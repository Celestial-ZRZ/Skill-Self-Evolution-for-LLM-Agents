"""S7 质量门控负面效果诊断：定位 C2（Gated）低于 C1（Naive）的机制。

分四层取证：
1. 行为层：两组评估运行的终止原因分布；
2. 文本层：两组最终 Skill 的具体命令示例密度；
3. 门控层：D2（可泛化性）判定与实际决策的对应关系；
4. 机制层：重放每组每关的最后一个决策步，检查模型输出是否在合法动作列表内。

前 3 层只读日志，不调用模型；第 4 层需要 `--replay` 并产生真实 API 调用。

用法：
    # 只做离线统计
    python scripts/analyze_gate_harm.py --group C2
    # 加做重放（需授权）
    python scripts/analyze_gate_harm.py --group C1 --group C2 --replay --allow-paid-api
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from skillevo.agent import decision_messages
from skillevo.dynamic_skill import build_dynamic_context
from skillevo.environment import Observation
from skillevo.experiment import load_s7_settings
from skillevo.llm import DeepSeekClient, DeepSeekParameters
from skillevo.runlog import read_task_runs
from skillevo.skill_store import load_snapshot

SESSIONS = Path("data/s7-deepseek-r2/sessions")
LOGS = Path("logs/s7-deepseek-r2")


def termination_stats(group: str) -> dict:
    runs = list(read_task_runs(LOGS / group))
    reasons = Counter(run.result.termination_reason for run in runs)
    per_type: dict[str, Counter] = {}
    for run in runs:
        per_type.setdefault(run.task.task_type, Counter())[run.result.termination_reason] += 1
    return {"total": len(runs), "reasons": reasons, "per_type": per_type}


def skill_text_stats(group: str) -> dict:
    base = SESSIONS / f"s7-{group.lower()}"
    active = json.loads((base / "active.json").read_text(encoding="utf-8"))
    path = base / "snapshots" / active["snapshot_id"] / "skills.jsonl"
    skills = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    quoted = must = admissible = words = 0
    for skill in skills:
        text = " ".join(
            [skill["description"], *skill["procedure"],
             *skill["applicable_conditions"], *(skill.get("pitfalls") or [])]
        )
        quoted += len(re.findall(r"'[a-z][^']{2,40}'", text))
        must += len(re.findall(r"\bmust\b", text, re.I))
        admissible += len(re.findall(r"admissible", text, re.I))
        words += len(text.split())
    return {
        "skills": len(skills), "words": words, "quoted_commands": quoted,
        "must": must, "admissible": admissible,
    }


def gate_stats(group: str) -> dict:
    base = SESSIONS / f"s7-{group.lower()}"
    decisions = Counter()
    d2_vs_decision: Counter = Counter()
    l1_status = Counter()
    dim_status: Counter = Counter()
    for line in (base / "stages.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record.get("stage") not in ("GATE", "REVISION_GATE"):
            continue
        gate = record.get("gate_result") or {}
        if not gate:
            continue
        decisions[gate.get("decision")] += 1
        for check in gate.get("l1") or []:
            l1_status[check.get("status")] += 1
        review = gate.get("l2") or {}
        if not review:
            continue
        for key in ("d1", "d2", "d3", "d4", "d5"):
            block = review.get(key) or {}
            if block:
                dim_status[(key, block.get("status"))] += 1
        d2_vs_decision[((review.get("d2") or {}).get("status"), gate.get("decision"))] += 1
    return {
        "decisions": decisions, "l1_status": l1_status,
        "dim_status": dim_status, "d2_vs_decision": d2_vs_decision,
    }


def replay_group(group: str, task_type: str, *, allow_paid_api: bool) -> list[dict]:
    """重放每关的最后一个决策步，返回模型输出与合法性。"""
    settings = load_s7_settings(Path("configs/s7-experiment.deepseek.example.yaml"))
    client = DeepSeekClient(
        "deepseek-flash",
        DeepSeekParameters(thinking="disabled", max_tokens=128, timeout_seconds=30, temperature=0),
        allow_paid_api=allow_paid_api,
    )
    base = SESSIONS / f"s7-{group.lower()}"
    results = []
    for run in read_task_runs(LOGS / group):
        if run.task.task_type != task_type or not run.steps:
            continue
        snapshot_id = run.execution.skill_snapshot_id
        snapshot = load_snapshot(base / "snapshots" / snapshot_id) if snapshot_id else None
        context = build_dynamic_context(
            run.task, snapshot, session_id=f"s7-{group.lower()}", config=settings.retrieval,
        )
        last = run.steps[-1]
        state = Observation(text=last.observation_before,
                            admissible_actions=last.admissible_actions, done=False, won=False)
        trace = run.model_copy(update={"steps": run.steps[:-1]})
        reply = client.complete(decision_messages(trace, state, context))
        try:
            action = json.loads(reply.content).get("action")
        except (ValueError, AttributeError):
            action = reply.content
        results.append({
            "task_id": run.task.task_id,
            "success": run.result.success,
            "reason": run.result.termination_reason,
            "recorded_action": last.action,
            "replayed_action": action,
            "legal": action in state.admissible_actions,
        })
    close = getattr(client, "close", None)
    if callable(close):
        close()
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", action="append", required=True, choices=["A", "B", "C1", "C2"])
    parser.add_argument("--replay", action="store_true", help="重放最后决策步（产生真实 API 调用）")
    parser.add_argument("--task-type", default="look_at_obj_in_light")
    parser.add_argument("--allow-paid-api", action="store_true")
    args = parser.parse_args(argv)

    for group in args.group:
        print("=" * 74)
        print(f"组 {group}")
        stats = termination_stats(group)
        print(f"  评估 {stats['total']} 关，终止原因: {dict(stats['reasons'])}")
        for task_type, counter in sorted(stats["per_type"].items()):
            print(f"    {task_type:<32} {dict(counter)}")

        texts = skill_text_stats(group)
        print(f"  Skill 文本: {texts['skills']} 条 / {texts['words']} 词 / "
              f"引号内具体命令 {texts['quoted_commands']} 处 / must {texts['must']} / "
              f"admissible {texts['admissible']}")

        gates = gate_stats(group)
        print(f"  Gate 决策: {dict(gates['decisions'])}")
        if gates["dim_status"]:
            for key in ("d1", "d2", "d3", "d4", "d5"):
                row = {status: gates["dim_status"][(key, status)]
                       for status in ("PASS", "PARTIAL", "FAIL")
                       if gates["dim_status"][(key, status)]}
                print(f"    {key}: {row}")
            print(f"  D2 状态 → 最终决策: {dict(gates['d2_vs_decision'])}")

        if args.replay:
            if not args.allow_paid_api:
                parser.error("--replay 需要显式 --allow-paid-api")
            print(f"  重放 {args.task_type} 的最后一个决策步：")
            rows = replay_group(group, args.task_type, allow_paid_api=args.allow_paid_api)
            illegal = 0
            for row in rows:
                illegal += not row["legal"]
                print(f"    {'成功' if row['success'] else '失败'} "
                      f"原动作={row['recorded_action']!r} 重放={row['replayed_action']!r} "
                      f"合法={row['legal']}")
            print(f"    -> 重放合法 {len(rows) - illegal} / 非法 {illegal}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
