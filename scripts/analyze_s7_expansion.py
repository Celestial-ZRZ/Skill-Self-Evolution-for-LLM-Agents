"""Verify both completed S7 expansion rounds and export descriptive metrics offline."""

# 创新点 7（见 reports/s8/技术创新报告.md 第 4.6 节）：S7 门控扩样离线复算脚本。
# 只读归档，复核两轮门控对照的逐关配对、失败阶段与分角色用量。

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
import hashlib
import json
from math import ceil, comb
from pathlib import Path
import re
from statistics import mean, median

__all__ = ["analyze_expansion"]

_GROUPS = ("C1", "C2")
_ROUNDS = ("s7-gate-expansion-r1", "s7-gate-expansion-r2")
_PIN = "155c87b32ff051f4a87fd27b4418ce74e973f21e"
# Bind the two archived experiment.json files independently of the supplied
# summary. These identities cover settings, prompts, pools, seeds and source.
_IDENTITIES = {
    "s7-gate-expansion-r1": "9740c8082e142c47f79dbd827d8e48c57541cc7d768f5de44fac894e428424cc",
    "s7-gate-expansion-r2": "d992146bd2afbfe428a2d424b2eb3672ef43425fec77ff7d4dcc0dcc7e2d7d28",
}
_TECHNICAL = {"model_error", "environment_error", "interrupted"}
_TRANSFORMS = {f"pick_{word}_then_place_in_recep": word for word in ("clean", "cool", "heat")}
_LIGHT = "look_at_obj_in_light"
_TWO = "pick_two_obj_and_place"
_SIMPLE = "pick_and_place_simple"
_NAME = r"[a-z]+ \d+"
_ACTION = re.compile(rf"(take|move|clean|cool|heat) ({_NAME}) (from|to|with) ({_NAME})")


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _digest(value, *, compact=False):
    options = {"separators": (",", ":")} if compact else {}
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, **options).encode()).hexdigest()


def _kind(name):
    return name.partition(" ")[0]


def _milestones(run):
    task = run["task"]
    task_type = task["task_type"]
    scenario = task["game_id"].split("/")[-2].split("-")
    if len(scenario) != 5 or scenario[0] != task_type or task_type not in {_LIGHT, _TWO, _SIMPLE, *_TRANSFORMS}:
        return {"failure_stage": None, "milestones": {}}
    target, destination = scenario[1].lower(), scenario[3].lower()
    transform = _TRANSFORMS.get(task_type)
    seen, picked, held, processed, delivered, lamps = {}, set(), set(), set(), set(), {}
    current = None
    for j, step in enumerate(run["steps"], 1):
        if any(a.startswith(f"take {target} ") for a in step["admissible_actions"]):
            seen.setdefault("actionable_pickup", j)
        action, feedback = step["action"] or "", step["observation_after"] or ""
        match = _ACTION.fullmatch(action)
        if match:
            verb, obj, preposition, receptacle = match.groups()
            if _kind(obj) != target:
                continue
            if verb == "take" and preposition == "from" and feedback.startswith(f"You pick up the {obj} from the {receptacle}."):
                picked.add(obj)
                held.add(obj)
                seen.setdefault("pickup", j)
                if len(picked) >= 2:
                    seen.setdefault("second_pickup", j)
            elif verb == transform and preposition == "with" and feedback.startswith(f"You {verb} the {obj} using the {receptacle}."):
                processed.add(obj)
                seen.setdefault("processing", j)
            elif verb == "move" and preposition == "to" and feedback.startswith(f"You move the {obj} to the {receptacle}."):
                held.discard(obj)
                if _kind(receptacle) == destination and (not transform or obj in processed):
                    delivered.add(obj)
                    seen.setdefault("delivery", j)
                    if len(delivered) >= 2:
                        seen.setdefault("second_delivery", j)
        elif action.startswith("go to ") and feedback.startswith(f"You arrive at {action[6:]}."):
            current = action[6:]
            if held and current in lamps.values():
                seen.setdefault("carry_back_to_lamp", j)
        elif task_type == _LIGHT and action.startswith(f"use {destination} "):
            lamp = action[4:]
            if feedback.startswith(f"You turn on the {lamp}."):
                lamps[lamp] = current
                seen.setdefault("lamp_on", j)
            elif feedback.startswith(f"You turn off the {lamp}."):
                lamps.pop(lamp, None)
    if run["result"]["success"]:
        stage = None
    elif run["result"]["termination_reason"] in _TECHNICAL:
        stage = "technical"
    elif not picked:
        stage = "pickup_available_not_taken" if "actionable_pickup" in seen else "no_target_pickup_available"
    elif task_type == _TWO and len(picked) < 2:
        stage = "second_item_not_picked"
    elif transform and not processed:
        stage = "target_not_processed"
    elif task_type == _LIGHT and "lamp_on" not in seen:
        stage = "target_picked_no_lamp_on"
    elif task_type == _LIGHT and "carry_back_to_lamp" not in seen:
        stage = "target_picked_lamp_on_no_carry_back"
    elif task_type != _LIGHT and len(delivered) < (2 if task_type == _TWO else 1):
        stage = "destination_not_reached"
    else:
        stage = None  # no reliable explanation of the engine's remaining conditions
    return {"failure_stage": stage, "milestones": seen}


