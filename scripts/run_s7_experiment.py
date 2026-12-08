"""S7 实验主入口：按配置跑 A（无 Skill）/ B（静态）/ C1（动态 Naive）/ C2（动态 Gated）。

真实 DeepSeek 调用必须显式传 ``--allow-paid-api`` 且配置 ``DEEPSEEK_API_KEY``。
默认 Mock，便于离线验证整条流程。
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

from skillevo.agent import AgentLoop
from skillevo.alfworld_pool import PooledAlfworldEnvironment
from skillevo.experiment import (
    S7Settings,
    build_client,
    learn_dynamic,
    load_s7_settings,
    run_dynamic_eval,
    run_no_skill,
    run_static,
    summarize,
    to_s6_settings,
)
from skillevo.evolution_store import SessionStore
from skillevo.skill_store import load_snapshot
from skillevo.taskpool import TaskPool

GROUPS = ("A", "B", "C1", "C2")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/s7-experiment.yaml"))
    parser.add_argument("--groups", default="A,B,C1,C2",
                        help="逗号分隔，例如 A,B,C1,C2")
    parser.add_argument("--code-revision")
    parser.add_argument("--allow-paid-api", action="store_true",
                        help="真实 DeepSeek 调用需项目负责人授权后显式传入")
    return parser


def _load_pool(path: Path) -> TaskPool:
    return TaskPool.model_validate_json(path.read_text(encoding="utf-8"))


def _build_loop(settings: S7Settings, pool: TaskPool, action_client):
    environment = PooledAlfworldEnvironment(settings.environment_config, pool)
    return environment, AgentLoop(
        environment, action_client, max_steps=settings.max_steps,
        experiment_id=settings.experiment_id, code_revision=None,
    )


def _run_group_a(settings: S7Settings, test_pool: TaskPool, action_client, code_revision: str | None):
    env, loop = _build_loop(settings, test_pool, action_client)
    try:
        runs = run_no_skill(loop, test_pool.tasks("test"), settings.output_dir / "A")
        return runs
    finally:
        env.close()


def _run_group_b(settings: S7Settings, test_pool: TaskPool, action_client, code_revision: str | None):
    snapshot = load_snapshot(settings.seed_snapshot_dir)
    env, loop = _build_loop(settings, test_pool, action_client)
    try:
        return run_static(
            loop, test_pool.tasks("test"), snapshot, settings.output_dir / "B",
            retrieval=settings.retrieval,
        )
    finally:
        env.close()


def _run_group_c(
    settings: S7Settings,
    train_pool: TaskPool,
    test_pool: TaskPool,
    action_client,
    generator_client,
    reviewer_client,
    *,
    group: str,
    gate_mode: str,
):
    session_id = f"s7-{group.lower()}"
    store_kwargs: dict = {"library_mode": settings.library_mode}
    if settings.library_mode == "seed":
        store_kwargs["seed_snapshot_dir"] = settings.seed_snapshot_dir
    store = SessionStore.create(settings.session_root, session_id, **store_kwargs)
    s6 = to_s6_settings(settings, gate_mode=gate_mode, session_id=session_id)
    env_train = PooledAlfworldEnvironment(settings.environment_config, train_pool)
    try:
        outcome = learn_dynamic(
            store, env_train, action_client, generator_client,
            train_pool.tasks("train"), s6,
            reviewer_client=reviewer_client,
            output_dir=settings.output_dir / group / "learn",
        )
    finally:
        env_train.close()
    if outcome.paused:
        return None, {"paused": True, "reason": outcome.pause_reason}
    final_snapshot = store.load_active_snapshot()
    snapshot_info = {
        "snapshot_id": final_snapshot.snapshot_id if final_snapshot else None,
        "skill_count": final_snapshot.skill_count if final_snapshot else 0,
        "updates": [record.status for record in store.read_updates()],
        "operations": [
            record.operation for record in store.read_updates() if record.status == "UPDATED"
        ],
    }
    env_test, loop = _build_loop(settings, test_pool, action_client)
    try:
        runs = run_dynamic_eval(
            loop, test_pool.tasks("test"), final_snapshot, settings.output_dir / group,
            session_id=session_id, retrieval=settings.retrieval,
        )
        return runs, snapshot_info
    finally:
        env_test.close()


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        settings = load_s7_settings(args.config)
    except (OSError, ValueError) as error:
        parser.error(f"无法读取有效配置：{error}")

    selected = tuple(item.strip() for item in args.groups.split(",") if item.strip())
    unknown = [g for g in selected if g not in GROUPS]
    if unknown:
        parser.error(f"未知组：{unknown}")

    if args.code_revision is not None and not re.fullmatch(r"[0-9a-f]{7,64}", args.code_revision):
        parser.error("--code-revision 需要 Git Hash")

    if settings.allow_paid_api and not args.allow_paid_api:
        parser.error("配置要求真实调用，需显式传 --allow-paid-api")
    if args.allow_paid_api and not os.environ.get("DEEPSEEK_API_KEY"):
        parser.error("缺少 DEEPSEEK_API_KEY")

    action_client = build_client(settings.action_model, allow_paid_api=args.allow_paid_api)
    generator_client = build_client(settings.generator_model, allow_paid_api=args.allow_paid_api)
    reviewer_client = build_client(settings.reviewer_model, allow_paid_api=args.allow_paid_api)

    train_pool = _load_pool(settings.train_pool)
    test_pool = _load_pool(settings.test_pool)

    report: dict[str, object] = {
        "experiment_id": settings.experiment_id,
        "gate_mode": settings.gate_mode,
        "code_revision": args.code_revision,
        "groups": {},
    }

    try:
        if "A" in selected:
            runs = _run_group_a(settings, test_pool, action_client, args.code_revision)
            report["groups"]["A"] = summarize(runs)

        if "B" in selected:
            runs = _run_group_b(settings, test_pool, action_client, args.code_revision)
            report["groups"]["B"] = summarize(runs)

        if "C1" in selected:
            runs, info = _run_group_c(
                settings, train_pool, test_pool, action_client,
                generator_client, reviewer_client, group="C1", gate_mode="naive",
            )
            if runs is None:
                report["groups"]["C1"] = info
            else:
                report["groups"]["C1"] = {"summary": summarize(runs), "final_snapshot": info}

        if "C2" in selected:
            runs, info = _run_group_c(
                settings, train_pool, test_pool, action_client,
                generator_client, reviewer_client,
                group="C2", gate_mode=settings.gate_mode,
            )
            if runs is None:
                report["groups"]["C2"] = info
            else:
                report["groups"]["C2"] = {"summary": summarize(runs), "final_snapshot": info}
    finally:
        for client in (action_client, generator_client, reviewer_client):
            close = getattr(client, "close", None)
            if callable(close):
                close()

    settings.output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = settings.output_dir / "summary.json"
    summary_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"汇总已写入 {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
