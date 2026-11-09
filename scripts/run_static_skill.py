"""在真实 ALFWorld 关卡上运行静态 Skill 模式（S5 的 T5.4 执行入口）。

用法（容器内，从仓库根目录）：

    python scripts/run_static_skill.py \
        --config configs/s5-static.yaml \
        --task-config configs/s4-baseline.yaml

默认使用 Mock 模型：不需要 API Key，只验证"冻结快照 → 检索 → 注入 → 执行 → 落日志"链路。
真实模型必须显式加 ``--allow-paid-api`` 且已配置 ``DEEPSEEK_API_KEY``/``DEEPSEEK_MODEL``。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from contextlib import ExitStack, suppress
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from skillevo.agent import AgentLoop  # noqa: E402
from skillevo.alfworld_env import AlfworldEnvironment  # noqa: E402
from skillevo.llm import DeepSeekClient, DeepSeekParameters, LLMClient, MockClient  # noqa: E402
from skillevo.skill_store import load_snapshot  # noqa: E402
from skillevo.static_skill import load_settings, run_static_task  # noqa: E402


def build_client(model_config: dict, *, allow_paid_api: bool) -> LLMClient:
    if not isinstance(model_config, dict):
        raise ValueError("model 必须是映射")
    provider = str(model_config.get("provider", "mock")).lower()
    if provider == "mock":
        return MockClient()
    if provider != "deepseek":
        raise ValueError(f"不支持的 model.provider：{provider}")
    if not allow_paid_api:
        raise ValueError("真实模型调用需要显式 --allow-paid-api")
    import os

    model_id = model_config.get("model_id") or os.environ.get("DEEPSEEK_MODEL")
    if not model_id:
        raise ValueError("缺少模型 ID：配置 model.model_id 或环境变量 DEEPSEEK_MODEL")
    if not os.environ.get("DEEPSEEK_API_KEY"):
        raise ValueError("缺少 DEEPSEEK_API_KEY")
    parameters = DeepSeekParameters(**(model_config.get("parameters") or {}))
    return DeepSeekClient(model_id, parameters, allow_paid_api=True)


def build_scripted_client(path: Path) -> MockClient:
    """按 JSON 顺序回放动作；仅用于复现已知轨迹，不代表模型能力。"""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    actions = payload.get("actions") if isinstance(payload, dict) else payload
    if not isinstance(actions, list) or not actions or not all(isinstance(item, str) for item in actions):
        raise ValueError(f"脚本文件必须是非空字符串数组或含 actions 的对象：{path}")
    return MockClient([json.dumps({"action": action}, ensure_ascii=False) for action in actions])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="在真实 ALFWorld 关卡上运行静态 Skill 模式")
    parser.add_argument("--config", type=Path, default=Path("configs/s5-static.yaml"))
    parser.add_argument("--task-config", type=Path, default=Path("configs/s4-baseline.yaml"))
    parser.add_argument("--output-dir", type=Path, default=None, help="覆盖配置中的日志目录")
    parser.add_argument("--seed", type=int, default=None, help="覆盖任务配置中的 seed")
    parser.add_argument("--max-steps", type=int, default=None, help="覆盖步数上限")
    parser.add_argument("--experiment-id", default=None, help="覆盖 S5 配置中的实验标识")
    parser.add_argument("--code-revision", default=None, help="本次执行所用的 Git Commit Hash")
    parser.add_argument("--allow-paid-api", action="store_true", help="允许真实模型付费调用")
    parser.add_argument(
        "--script",
        type=Path,
        default=None,
        help="按 JSON 列表顺序回放动作（oracle 演示，用于复现成功案例；不代表模型能力）",
    )
    args = parser.parse_args(argv)

    try:
        settings = load_settings(args.config)
        task_config = yaml.safe_load(args.task_config.read_text(encoding="utf-8")) or {}
        if not isinstance(task_config, dict):
            raise ValueError(f"任务配置顶层必须是映射：{args.task_config}")
        # 执行预算和分组属于 S5 配置；S4 配置只提供任务/模型及环境信息。
        max_steps = args.max_steps if args.max_steps is not None else settings.max_steps
        experiment_id = args.experiment_id if args.experiment_id is not None else settings.experiment_id
        if max_steps < 1 or not experiment_id.strip():
            raise ValueError("max_steps 必须为正整数，experiment_id 不能为空")
        if args.code_revision is not None and not re.fullmatch(r"[0-9a-f]{7,64}", args.code_revision):
            raise ValueError("code_revision 必须为 Git Commit Hash")
        snapshot = load_snapshot(settings.snapshot_dir)
        output_dir = args.output_dir or settings.output_dir
        with ExitStack() as resources:
            if args.script is not None:
                client = build_scripted_client(args.script)
                policy = f"scripted-oracle:{args.script}"
            else:
                client = build_client(task_config.get("model", {}), allow_paid_api=args.allow_paid_api)
                policy = client.description.provider
            close_client = getattr(client, "close", None)
            if callable(close_client):
                resources.callback(close_client)

            environment = AlfworldEnvironment(Path(task_config["environment_config"]))
            try:
                seed = args.seed if args.seed is not None else task_config.get("seed", 0)
                task = environment.task_spec(task_config["task_text"], seed)
                loop = AgentLoop(
                    environment, client, max_steps=max_steps, experiment_id=experiment_id,
                    environment_version=task_config.get("environment_version"),
                    code_revision=args.code_revision,
                )
                run = run_static_task(loop, task, snapshot, output_dir, config=settings.retrieval)
            except BaseException:
                # 正常 TaskRun 的 close 及错误记录由 S4 Loop 负责；这里只兜底未返回的运行。
                with suppress(Exception):
                    environment.close()
                raise
    except (OSError, KeyError, TypeError, ValueError, RuntimeError, yaml.YAMLError) as error:
        # YAML/ValidationError 可能携带原始配置值，不能直接写入诊断输出。
        print(json.dumps({"error": "static_run_setup_or_io_error", "error_type": type(error).__name__},
                         ensure_ascii=False), file=sys.stderr)
        return 2

    print(
        json.dumps(
            {
                "run_id": str(run.run_id),
                "experiment_id": run.experiment_id,
                "task_id": run.task.task_id,
                "mode": run.execution.mode,
                "skill_snapshot_id": run.execution.skill_snapshot_id,
                "injected_skill_ids": list(run.execution.injected_skill_ids),
                "success": run.result.success,
                "termination_reason": run.result.termination_reason,
                "step_count": run.result.step_count,
                "max_steps": run.execution.max_steps,
                "error": run.result.error and run.result.error.model_dump(),
                "cleanup_error": run.cleanup_error and run.cleanup_error.model_dump(),
                "policy": policy,
                "log_file": str(Path(output_dir) / str(run.run_id) / "run.jsonl"),
            },
            ensure_ascii=False,
        )
    )
    return int(run.result.error is not None or run.cleanup_error is not None)


if __name__ == "__main__":
    raise SystemExit(main())
