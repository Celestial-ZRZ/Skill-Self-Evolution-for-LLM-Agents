"""Run one local training trial with the S4 no-skill policy."""

import argparse
import json
import os
import re
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import Field, PositiveInt

from skillevo.agent import AgentLoop
from skillevo.alfworld_env import AlfworldEnvironment
from skillevo.contracts import NonEmptyText, Record
from skillevo.llm import DeepSeekClient, DeepSeekParameters, MockClient
from skillevo.runlog import run_logged_task


class MockConfig(Record):
    provider: Literal["mock"]


class DeepSeekConfig(Record):
    provider: Literal["deepseek"]
    model_id: NonEmptyText | None = None
    parameters: DeepSeekParameters


class BaselineConfig(Record):
    experiment_id: NonEmptyText
    environment_config: NonEmptyText
    task_text: NonEmptyText
    seed: int
    max_steps: PositiveInt
    model: Annotated[MockConfig | DeepSeekConfig, Field(discriminator="provider")]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/s4-baseline.yaml"))
    parser.add_argument("--code-revision", help="Git commit used to run this checkout")
    parser.add_argument("--output-dir", type=Path, default=Path("logs/s4"))
    parser.add_argument("--allow-paid-api", action="store_true", help="Use only after separate budget approval")
    args = parser.parse_args(argv)
    if args.code_revision is not None and not re.fullmatch(r"[0-9a-f]{7,64}", args.code_revision):
        parser.error("--code-revision requires a Git hash")
    try:
        config = BaselineConfig.model_validate(yaml.safe_load(args.config.read_text(encoding="utf-8")))
    except (OSError, ValueError, yaml.YAMLError):
        parser.error("Cannot read a valid S4 configuration. Check the fields against configs/s4-baseline.yaml.")

    with ExitStack() as resources:
        if isinstance(config.model, DeepSeekConfig):
            if not args.allow_paid_api:
                parser.error("Real requests require separate approval and --allow-paid-api")
            model_id = config.model.model_id or os.environ.get("DEEPSEEK_MODEL")
            if not model_id:
                parser.error("Set DEEPSEEK_MODEL or model.model_id to the approved ID")
            try:
                client = DeepSeekClient(model_id, config.model.parameters, allow_paid_api=args.allow_paid_api)
            except ValueError:
                parser.error("Check the configured DeepSeek model ID and official HTTPS base URL")
            resources.callback(client.close)
        else:
            client = MockClient()
        try:
            env = AlfworldEnvironment(Path(config.environment_config))
            task = env.task_spec(config.task_text, config.seed)
        except (KeyError, TypeError, OSError, ValueError, yaml.YAMLError):
            parser.error("Cannot identify a single training task from the environment configuration")
        loop = AgentLoop(
            env, client, max_steps=config.max_steps, experiment_id=config.experiment_id,
            environment_version=f"alfworld/{version('alfworld')} textworld/{version('textworld')}",
            code_revision=args.code_revision,
        )
        try:
            run = run_logged_task(loop, task, args.output_dir)
        except OSError:
            parser.exit(1, "Journal write failed. Inspect the output directory before retrying.\n")
    log_file = args.output_dir / str(run.run_id) / "run.jsonl"
    print(json.dumps({"run_id": str(run.run_id), "task_id": task.task_id, "log_file": log_file.as_posix(),
                      **run.result.model_dump(), "cleanup_error": run.cleanup_error and run.cleanup_error.model_dump()}))
    return int(run.result.error is not None or run.cleanup_error is not None)


if __name__ == "__main__":
    raise SystemExit(main())
