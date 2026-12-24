"""Audit archived S7 C2 runs and reconstruct within-round comparisons offline."""

# 创新点 7（见 reports/s8/技术创新报告.md 第 4.6 节）：S7 历史门控试跑离线审计脚本。
# 按轮分别复算 C1/C2 配对结果，不合并不同配置或重复任务的分母。

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from math import comb
from pathlib import Path
from statistics import mean

__all__ = ["analyze_gate_history"]

_TECHNICAL = {"model_error", "environment_error", "interrupted"}


def _records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _traces(directory):
    traces = [json.loads(p.read_text(encoding="utf-8")) for p in directory.glob("*/run.jsonl")]
    for run in traces:
        result = run["result"]
        won = run["initial_won"] or any(s["won"] is True for s in run["steps"])
        if result["step_count"] != len(run["steps"]) or result["success"] != won or (
            (result["termination_reason"] == "success") != won
        ):
            raise ValueError(f"Inconsistent trace: {run['run_id']}")
    return sorted(traces, key=lambda r: (r["started_at"], r["run_id"]))


def _task_key(run):
    return run["task"]["task_id"], run["task"]["seed"]


def _usage(usages):
    n = len(usages)
    known = [u for u in usages if u is not None]
    ti = sum(u["input_tokens"] for u in known)
    to = sum(u["output_tokens"] for u in known)
    return {"requests": n, "unknown": n - len(known), "input": ti, "output": to, "known_tokens": ti + to}


def _trace_usage(runs):
    return _usage([s["usage"] for r in runs for s in r["steps"]])


def _group(runs):
    if not runs:
        return {"n": 0}
    counts = dict(Counter(run["result"]["termination_reason"] for run in runs))
    usage = _trace_usage(runs)
    n = len(runs)
    return {
        "n": n, "success": counts.get("success", 0), "ends": counts,
        "steps_per_task": usage["requests"] / n,
        "known_tokens_per_task": usage["known_tokens"] / n,
        **usage,
    }


def _paired(left, right):
    if left.keys() != right.keys():
        raise ValueError("C1/C2 evaluation task and seed sets differ")
    pairs = [(run, right[k]) for k, run in left.items()]
    for a, b in pairs:
        if any(a[k] != b[k] for k in ("task", "initial_observation", "model", "code_revision", "environment_version")):
            raise ValueError(f"Evaluation identity mismatch: {_task_key(a)}")
        if a["execution"]["max_steps"] != b["execution"]["max_steps"]:
            raise ValueError(f"Evaluation step budget mismatch: {_task_key(a)}")
    return pairs


def _paired_metrics(pairs):
    categories = Counter(tuple(r["result"]["success"] for r in p) for p in pairs)
    shared = [p for p in pairs if all(r["result"]["success"] for r in p)]
    both_known_first = [p for p in pairs if all(r["steps"] and r["steps"][0]["usage"] is not None for r in p)]
    diff = [b["steps"][0]["usage"]["input_tokens"] - a["steps"][0]["usage"]["input_tokens"]
            for a, b in both_known_first]
    c1, c2 = categories[True, False], categories[False, True]
    return {
        "groups": {g: _group([p[i] for p in pairs]) for i, g in enumerate(("C1", "C2"))},
        "both_won": len(shared), "only_c1": c1, "only_c2": c2, "both_failed": categories[False, False],
        "both_won_groups": {g: _group([p[i] for p in shared]) for i, g in enumerate(("C1", "C2"))},
        "first_input_delta": {"longer": sum(d > 0 for d in diff), "shorter": sum(d < 0 for d in diff),
                              "equal": diff.count(0), "mean": mean(diff) if diff else None},
        "mcnemar_exact_p": min(1.0, 2 * sum(comb(c1 + c2, k) for k in range(min(c1, c2) + 1)) / 2 ** (c1 + c2)),
    }


def _gate(session):
    stages = _records(session / "stages.jsonl")
    gates = [s["gate_result"] for s in stages if s.get("gate_result")]
    scored = [g["l2"] for g in gates if g.get("l2")]
    accepted = [g["l2"] for g in gates if g.get("l2") and g["decision"] == "ACCEPT"]
    p0 = [g for g in gates if g["revision_attempt"] == 0]
    return {
        "library_mode": json.loads((session / "session.json").read_text(encoding="utf-8"))["library_mode"],
        "outcomes": dict(Counter(o["status"] for o in _records(session / "outcomes.jsonl"))),
        "gate_modes": sorted({g["gate_mode"] for g in gates}),
        "generator_versions": sorted({s["proposal"]["generator_prompt_version"] for s in stages if s.get("proposal")}),
        "reviewer_versions": sorted({l2["reviewer_prompt_version"] for l2 in scored}),
        "l2_results": len(scored), "accepted_with_l2": len(accepted),
        "accepted_with_d2_nonpass": sum(r["d2"]["status"] != "PASS" for r in accepted),
        "initial_decisions": dict(Counter(g["decision"] for g in p0)),
    }


