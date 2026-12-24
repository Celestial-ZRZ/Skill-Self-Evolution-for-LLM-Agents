"""Audit and reconcile a single technical-failure retry without editing raw logs."""

# 创新点 7（见 reports/s8/技术创新报告.md 第 4.6 节）：技术失败补跑审计与对账。
# 保留原始首评不变，单独记录补跑映射与原/新 run ID 及摘要，支持离线复算。

from __future__ import annotations

from collections import Counter
from pathlib import Path

from skillevo.contracts import Execution
from skillevo.dynamic_skill import build_dynamic_context
from skillevo.experiment import summarize
from skillevo.experiment_runtime import atomic_json, digest, read_json
from skillevo.retrieval import KeywordRetriever, RetrievalConfig, render_context
from skillevo.runlog import read_task_runs

TECHNICAL = frozenset({"model_error", "environment_error", "interrupted"})


def task_key(run):
    return run.task.task_id, run.task.seed


def _indexed(runs):
    result = {task_key(run): run for run in runs}
    if len(result) != len(runs) or len({str(run.run_id) for run in runs}) != len(runs):
        raise ValueError("Duplicate task/seed or run ID; retries must be separate from originals")
    return result


def reconcile(originals, retries):
    """Replace each matching technical failure once, including a failed retry.

    This validates observable log metadata, not missing historical snapshot files.
    Actual calls require the stronger frozen contract enforced by prepare_retry.
    """
    originals, retries = tuple(originals), tuple(retries)
    if not originals:
        raise ValueError("Original run set is empty")
    source, replacements = _indexed(originals), _indexed(retries)
    mapping = []
    for key, retry in replacements.items():
        if key not in source:
            raise ValueError("Retry task/seed has no original")
        original = source[key]
        if original.result.termination_reason not in TECHNICAL:
            raise ValueError("Only original technical failures may be retried")
        if str(retry.run_id) in {str(run.run_id) for run in originals}:
            raise ValueError("Retry must have a new run ID")
        for field in ("task", "model", "execution", "experiment_id", "code_revision", "environment_version"):
            if getattr(original, field) != getattr(retry, field):
                raise ValueError(f"Retry changed {field}")
        if retry.started_at < original.finished_at:
            raise ValueError("Retry precedes its original")
        mapping.append({
            "task_id": key[0], "seed": key[1], "original_run_id": str(original.run_id),
            "retry_run_id": str(retry.run_id), "original_digest": digest(original.model_dump(mode="json")),
            "retry_digest": digest(retry.model_dump(mode="json")),
            "retry_termination": retry.result.termination_reason,
        })
    effective = tuple(replacements.get(task_key(run), run) for run in originals)
    all_attempts = (*originals, *retries)
    observed = summarize(all_attempts)
    report = {
        "original_summary": summarize(originals), "retry_summary": summarize(retries),
        "summary": summarize(effective), "mapping": mapping,
        "termination": dict(Counter(run.result.termination_reason for run in effective)),
        "effective_run_ids": [str(run.run_id) for run in effective],
        "all_attempts_usage": {
            "attempts": len(all_attempts), "input_tokens": observed["input_tokens"],
            "output_tokens": observed["output_tokens"],
            "unknown_usage_runs": sum(run.usage is None or run.usage.input_tokens is None
                                      or run.usage.output_tokens is None for run in all_attempts),
            "note": "Observed tokens only; unknown usage is not zero cost. See API reservation ledger.",
        },
    }
    return effective, report


def evaluation_context(contract, snapshot, task):
    retrieval = RetrievalConfig.model_validate(contract["retrieval"])
    if contract["mode"] == "no_skill":
        return None
    if contract["mode"] == "dynamic_skill":
        return build_dynamic_context(task, snapshot, session_id=contract["session_id"], config=retrieval)
    if contract["mode"] == "static_skill" and snapshot is not None:
        return render_context(KeywordRetriever(retrieval).retrieve(task, snapshot), snapshot, retrieval)
    raise ValueError("Invalid frozen evaluation mode/snapshot")


