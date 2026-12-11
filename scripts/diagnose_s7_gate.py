"""Read-only S7 gate-effect diagnostics from existing TaskRun journals.

No clients, environment runs, gate changes or snapshot writes. Missing session
evidence is listed, never inferred from aggregate success rates or skill names.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from skillevo.experiment import load_s7_settings, summarize
from skillevo.experiment_retry import reconcile, task_key
from skillevo.experiment_runtime import atomic_json
from skillevo.runlog import read_task_runs

SESSION_FILES = (
    "session.json", "active.json", "checkpoint.json", "stages.jsonl", "outcomes.jsonl",
    "updates.jsonl", "history.jsonl", "provenance.jsonl", "experiences.jsonl",
    "api_budget.jsonl", "api_usage.jsonl",
)
SNAPSHOT_FILES = ("manifest.json", "skills.jsonl", "s6_meta.json")


def counts(values):
    return dict(sorted(Counter(values).items(), key=lambda pair: str(pair[0])))


def decision(step):
    return (step.action, step.attempted_action, step.error.code if step.error else None)


def repeated_pairs(run):
    """Additional occurrences of the same observed text + executed action.

    This is a descriptive repetition measure, not proof of an environment loop.
    """
    pairs = Counter((s.observation_before, s.action) for s in run.steps if s.action is not None)
    return sum(n - 1 for n in pairs.values())


def group_metrics(runs):
    runs = tuple(runs)
    return {
        "summary": summarize(runs),
        "termination": counts(r.result.termination_reason for r in runs),
        "snapshot_ids": counts(r.execution.skill_snapshot_id for r in runs),
        "modes": counts(r.execution.mode for r in runs),
        "seeds": counts(r.task.seed for r in runs),
        "injected_count": counts(len(r.execution.injected_skill_ids) for r in runs),
        "injected_ids": counts(s for r in runs for s in r.execution.injected_skill_ids),
        "runs_with_repeated_observation_action": sum(repeated_pairs(r) > 0 for r in runs),
        "repeated_observation_action_count": sum(repeated_pairs(r) for r in runs),
        "invalid_action_raw_command_missing": sum(
            r.result.termination_reason == "invalid_action" and bool(r.steps)
            and r.steps[-1].action is None and r.steps[-1].attempted_action is None for r in runs
        ),
        "by_task_type": {
            kind: {
                "summary": summarize(tuple(r for r in runs if r.task.task_type == kind)),
                "injection_combinations": [
                    {"ids": list(ids), "n": n}
                    for ids, n in sorted(Counter(r.execution.injected_skill_ids for r in runs
                                                if r.task.task_type == kind).items())
                ],
                "termination": counts(r.result.termination_reason for r in runs if r.task.task_type == kind),
            }
            for kind in sorted({r.task.task_type for r in runs}, key=str)
        },
    }


def paired_cases(left, right):
    left, _ = reconcile(tuple(left), ())
    right, _ = reconcile(tuple(right), ())
    indexed = {task_key(r): r for r in right}
    if set(indexed) != {task_key(r) for r in left}:
        raise ValueError("Cannot pair different task/seed sets")
    rows = []
    for a in sorted(left, key=lambda r: (r.task.task_id, str(r.task.seed))):
        b = indexed[task_key(a)]
        if a.task != b.task:
            raise ValueError("Cannot pair changed TaskSpecs")
        prefix = 0
        for s, t in zip(a.steps, b.steps):
            if decision(s) != decision(t):
                break
            prefix += 1
        rows.append({
            "task_id": a.task.task_id, "task_text": a.task.task_text,
            "task_type": a.task.task_type, "seed": a.task.seed,
            "initial_observation_equal": a.initial_observation == b.initial_observation,
            "model_metadata_equal": a.model == b.model,
            "first_admissible_actions_equal": (a.steps[0].admissible_actions == b.steps[0].admissible_actions)
            if a.steps and b.steps else None,
            "first_input_tokens": {
                label: run.steps[0].usage.input_tokens if run.steps and run.steps[0].usage is not None else None
                for label, run in (("C1", a), ("C2", b))
            },
            "same_injected_ids_in_order": a.execution.injected_skill_ids == b.execution.injected_skill_ids,
            "same_decision_prefix_steps": prefix,
            "decisions_identical": len(a.steps) == len(b.steps) == prefix,
            "different_success": a.result.success != b.result.success,
            "C1": {"run_id": str(a.run_id), "result": a.result.model_dump(mode="json"),
                   "injected_ids": list(a.execution.injected_skill_ids)},
            "C2": {"run_id": str(b.run_id), "result": b.result.model_dump(mode="json"),
                   "injected_ids": list(b.execution.injected_skill_ids)},
        })
    return rows


def snapshot_requirements(session_dir, runs):
    refs = sorted({r.execution.skill_snapshot_id for r in runs if r.execution.skill_snapshot_id
                   and not r.execution.skill_snapshot_id.startswith("s6-empty:")})
    return [{"snapshot_id": ref, "directory": (session_dir / "snapshots" / ref).as_posix(),
             "files": {name: (session_dir / "snapshots" / ref / name).is_file() for name in SNAPSHOT_FILES}}
            for ref in refs]


def diagnose(settings):
    root = settings.output_dir
    report = {"experiment_id": settings.experiment_id,
              "configured_gate": {"mode": settings.gate_mode, "l2_pass_threshold": settings.l2_pass_threshold,
                                  "blocking_dimensions": list(settings.blocking_dimensions),
                                  "forbid_instance_commands": settings.forbid_instance_commands},
              "configured_seed": settings.seed, "groups": {}, "missing_evidence": {}}
    effective = {}
    sources = []
    paths_by_run = {}
    for group in ("C1", "C2"):
        source_dir = root / group
        originals = tuple(read_task_runs(source_dir))
        retry_dir = root / f"{group}-retry"
        retries = tuple(read_task_runs(retry_dir)) if retry_dir.exists() else ()
        effective[group], reconciled = reconcile(originals, retries)
        learning = tuple(read_task_runs(source_dir / "learn"))
        reconcile(learning, ())  # Validate uniqueness, retaining all failed learning runs.
        ordered = sorted(learning, key=lambda r: r.started_at)
        report["groups"][group] = {
            "evaluation": group_metrics(effective[group]), "retry_mapping": reconciled["mapping"],
            "learning": group_metrics(learning),
            "learning_order": [r.task.task_id for r in ordered],
            "learning_technical_failures": [
                {"sequence_1based": i + 1, "run_id": str(r.run_id), "task_id": r.task.task_id,
                 "task_type": r.task.task_type, "reason": r.result.termination_reason}
                for i, r in enumerate(ordered)
                if r.result.termination_reason in ("model_error", "environment_error", "interrupted")
            ],
        }
        session_dir = settings.session_root / f"s7-{group.lower()}"
        report["missing_evidence"][group] = {
            "session_directory": session_dir.as_posix(),
            "session_files": {name: (session_dir / name).is_file() for name in SESSION_FILES},
            "evaluation_snapshots": snapshot_requirements(session_dir, effective[group]),
            "all_observed_snapshots": snapshot_requirements(session_dir, (*learning, *originals, *retries)),
        }
        for directory in (source_dir, source_dir / "learn", retry_dir):
            for path in sorted(directory.glob("*/run.jsonl")):
                sources.append(path)
                for run in read_task_runs(path):
                    if str(run.run_id) in paths_by_run:
                        raise ValueError("Duplicated run ID across raw log files")
                    paths_by_run[str(run.run_id)] = path.as_posix()
    report["paired"] = paired_cases(effective["C1"], effective["C2"])
    token_pairs = [p["first_input_tokens"] for p in report["paired"]
                   if all(n is not None for n in p["first_input_tokens"].values())]
    report["paired_first_step_input"] = {
        "n": len(token_pairs),
        "C1_mean": sum(p["C1"] for p in token_pairs) / len(token_pairs) if token_pairs else None,
        "C2_mean": sum(p["C2"] for p in token_pairs) / len(token_pairs) if token_pairs else None,
        "C2_less_than_C1": sum(p["C2"] < p["C1"] for p in token_pairs),
        "note": "Total first-request input, not an isolated measurement of Skill text length or usefulness.",
    }
    report["learning_order_equal"] = report["groups"]["C1"]["learning_order"] == report["groups"]["C2"]["learning_order"]
    report["raw_paths_by_run_id"] = paths_by_run
    report["raw_files_sha256"] = {path.as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in sources}
    report["limitations"] = [
        "Injected IDs prove recorded selection, not that the model followed or benefited from the text.",
        "Equal IDs across groups do not imply equal versions, bodies or rendered contexts.",
        "Skill names are not verified applicability; snapshot bodies and retrieval replay are required.",
        "Configured gate values are not reconstructed historical runtime provenance.",
        "Behavioral differences are observations, not causal effects of gate decisions.",
    ]
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/s7-full.yaml"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    settings = load_s7_settings(args.config)
    if args.out.exists() or any(args.out.resolve().is_relative_to(path.resolve()) for path in
                               (settings.output_dir, settings.session_root, settings.snapshot_root)):
        parser.error("Use a new audit output outside the source logs/session/snapshot directories")
    report = diagnose(settings)
    atomic_json(args.out, report)
    print(json.dumps({
        "raw_files": len(report["raw_files_sha256"]),
        "discordant_pairs": sum(r["different_success"] for r in report["paired"]),
        "learning_order_equal": report["learning_order_equal"],
        "groups": {g: d["evaluation"]["summary"] for g, d in report["groups"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
