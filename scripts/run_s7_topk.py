"""S7 frozen-snapshot Top-k sweep; shares the parent experiment API budget."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from skillevo.agent import AgentLoop
from skillevo.alfworld_pool import PooledAlfworldEnvironment
from skillevo.experiment import build_client, load_s7_settings, run_static, summarize
from skillevo.experiment_runtime import (
    ExperimentRuntime, atomic_json, check_paid_authorization, code_revision, digest,
    experiment_lock, identity, read_json, seeded_pool,
)
from skillevo.evolution_store import SessionStore
from skillevo.skill_store import load_snapshot, save_snapshot


def resolve_snapshot(*, from_session: Path | None, snapshot: Path | None):
    if bool(from_session) == bool(snapshot):
        raise ValueError("Specify exactly one of --from-session or --snapshot")
    if snapshot is not None:
        return load_snapshot(snapshot), f"snapshot:{snapshot.as_posix()}"
    store = SessionStore.open(from_session.parent, from_session.name)
    frozen = store.load_active_snapshot()
    if frozen is None:
        raise ValueError("Session has no Active snapshot")
    return frozen, f"session:{from_session.name}/{frozen.snapshot_id}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--from-session", type=Path)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--ks", default="1,3,5")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--code-revision")
    parser.add_argument("--allow-paid-api", action="store_true")
    args = parser.parse_args(argv)
    try:
        settings = load_s7_settings(args.config)
        check_paid_authorization(settings, args.allow_paid_api)
        ks = [int(item) for item in args.ks.split(",") if item.strip()]
        if not ks or any(k < 1 for k in ks) or len(set(ks)) != len(ks):
            raise ValueError("--ks requires distinct positive integers")
        if args.out.resolve() == settings.output_dir.resolve() or settings.output_dir.resolve().is_relative_to(args.out.resolve()):
            raise ValueError("Top-k output must not replace the parent experiment")
        snapshot, label = resolve_snapshot(from_session=args.from_session, snapshot=args.snapshot)
        if snapshot.skill_count == 0:
            raise ValueError("Snapshot is empty")
        train = seeded_pool(settings.train_pool, settings.seed)
        pool = seeded_pool(settings.test_pool, settings.seed)
        tasks = pool.tasks("test")
        if not tasks:
            raise ValueError("Empty test pool")
        manifest = identity(settings, train, pool, code_revision(args.code_revision))
        with experiment_lock(settings.output_dir):
            runtime = ExperimentRuntime(settings, manifest)
            with experiment_lock(args.out):
                return _run_sweep(args, settings, ks, snapshot, label, pool, tasks, manifest, runtime)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(2, f"Top-k stopped: {error}\n")


def _run_sweep(args, settings, ks, snapshot, label, pool, tasks, manifest, runtime):
    client = None
    try:
        topk_identity = {"experiment_identity": digest(manifest),
                         "snapshot_id": snapshot.snapshot_id, "snapshot_digest": snapshot.digest}
        path = args.out / "topk.json"
        if path.exists():
            if read_json(path) != topk_identity:
                raise ValueError("Top-k identity/snapshot changed")
            frozen = load_snapshot(args.out / "snapshot")
            if frozen.digest != snapshot.digest or frozen.snapshot_id != snapshot.snapshot_id:
                raise ValueError("Stored Top-k snapshot changed")
        else:
            if any(p.name != ".writer.lock" for p in args.out.iterdir()):
                raise ValueError("Nonempty legacy/incomplete Top-k directory")
            save_snapshot(snapshot, args.out / "snapshot")
            atomic_json(path, topk_identity)
        for k in ks:
            if (args.out / f"k{k}").exists():
                raise ValueError(f"k{k} already exists; no implicit rerun")
        client = build_client(settings.action_model, allow_paid_api=args.allow_paid_api)
        action = runtime.wrap(client)
        for k in ks:
            runtime.check_budget()
            directory = args.out / f"k{k}"
            directory.mkdir()
            retrieval = settings.retrieval.model_copy(update={"top_k": k})
            runtime.freeze(directory, tasks, snapshot, mode="static_skill", retrieval=retrieval,
                           experiment_id=f"{settings.experiment_id}-topk")
            env = PooledAlfworldEnvironment(settings.environment_config, pool)
            loop = AgentLoop(env, action, max_steps=settings.max_steps,
                             action_prompt_version=settings.action_prompt_version,
                             experiment_id=f"{settings.experiment_id}-topk", **runtime.loop_metadata)
            try:
                runs = run_static(loop, tasks, snapshot, directory, retrieval=retrieval)
            finally:
                env.close()
            runtime.check_budget()
            summary = summarize(runs)
            summary["avg_injected"] = sum(len(r.execution.injected_skill_ids) for r in runs) / len(runs)
            summary["avg_input_tokens"] = summary["input_tokens"] / len(runs)
            atomic_json(directory / "result.json", summary)
            report = {"experiment_id": f"{settings.experiment_id}-topk",
                      **runtime.loop_metadata, "snapshot": label, "skill_count": snapshot.skill_count,
                      "tasks": len(tasks), "runs": {
                          p.parent.name: read_json(p) for p in sorted(args.out.glob("k*/result.json"))
                      }}
            atomic_json(args.out / "summary.json", report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    finally:
        close = getattr(client, "close", None)
        if callable(close):
            close()


if __name__ == "__main__":
    raise SystemExit(main())
