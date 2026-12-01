"""S7 实验运行器：统一执行无 Skill / 静态 / 动态（Naive/Gated）四组，并汇总结果。

本模块不 import ALFWorld；环境、客户端由调用方构造后传入，便于离线单测与复用。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from skillevo.agent import AgentLoop
from skillevo.contracts import TaskRun, TaskSpec
from skillevo.dynamic_skill import build_dynamic_context
from skillevo.evolution_loop import LearningSession, S6Settings, SessionOutcome
from skillevo.evolution_store import SessionStore
from skillevo.llm import LLMClient
from skillevo.retrieval import KeywordRetriever, RetrievalConfig
from skillevo.runlog import run_logged_task
from skillevo.skill import SkillSnapshot
from skillevo.static_skill import run_static_task

__all__ = [
    "GroupResult",
    "learn_dynamic",
    "run_dynamic_eval",
    "run_no_skill",
    "run_static",
    "summarize",
]


@dataclass(frozen=True)
class GroupResult:
    """一组实验的运行结果：组名 + 该组全部 TaskRun。"""

    group: str
    runs: tuple[TaskRun, ...]


def run_no_skill(loop: AgentLoop, tasks: tuple[TaskSpec, ...], output_dir: Path) -> tuple[TaskRun, ...]:
    """无 Skill 基线：不注入任何上下文，逐任务执行并落盘。"""
    return tuple(run_logged_task(loop, task, Path(output_dir)) for task in tasks)


def run_static(
    loop: AgentLoop,
    tasks: tuple[TaskSpec, ...],
    snapshot: SkillSnapshot,
    output_dir: Path,
    *,
    retrieval: RetrievalConfig | None = None,
) -> tuple[TaskRun, ...]:
    """静态 Skill：从冻结快照检索并注入，测试期间不更新。"""
    config = retrieval or RetrievalConfig()
    retriever = KeywordRetriever(config)
    return tuple(
        run_static_task(loop, task, snapshot, Path(output_dir), retriever=retriever)
        for task in tasks
    )


def run_dynamic_eval(
    loop: AgentLoop,
    tasks: tuple[TaskSpec, ...],
    snapshot: SkillSnapshot | None,
    output_dir: Path,
    *,
    session_id: str,
    retrieval: RetrievalConfig | None = None,
) -> tuple[TaskRun, ...]:
    """动态 Skill 的冻结评估：只注入快照中的 active Skill，不再更新。"""
    config = retrieval or RetrievalConfig()
    runs: list[TaskRun] = []
    for task in tasks:
        context = build_dynamic_context(task, snapshot, session_id=session_id, config=config)
        runs.append(run_logged_task(loop, task, Path(output_dir), context=context))
    return tuple(runs)


def learn_dynamic(
    store: SessionStore,
    environment,
    action_client: LLMClient,
    generator_client: LLMClient,
    tasks: tuple[TaskSpec, ...],
    settings: S6Settings,
    *,
    reviewer_client: LLMClient | None = None,
    output_dir: Path | None = None,
) -> SessionOutcome:
    """在给定任务上跑完整动态演化闭环；返回 SessionOutcome（最终快照经 store 读取）。"""
    session = LearningSession(
        store, environment, action_client, generator_client, tasks,
        settings=settings, output_dir=output_dir, reviewer_client=reviewer_client,
    )
    return session.run()


def summarize(runs: tuple[TaskRun, ...]) -> dict:
    """汇总一组 TaskRun 的成功率、按任务类型分解、步数与 Token 用量。"""
    runs = tuple(runs)
    total = len(runs)
    success = sum(1 for run in runs if run.result.success)

    by_type: dict[str, dict[str, int]] = {}
    for run in runs:
        key = run.task.task_type or "unknown"
        bucket = by_type.setdefault(key, {"n": 0, "success": 0})
        bucket["n"] += 1
        bucket["success"] += int(run.result.success)

    input_tokens = sum((run.usage.input_tokens or 0) if run.usage is not None else 0 for run in runs)
    output_tokens = sum((run.usage.output_tokens or 0) if run.usage is not None else 0 for run in runs)
    step_sum = sum(run.result.step_count for run in runs)

    return {
        "n": total,
        "success": success,
        "success_rate": (success / total) if total else 0.0,
        "avg_steps": (step_sum / total) if total else 0.0,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "by_task_type": {
            task_type: {
                "n": bucket["n"],
                "success": bucket["success"],
                "rate": (bucket["success"] / bucket["n"]) if bucket["n"] else 0.0,
            }
            for task_type, bucket in sorted(by_type.items())
        },
    }
