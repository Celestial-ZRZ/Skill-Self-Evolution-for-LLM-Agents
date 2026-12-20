"""S7 逐阶段归因：把一次学习会话拆成 GENERATE / L0 / L1 / L2 / REVISION / COMMIT 六段统计。

用于回答"某项改动作用在流水线的哪一段"，而不是只看最终成功率。

用法：
    python scripts/analyze_pipeline.py --session data/s7-v7/sessions/s7-c2 \
        --logs logs/s7-v7/C2 [--session ... --logs ...]
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from skillevo.runlog import read_task_runs

INSTANCE_COMMAND = re.compile(
    r"""['"][^'"]{0,60}\b(go to|take|move|examine|use|open|close|put)\b[^'"]{0,60}['"]""", re.I
)
INSTANCE_NUMBER = re.compile(r"\b[a-z]{3,}\s\d+\b", re.I)
PLACEHOLDER = re.compile(r"<[a-z_]+>")


def _draft_text(draft: dict) -> str:
    return " ".join([
        draft.get("description", ""), *draft.get("procedure", []),
        *draft.get("applicable_conditions", []), *(draft.get("pitfalls") or []),
    ])


def draft_metrics(draft: dict | None) -> dict:
    if not draft:
        return {}
    procedure = draft.get("procedure", []) or []
    return {
        "instance_commands": len(INSTANCE_COMMAND.findall(_draft_text(draft))),
        "instance_numbers": len(INSTANCE_NUMBER.findall(_draft_text(draft))),
        "steps": len(procedure),
        "steps_with_placeholder": sum(1 for step in procedure if PLACEHOLDER.search(step)),
        "task_types": len(draft.get("task_types") or []),
    }


def analyze(session: Path, logs: Path) -> dict:
    stages = [json.loads(line) for line in
              (session / "stages.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]

    out: dict[str, object] = {"tasks": len(list(read_task_runs(logs)))}

    # ── GENERATE ──────────────────────────────────────────────
    proposals = [s for s in stages if s.get("stage") == "PROPOSAL" and s.get("proposal")]
    p0_metrics = [draft_metrics((s["proposal"] or {}).get("skill_draft")) for s in proposals]
    drafted = [m for m in p0_metrics if m]  # 只统计真正带草稿的提案（排除 NO_CHANGE）
    versions = Counter((s["proposal"] or {}).get("generator_prompt_version") for s in proposals)
    out["generate"] = {
        "proposals": len(proposals),
        "prompt_versions": dict(versions),
        "with_skill_draft": len(drafted),
        "with_instance_commands": sum(1 for m in drafted if m.get("instance_commands")),
        "with_instance_numbers": sum(1 for m in drafted if m.get("instance_numbers")),
        "avg_placeholder_ratio": round(
            sum((m["steps_with_placeholder"] / m["steps"]) for m in drafted if m.get("steps"))
            / max(1, sum(1 for m in drafted if m.get("steps"))), 3),
        "avg_task_types": round(
            sum(m.get("task_types", 0) for m in drafted) / max(1, len(drafted)), 2),
    }

    # ── GATE (L0 / L1 / L2 / 决策) ────────────────────────────
    gates = [s["gate_result"] for s in stages
             if s.get("stage") in ("GATE", "REVISION_GATE") and s.get("gate_result")]
    l0_codes = Counter()
    l1_status = Counter()
    dims = Counter()
    decisions = Counter()
    for gate in gates:
        for issue in (gate.get("l0") or {}).get("issues", []):
            l0_codes[issue.get("code")] += 1
        for check in gate.get("l1") or []:
            l1_status[check.get("status")] += 1
        review = gate.get("l2") or {}
        for key in ("d1", "d2", "d3", "d4", "d5"):
            block = review.get(key) or {}
            if block:
                dims[(key, block.get("status"))] += 1
        decisions[gate.get("decision")] += 1
    out["l0"] = dict(l0_codes) or "无问题（未触发任何 L0 规则）"
    out["l1"] = dict(l1_status) or "（naive 模式不执行 L1）"
    out["l2"] = {
        key: {status: dims[(key, status)] for status in ("PASS", "PARTIAL", "FAIL")
              if dims[(key, status)]}
        for key in ("d1", "d2", "d3", "d4", "d5")
        if any(dims[(key, status)] for status in ("PASS", "PARTIAL", "FAIL"))
    } or "（naive 模式不执行 L2）"
    out["decisions"] = dict(decisions)

    # ── REVISION（P0 → P1 的变化）─────────────────────────────
    revisions = [s for s in stages if s.get("stage") == "REVISION" and s.get("proposal")]
    pairs = []
    by_id = {s["proposal"]["proposal_id"]: s["proposal"] for s in proposals}
    for revision in revisions:
        revised = revision["proposal"]
        original = by_id.get(revised.get("revision_of") or "")
        if not original:
            continue
        pairs.append((draft_metrics(original.get("skill_draft")),
                      draft_metrics(revised.get("skill_draft")),
                      revised.get("operation")))
    out["revision"] = {
        "count": len(revisions),
        "pairs": pairs,
    }

    # ── COMMIT（更新与最终库）──────────────────────────────────
    updates = [json.loads(line) for line in
               (session / "updates.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    active = json.loads((session / "active.json").read_text(encoding="utf-8"))
    skills = []
    if active.get("snapshot_id"):
        path = session / "snapshots" / active["snapshot_id"] / "skills.jsonl"
        skills = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    out["commit"] = {
        "updates": dict(Counter(u.get("status") for u in updates)),
        "operations": dict(Counter(u.get("operation") for u in updates if u.get("status") == "UPDATED")),
        "skills": len(skills),
        "skill_metrics": [draft_metrics(s) | {"skill_id": s["skill_id"]} for s in skills],
    }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, action="append", required=True)
    parser.add_argument("--logs", type=Path, action="append", required=True)
    args = parser.parse_args(argv)
    if len(args.session) != len(args.logs):
        parser.error("--session 与 --logs 必须成对出现")
    for session, logs in zip(args.session, args.logs):
        print("=" * 78)
        print(f"会话 {session}")
        print(json.dumps(analyze(session, logs), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
