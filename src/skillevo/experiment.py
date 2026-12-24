"""S7 实验运行器：统一执行无 Skill / 静态 / 动态（Naive/Gated）四组，并汇总结果。

本模块不 import ALFWorld；环境、客户端由调用方构造后传入，便于离线单测与复用。
"""

# 创新点 7（见 reports/s8/技术创新报告.md 第 4.6 节）：冻结评估与可复现实验治理。
# 统一执行无 Skill / 静态 / 动态（Naive/Gated）四组并汇总配对结果，不在此构造环境。

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from skillevo.agent import PROMPT_VERSION, ActionPromptVersion, AgentLoop
from skillevo.api_budget import BudgetedClient, SessionAPIBudget, SessionAPISettings
from skillevo.contracts import GenerationParameters, ModelDescription, TaskRun, TaskSpec
from skillevo.dynamic_skill import HistoryRetrievalConfig, build_dynamic_context
from skillevo.evolution_loop import (
    PROPOSAL_PROMPT_VERSION,
    REVIEWER_PROMPT_VERSION,
    BudgetSettings,
    LearningSession,
    RoleSettings,
    S6Settings,
    SessionOutcome,
)
from skillevo.evolution_store import SessionStore
from skillevo.llm import (
    Completion,
    DeepSeekClient,
    DeepSeekParameters,
    LLMClient,
    MockClient,
)
from skillevo.retrieval import KeywordRetriever, RetrievalConfig
from skillevo.runlog import run_logged_task
from skillevo.skill import SkillSnapshot
from skillevo.static_skill import run_static_task

__all__ = [
    "GroupResult",
    "ModelSettings",
    "MockProposalClient",
    "MockReviewerClient",
    "S7Settings",
    "build_client",
    "learn_dynamic",
    "load_s7_settings",
    "run_dynamic_eval",
    "run_no_skill",
    "run_static",
    "summarize",
    "to_s6_settings",
]


class MockProposalClient:
    """离线 Mock：对 Proposal 请求返回合法 NO_CHANGE，不改变 Skill 库。"""

    description = ModelDescription(
        provider="mock", model_id="mock-proposal-v1", parameters=GenerationParameters(),
    )

    def complete(self, messages) -> Completion:
        payload = json.loads(messages[-1].content)
        return Completion(
            content=json.dumps({
                "operation": "NO_CHANGE", "target_skill_id": None, "target_version": None,
                "skill_draft": None, "retire_skill_ids": [], "retire_reason": None,
                "source_experience_ids": [payload["current_experience"]["experience_id"]],
                "source_run_ids": [payload["current_run"]["run_id"]],
                "observations": [], "inferences": [],
                "rationale": "Offline no-change smoke.",
            }, ensure_ascii=False),
            model_id="mock-proposal-v1", finish_reason="stop",
        )


class MockReviewerClient:
    """离线 Mock：对 L2 五维评审全部返回 PASS。"""

    description = ModelDescription(
        provider="mock", model_id="mock-reviewer-v1", parameters=GenerationParameters(),
    )

    def complete(self, messages) -> Completion:
        dim = {"status": "PASS", "issues": [], "sources": [], "repairable": False, "suggestion": None}
        result = {f"d{i}": dim for i in range(1, 6)}
        if messages and "completion_claims" in messages[0].content:
            result["completion_claims"] = []
        return Completion(
            content=json.dumps(result),
            model_id="mock-reviewer-v1", finish_reason="stop",
        )


class ModelSettings(BaseModel):
    """单个模型角色的配置；mock 无需 model_id/parameters，deepseek 两者必填。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: Literal["mock", "mock_proposal", "mock_reviewer", "deepseek"] = "mock"
    model_id: str | None = None
    parameters: DeepSeekParameters | None = None

    @model_validator(mode="after")
    def _deepseek_requires_fields(self) -> "ModelSettings":
        if self.provider == "deepseek" and (not self.model_id or self.parameters is None):
            raise ValueError("deepseek 角色必须提供 model_id 与 parameters")
        return self


class S7Settings(BaseModel):
    """S7 实验配置；A/B/C 共用路径与模型，C 组再派生 S6Settings。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    experiment_id: str = Field(min_length=1)
    environment_config: Path
    train_pool: Path
    test_pool: Path
    seed_snapshot_dir: Path = Path("skills/seed-v1")
    output_dir: Path = Path("logs/s7")
    max_steps: int = Field(default=20, ge=1)
    seed: int = 0
    allow_paid_api: bool = False
    gate_mode: Literal["naive", "quality_gated"] = "quality_gated"
    l2_pass_threshold: int = Field(default=5, ge=1, le=5)
    blocking_dimensions: tuple[Literal["d1", "d2", "d3", "d4", "d5"], ...] = ()
    forbid_instance_commands: bool = False
    library_mode: Literal["seed", "empty"] = "seed"
    action_model: ModelSettings = ModelSettings()
    generator_model: ModelSettings = ModelSettings()
    reviewer_model: ModelSettings = ModelSettings()
    action_prompt_version: ActionPromptVersion = PROMPT_VERSION
    generator_prompt_version: str = PROPOSAL_PROMPT_VERSION
    reviewer_prompt_version: str = REVIEWER_PROMPT_VERSION
    retrieval: RetrievalConfig = RetrievalConfig()
    history: HistoryRetrievalConfig = HistoryRetrievalConfig()
    budget: BudgetSettings = BudgetSettings()
    session_root: Path = Path("data/s7/sessions")
    snapshot_root: Path = Path("data/s7/snapshots")
    global_api_budget: SessionAPISettings | None = None