def _usage(values):
    known = [u for u in values if u is not None]
    return {"requests": len(values), "unknown": len(values) - len(known),
            **{k: sum(u[k] for u in known) for k in ("input_tokens", "output_tokens")}}


def _row(run, skills):
    steps = run["steps"]
    result = run["result"]
    _require(result["step_count"] == len(steps) and result["success"] == (run["initial_won"] or any(s["won"] is True for s in steps)),
             f"Run result contradicts trace: {run['run_id']}")
    actions = [s for s in steps if s["action"] is not None]
    for s in actions:
        _require(s["action"] in s["admissible_actions"], f"Non-admissible action marked executed: {run['run_id']}")
    usage = [s["usage"] for s in steps]
    injected = run["execution"]["injected_skill_ids"]
    return {
        "run_id": run["run_id"], "end": result["termination_reason"], "success": result["success"],
        "steps": len(steps), "executed": len(actions),
        "repeat_action": sum(a["action"] == b["action"] for a, b in zip(actions, actions[1:])),
        "repeat_observation": sum(a["observation_after"] is not None and a["observation_after"] == b["observation_after"]
                                  for a, b in zip(actions, actions[1:])),
        "seconds": (datetime.fromisoformat(run["finished_at"]) - datetime.fromisoformat(run["started_at"])).total_seconds(),
        "first_input": usage[0]["input_tokens"] if usage and usage[0] else None,
        "prompt_inputs": [u["input_tokens"] for u in usage if u is not None],
        "injected": len(injected), "same_type_injected": sum(run["task"]["task_type"] in skills[k]["task_types"] for k in injected),
        **_usage(usage), **_milestones(run),
    }


def _dist(xs):
    if not xs:
        return None
    xs = sorted(xs)
    return {"mean": mean(xs), "median": median(xs), "p90": xs[ceil(0.90 * len(xs)) - 1], "max": xs[-1]}


def _group(rows):
    if not rows:
        return {"n": 0}
    n = len(rows)
    usage = {k: sum(r[k] for r in rows) for k in ("requests", "unknown", "input_tokens", "output_tokens")}
    total = usage["input_tokens"] + usage["output_tokens"]
    success = sum(r["success"] for r in rows)
    return {
        "n": n, "success": success, "ends": dict(Counter(r["end"] for r in rows)),
        "success_by_step": {k: sum(r["success"] and r["steps"] <= k for r in rows) for k in (5, 10, 15, 20)},
        **{k: _dist([r[k] for r in rows]) for k in ("steps", "executed", "seconds", "injected", "same_type_injected")},
        "first_input": _dist([r["first_input"] for r in rows if r["first_input"] is not None]),
        "per_request_input": _dist([v for r in rows for v in r["prompt_inputs"]]),
        "repeat_action_runs": sum(r["repeat_action"] > 0 for r in rows),
        "repeat_observation_runs": sum(r["repeat_observation"] > 0 for r in rows),
        **{k: sum(r[k] for r in rows) for k in ("repeat_action", "repeat_observation")},
        "failure_stages": dict(Counter(r["failure_stage"] or "unclassified" for r in rows if not r["success"])),
        "milestones": dict(Counter(v for r in rows for v in r["milestones"])),
        "known_tokens_per_task": total / n, "known_tokens_per_success": total / success if success else None, **usage,
    }


