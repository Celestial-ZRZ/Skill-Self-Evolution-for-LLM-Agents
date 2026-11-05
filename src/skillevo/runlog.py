"""Atomic per-run JSONL journals in the project container; platform-independent reader."""

import argparse
import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import ValidationError

from skillevo.contracts import InjectedContext, RunError, RunTrace, TaskRun, TaskSpec

if TYPE_CHECKING:
    from skillevo.agent import AgentLoop


def read_task_runs(path: Path) -> Iterator[TaskRun]:
    """Validate each JSONL line, or read the finalized runs under a log directory."""
    if path.is_dir():
        final = path / "run.jsonl"
        files = [final] if final.is_file() else sorted(path.glob("*/run.jsonl"))
        for file in files:
            yield from read_task_runs(file)
        return

    with path.open("rb") as stream:
        for number, line in enumerate(stream, 1):
            try:
                yield TaskRun.model_validate_json(line)
            except ValidationError:
                raise ValueError(f"{path}, line {number}: invalid TaskRun schema or trajectory") from None


def _atomic_record(path: Path, record: RunTrace) -> None:
    with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as out:
        temporary = Path(out.name)
        try:
            out.write(record.model_dump_json().encode("utf-8") + b"\n")
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def _writer_lock(directory: Path) -> Iterator[None]:
    # Only the writer and recovery command run in the Linux project container.
    import fcntl

    with (directory / ".writer.lock").open("ab") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("This run still has an active writer") from None
        yield


def _publish(directory: Path, run: TaskRun) -> None:
    if directory.name != str(run.run_id):
        raise ValueError("Run directory and record ID differ")
    _atomic_record(directory / "run.jsonl", run)
    (directory / "pending.json").unlink(missing_ok=True)


def run_logged_task(
    loop: "AgentLoop", task: TaskSpec, output_dir: Path, context: InjectedContext | None = None,
) -> TaskRun:
    """Reserve a unique directory and persist the known trace before external calls."""
    with ExitStack() as resources:
        directory = None

        def checkpoint(trace: RunTrace) -> None:
            nonlocal directory
            if directory is None:
                directory = output_dir / str(trace.run_id)
                directory.mkdir(parents=True, exist_ok=False)
                resources.enter_context(_writer_lock(directory))
            _atomic_record(directory / "pending.json", trace)

        run = loop.run_task(task, context, on_checkpoint=checkpoint)
        assert directory is not None
        _publish(directory, run)
        return run


def recover_run(directory: Path) -> TaskRun:
    """Finalize an abandoned journal without replaying any model calls or actions."""
    with _writer_lock(directory):
        final = directory / "run.jsonl"
        pending = directory / "pending.json"
        if final.exists():
            run, = read_task_runs(final)
            if str(run.run_id) != directory.name:
                raise ValueError("Run directory and record ID differ")
            pending.unlink(missing_ok=True)
            return run

        data = pending.read_bytes()
        payload = json.loads(data)
        if not isinstance(payload, dict):
            raise ValueError("Invalid pending journal record")
        if "result" in payload:
            # The process stopped after observing the outcome and before publication.
            run = TaskRun.model_validate_json(data)
        else:
            trace = RunTrace.model_validate_json(data)
            error = RunError(category="interrupted", code="outcome_unknown_after_checkpoint")
            run = TaskRun.finish(trace, "interrupted", error)
        _publish(directory, run)
        return run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("read", "recover"))
    parser.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    try:
        runs = read_task_runs(args.path) if args.command == "read" else [recover_run(args.path)]
        for run in runs:
            print(json.dumps({"run_id": str(run.run_id), "task_id": run.task.task_id,
                              "provider": run.model.provider, **run.result.model_dump()}))
    except (OSError, ValueError, RuntimeError) as exc:
        if isinstance(exc, ValidationError):
            parser.exit(1, "Invalid journal record.\n")
        parser.exit(1, f"{exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
