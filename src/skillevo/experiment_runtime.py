"""S7 CLI runtime: immutable identity, frozen evaluation and shared API accounting.

Callers hold experiment_lock for the whole invocation. No environment or HTTP
client is constructed here. Historical directories without a manifest are read
only; they cannot silently acquire a fresh budget or new evaluation runs.
"""

# 创新点 7（见 reports/s8/技术创新报告.md 第 4.6 节）：实验身份清单、冻结评估快照与共享预算账本。
# 记录配置、代码与任务池摘要，拒绝混用版本；历史目录只读，不能静默追加预算或新评估。

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import re
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from skillevo.agent import GUIDED_PROMPT_VERSION, GUIDED_SYSTEM, SYSTEM
from skillevo.api_budget import BudgetedClient, SessionAPIBudget
from skillevo.evolution_loop import prompt_metadata
from skillevo.evolution_store import SessionStore
from skillevo.experiment import summarize
from skillevo.skill_store import load_snapshot, save_snapshot
from skillevo.taskpool import TaskPool


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".write-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


@contextmanager
def experiment_lock(directory: Path):
    import fcntl

    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".writer.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Another process owns this experiment") from error
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def code_revision(value: str | None) -> str:
    if value is None:
        try:
            value = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL,
            ).strip()
        except (OSError, subprocess.CalledProcessError) as error:
            raise ValueError("Cannot resolve Git revision; pass --code-revision from the host") from error
    if not re.fullmatch(r"[0-9a-f]{7,64}", value):
        raise ValueError("--code-revision must be a Git hash")
    return value