def _pair(rows):
    buckets = Counter((r["C1"]["success"], r["C2"]["success"]) for r in rows)
    a, b = buckets[True, False], buckets[False, True]
    subsets = {"all": rows, "both_won": [r for r in rows if r["C1"]["success"] and r["C2"]["success"]],
               "no_technical": [r for r in rows if all(r[g]["end"] not in _TECHNICAL for g in _GROUPS)]}
    return {
        **{k: {g: _group([r[g] for r in v]) for g in _GROUPS} for k, v in subsets.items()},
        "counts": [buckets[True, True], a, b, buckets[False, False]],
        "mcnemar_exact_p": min(1.0, 2 * sum(comb(a + b, k) for k in range(min(a, b) + 1)) / 2 ** (a + b)),
    }


def _ledger(archive, runs):
    path = archive / "_runtime/s7-budget"
    attempts = _lines(path / "api_budget.jsonl")
    responses = _lines(path / "api_usage.jsonl")
    ids = {r["request_id"] for r in attempts}
    returned = {r["request_id"]: r for r in responses}
    _require(len(attempts) == len(ids) == len(responses) and ids == returned.keys(), "Unequal ledger IDs")
    _require(all(r["model_id"] == "deepseek-flash" for r in attempts), "Unexpected ledger model")
    phases = sorted((min(r["started_at"] for r in traces), name) for name, traces in runs.items())
    by_phase = {name: defaultdict(list) for _, name in phases}
    for a in attempts:
        phase = next((name for start, name in reversed(phases) if start <= a["created_at"]), None)
        _require(phase is not None, "Request precedes evaluation/learning phases")
        by_phase[phase][a["role"]].append(returned[a["request_id"]]["usage"])
    result = {phase: {role: _usage(v) for role, v in roles.items()} for phase, roles in by_phase.items()}
    for phase, traces in runs.items():
        allowed = {"action"} if phase.endswith("-test") else {"action", "generator"}
        if phase == "C2-learn":
            allowed.add("reviewer")
            _require("reviewer" in result[phase], "Missing C2 Reviewer requests")
        _require(set(result[phase]) <= allowed, f"Unexpected API role in {phase}")
        _require(result[phase].get("action") == _usage([s["usage"] for r in traces for s in r["steps"]]),
                 f"Action ledger and traces disagree: {archive}/{phase}")
    return {
        "roles": result, "total": _usage([r["usage"] for r in responses]),
        "errors": dict(Counter(r["error_code"] for r in responses if r["error_code"])),
        "reserved_usd": str(sum(Decimal(r["reserved_cost"]) for r in attempts)),
        "first_request": attempts[0]["created_at"], "last_response": responses[-1]["finished_at"],
    }


