"""补跑评估阶段的技术失败任务（model_error / environment_error / interrupted）。

只重跑"技术失败"的任务，成功/失败（业务）结果保持不变，用于修复网络抖动造成的样本丢失。
不会改动学习阶段与冻结快照。

用法：
    python scripts/rerun_failed.py --config configs/s7-full.yaml --group C2 \
        --out logs/s7-full/C2-retry --allow-paid-api
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from skillevo.agent import AgentLoop
from skillevo.alfworld_pool import PooledAlfworldEnvironment
from skillevo.experiment import build_client, load_s7_settings, run_dynamic_eval
from skillevo.runlog import read_task_runs
from skillevo.skill_store import load_snapshot
from skillevo.taskpool import TaskPool

TECHNICAL = {"model_error", "environment_error", "interrupted"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--group", required=True, choices=["A", "B", "C1", "C2"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--allow-paid-api", action="store_true")
    args = parser.parse_args(argv)

    settings = load_s7_settings(args.config)
    source = settings.output_dir / args.group
    existing = list(read_task_runs(source))
    failed = [run.task for run in existing if run.result.termination_reason in TECHNICAL]
    print(f"{args.group}: 共 {len(existing)} 关，其中技术失败 {len(failed)} 关")
    if not failed:
        print("无需补跑")
        return 0

    print("失败原因分布:", dict(Counter(
        run.result.termination_reason for run in existing
        if run.result.termination_reason in TECHNICAL)))
    for task in failed:
        print("  待补跑:", task.task_id)

    pool = TaskPool.model_validate_json(Path(settings.test_pool).read_text(encoding="utf-8"))
    snapshot = None
    if args.group in ("C1", "C2"):
        session = settings.session_root / f"s7-{args.group.lower()}"
        active = json.loads((session / "active.json").read_text(encoding="utf-8"))
        if active.get("snapshot_id"):
            snapshot = load_snapshot(session / "snapshots" / active["snapshot_id"])
    else:
        snapshot = load_snapshot(settings.seed_snapshot_dir)

    client = build_client(settings.action_model, allow_paid_api=args.allow_paid_api)
    environment = PooledAlfworldEnvironment(settings.environment_config, pool)
    loop = AgentLoop(environment, client, max_steps=settings.max_steps,
                     experiment_id=settings.experiment_id)
    try:
        if args.group == "A":
            from skillevo.runlog import run_logged_task
            runs = tuple(run_logged_task(loop, task, args.out) for task in failed)
        elif args.group == "B":
            from skillevo.static_skill import run_static_task
            from skillevo.retrieval import KeywordRetriever
            retriever = KeywordRetriever(settings.retrieval)
            runs = tuple(run_static_task(loop, task, snapshot, args.out, retriever=retriever)
                         for task in failed)
        else:
            runs = run_dynamic_eval(
                loop, tuple(failed), snapshot, args.out,
                session_id=f"s7-{args.group.lower()}", retrieval=settings.retrieval,
            )
    finally:
        environment.close()
        close = getattr(client, "close", None)
        if callable(close):
            close()

    print("补跑结果:", dict(Counter(run.result.termination_reason for run in runs)))
    print(f"日志写入 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
