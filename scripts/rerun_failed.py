"""Retry each original technical failure once using its frozen evaluation contract.

Use --finalize-only after an interruption if all reserved retry logs are present.
Historical directories without experiment/evaluation metadata are read-only;
scripts/reconcile_s7.py audits those logs without making model requests.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from skillevo.agent import AgentLoop
from skillevo.alfworld_pool import PooledAlfworldEnvironment
from skillevo.experiment import build_client, load_s7_settings
from skillevo.experiment_retry import evaluation_context, finalize_retry, prepare_retry
from skillevo.experiment_runtime import (
    ExperimentRuntime, check_paid_authorization, code_revision, experiment_lock,
    identity, seeded_pool,
)
from skillevo.runlog import run_logged_task


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--group", required=True, choices=["A", "B", "C1", "C2"])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--code-revision")
    parser.add_argument("--allow-paid-api", action="store_true")
    parser.add_argument("--finalize-only", action="store_true")
    args = parser.parse_args(argv)
    client = None
    try:
        settings = load_s7_settings(args.config)
        train = seeded_pool(settings.train_pool, settings.seed)
        pool = seeded_pool(settings.test_pool, settings.seed)
        manifest = identity(settings, train, pool, code_revision(args.code_revision))
        with experiment_lock(settings.output_dir):
            # Existing originals are mandatory; a retry cannot create a new budget.
            if not (settings.output_dir / "experiment.json").is_file():
                raise ValueError("Legacy evaluation has no frozen contract; use offline reconcile_s7.py")
            runtime = ExperimentRuntime(settings, manifest)
            if args.finalize_only:
                report = finalize_retry(runtime, args.group)
            else:
                if args.out is None:
                    raise ValueError("--out is required for a retry")
                check_paid_authorization(settings, args.allow_paid_api)
                client = build_client(settings.action_model, allow_paid_api=args.allow_paid_api)
                action = runtime.wrap(client)
                _, failed, contract, snapshot = prepare_retry(runtime, args.group, args.out, client.description)
                if not failed:
                    print("No original technical failures to retry")
                    return 0
                for original in failed:
                    runtime.check_budget()
                    env = PooledAlfworldEnvironment(settings.environment_config, pool)
                    loop = AgentLoop(env, action, max_steps=settings.max_steps,
                                     action_prompt_version=settings.action_prompt_version,
                                     experiment_id=contract["experiment_id"], **runtime.loop_metadata)
                    try:
                        run_logged_task(loop, original.task, args.out,
                                        context=evaluation_context(contract, snapshot, original.task))
                    finally:
                        env.close()
                # Persist even an unsuccessful retry; never choose the best outcome.
                report = finalize_retry(runtime, args.group)
                runtime.check_budget()
            print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(2, f"Retry stopped: {error}\n")
    finally:
        close = getattr(client, "close", None)
        if callable(close):
            close()


if __name__ == "__main__":
    raise SystemExit(main())