def environment_version() -> str:
    versions = {"python": platform.python_version()}
    for package in ("alfworld", "textworld"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = "unavailable"
    return ";".join(f"{name}={version}" for name, version in versions.items())


def seeded_pool(path: Path, seed: int) -> TaskPool:
    pool = TaskPool.model_validate_json(path.read_text(encoding="utf-8"))
    return TaskPool(entries=tuple(
        entry.model_copy(update={"task": entry.task.model_copy(update={"seed": seed})})
        for entry in pool.entries
    ))


def check_paid_authorization(settings, allowed: bool) -> None:
    roles = (settings.action_model, settings.generator_model, settings.reviewer_model)
    if any(role.provider == "deepseek" for role in roles):
        if not (settings.allow_paid_api and allowed):
            raise ValueError("Real clients require both config authorization and --allow-paid-api")
        if settings.global_api_budget is None:
            raise ValueError("Real clients require global_api_budget")
        if not os.environ.get("DEEPSEEK_API_KEY"):
            raise ValueError("Missing DEEPSEEK_API_KEY")


def identity(settings, train_pool: TaskPool, test_pool: TaskPool, revision: str) -> dict:
    # Includes dirty source content as well as the declared commit. No credentials.
    repo = Path(__file__).resolve().parents[2]
    source_files = sorted([*(repo / "src").rglob("*.py"), *(repo / "scripts").glob("*.py")])
    source_digest = digest({
        path.relative_to(repo).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in source_files
    })
    seed = load_snapshot(settings.seed_snapshot_dir) if settings.seed_snapshot_dir.exists() else None
    action = {"version": settings.action_prompt_version, "sha256": hashlib.sha256(SYSTEM.encode()).hexdigest()}
    if settings.action_prompt_version == GUIDED_PROMPT_VERSION:
        action["guided_sha256"] = hashlib.sha256(GUIDED_SYSTEM.encode()).hexdigest()
    return {
        "schema_version": 1,
        "settings": settings.model_dump(mode="json"),
        "code_revision": revision,
        "source_digest": source_digest,
        "environment_version": environment_version(),
        "environment_config_digest": hashlib.sha256(settings.environment_config.read_bytes()).hexdigest(),
        "pools": {"train": train_pool.model_dump(mode="json"), "test": test_pool.model_dump(mode="json")},
        "seed_snapshot": {"snapshot_id": seed.snapshot_id, "digest": seed.digest} if seed else None,
        "prompts": {
            **prompt_metadata(settings.generator_prompt_version, settings.reviewer_prompt_version),
            "action": action,
        },
    }


class ExperimentRuntime:
    """One experiment identity and one persistent budget across all CLI entry points."""

    def __init__(self, settings, manifest: dict):
        self.settings = settings
        self.root = settings.output_dir
        self.manifest = manifest
        manifest_path = self.root / "experiment.json"
        budget_root = self.root / "_runtime"
        if manifest_path.exists():
            if read_json(manifest_path) != manifest:
                raise ValueError("Experiment identity changed; do not mix configurations/code/pools")
            store = SessionStore.open(budget_root, "s7-budget")
        else:
            if self.root.exists() and any(p.name != ".writer.lock" for p in self.root.iterdir()):
                raise ValueError("Nonempty legacy/incomplete output directory; use a new experiment directory")
            store = SessionStore.create(budget_root, "s7-budget", library_mode="empty")
            atomic_json(manifest_path, manifest)
        self.api_budget = SessionAPIBudget(store, settings.global_api_budget)

    def wrap(self, client, role: str = "action"):
        if client.description.provider == "mock":
            return client
        if not self.settings.allow_paid_api:
            raise ValueError("Real client is not authorized")
        wrapped = BudgetedClient(client, self.api_budget, role=role)
        wrapped.validate()
        self.check_budget()
        return wrapped

    def check_budget(self):
        if self.api_budget.store.checkpoint().pause is not None:
            raise ValueError("Experiment budget is paused; inspect the persistent ledger before continuing")

    @property
    def loop_metadata(self):
        return {key: self.manifest[key] for key in ("code_revision", "environment_version")}

    def start_group(self, group: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", group):
            raise ValueError("Invalid group name")
        self.check_budget()
        directory = self.root / group
        directory.mkdir(exist_ok=False)
        atomic_json(directory / "started.json", {"identity_digest": digest(self.manifest)})
        return directory

    def freeze(self, directory: Path, tasks, snapshot, *, mode: str, session_id: str | None = None,
               retrieval=None, experiment_id: str | None = None):
        path = directory / "evaluation.json"
        if path.exists():
            raise ValueError("Evaluation is already frozen")
        if snapshot is not None:
            save_snapshot(snapshot, directory / "snapshot")
        contract = {
            "identity_digest": digest(self.manifest),
            "tasks": [task.model_dump(mode="json") for task in tasks],
            "snapshot": {"snapshot_id": snapshot.snapshot_id, "digest": snapshot.digest} if snapshot else None,
            "mode": mode, "session_id": session_id,
            "retrieval": (retrieval or self.settings.retrieval).model_dump(mode="json"),
            "experiment_id": experiment_id or self.settings.experiment_id,
        }
        atomic_json(path, contract)
        return contract

    def frozen_snapshot(self, directory: Path):
        contract = read_json(directory / "evaluation.json")
        if contract["identity_digest"] != digest(self.manifest):
            raise ValueError("Frozen evaluation belongs to a different experiment")
        reference = contract["snapshot"]
        if reference is None:
            if (directory / "snapshot").exists():
                raise ValueError("Unexpected snapshot for an empty evaluation")
            return None
        snapshot = load_snapshot(directory / "snapshot")
        if {"snapshot_id": snapshot.snapshot_id, "digest": snapshot.digest} != reference:
            raise ValueError("Frozen snapshot mismatch")
        return snapshot

    def finish_group(self, group: str, runs, *, info=None):
        directory = self.root / group
        contract = read_json(directory / "evaluation.json")
        actual = [run.task.model_dump(mode="json") for run in runs]
        if actual != contract["tasks"]:
            raise ValueError("Evaluation did not produce exactly one run per ordered task")
        record = {"summary": summarize(runs), "run_ids": [str(run.run_id) for run in runs],
                  "evaluation_digest": digest(contract),
                  "run_digests": {str(run.run_id): digest(run.model_dump(mode="json")) for run in runs}}
        if info is not None:
            record["final_snapshot"] = info
        path = directory / "result.json"
        if path.exists():
            raise ValueError("Group result already exists")
        atomic_json(path, record)
        return self.rebuild_summary()

    def rebuild_summary(self):
        groups = {}
        for path in sorted(self.root.glob("*/result.json")):
            result = read_json(path)
            effective = path.parent / "retry-result.json"
            if effective.exists():
                retry = read_json(effective)
                result = {**result, "original_summary": result["summary"],
                          "summary": retry["summary"], "retry": retry}
            groups[path.parent.name] = result
        report = {
            "experiment_id": self.settings.experiment_id, "gate_mode": self.settings.gate_mode,
            **self.loop_metadata, "identity_digest": digest(self.manifest), "groups": groups,
        }
        atomic_json(self.root / "summary.json", report)
        return report