@dataclass(frozen=True)
class GroupResult:
    """一组实验的运行结果：组名 + 该组全部 TaskRun。"""

    group: str
    runs: tuple[TaskRun, ...]


def run_no_skill(loop: AgentLoop, tasks: tuple[TaskSpec, ...], output_dir: Path) -> tuple[TaskRun, ...]:
    """无 Skill 基线：不注入任何上下文，逐任务执行并落盘。"""
    return tuple(run_logged_task(loop, task, Path(output_dir)) for task in _budgeted_tasks(loop, tasks))


def _budgeted_tasks(loop: AgentLoop, tasks):
    for task in tasks:
        if isinstance(loop.client, BudgetedClient) and loop.client.budget.store.checkpoint().pause is not None:
            raise RuntimeError("Experiment API budget is paused; no further task may run")
        yield task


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
        for task in _budgeted_tasks(loop, tasks)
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
    for task in _budgeted_tasks(loop, tasks):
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
    code_revision: str | None = None,
    environment_version: str | None = None,
    api_budget: SessionAPIBudget | None = None,
) -> SessionOutcome:
    """在给定任务上跑完整动态演化闭环；返回 SessionOutcome（最终快照经 store 读取）。"""
    session = LearningSession(
        store, environment, action_client, generator_client, tasks,
        settings=settings, output_dir=output_dir, reviewer_client=reviewer_client,
        code_revision=code_revision, environment_version=environment_version, api_budget=api_budget,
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


def build_client(settings: ModelSettings, *, allow_paid_api: bool = False) -> LLMClient:
    """按模型配置构造客户端；deepseek 未授权时不发起真实请求。"""
    if settings.provider == "mock":
        return MockClient()
    if settings.provider == "mock_proposal":
        return MockProposalClient()
    if settings.provider == "mock_reviewer":
        return MockReviewerClient()
    if settings.provider == "deepseek":
        model_id = settings.model_id or os.environ.get("DEEPSEEK_MODEL")
        if not model_id:
            raise ValueError("deepseek 需要 model_id 或环境变量 DEEPSEEK_MODEL")
        assert settings.parameters is not None
        return DeepSeekClient(model_id, settings.parameters, allow_paid_api=allow_paid_api)
    raise ValueError(f"未知 provider：{settings.provider}")


def to_s6_settings(settings: S7Settings, *, gate_mode: str, session_id: str) -> S6Settings:
    """由 S7 配置派生 C 组学习阶段使用的 S6Settings。"""
    if gate_mode not in ("naive", "quality_gated"):
        raise ValueError(f"gate_mode 必须是 naive 或 quality_gated：{gate_mode}")
    return S6Settings(
        experiment_id=settings.experiment_id,
        session_id=session_id,
        library_mode=settings.library_mode,
        seed_snapshot_dir=settings.seed_snapshot_dir,
        snapshot_root=settings.snapshot_root,
        session_root=settings.session_root,
        logs_dir=settings.output_dir / "dynamic",
        max_steps=settings.max_steps,
        action_prompt_version=settings.action_prompt_version,
        retrieval=settings.retrieval,
        history=settings.history,
        gate_mode=gate_mode,
        l2_pass_threshold=settings.l2_pass_threshold,
        blocking_dimensions=settings.blocking_dimensions,
        forbid_instance_commands=settings.forbid_instance_commands,
        generator=RoleSettings(
            provider="deepseek" if settings.generator_model.provider == "deepseek" else "mock",
            model_id=settings.generator_model.model_id or "mock-generator-v1",
            prompt_version=settings.generator_prompt_version,
        ),
        reviewer=RoleSettings(
            provider="deepseek" if settings.reviewer_model.provider == "deepseek" else "mock",
            model_id=settings.reviewer_model.model_id or "mock-reviewer-v1",
            prompt_version=settings.reviewer_prompt_version,
        ),
        budget=settings.budget,
        allow_paid_api=settings.allow_paid_api,
        global_api_budget=settings.global_api_budget,
    )


def load_s7_settings(path: Path | str) -> S7Settings:
    """读取 YAML 配置并校验字段。"""
    path = Path(path)
    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError(f"YAML 解析失败：{path}") from error
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise ValueError(f"配置顶层必须是映射：{path}")
    try:
        return S7Settings.model_validate(payload)
    except ValidationError as error:
        raise ValueError(f"配置字段非法：{error.error_count()} 处") from error
