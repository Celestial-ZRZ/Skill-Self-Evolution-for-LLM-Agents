"""S7 Top-k 扫描：冻结同一份 Skill 快照，只改变检索注入条数，比较成功率与上下文成本。

变量隔离：快照固定、任务固定、模型参数固定，唯一变量是 `retrieval.top_k`。

用法：
    # 用某个会话演化出的快照
    python scripts/run_s7_topk.py --config configs/s7-full.yaml \
        --from-session data/s7-full/sessions/s7-c1 --ks 1,3,5 \
        --out logs/s7-topk --allow-paid-api

    # 或用人工种子快照
    python scripts/run_s7_topk.py --config configs/s7-full.yaml \
        --snapshot skills/seed-v1 --ks 1,3,5 --out logs/s7-topk-seed --allow-paid-api
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from skillevo.agent import AgentLoop
from skillevo.alfworld_pool import PooledAlfworldEnvironment
from skillevo.experiment import build_client, load_s7_settings, run_static, summarize
from skillevo.skill_store import load_snapshot
from skillevo.taskpool import TaskPool


def resolve_snapshot(*, from_session: Path | None, snapshot: Path | None):
    if bool(from_session) == bool(snapshot):
        raise SystemExit("必须且只能指定 --from-session 或 --snapshot 之一")
    if snapshot is not None:
        return load_snapshot(Path(snapshot)), f"snapshot:{Path(snapshot).as_posix()}"
    active = json.loads((from_session / "active.json").read_text(encoding="utf-8"))
    if not active.get("snapshot_id"):
        raise SystemExit("该会话没有 Active 快照（空库）")
    path = from_session / "snapshots" / active["snapshot_id"]
    return load_snapshot(path), f"session:{from_session.name}/{active['snapshot_id'][:16]}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--from-session", type=Path)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--ks", default="1,3,5", help="逗号分隔的 top_k，例如 1,3,5")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--allow-paid-api", action="store_true")
    args = parser.parse_args(argv)

    settings = load_s7_settings(args.config)
    ks = [int(item) for item in args.ks.split(",") if item.strip()]
    if not ks or any(k < 1 for k in ks):
        parser.error("--ks 必须是正整数列表")
    if len(set(ks)) != len(ks):
        parser.error("--ks 不能重复")

    snapshot, label = resolve_snapshot(from_session=args.from_session, snapshot=args.snapshot)
    if snapshot.skill_count == 0:
        raise SystemExit("快照为空")
    if max(ks) > snapshot.skill_count:
        print(f"警告：top_k={max(ks)} 超过快照 Skill 数 {snapshot.skill_count}，实际注入将受上限约束")

    pool = TaskPool.model_validate_json(Path(settings.test_pool).read_text(encoding="utf-8"))
    tasks = pool.tasks("test")
    client = build_client(settings.action_model, allow_paid_api=args.allow_paid_api)
    environment = PooledAlfworldEnvironment(settings.environment_config, pool)
    loop = AgentLoop(environment, client, max_steps=settings.max_steps,
                     experiment_id=f"{settings.experiment_id}-topk")

    report: dict[str, object] = {
        "experiment_id": f"{settings.experiment_id}-topk",
        "snapshot": label,
        "skill_count": snapshot.skill_count,
        "tasks": len(tasks),
        "runs": {},
    }
    try:
        for k in ks:
            retrieval = settings.retrieval.model_copy(update={"top_k": k})
            print(f"--- top_k={k} ---")
            runs = run_static(loop, tasks, snapshot, args.out / f"k{k}", retrieval=retrieval)
            summary = summarize(runs)
            summary["termination"] = dict(Counter(r.result.termination_reason for r in runs))
            summary["avg_injected"] = round(
                sum(len(r.execution.injected_skill_ids) for r in runs) / len(runs), 2)
            summary["avg_input_tokens"] = round(
                (summary["input_tokens"] / len(runs)), 1)
            report["runs"][f"k{k}"] = summary
            print(f"  {summary['success']}/{summary['n']} = {summary['success_rate']*100:.1f}%"
                  f" | 平均注入 {summary['avg_injected']} 条 | 平均输入 {summary['avg_input_tokens']} tokens"
                  f" | 步数 {summary['avg_steps']:.1f}")
    finally:
        environment.close()
        close = getattr(client, "close", None)
        if callable(close):
            close()

    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "summary.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"汇总写入 {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