def _learning(path, tasks, runs, group, manifest):
    settings = manifest["settings"]
    session = _json(path / "session.json")
    _require(session["library_mode"] == settings["library_mode"] and session["session_id"] == path.name
             and session["seed_snapshot_digest"] == manifest["seed_snapshot"]["digest"]
             and session["seed_snapshot_id"] == manifest["seed_snapshot"]["snapshot_id"],
             f"Unexpected {group} learning session or seed")
    outcomes = _lines(path / "outcomes.jsonl")
    _require([(o["task_index"], o["task_id"], o["run_id"]) for o in outcomes]
             == [(i, t["task_id"], r["run_id"]) for i, (t, r) in enumerate(zip(tasks, runs))], "Learning outcomes out of order")
    stages = _lines(path / "stages.jsonl")
    gates = [s["gate_result"] for s in stages if s.get("gate_result")]
    mode = "naive" if group == "C1" else "quality_gated"
    _require({g["gate_mode"] for g in gates} == {mode}, f"{group} must contain only {mode} decisions")
    if group == "C1":
        _require(all(g["l1"] is None and g["l2"] is None for g in gates), "Unexpected C1 L1/L2 results")
    else:
        _require(any(g["l2"] for g in gates), "Missing C2 L2 evidence")
    for role, records in (("generator", (s["proposal"] for s in stages if s.get("proposal"))),
                          ("reviewer", (g["l2"] for g in gates if g.get("l2")))):
        _require(all(r[f"{role}_model_id"] == settings[f"{role}_model"]["model_id"]
                     and r[f"{role}_prompt_version"] == settings[f"{role}_prompt_version"] for r in records),
                 f"Unexpected {group} {role} model or prompt")
    accepted = [g["l2"] for g in gates if g.get("l2") and g["decision"] == "ACCEPT"]
    return {"outcomes": dict(Counter(o["status"] for o in outcomes)),
            "paused_tasks": [o["task_index"] + 1 for o in outcomes if o["status"] == "PAUSED"],
            "initial_decisions": dict(Counter(g["decision"] for g in gates if g["revision_attempt"] == 0)),
            "scored": sum(g.get("l2") is not None for g in gates),
            "accepted_with_l2": len(accepted),
            "accepted_d2_non_pass": sum(g["d2"]["status"] != "PASS" for g in accepted),
            "accepted_d3_non_pass": sum(g["d3"]["status"] != "PASS" for g in accepted),
            "training_success": sum(r["result"]["success"] for r in runs)}


def _recoveries(root, archive, group, dates):
    for task_no in dates:
        item = _json(archive / group / f"recovery-at-{task_no}.json")
        checkpoint = _json(archive / group / f"checkpoint-at-{task_no}.json")
        _require(item["source_revision"] == _PIN and item["continue_from_task"] == task_no + 1
                 and checkpoint["pause"]["code"] == "BUDGET_EXHAUSTED" and checkpoint["task_budget"] is None,
                 "Recovery marker mismatch")
        for relative, prefix in item["protected_prefixes"].items():
            p = (root / relative).resolve()
            _require(p.is_relative_to(root.resolve()), "Recovery evidence path outside the repository")
            data = p.read_bytes()[:prefix["bytes"]]
            _require(len(data) == prefix["bytes"] and hashlib.sha256(data).hexdigest() == prefix["sha256"],
                     f"Recovery prefix differs from checkpoint: {relative}")


