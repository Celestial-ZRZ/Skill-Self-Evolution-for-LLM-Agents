"""Offline descriptive analysis of the frozen s7-course-r1 archive."""

# 创新点 7（见 reports/s8/技术创新报告.md 第 4.6 节）：S7 课程轮离线复算脚本。
# 只读原始日志与快照，复算配对成功率、成簇区间与分阶段用量，不调用环境或模型。

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from math import comb
from pathlib import Path
from random import Random
from statistics import mean, median

__all__ = ["analyze_course"]

_GROUPS = ("A", "B", "C1", "C2")
_CUTS = (5, 10, 15, 20)
_TECHNICAL = {"model_error", "environment_error", "interrupted"}


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _lines(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def _versioned(path, digest):
    value = _json(path)
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    if hashlib.sha256(canonical).hexdigest() != digest:
        raise ValueError(f"Archive digest mismatch: {path}")
    return value


def _usage(values):
    known = [u for u in values if u is not None]
    return {
        "requests": len(values), "unknown": len(values) - len(known),
        "input": sum(u["input_tokens"] for u in known),
        "output": sum(u["output_tokens"] for u in known),
    }


def _row(run):
    steps = run["steps"]
    result = run["result"]
    if result["step_count"] != len(steps) or result["success"] != (
        run["initial_won"] or any(step["won"] is True for step in steps)
    ):
        raise ValueError(f"Inconsistent result: {run['run_id']}")
    usage = _usage([step["usage"] for step in steps])
    return {
        "run_id": run["run_id"], "success": result["success"],
        "end": result["termination_reason"], "steps": len(steps),
        "executed_steps": sum(step["action"] is not None for step in steps),
        "first_input": steps[0]["usage"]["input_tokens"] if steps and steps[0]["usage"] else None,
        "first_action": steps[0]["action"] if steps else None,
        "known_tokens": usage["input"] + usage["output"], **usage,
    }


def _metrics(rows):
    steps = [r["steps"] for r in rows]
    first = [r["first_input"] for r in rows if r["first_input"] is not None]
    total = {k: sum(r[k] for r in rows) for k in ("input", "output", "requests", "unknown")}
    known_count = total["requests"] - total["unknown"]
    return {
        "n": len(rows), "success": sum(r["success"] for r in rows),
        "steps": mean(steps), "median_steps": median(steps),
        "executed_steps": mean(r["executed_steps"] for r in rows),
        "success_by_step": {k: sum(r["success"] and r["steps"] <= k for r in rows) for k in _CUTS},
        "ends": dict(Counter(r["end"] for r in rows)),
        "known_tokens_per_task": (total["input"] + total["output"]) / len(rows),
        "known_input_per_request": total["input"] / known_count if known_count else None,
        "known_first_input": mean(first) if first else None, **total,
    }


def _delta(left, right, key):
    return right[key] - left[key]


def _pair_stats(rows):
    if not rows:
        return {"n": 0}
    sd = [_delta(p["C1"], p["C2"], "steps") for p in rows]
    td = [_delta(p["C1"], p["C2"], "known_tokens") for p in rows]
    first = [p for p in rows if all(p[g]["first_input"] is not None for g in ("C1", "C2"))]
    fd = [_delta(p["C1"], p["C2"], "first_input") for p in first]
    complete = [p for p in rows if not (p["C1"]["unknown"] or p["C2"]["unknown"])]
    return {
        "n": len(rows), "n_complete_usage": len(complete),
        "steps_delta_sum": sum(sd), "steps_delta_median": median(sd),
        "known_tokens_delta_sum": sum(td), "known_tokens_delta_median": median(td),
        "steps_less_equal_more": [sum(x < 0 for x in sd), sd.count(0), sum(x > 0 for x in sd)],
        "known_tokens_less_equal_more": [sum(x < 0 for x in td), td.count(0), sum(x > 0 for x in td)],
        "first_input_n": len(fd), "first_input_delta_mean": mean(fd) if fd else None,
        "first_input_less_equal_more": [sum(x < 0 for x in fd), fd.count(0), sum(x > 0 for x in fd)],
        "first_action_changed_n": sum(
            p["C1"]["first_action"] != p["C2"]["first_action"] for p in first
        ),
        "group": {g: _metrics([p[g] for p in rows]) for g in ("C1", "C2")},
    }


def _pair_comparison(rows):
    buckets = {"both_won": [], "only_c1": [], "only_c2": [], "both_failed": []}
    names = {(True, True): "both_won", (True, False): "only_c1",
             (False, True): "only_c2", (False, False): "both_failed"}
    for pair in rows:
        buckets[names[pair["C1"]["success"], pair["C2"]["success"]]].append(pair)
    a, b = len(buckets["only_c1"]), len(buckets["only_c2"])
    return {
        "all": _pair_stats(rows), **{k: _pair_stats(v) for k, v in buckets.items()},
        "mcnemar_exact_p": min(1.0, 2 * sum(comb(a + b, k) for k in range(min(a, b) + 1)) / 2 ** (a + b)),
    }


def _bootstrap(rows):
    # Resample rooms as clusters; this does not resample the learning histories.
    rooms = defaultdict(list)
    for pair in rows:
        rooms[pair["room"]].append(pair)
    clusters = [(len(ps), sum(_delta(p["C1"], p["C2"], "success") for p in ps),
                 sum(_delta(p["C1"], p["C2"], "steps") for p in ps)) for ps in rooms.values()]
    rng = Random(20261219)
    success, steps = [], []
    for _ in range(10_000):
        selected = rng.choices(clusters, k=len(clusters))
        n, s, d = map(sum, zip(*selected))
        success.append(100 * s / n)
        steps.append(d / n)
    success.sort()
    steps.sort()
    return {
        "room_count": len(clusters), "replicates": len(success),
        "success_delta_pp_pct95": [success[249], success[9749]],
        "steps_delta_pct95": [steps[249], steps[9749]],
    }


def _role_usage(archive, phases):
    ledger = archive / "_runtime" / "s7-budget"
    requests = _lines(ledger / "api_budget.jsonl")
    returned = _lines(ledger / "api_usage.jsonl")
    by_id = {u["request_id"]: u for u in returned}
    ids = {r["request_id"] for r in requests}
    if len(ids) != len(requests) or len(by_id) != len(returned) or ids != set(by_id):
        raise ValueError("Request and response ledgers must pair one-to-one")
    starts = sorted((min(r["started_at"] for r in runs), phase) for phase, runs in phases.items())
    by_phase = {phase: defaultdict(list) for phase in phases}
    for r in requests:
        possible = [phase for start, phase in starts if start <= r["created_at"]]
        if not possible:
            raise ValueError("Request precedes all archived phases")
        by_phase[possible[-1]][r["role"]].append(by_id[r["request_id"]]["usage"])
    result = {phase: {role: _usage(values) for role, values in roles.items()}
              for phase, roles in by_phase.items()}
    for phase, runs in phases.items():
        expected = _usage([step["usage"] for r in runs for step in r["steps"]])
        if result[phase]["action"] != expected:
            raise ValueError(f"Action ledger and run traces disagree: {phase}")
    return result


def _evolution(root, group):
    session = root / "data" / "s7-course-r1" / "sessions" / f"s7-{group.lower()}"
    outcomes = _lines(session / "outcomes.jsonl")
    gates = [s["gate_result"] for s in _lines(session / "stages.jsonl") if s["gate_result"]]
    accepted = [g["l2"] for g in gates if g["decision"] == "ACCEPT" and g["l2"]]
    dims = [f"d{i}" for i in range(1, 6)]
    return {
        "outcomes": dict(Counter(x["status"] for x in outcomes)),
        "initial_decisions": dict(Counter(g["decision"] for g in gates if g["revision_attempt"] == 0)),
        "accepted_with_l2": len(accepted),
        "accepted_nonpass_by_dimension": {d: sum(r[d]["status"] != "PASS" for r in accepted) for d in dims},
        "accepted_nonpass_count": dict(Counter(sum(r[d]["status"] != "PASS" for d in dims) for r in accepted)),
    }


def analyze_course(root: Path) -> dict:
    """Read the unmodified course archive and return JSON-compatible metrics."""
    archive = root / "logs" / "s7-course-r1"
    groups = _json(archive / "first-summary.json")["groups"]
    tasks = [entry["task"] for entry in _json(root / "data" / "s7" / "pool-test-course-60.json")["entries"]]
    if len(tasks) != 60 or len({t["task_id"] for t in tasks}) != 60:
        raise ValueError("Expected 60 unique held-out tasks")
    phases = {}
    for g in _GROUPS:
        ordered, digests = groups[g]["run_ids"], groups[g]["run_digests"]
        if len(ordered) != len(tasks) or len(set(ordered)) != len(tasks) or set(ordered) != set(digests):
            raise ValueError(f"Incorrect first-run manifest: {g}")
        phases[g] = [_versioned(archive / g / rid / "run.jsonl", digests[rid]) for rid in ordered]
        if [r["task"] for r in phases[g]] != tasks or [r["run_id"] for r in phases[g]] != ordered:
            raise ValueError(f"Task order mismatch: {g}")
    rows = []
    by_type = defaultdict(list)
    for i, task in enumerate(tasks):
        runs = [phases[g][i] for g in _GROUPS]
        if len({(r["initial_observation"], r["execution"]["max_steps"]) for r in runs}) != 1:
            raise ValueError(f"Initial state or step budget mismatch: {task['task_id']}")
        entry = {"index": i + 1, "type": task["task_type"], "task_text": task["task_text"],
                 "room": task["game_id"].split("/")[-2].rsplit("-", 1)[-1],
                 **{g: _row(r) for g, r in zip(_GROUPS, runs)}}
        rows.append(entry)
        by_type[entry["type"]].append(entry)
    if sorted(map(len, by_type.values())) != [10] * 6:
        raise ValueError("Expected six task types with ten runs per type")
    for g in ("C1", "C2"):
        learn = [_json(p) for p in (archive / g / "learn").glob("*/run.jsonl")]
        if len(learn) != 48 or any(r["task"]["dataset_split"] != "train" for r in learn):
            raise ValueError(f"Expected 48 learning traces: {g}")
        phases[f"{g}-learn"] = learn
    mapping, = _json(archive / "C2" / "retry-result.json")["mapping"]
    rid = mapping["retry_run_id"]
    retry = _versioned(archive / "C2-retry" / rid / "run.jsonl", mapping["retry_digest"])
    i = groups["C2"]["run_ids"].index(mapping["original_run_id"])
    if (rows[i]["C2"]["end"] not in _TECHNICAL or retry["task"] != tasks[i] or retry["run_id"] != rid
            or mapping["original_digest"] != groups["C2"]["run_digests"][mapping["original_run_id"]]):
        raise ValueError("Invalid technical retry mapping")
    retry_rows = rows[:]
    retry_rows[i] = {**rows[i], "C2": _row(retry)}
    phases["C2-retry"] = [retry]
    return {
        "groups": {g: _metrics([p[g] for p in rows]) for g in _GROUPS},
        "by_type": {t: _pair_comparison(ps) for t, ps in by_type.items()},
        "pairs": _pair_comparison(rows), "bootstrap": _bootstrap(rows),
        "nontechnical": _pair_stats([p for p in rows if all(p[g]["end"] not in _TECHNICAL for g in ("C1", "C2"))]),
        "with_retry": _pair_comparison(retry_rows)["all"],
        "phase_roles": _role_usage(archive, phases),
        "evolution": {g: _evolution(root, g) for g in ("C1", "C2")}, "tasks": rows,
    }


def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."), help="repository root")
    args = parser.parse_args()
    print(json.dumps(analyze_course(args.root), ensure_ascii=True, indent=2))


if __name__ == "__main__":
    _main()