def _learn_roles(ledger, learned, evaluated, *, shared):
    reqs = _records(ledger / "api_budget.jsonl")
    returned = _records(ledger / "api_usage.jsonl")
    ids = {r["request_id"] for r in reqs}
    returned_by_id = {r["request_id"]: r["usage"] for r in returned}
    if len(ids) != len(reqs) or len(returned) != len(ids) or ids != returned_by_id.keys():
        raise ValueError(f"Unpaired ledger: {ledger}")
    if shared:
        start, end = learned[0]["started_at"], evaluated[0]["started_at"]
        reqs = [r for r in reqs if start <= r["created_at"] < end]
    by_role = defaultdict(list)
    for r in reqs:
        by_role[r["role"]].append(returned_by_id[r["request_id"]])
    result = {role: _usage(values) for role, values in by_role.items()}
    action_usage = _trace_usage(learned)
    if result.get("action") != action_usage:
        raise ValueError(f"Learning action usage differs from ledger: {ledger}")
    return result


def _round(root, archive):
    groups, first = {}, {}
    for g in ("C1", "C2"):
        assessed = _traces(archive / g)
        if not assessed:
            continue
        learned = _traces(archive / g / "learn")
        if not learned or any(r["task"]["dataset_split"] != "train" for r in learned) or any(
            r["task"]["dataset_split"] not in ("test", "validation") or r["model"]["provider"] != "deepseek"
            for r in assessed
        ):
            raise ValueError(f"Unexpected split or model in {archive}/{g}")
        session = root / "data" / archive.name / "sessions" / f"s7-{g.lower()}"
        local = session / "api_budget.jsonl"
        shared = not local.is_file()
        ledger = archive / "_runtime" / "s7-budget" if shared else session
        usage = _learn_roles(ledger, learned, assessed, shared=shared)
        first[g] = {}
        repeats = []
        for run in assessed:
            k = _task_key(run)
            if k in first[g]:
                repeats.append(run)
            else:
                first[g][k] = run
        type_first = defaultdict(list)
        for run in first[g].values():
            type_first[run["task"]["task_type"]].append(run)
        groups[g] = {
            "first": _group(list(first[g].values())), "extra_attempts": _group(repeats),
            "first_by_type": {t: _group(rs) for t, rs in sorted(type_first.items())},
            "all_evaluation_attempts": _group(assessed), "learned": _group(learned), "learning_roles": usage,
            "gate": _gate(session), "snapshot_ids": sorted({r["execution"]["skill_snapshot_id"] for r in assessed}),
        }
    if "C1" in groups:
        c1 = groups["C1"]
        if (c1["gate"]["gate_modes"] != ["naive"] or c1["gate"]["l2_results"]
                or c1["learning_roles"].get("reviewer", {}).get("requests", 0)):
            raise ValueError(f"C1 must be naive without Reviewer activity: {archive}")
    if groups["C2"]["gate"]["gate_modes"] != ["quality_gated"]:
        raise ValueError(f"C2 must contain only quality_gated decisions: {archive}")
    active = groups["C2"]["gate"]["l2_results"] > 0
    reviewers = groups["C2"]["learning_roles"].get("reviewer", {}).get("requests", 0)
    if active and not reviewers:
        raise ValueError(f"C2 L2 results have no Reviewer ledger entries: {archive}")
    category = "gate_not_reached" if not active else "paired" if "C1" in groups else "gated_only"
    paired = None
    if "C1" in groups:
        pairs = _paired(first["C1"], first["C2"])
        by_type = defaultdict(list)
        for pair in pairs:
            by_type[pair[0]["task"]["task_type"]].append(pair)
        paired = {
            "all": _paired_metrics(pairs), "by_type": {t: _paired_metrics(ps) for t, ps in sorted(by_type.items())},
            "no_technical_failures": _paired_metrics([
                p for p in pairs if all(r["result"]["termination_reason"] not in _TECHNICAL for r in p)
            ]),
        }
    retries = _traces(archive / "C2-retry")
    if retries:
        merged = first["C2"].copy()
        for run in retries:
            old = merged[_task_key(run)]
            if (old["result"]["termination_reason"] not in _TECHNICAL or old["task"] != run["task"]
                    or old["execution"] != run["execution"] or old["model"]["parameters"] != run["model"]["parameters"]):
                raise ValueError(f"Invalid retry: {run['run_id']}")
            merged[_task_key(run)] = run
        paired["after_c2_technical_retry"] = _paired_metrics(_paired(first["C1"], merged))
        paired["c2_retry_attempts"] = _group(retries)
    return {"category": category, "groups": groups, "paired": paired,
            "evaluation_task_ids": sorted({k[0] for k in first["C2"]})}


def analyze_gate_history(root: Path) -> dict:
    """Summarize every archived DeepSeek S7 round with C2 traces."""
    logs = root / "logs"
    rounds = {p.name: _round(root, p) for p in sorted(logs.glob("s7-*"))
              if any((p / "C2").glob("*/run.jsonl"))}
    if not rounds:
        raise ValueError("No archived S7 C2 evaluation found")
    paired = [r for r in rounds.values() if r["category"] == "paired"]
    return {"rounds": rounds,
            "unique_paired_task_count": len({t for r in paired for t in r["evaluation_task_ids"]})}


def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    print(json.dumps(analyze_gate_history(args.root), ensure_ascii=True, indent=2))


if __name__ == "__main__":
    _main()
