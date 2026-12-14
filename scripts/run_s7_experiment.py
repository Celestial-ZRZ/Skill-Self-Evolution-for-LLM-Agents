"""Run S7 A/B/C1/C2 with frozen identity, per-group results and a shared budget."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from skillevo.agent import AgentLoop
from skillevo.alfworld_pool import PooledAlfworldEnvironment
from skillevo.experiment import (
    build_client, learn_dynamic, load_s7_settings, run_dynamic_eval,
    run_no_skill, run_static, to_s6_settings,
)
from skillevo.experiment_runtime import (
    ExperimentRuntime, check_paid_authorization, code_revision, experiment_lock,
    identity, seeded_pool,
)
from skillevo.evolution_store import SessionStore
from skillevo.skill_store import load_snapshot

GROUPS = ("A", "B", "C1", "C2")


def _build_loop(settings, pool, action_client, *, code_revision, environment_version):
    environment = PooledAlfworldEnvironment(settings.environment_config, pool)
    return environment, AgentLoop(
        environment, action_client, max_steps=settings.max_steps,
        action_prompt_version=settings.action_prompt_version,
        experiment_id=settings.experiment_id, code_revision=code_revision,
        environment_version=environment_version,
    )


def _run_group(runtime, group, train_pool, test_pool, clients):
    settings = runtime.settings
    directory = runtime.start_group(group)
    action, generator, reviewer = clients
    snapshot, info = None, None
    session_id = f"s7-{group.lower()}"
    if group == "B":
        snapshot = load_snapshot(settings.seed_snapshot_dir)
    if group in ("C1", "C2"):
        kwargs = {"library_mode": settings.library_mode}
        if settings.library_mode == "seed":
            kwargs["seed_snapshot_dir"] = settings.seed_snapshot_dir
        store = SessionStore.create(settings.session_root, session_id, **kwargs)
        s6 = to_s6_settings(settings, gate_mode="naive" if group == "C1" else settings.gate_mode,
                            session_id=session_id)
        env = PooledAlfworldEnvironment(settings.environment_config, train_pool)
        try:
            outcome = learn_dynamic(
                store, env, action, generator, train_pool.tasks("train"), s6,
                reviewer_client=reviewer, output_dir=directory / "learn",
                api_budget=runtime.api_budget, **runtime.loop_metadata,
            )
        finally:
            env.close()
        if outcome.paused:
            raise RuntimeError(f"Learning paused: {outcome.pause_reason}; group is incomplete")
        snapshot = store.load_active_snapshot()
        info = {
            "snapshot_id": snapshot.snapshot_id if snapshot else None,
            "skill_count": snapshot.skill_count if snapshot else 0,
            "updates": [record.status for record in store.read_updates()],
            "operations": [record.operation for record in store.read_updates() if record.status == "UPDATED"],
        }
    tasks = test_pool.tasks("test")
    runtime.freeze(directory, tasks, snapshot,
                   mode="no_skill" if group == "A" else "static_skill" if group == "B" else "dynamic_skill",
                   session_id=session_id if group in ("C1", "C2") else None)
    env, loop = _build_loop(settings, test_pool, runtime.wrap(action), **runtime.loop_metadata)
    try:
        if group == "A":
            runs = run_no_skill(loop, tasks, directory)
        elif group == "B":
            runs = run_static(loop, tasks, snapshot, directory, retrieval=settings.retrieval)
        else:
            runs = run_dynamic_eval(loop, tasks, snapshot, directory,
                                    session_id=session_id, retrieval=settings.retrieval)
    finally:
        env.close()
    runtime.check_budget()
    return runtime.finish_group(group, runs, info=info)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/s7-experiment.yaml"))
    parser.add_argument("--groups", default="A,B,C1,C2")
    parser.add_argument("--code-revision")
    parser.add_argument("--allow-paid-api", action="store_true")
    args = parser.parse_args(argv)
    selected = tuple(item.strip() for item in args.groups.split(",") if item.strip())
    if not selected or len(set(selected)) != len(selected) or any(g not in GROUPS for g in selected):
        parser.error("--groups requires distinct groups from A,B,C1,C2")
    clients = []
    try:
        settings = load_s7_settings(args.config)
        check_paid_authorization(settings, args.allow_paid_api)
        train = seeded_pool(settings.train_pool, settings.seed)
        test = seeded_pool(settings.test_pool, settings.seed)
        if not train.tasks("train") or not test.tasks("test"):
            raise ValueError("Learning/evaluation pools must not be empty")
        manifest = identity(settings, train, test, code_revision(args.code_revision))
        with experiment_lock(settings.output_dir):
            runtime = ExperimentRuntime(settings, manifest)
            for model in (settings.action_model, settings.generator_model, settings.reviewer_model):
                clients.append(build_client(model, allow_paid_api=args.allow_paid_api))
            for role, client in zip(("action", "generator", "reviewer"), clients):
                runtime.wrap(client, role)  # Local validation only.
            for group in selected:
                report = _run_group(runtime, group, train, test, clients)
            print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(2, f"S7 stopped: {error}\n")
    finally:
        for client in clients:
            close = getattr(client, "close", None)
            if callable(close):
                close()


if __name__ == "__main__":
    raise SystemExit(main())
