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
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from skillevo.agent import AgentLoop  # noqa: E402
from skillevo.alfworld_env import AlfworldEnvironment  # noqa: E402
from skillevo.llm import DeepSeekClient, DeepSeekParameters, LLMClient, MockClient  # noqa: E402
from skillevo.skill_store import load_snapshot  # noqa: E402
from skillevo.static_skill import load_settings, run_static_task  # noqa: E402


def build_client(model_config: dict, *, allow_paid_api: bool) -> LLMClient:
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
        snapshot = load_snapshot(settings.snapshot_dir)
        if args.script is not None:
            client = build_scripted_client(args.script)
            policy = f"scripted-oracle:{args.script}"
        else:
            client = build_client(task_config.get("model") or {}, allow_paid_api=args.allow_paid_api)
            policy = str((task_config.get("model") or {}).get("provider", "mock"))

        environment = AlfworldEnvironment(Path(task_config["environment_config"]))
        seed = args.seed if args.seed is not None else task_config.get("seed", 0)
        task = environment.task_spec(str(task_config["task_text"]), seed)
        output_dir = args.output_dir or settings.output_dir
        max_steps = args.max_steps or int(task_config.get("max_steps", settings.max_steps))

        loop = AgentLoop(
            environment,
            client,
            max_steps=max_steps,
            experiment_id=str(task_config.get("experiment_id", settings.experiment_id)),
            environment_version=task_config.get("environment_version"),
        )
        try:
            run = run_static_task(loop, task, snapshot, output_dir, config=settings.retrieval)
        finally:
            environment.close()
    except (FileNotFoundError, KeyError, ValueError, RuntimeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2

    print(
        json.dumps(
            {
                "run_id": str(run.run_id),
                "task_id": run.task.task_id,
                "mode": run.execution.mode,
                "skill_snapshot_id": run.execution.skill_snapshot_id,
                "injected_skill_ids": list(run.execution.injected_skill_ids),
                "success": run.result.success,
                "termination_reason": run.result.termination_reason,
                "step_count": run.result.step_count,
                "policy": policy,
                "log_file": str(Path(output_dir) / str(run.run_id) / "run.jsonl"),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