def original_runs(directory: Path):
    contract = read_json(directory / "evaluation.json")
    result = read_json(directory / "result.json")
    if digest(contract) != result.get("evaluation_digest"):
        raise ValueError("Frozen evaluation contract changed")
    runs = tuple(read_task_runs(directory))
    indexed = _indexed(runs)
    if len(runs) != len(contract["tasks"]):
        raise ValueError("Incomplete original evaluation")
    ordered = []
    for task in contract["tasks"]:
        run = indexed.get((task["task_id"], task["seed"]))
        if run is None or run.task.model_dump(mode="json") != task:
            raise ValueError("Original TaskSpec differs from frozen evaluation")
        ordered.append(run)
    if [str(r.run_id) for r in ordered] != result["run_ids"]:
        raise ValueError("Original run IDs differ from saved result")
    if {str(r.run_id): digest(r.model_dump(mode="json")) for r in ordered} != result.get("run_digests"):
        raise ValueError("Original log content differs from saved result")
    return tuple(ordered)


def prepare_retry(runtime, group, output: Path, description):
    directory = runtime.root / group
    originals = original_runs(directory)
    contract = read_json(directory / "evaluation.json")
    snapshot = runtime.frozen_snapshot(directory)
    failed = tuple(run for run in originals if run.result.termination_reason in TECHNICAL)
    if (directory / "retry-intent.json").exists():
        raise ValueError("One retry batch already reserved; use --finalize-only to reconcile completed logs")
    output = output.resolve()
    # One dedicated, immediate child; cannot replace originals, snapshots or budget state.
    if (output.parent != runtime.root.resolve() or output.exists()
            or output.name in ("A", "B", "C1", "C2", "_runtime")):
        raise ValueError("Retry output must be a new directory directly under the experiment output")
    for run in originals:
        context = evaluation_context(contract, snapshot, run.task)
        expected = Execution(
            mode=context.mode if context else "no_skill", max_steps=runtime.settings.max_steps,
            context_source=context.source if context else None,
            skill_snapshot_id=context.skill_snapshot_id if context else None,
            injected_skill_ids=context.skill_ids if context else (),
        )
        if (run.execution != expected or run.experiment_id != contract["experiment_id"]
                or run.code_revision != runtime.manifest["code_revision"]
                or run.environment_version != runtime.manifest["environment_version"]
                or run.model.provider != description.provider
                or run.model.requested_model_id != description.model_id
                or run.model.parameters != description.parameters
                or run.model.prompt_version != runtime.manifest["prompts"]["action"]["version"]):
            raise ValueError("Original execution metadata does not match frozen runtime/client")
    if failed:
        atomic_json(directory / "retry-intent.json", {
            "output": output.name, "identity_digest": digest(runtime.manifest),
            "source_run_ids": [str(run.run_id) for run in failed],
            "source_digests": {str(run.run_id): digest(run.model_dump(mode="json")) for run in originals},
        })
        output.mkdir()
    return originals, failed, contract, snapshot


def finalize_retry(runtime, group):
    directory = runtime.root / group
    intent = read_json(directory / "retry-intent.json")
    if intent["identity_digest"] != digest(runtime.manifest):
        raise ValueError("Retry identity changed")
    name = intent["output"]
    if Path(name).name != name or name in (".", "..", "_runtime"):
        raise ValueError("Invalid retry output")
    runtime.frozen_snapshot(directory)
    originals = original_runs(directory)
    if [str(r.run_id) for r in originals if r.result.termination_reason in TECHNICAL] != intent["source_run_ids"]:
        raise ValueError("Retry intent differs from the original technical failures")
    if {str(r.run_id): digest(r.model_dump(mode="json")) for r in originals} != intent["source_digests"]:
        raise ValueError("Original logs changed since retry reservation")
    retries = tuple(read_task_runs(runtime.root / name))
    _, report = reconcile(originals, retries)
    if set(item["original_run_id"] for item in report["mapping"]) != set(intent["source_run_ids"]):
        raise ValueError("Retry batch incomplete; inspect logs, do not start another batch")
    report["source_directory"] = group
    report["retry_directory"] = name
    path = directory / "retry-result.json"
    if path.exists() and read_json(path) != report:
        raise ValueError("Published retry result changed")
    atomic_json(path, report)
    runtime.rebuild_summary()
    return report