def _round(root, name):
    archive = root / "logs" / name
    manifest = _json(archive / "experiment.json")
    summary = _json(archive / "summary.json")
    _require(set(summary["groups"]) == set(_GROUPS) and _digest(manifest) == summary["identity_digest"]
             and manifest["code_revision"] == _PIN, "Incomplete expansion or wrong frozen experiment")
    _require(summary["identity_digest"] == _IDENTITIES[name], f"Frozen experiment identity differs: {name}")
    settings = manifest["settings"]
    action_model = dict(settings["action_model"], requested_model_id=settings["action_model"]["model_id"],
                        prompt_version=settings["action_prompt_version"])
    test = [e["task"] for e in manifest["pools"]["test"]["entries"]]
    train = [e["task"] for e in manifest["pools"]["train"]["entries"]]
    _require(len(test) == 48 and len(train) == 36 and len({t["task_id"] for t in test + train}) == 84, "Wrong pool sizes")
    rows = [{"index": i + 1, "type": t["task_type"], "source": t["game_id"].split("/")[1], "task": t["task_text"]}
            for i, t in enumerate(test)]
    runs, learning = {}, {}
    for group in _GROUPS:
        d = archive / group
        g = _json(d / "result.json")
        eval_contract = _json(d / "evaluation.json")
        session_id = f"s7-{group.lower()}"
        _require(eval_contract["session_id"] == session_id and eval_contract["experiment_id"] == name
                 and eval_contract["mode"] == "dynamic_skill" and eval_contract["retrieval"] == settings["retrieval"],
                 f"Unexpected {group} evaluation settings")
        _require(g == summary["groups"][group] and _digest(eval_contract) == g["evaluation_digest"]
                 and eval_contract["identity_digest"] == summary["identity_digest"] and eval_contract["tasks"] == test,
                 "Evaluation digest or task contract mismatch")
        snap = _json(d / "snapshot/manifest.json")
        skills = {s["skill_id"]: s for s in _lines(d / "snapshot/skills.jsonl")}
        _require(_digest([skills[k] for k in sorted(skills)], compact=True) == snap["digest"]
                 and eval_contract["snapshot"] == {k: snap[k] for k in ("digest", "snapshot_id")}, "Snapshot digest mismatch")
        run_ids = g["run_ids"]
        _require(len(run_ids) == len(set(run_ids)) == len(test), "Evaluation IDs are incomplete")
        assessed = [_json(d / rid / "run.jsonl") for rid in run_ids]
        _require(set(run_ids) == {p.parent.name for p in d.glob("*/run.jsonl")}, "Unexpected extra evaluation traces")
        for row, task, rid, run in zip(rows, test, run_ids, assessed):
            _require(run["task"] == task and run["run_id"] == rid and _digest(run) == g["run_digests"][rid]
                     and run["execution"]["skill_snapshot_id"] == snap["snapshot_id"], f"First-evaluation mismatch: {rid}")
            row[group] = _row(run, skills)
        learned = sorted((_json(p) for p in (d / "learn").glob("*/run.jsonl")), key=lambda r: r["started_at"])
        _require([r["task"] for r in learned] == train, "Training sequence differs from the manifest")
        for run in learned + assessed:
            _require(run["experiment_id"] == name and run["model"] == action_model
                     and run["execution"]["max_steps"] == settings["max_steps"]
                     and run["execution"]["mode"] == "dynamic_skill" and run["code_revision"] == _PIN
                     and run["environment_version"] == manifest["environment_version"],
                     f"Run differs from frozen conditions: {run['run_id']}")
        runs[f"{group}-learn"], runs[f"{group}-test"] = learned, assessed
        learning[group] = _learning(root / "data" / name / "sessions" / session_id, train, learned, group, manifest)
        learning[group]["skill_versions"] = {k: s["version"] for k, s in skills.items()}
        _recoveries(root, archive, group, learning[group]["paused_tasks"])
    for a, b in zip(runs["C1-test"], runs["C2-test"]):
        _require(all(a[k] == b[k] for k in ("initial_observation", "model", "environment_version", "code_revision")),
                 "Evaluation pairing metadata mismatch")
    splits = {k: {v: _pair([r for r in rows if r[k] == v]) for v in sorted({r[k] for r in rows})}
              for k in ("type", "source")}
    return {"comparison": _pair(rows), "by_type": splits["type"], "by_source": splits["source"], "tasks": rows,
            "learning": learning, "ledger": _ledger(archive, runs), "identity": manifest}


def analyze_expansion(root: Path) -> dict:
    """Analyze the two finalized expansion archives without any model or environment calls."""
    rounds = {name: _round(root, name) for name in _ROUNDS}
    l, r = (v["identity"] for v in rounds.values())
    _require(l["pools"]["test"] == r["pools"]["test"] and l["source_digest"] == r["source_digest"]
             and l["prompts"] == r["prompts"] and l["environment_version"] == r["environment_version"],
             "Frozen evaluation conditions differ across repeats")
    repeated = {g: Counter((a[g]["success"], b[g]["success"])
                           for a, b in zip(rounds[_ROUNDS[0]]["tasks"], rounds[_ROUNDS[1]]["tasks"])) for g in _GROUPS}
    return {"rounds": rounds, "repeated_same_task": {g: {"both_won": c[True, True], "only_r1": c[True, False],
                                                          "only_r2": c[False, True], "both_failed": c[False, False]}
                                                    for g, c in repeated.items()}}


def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    print(json.dumps(analyze_expansion(args.root), indent=2, ensure_ascii=True))


if __name__ == "__main__":
    _main()
