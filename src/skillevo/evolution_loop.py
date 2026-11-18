"""S6 演化服务：配置、Proposal 生成与共同 L0 校验。

公开面见 ``docs/modules/evolution_loop.md``。本模块只通过 ``LLMClient`` 协议调用
可替换的模型；默认离线 Mock，不导入 ALFWorld 实现，也不构造环境。
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from skillevo.contracts import TaskRun
from skillevo.dynamic_skill import (
    EMPTY_VIEW_DIGEST,
    HistoryHit,
    HistoryRetrievalConfig,
    dynamic_view_id,
)
from skillevo.evolution import (
    GateDecision,
    GateResult,
    GateTechnicalError,
    Inference,
    L0Issue,
    L0Result,
    L1Check,
    L2Dimension,
    L2Review,
    Observation,
    ProposalOperation,
    SkillDraft,
    SkillUpdateProposal,
)
from skillevo.experience import Experience
from skillevo.llm import ErrorCode, LLMClient, Message, ModelCallError
from skillevo.retrieval import RetrievalConfig
from skillevo.skill import SkillSnapshot

__all__ = [
    "PROPOSAL_PROMPT_VERSION",
    "REVIEWER_PROMPT_VERSION",
    "BudgetSettings",
    "ProposalBudget",
    "ProposalContext",
    "ProposalGenerationError",
    "ReviewerError",
    "RoleSettings",
    "S6Settings",
    "build_proposal_messages",
    "decide_gate",
    "gate_proposal",
    "generate_proposal",
    "generate_revision",
    "load_settings",
    "run_l1",
    "run_l2",
    "validate_l0",
]

PROPOSAL_PROMPT_VERSION = "s6-proposal-json-v1"
REVIEWER_PROMPT_VERSION = "s6-review-v1"
_DEFAULT_CONFIG = Path("configs/s6-mock.yaml")
_MAX_SOURCES = 6  # 当前 Experience + 最多 5 条历史

GENERATOR_SYSTEM = (
    "You are the S6 Skill proposal generator. Return exactly one JSON object, with no markdown or extra text. "
    "Required fields: operation, target_skill_id, target_version, skill_draft, retire_skill_ids, retire_reason, "
    "source_experience_ids, source_run_ids, observations, inferences, rationale. "
    "operation is one of ADD, REVISE, RETIRE, NO_CHANGE, REVISE_RETIRE. "
    "Conservative policy: prefer NO_CHANGE when existing active skills already cover the evidence; prefer REVISE for a "
    "minimal improvement; use ADD only for genuinely independent reusable knowledge; RETIRE or REVISE_RETIRE require a "
    "specific locatable problem and at least two distinct task instances. "
    "Keep observations (facts with source_ids) strictly separate from inferences (causal or generalization judgments "
    "that reference observation claim_id values). For each observation include a data object with the kind-specific "
    "fields: task_result {success, termination_reason, step_count}; action_occurred {step_index, action}; "
    "environment_feedback {step_index, observation_after, done, won}; task_requirement {requirement}; "
    "skill_reference {skill_id, version}. If a claim cannot be structured, omit data so it is treated as UNVERIFIED. "
    "Do not include proposal_id, update_id, base_snapshot_id, base_snapshot_digest, generator_model_id, "
    "generator_prompt_version, or timestamps; the deterministic runner adds them. Use only the provided source IDs "
    "and active snapshot skills."
)

REVIEWER_SYSTEM = (
    "You are the S6 independent quality reviewer. Return exactly one JSON object with fields d1, d2, d3, d4, d5. "
    "Each dimension must be {status: PASS|PARTIAL|FAIL, issues: [strings], sources: [strings], repairable: bool, "
    "suggestion: string|null}. d1 is evidence consistency, d2 generalizability, d3 actionability, d4 applicability, "
    "d5 library consistency. Base your judgment on the provided TaskRun/Experience/environment facts, the frozen "
    "snapshot, and the L1 checks. The proposal's observations, inferences, and rationale are claims, not facts; do not "
    "treat the generator's explanation as independent evidence. UNVERIFIED L1 checks are not automatically PASS or "
    "FAIL. PASS means quality review passed, not that future task success is proven."
)


class RoleSettings(BaseModel):
    """Generator/Reviewer 各自的模型与 Prompt 版本；默认可以使用同一底层模型。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: Literal["mock", "deepseek"] = "mock"
    model_id: str = Field(min_length=1)
    prompt_version: str = Field(min_length=1)


class BudgetSettings(BaseModel):
    """S6 请求预算与熔断阈值；持久化与恢复由 T6.7 实现。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_llm_request_attempts_per_task: int = Field(default=12, ge=1)
    technical_retries: int = Field(default=2, ge=0)
    format_repairs: int = Field(default=1, ge=0)
    quality_revisions: int = Field(default=1, ge=0)
    conflict_regenerations: int = Field(default=1, ge=0)
    max_consecutive_update_errors: int = Field(default=3, ge=1)
    max_consecutive_run_errors: int = Field(default=2, ge=1)


class S6Settings(BaseModel):
    """``configs/s6-mock.yaml`` 的离线默认配置；所有路径相对仓库根目录。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    experiment_id: str = Field(default="s6-mock", min_length=1)
    session_id: str = Field(default="s6-mock-session", min_length=1)
    library_mode: Literal["seed", "empty"] = "seed"
    seed_snapshot_dir: Path = Field(default=Path("skills/seed-v1"))
    snapshot_root: Path = Field(default=Path("data/s6/snapshots"))
    session_root: Path = Field(default=Path("data/s6/sessions"))
    logs_dir: Path = Field(default=Path("logs/s6"))
    max_steps: int = Field(default=20, ge=1)
    retrieval: RetrievalConfig = RetrievalConfig()
    history: HistoryRetrievalConfig = HistoryRetrievalConfig()
    gate_mode: Literal["naive", "quality_gated"] = "naive"
    generator: RoleSettings = RoleSettings(
        provider="mock", model_id="mock-generator-v1", prompt_version=PROPOSAL_PROMPT_VERSION,
    )
    reviewer: RoleSettings = RoleSettings(
        provider="mock", model_id="mock-reviewer-v1", prompt_version="s6-review-v1",
    )
    budget: BudgetSettings = BudgetSettings()
    allow_paid_api: bool = False


def load_settings(path: Path = _DEFAULT_CONFIG) -> S6Settings:
    """读取 YAML 配置并校验字段；未知字段直接报错。"""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    try:
        payload = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ValueError(f"YAML 解析失败：{path}") from error
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise ValueError(f"配置顶层必须是映射：{path}")
    try:
        return S6Settings.model_validate(payload)
    except ValidationError as error:
        raise ValueError(f"配置字段非法：{error.error_count()} 处") from error


class ProposalBudget(BaseModel):
    """单次 Proposal 生成可用的本地尝试上限；T6.7 会持久化累计计数。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_attempts: int = Field(default=12, ge=1)
    technical_retries: int = Field(default=2, ge=0)
    format_repairs: int = Field(default=1, ge=0)

    @classmethod
    def from_settings(cls, settings: BudgetSettings) -> "ProposalBudget":
        return cls(
            max_attempts=settings.max_llm_request_attempts_per_task,
            technical_retries=settings.technical_retries,
            format_repairs=settings.format_repairs,
        )


class ProposalContext(BaseModel):
    """生成器所需的只读上下文：当前运行、当前 Experience、历史与冻结快照。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    session_id: str = Field(min_length=1)
    current_run: TaskRun
    current_experience: Experience
    history: tuple[HistoryHit, ...] = ()
    snapshot: SkillSnapshot | None = None

    @property
    def base_snapshot_id(self) -> str:
        return self.snapshot.snapshot_id if self.snapshot is not None else dynamic_view_id(self.session_id)

    @property
    def base_snapshot_digest(self) -> str:
        return self.snapshot.digest if self.snapshot is not None else EMPTY_VIEW_DIGEST

    @model_validator(mode="after")
    def _consistent_context(self) -> "ProposalContext":
        if self.current_run.task.dataset_split != "train" or self.current_experience.dataset_split != "train":
            raise ValueError("ProposalContext 只允许 train 任务")
        if self.current_experience.run_id != str(self.current_run.run_id):
            raise ValueError("current_experience.run_id 与 current_run 不一致")
        if self.current_experience.task_id != self.current_run.task.task_id:
            raise ValueError("current_experience.task_id 与 current_run 不一致")
        if self.current_run.execution.mode != "dynamic_skill":
            raise ValueError("ProposalContext 的运行必须是 dynamic_skill")
        expected_snapshot_id = self.snapshot.snapshot_id if self.snapshot is not None else dynamic_view_id(self.session_id)
        if self.current_run.execution.skill_snapshot_id != expected_snapshot_id:
            raise ValueError("current_run 的 base snapshot 与 ProposalContext 不一致")
        members = {} if self.snapshot is None else {
            skill.skill_id: skill for skill in self.snapshot.skills
        }
        for skill_id in self.current_run.execution.injected_skill_ids:
            skill = members.get(skill_id)
            if skill is None or skill.status != "active":
                raise ValueError(f"current_run 注入了快照外或非 active 的 Skill：{skill_id}")
        if len(self.history) > 5:
            raise ValueError("history 最多 5 条")
        sequences = [hit.entry.task_sequence for hit in self.history]
        if len(sequences) != len(set(sequences)):
            raise ValueError("history 的 task_sequence 不能重复")
        for hit in self.history:
            if hit.entry.session_id != self.session_id:
                raise ValueError("history 不属于当前会话")
            if hit.entry.task_instance_id == self.current_run.task.task_id:
                raise ValueError("history 不能包含当前任务实例")
        return self


class ProposalGenerationError(RuntimeError):
    """Proposal 生成失败；区分格式、技术、鉴权、Mock 耗尽与预算耗尽。"""

    def __init__(self, message: str, *, code: str, attempts: int, last_error: Exception | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.attempts = attempts
        self.last_error = last_error


def _snapshot_payload(
    snapshot: SkillSnapshot | None, *, base_id: str, base_digest: str,
) -> dict[str, object]:
    skills = () if snapshot is None else snapshot.skills
    return {
        "snapshot_id": base_id,
        "digest": base_digest,
        "skills": [
            {
                "skill_id": skill.skill_id,
                "version": skill.version,
                "status": skill.status,
                "skill_name": skill.skill_name,
                "description": skill.description,
                "applicable_conditions": list(skill.applicable_conditions),
                "procedure": list(skill.procedure),
                "pitfalls": list(skill.pitfalls),
                "keywords": list(skill.keywords),
                "task_types": list(skill.task_types),
                "source_experience_ids": list(skill.source_experience_ids),
            }
            for skill in skills
        ],
    }


def build_proposal_messages(
    context: ProposalContext, *, prompt_version: str = PROPOSAL_PROMPT_VERSION,
) -> tuple[Message, Message]:
    """构造一次独立的 Proposal 请求；不携带 Reviewer 或历史对话上下文。"""
    if not isinstance(context, ProposalContext):
        raise TypeError(f"context 必须是 ProposalContext，实际为 {type(context).__name__}")
    if not isinstance(prompt_version, str) or not prompt_version.strip():
        raise ValueError("prompt_version 不能为空")
    payload = {
        "prompt_version": prompt_version,
        "session_id": context.session_id,
        "task": context.current_run.task.model_dump(mode="json"),
        "current_run": {
            "run_id": str(context.current_run.run_id),
            "execution": context.current_run.execution.model_dump(mode="json"),
            "initial_observation": context.current_run.initial_observation,
            "result": context.current_run.result.model_dump(mode="json"),
            "steps": [step.model_dump(mode="json") for step in context.current_run.steps],
        },
        "current_experience": context.current_experience.model_dump(mode="json"),
        "history": [
            {
                "entry": hit.entry.model_dump(mode="json"),
                "score": hit.score,
                "matched_task_type": hit.matched_task_type,
                "matched_skill_ids": list(hit.matched_skill_ids),
                "matched_terms": list(hit.matched_terms),
            }
            for hit in context.history
        ],
        "active_snapshot": _snapshot_payload(
            context.snapshot, base_id=context.base_snapshot_id, base_digest=context.base_snapshot_digest,
        ),
        "allowed_operations": ["ADD", "REVISE", "RETIRE", "NO_CHANGE", "REVISE_RETIRE"],
    }
    return (
        Message(role="system", content=GENERATOR_SYSTEM),
        Message(role="user", content=json.dumps(payload, ensure_ascii=False, sort_keys=True)),
    )


class _ProposalPayload(BaseModel):
    """模型返回的可信字段；身份、基线快照和 Generator 元数据由运行器补齐。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    operation: ProposalOperation
    target_skill_id: str | None = None
    target_version: int | None = None
    skill_draft: SkillDraft | None = None
    retire_skill_ids: tuple[str, ...] = ()
    retire_reason: str | None = None
    source_experience_ids: tuple[str, ...] = Field(min_length=1)
    source_run_ids: tuple[str, ...] = Field(min_length=1)
    observations: tuple[Observation, ...] = ()
    inferences: tuple[Inference, ...] = ()
    rationale: str = Field(min_length=1)


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    payload: dict[str, object] = {}
    for key, value in pairs:
        if key in payload:
            raise ValueError(f"JSON 字段重复：{key}")
        payload[key] = value
    return payload


def _parse_payload(text: str) -> _ProposalPayload:
    try:
        raw = json.loads(text, object_pairs_hook=_unique_pairs)
    except (json.JSONDecodeError, ValueError) as error:
        raise ValueError("响应不是合法的 JSON 对象") from error
    if not isinstance(raw, dict):
        raise ValueError("响应必须是 JSON 对象")
    return _ProposalPayload.model_validate(raw)


def _build_proposal(
    payload: _ProposalPayload,
    context: ProposalContext,
    client: LLMClient,
    *,
    proposal_id: str,
    update_id: str,
    prompt_version: str,
    created_at: datetime,
    revision_attempt: int = 0,
    revision_of: str | None = None,
) -> SkillUpdateProposal:
    return SkillUpdateProposal(
        proposal_id=proposal_id,
        update_id=update_id,
        revision_attempt=revision_attempt,
        revision_of=revision_of,
        operation=payload.operation,
        base_snapshot_id=context.base_snapshot_id,
        base_snapshot_digest=context.base_snapshot_digest,
        target_skill_id=payload.target_skill_id,
        target_version=payload.target_version,
        skill_draft=payload.skill_draft,
        retire_skill_ids=payload.retire_skill_ids,
        retire_reason=payload.retire_reason,
        source_experience_ids=payload.source_experience_ids,
        source_run_ids=payload.source_run_ids,
        observations=payload.observations,
        inferences=payload.inferences,
        rationale=payload.rationale,
        generator_model_id=client.description.model_id,
        generator_prompt_version=prompt_version,
        created_at=created_at,
    )


def _repair_message(raw: str, error: Exception) -> str:
    return (
        f"Your previous response was invalid: {error}. Return exactly one corrected JSON object with the required "
        "fields; no markdown, no extra keys, and do not invent proposal_id/update_id/base snapshot metadata. "
        "Previous response:\n" + raw
    )


def _validated_identifiers(
    proposal_id: str | None, update_id: str | None, created_at: datetime | None,
) -> tuple[str, str, datetime]:
    if proposal_id is None:
        proposal_id = f"prop:{uuid.uuid4()}"
    elif not isinstance(proposal_id, str) or not proposal_id.startswith("prop:"):
        raise ValueError("proposal_id 必须以 prop: 开头")
    if update_id is None:
        update_id = f"upd:{uuid.uuid4()}"
    elif not isinstance(update_id, str) or not update_id.startswith("upd:"):
        raise ValueError("update_id 必须以 upd: 开头")
    if created_at is not None and not isinstance(created_at, datetime):
        raise TypeError("created_at 必须是 datetime 或 None")
    return proposal_id, update_id, created_at or datetime.now(timezone.utc)


def _generate_from_messages(
    client: LLMClient,
    context: ProposalContext,
    messages: list[Message],
    *,
    budget: ProposalBudget,
    prompt_version: str,
    proposal_id: str,
    update_id: str,
    created_at: datetime,
    revision_attempt: int = 0,
    revision_of: str | None = None,
) -> SkillUpdateProposal:
    attempts = 0
    format_repairs = 0
    technical_retries = 0
    last_error: Exception | None = None
    last_code = "format_error"
    while attempts < budget.max_attempts:
        attempts += 1
        try:
            completion = client.complete(messages)
        except ModelCallError as error:
            last_error = error
            if error.code in (ErrorCode.PAID_API_DISABLED, ErrorCode.MISSING_KEY) or (
                error.code == ErrorCode.HTTP and error.http_status in (401, 403)
            ):
                raise ProposalGenerationError(
                    "模型鉴权或许可失败，停止生成", code="auth_error",
                    attempts=attempts, last_error=error,
                ) from error
            if error.code == ErrorCode.MOCK_EXHAUSTED:
                raise ProposalGenerationError(
                    "Mock 响应耗尽", code="mock_exhausted", attempts=attempts, last_error=error,
                ) from error
            last_code = "technical_error"
            if technical_retries >= budget.technical_retries:
                break
            technical_retries += 1
            continue
        try:
            payload = _parse_payload(completion.content)
            return _build_proposal(
                payload, context, client, proposal_id=proposal_id, update_id=update_id,
                prompt_version=prompt_version, created_at=created_at,
                revision_attempt=revision_attempt, revision_of=revision_of,
            )
        except (ValueError, ValidationError) as error:
            last_error = error
            last_code = "format_error"
            if format_repairs >= budget.format_repairs:
                break
            format_repairs += 1
            messages.append(Message(role="user", content=_repair_message(completion.content, error)))

    code = "budget_exhausted" if attempts >= budget.max_attempts else last_code
    raise ProposalGenerationError(
        f"Proposal 生成失败（尝试 {attempts} 次）", code=code, attempts=attempts, last_error=last_error,
    )


def generate_proposal(
    client: LLMClient,
    context: ProposalContext,
    *,
    budget: ProposalBudget | None = None,
    prompt_version: str = PROPOSAL_PROMPT_VERSION,
    proposal_id: str | None = None,
    update_id: str | None = None,
    created_at: datetime | None = None,
) -> SkillUpdateProposal:
    """生成一份逻辑 Proposal；格式修复一次、技术重试两次，共享硬预算。"""
    if not isinstance(context, ProposalContext):
        raise TypeError(f"context 必须是 ProposalContext，实际为 {type(context).__name__}")
    if not hasattr(client, "complete") or not hasattr(client, "description"):
        raise TypeError("client 必须实现 LLMClient.complete/description")
    active_budget = budget or ProposalBudget()
    if not isinstance(active_budget, ProposalBudget):
        raise TypeError(f"budget 必须是 ProposalBudget，实际为 {type(active_budget).__name__}")
    if not isinstance(prompt_version, str) or not prompt_version.strip():
        raise ValueError("prompt_version 不能为空")
    proposal_id, update_id, created_at = _validated_identifiers(proposal_id, update_id, created_at)
    messages = list(build_proposal_messages(context, prompt_version=prompt_version))
    return _generate_from_messages(
        client, context, messages, budget=active_budget, prompt_version=prompt_version,
        proposal_id=proposal_id, update_id=update_id, created_at=created_at,
    )


def _issue(code: str, message: str, *, field: str | None = None, source_id: str | None = None) -> L0Issue:
    return L0Issue(code=code, message=message, field=field, source_id=source_id)


def _source_maps(
    experiences: Iterable[Experience], runs: Iterable[TaskRun],
) -> tuple[dict[str, Experience], dict[str, TaskRun]]:
    exp_map: dict[str, Experience] = {}
    for item in experiences:
        if not isinstance(item, Experience):
            raise TypeError(f"experiences 只能包含 Experience，实际为 {type(item).__name__}")
        if item.experience_id in exp_map:
            raise ValueError(f"experiences 的 experience_id 重复：{item.experience_id}")
        exp_map[item.experience_id] = item
    run_map: dict[str, TaskRun] = {}
    for item in runs:
        if not isinstance(item, TaskRun):
            raise TypeError(f"runs 只能包含 TaskRun，实际为 {type(item).__name__}")
        key = str(item.run_id)
        if key in run_map:
            raise ValueError(f"runs 的 run_id 重复：{key}")
        run_map[key] = item
    return exp_map, run_map


def validate_l0(
    proposal: SkillUpdateProposal,
    *,
    session_id: str,
    current_experience_id: str,
    snapshot: SkillSnapshot | None,
    experiences: Iterable[Experience],
    runs: Iterable[TaskRun],
) -> L0Result:
    """共同 L0：Schema、来源、合法目标/版本、快照、退役实例与合并安全。

    只校验字段和引用，不做语义因果判断；L1/L2 由 T6.4 处理。
    """
    if not isinstance(proposal, SkillUpdateProposal):
        raise TypeError(f"proposal 必须是 SkillUpdateProposal，实际为 {type(proposal).__name__}")
    if not isinstance(session_id, str) or not session_id.strip():
        raise ValueError("session_id 不能为空")
    if not isinstance(current_experience_id, str) or not current_experience_id.strip():
        raise ValueError("current_experience_id 不能为空")
    if snapshot is not None and not isinstance(snapshot, SkillSnapshot):
        raise TypeError("snapshot 必须是 SkillSnapshot 或 None")

    exp_map, run_map = _source_maps(experiences, runs)

    issues: list[L0Issue] = []
    expected_snapshot_id = snapshot.snapshot_id if snapshot is not None else dynamic_view_id(session_id)
    expected_digest = snapshot.digest if snapshot is not None else EMPTY_VIEW_DIGEST
    if proposal.base_snapshot_id != expected_snapshot_id or proposal.base_snapshot_digest != expected_digest:
        issues.append(_issue(
            "BASE_SNAPSHOT_MISMATCH", "提案基线快照与当前冻结快照不一致",
            field="base_snapshot_id",
        ))
    if len(proposal.source_experience_ids) > _MAX_SOURCES:
        issues.append(_issue(
            "SOURCE_LIMIT", f"来源 Experience 最多 {_MAX_SOURCES} 条（当前 + 5 条历史）",
            field="source_experience_ids",
        ))
    if current_experience_id not in proposal.source_experience_ids:
        issues.append(_issue(
            "CURRENT_EXPERIENCE_MISSING", "提案必须包含当前任务的 Experience",
            field="source_experience_ids", source_id=current_experience_id,
        ))

    cited_experiences: list[Experience] = []
    for experience_id in proposal.source_experience_ids:
        experience = exp_map.get(experience_id)
        if experience is None:
            issues.append(_issue(
                "SOURCE_EXPERIENCE_MISSING", f"来源 Experience 不存在：{experience_id}",
                field="source_experience_ids", source_id=experience_id,
            ))
            continue
        cited_experiences.append(experience)
        if experience.dataset_split != "train":
            issues.append(_issue(
                "SOURCE_SPLIT", f"来源 Experience 不是 train：{experience_id}",
                field="source_experience_ids", source_id=experience_id,
            ))
        if experience.run_id not in proposal.source_run_ids:
            issues.append(_issue(
                "SOURCE_RUN_MISSING", f"来源 Experience 的 run_id 未被提案引用：{experience_id}",
                field="source_run_ids", source_id=experience_id,
            ))

    for run_id in proposal.source_run_ids:
        run = run_map.get(run_id)
        if run is None:
            issues.append(_issue(
                "SOURCE_RUN_MISSING", f"来源 TaskRun 不存在：{run_id}",
                field="source_run_ids", source_id=run_id,
            ))
            continue
        if run.task.dataset_split != "train":
            issues.append(_issue(
                "SOURCE_SPLIT", f"来源 TaskRun 不是 train：{run_id}",
                field="source_run_ids", source_id=run_id,
            ))

    linked_run_ids = {experience.run_id for experience in cited_experiences}
    for run_id in proposal.source_run_ids:
        if run_id not in linked_run_ids:
            issues.append(_issue(
                "SOURCE_RUN_UNLINKED", f"来源 TaskRun 没有对应的 Experience：{run_id}",
                field="source_run_ids", source_id=run_id,
            ))
    for experience in cited_experiences:
        run = run_map.get(experience.run_id)
        if run is None:
            continue
        facts_match = (
            run.task.task_id == experience.task_id
            and run.result.success == experience.success
            and run.result.termination_reason == experience.termination_reason
            and run.result.step_count == experience.step_count
        )
        if not facts_match:
            issues.append(_issue(
                "SOURCE_FACT_MISMATCH", f"Experience 与 TaskRun 的事实不一致：{experience.experience_id}",
                field="source_experience_ids", source_id=experience.experience_id,
            ))

    skills = () if snapshot is None else snapshot.skills
    skill_map = {skill.skill_id: skill for skill in skills}
    if proposal.operation == "ADD":
        draft = proposal.skill_draft
        if draft is not None and draft.skill_id in skill_map:
            issues.append(_issue(
                "ADD_TARGET_EXISTS", f"ADD 的 skill_id 已存在，应改用 REVISE：{draft.skill_id}",
                field="skill_draft.skill_id", source_id=draft.skill_id,
            ))
    elif proposal.operation in ("REVISE", "RETIRE", "REVISE_RETIRE"):
        target = skill_map.get(proposal.target_skill_id or "")
        if target is None:
            issues.append(_issue(
                "TARGET_NOT_IN_SNAPSHOT", f"目标 Skill 不在基线快照中：{proposal.target_skill_id}",
                field="target_skill_id", source_id=proposal.target_skill_id,
            ))
        else:
            if target.version != proposal.target_version:
                issues.append(_issue(
                    "TARGET_VERSION_MISMATCH",
                    f"目标版本不符：快照 v{target.version}，提案 v{proposal.target_version}",
                    field="target_version", source_id=target.skill_id,
                ))
            if target.status != "active":
                issues.append(_issue(
                    "TARGET_NOT_ACTIVE", f"只能更新 active Skill：{target.skill_id}（{target.status}）",
                    field="target_skill_id", source_id=target.skill_id,
                ))
        for retire_id in proposal.retire_skill_ids:
            retire_skill = skill_map.get(retire_id)
            if retire_skill is None:
                issues.append(_issue(
                    "RETIRE_SKILL_NOT_IN_SNAPSHOT", f"待退役 Skill 不在基线快照中：{retire_id}",
                    field="retire_skill_ids", source_id=retire_id,
                ))
            elif retire_skill.status != "active":
                issues.append(_issue(
                    "RETIRE_SKILL_NOT_ACTIVE", f"只能退役 active Skill：{retire_id}（{retire_skill.status}）",
                    field="retire_skill_ids", source_id=retire_id,
                ))

    if proposal.operation in ("RETIRE", "REVISE_RETIRE"):
        instances = {experience.task_id for experience in cited_experiences}
        if len(instances) < 2:
            issues.append(_issue(
                "RETIRE_SOURCE_COUNT", "独立退役至少需要两个不同任务实例的有效来源",
                field="source_experience_ids",
            ))
        if not (proposal.retire_reason or "").strip():
            issues.append(_issue(
                "RETIRE_REASON_MISSING", "退役必须说明具体可定位的问题",
                field="retire_reason",
            ))

    allowed_sources = set(proposal.source_experience_ids) | set(proposal.source_run_ids)
    for observation in proposal.observations:
        missing = set(observation.source_ids) - allowed_sources
        if missing:
            issues.append(_issue(
                "OBSERVATION_SOURCE_MISSING",
                f"observation 引用了提案外来源：{', '.join(sorted(missing))}",
                field="observations.source_ids", source_id=observation.claim_id,
            ))
    claim_ids = {observation.claim_id for observation in proposal.observations}
    for inference in proposal.inferences:
        missing = set(inference.based_on_claim_ids) - claim_ids
        if missing:
            issues.append(_issue(
                "INFERENCE_SOURCE_MISSING",
                f"inference 引用了未知 claim_id：{', '.join(sorted(missing))}",
                field="inferences.based_on_claim_ids", source_id=inference.inference_id,
            ))

    return L0Result(passed=not issues, issues=tuple(issues))


class ReviewerError(RuntimeError):
    """L2 评审失败；technical_error 与质量 REJECT 严格分开。"""

    def __init__(self, message: str, *, code: str, last_error: Exception | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.last_error = last_error


def _observation_runs(
    observation: Observation,
    exp_map: dict[str, Experience],
    run_map: dict[str, TaskRun],
) -> tuple[TaskRun, ...]:
    runs: list[TaskRun] = []
    seen: set[str] = set()
    for source_id in observation.source_ids:
        run = run_map.get(source_id)
        if run is None and source_id in exp_map:
            run = run_map.get(exp_map[source_id].run_id)
        if run is not None and str(run.run_id) not in seen:
            seen.add(str(run.run_id))
            runs.append(run)
    return tuple(runs)


def _check_observation(
    observation: Observation, run: TaskRun, snapshot: SkillSnapshot | None,
) -> L1Check:
    data = observation.data
    status = "UNVERIFIED"
    message = "结构化信息不足，无法确定性核验"
    keys = set(data)

    if observation.kind == "task_result" and keys <= {"success", "termination_reason", "step_count"} and keys:
        mismatches: list[str] = []
        if "success" in data and data["success"] != run.result.success:
            mismatches.append("success")
        if "termination_reason" in data and data["termination_reason"] != run.result.termination_reason:
            mismatches.append("termination_reason")
        if "step_count" in data and (
            type(data["step_count"]) is not int or data["step_count"] != run.result.step_count
        ):
            mismatches.append("step_count")
        if mismatches:
            status, message = "CONTRADICTED", f"与运行结果不一致：{', '.join(mismatches)}"
        else:
            status, message = "VERIFIED", "与运行结果一致"
    elif observation.kind == "action_occurred" and keys <= {"step_index", "action"} and keys:
        index = data.get("step_index")
        action = data.get("action")
        if type(index) is int and isinstance(action, str):
            if index < 0 or index >= len(run.steps):
                status, message = "CONTRADICTED", "该步骤在运行记录中不存在"
            else:
                step = run.steps[index]
                if step.action == action:
                    status, message = "VERIFIED", "动作与运行记录一致"
                else:
                    status, message = "CONTRADICTED", "动作与运行记录不一致"
    elif observation.kind == "environment_feedback" and keys <= {
        "step_index", "observation_after", "done", "won",
    } and keys:
        index = data.get("step_index")
        feedback = data.get("observation_after")
        if type(index) is int and isinstance(feedback, str):
            if index < 0 or index >= len(run.steps):
                status, message = "CONTRADICTED", "该步骤在运行记录中不存在"
            else:
                step = run.steps[index]
                matches = step.observation_after == feedback
                if "done" in data and data["done"] != step.done:
                    matches = False
                if "won" in data and data["won"] != step.won:
                    matches = False
                if matches:
                    status, message = "VERIFIED", "环境反馈与运行记录一致"
                else:
                    status, message = "CONTRADICTED", "环境反馈与运行记录不一致"
    elif observation.kind == "task_requirement" and keys == {"requirement"}:
        requirement = data.get("requirement")
        if isinstance(requirement, str) and requirement.strip() and requirement in run.task.task_text:
            status, message = "VERIFIED", "要求可从任务文本直接核对"
        else:
            status, message = "UNVERIFIED", "要求与任务文本无直接包含关系，无法确定性核验"
    elif observation.kind == "skill_reference" and keys == {"skill_id", "version"}:
        skill_id = data.get("skill_id")
        version = data.get("version")
        if isinstance(skill_id, str) and type(version) is int:
            if snapshot is None:
                status, message = "CONTRADICTED", "空库快照中不存在该 Skill"
            else:
                skill = next((item for item in snapshot.skills if item.skill_id == skill_id), None)
                if skill is None:
                    status, message = "CONTRADICTED", "快照中不存在该 Skill"
                elif skill.version != version:
                    status, message = "CONTRADICTED", "快照中的 Skill 版本不一致"
                else:
                    status, message = "VERIFIED", "快照中的 Skill 版本一致"

    return L1Check(
        claim_id=observation.claim_id, kind=observation.kind, status=status, message=message,
        source_ids=observation.source_ids, repairable=status == "CONTRADICTED", blocking=False,
    )


def run_l1(
    proposal: SkillUpdateProposal,
    *,
    snapshot: SkillSnapshot | None,
    experiences: Iterable[Experience],
    runs: Iterable[TaskRun],
) -> tuple[L1Check, ...]:
    """只读取真实运行记录，对有限事实做确定性核验；无法判断返回 UNVERIFIED。"""
    if not isinstance(proposal, SkillUpdateProposal):
        raise TypeError(f"proposal 必须是 SkillUpdateProposal，实际为 {type(proposal).__name__}")
    if snapshot is not None and not isinstance(snapshot, SkillSnapshot):
        raise TypeError("snapshot 必须是 SkillSnapshot 或 None")
    exp_map, run_map = _source_maps(experiences, runs)
    checks: list[L1Check] = []
    for observation in proposal.observations:
        claim_runs = _observation_runs(observation, exp_map, run_map)
        if len(claim_runs) != 1:
            checks.append(L1Check(
                claim_id=observation.claim_id, kind=observation.kind, status="UNVERIFIED",
                message="无法唯一确定来源 TaskRun", source_ids=observation.source_ids,
            ))
        else:
            checks.append(_check_observation(observation, claim_runs[0], snapshot))
    return tuple(checks)


class _L2Payload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    d1: L2Dimension
    d2: L2Dimension
    d3: L2Dimension
    d4: L2Dimension
    d5: L2Dimension


def _parse_l2(text: str) -> _L2Payload:
    try:
        raw = json.loads(text, object_pairs_hook=_unique_pairs)
    except (json.JSONDecodeError, ValueError) as error:
        raise ValueError("Reviewer 响应不是合法 JSON 对象") from error
    if not isinstance(raw, dict):
        raise ValueError("Reviewer 响应必须是 JSON 对象")
    return _L2Payload.model_validate(raw)


def run_l2(
    client: LLMClient,
    proposal: SkillUpdateProposal,
    *,
    snapshot: SkillSnapshot | None,
    experiences: Iterable[Experience],
    runs: Iterable[TaskRun],
    l1: Iterable[L1Check],
    prompt_version: str = REVIEWER_PROMPT_VERSION,
    created_at: datetime | None = None,
) -> L2Review:
    """独立 Reviewer：读取真实证据与 L1，不继承 Generator 的请求上下文。"""
    if not isinstance(proposal, SkillUpdateProposal):
        raise TypeError(f"proposal 必须是 SkillUpdateProposal，实际为 {type(proposal).__name__}")
    if not hasattr(client, "complete") or not hasattr(client, "description"):
        raise TypeError("client 必须实现 LLMClient.complete/description")
    if snapshot is not None and not isinstance(snapshot, SkillSnapshot):
        raise TypeError("snapshot 必须是 SkillSnapshot 或 None")
    if not isinstance(prompt_version, str) or not prompt_version.strip():
        raise ValueError("prompt_version 不能为空")
    exp_map, run_map = _source_maps(experiences, runs)
    try:
        cited_experiences = [exp_map[item] for item in proposal.source_experience_ids]
        cited_runs = [run_map[item] for item in proposal.source_run_ids]
    except KeyError as error:
        raise ValueError(f"L2 来源缺失：{error}") from error
    checks = tuple(l1)
    if any(not isinstance(check, L1Check) for check in checks):
        raise TypeError("l1 只能包含 L1Check")

    payload = {
        "proposal": proposal.model_dump(mode="json"),
        "l1": [check.model_dump(mode="json") for check in checks],
        "base_snapshot": _snapshot_payload(
            snapshot, base_id=proposal.base_snapshot_id, base_digest=proposal.base_snapshot_digest,
        ),
        "cited_experiences": [experience.model_dump(mode="json") for experience in cited_experiences],
        "cited_runs": [run.model_dump(mode="json") for run in cited_runs],
    }
    messages = (
        Message(role="system", content=REVIEWER_SYSTEM),
        Message(role="user", content=json.dumps(payload, ensure_ascii=False, sort_keys=True)),
    )
    try:
        completion = client.complete(messages)
    except ModelCallError as error:
        if error.code in (ErrorCode.PAID_API_DISABLED, ErrorCode.MISSING_KEY) or (
            error.code == ErrorCode.HTTP and error.http_status in (401, 403)
        ):
            raise ReviewerError(
                "Reviewer 鉴权或许可失败", code="auth_error", last_error=error,
            ) from error
        if error.code == ErrorCode.MOCK_EXHAUSTED:
            raise ReviewerError(
                "Reviewer Mock 响应耗尽", code="mock_exhausted", last_error=error,
            ) from error
        raise ReviewerError(
            "Reviewer 技术故障", code="technical_error", last_error=error,
        ) from error
    try:
        parsed = _parse_l2(completion.content)
    except (ValueError, ValidationError) as error:
        raise ReviewerError(
            "Reviewer 响应格式非法", code="format_error", last_error=error,
        ) from error
    return L2Review(
        d1=parsed.d1, d2=parsed.d2, d3=parsed.d3, d4=parsed.d4, d5=parsed.d5,
        reviewer_model_id=client.description.model_id,
        reviewer_prompt_version=prompt_version,
        created_at=created_at or datetime.now(timezone.utc),
    )


def decide_gate(
    gate_mode: Literal["naive", "quality_gated"],
    l0: L0Result,
    proposal: SkillUpdateProposal,
    *,
    l1: Iterable[L1Check] | None = None,
    l2: L2Review | None = None,
    revision_attempt: int = 0,
) -> GateDecision:
    """确定性决策表；LLM 只提供维度状态，最终分类由代码计算。"""
    if gate_mode not in ("naive", "quality_gated"):
        raise ValueError("gate_mode 必须是 naive 或 quality_gated")
    if not isinstance(l0, L0Result):
        raise TypeError("l0 必须是 L0Result")
    if not isinstance(proposal, SkillUpdateProposal):
        raise TypeError("proposal 必须是 SkillUpdateProposal")
    if type(revision_attempt) is not int or revision_attempt not in (0, 1):
        raise ValueError("revision_attempt 必须是 0 或 1")
    if not l0.passed:
        return "REJECT"
    if proposal.operation == "NO_CHANGE":
        return "UNCHANGED"
    if gate_mode == "naive":
        return "ACCEPT"
    if l1 is None or l2 is None:
        raise ValueError("Quality-Gated 决策需要 L1 与 L2")
    checks = tuple(l1)
    if any(not isinstance(check, L1Check) for check in checks):
        raise TypeError("l1 只能包含 L1Check")
    if not isinstance(l2, L2Review):
        raise TypeError("l2 必须是 L2Review")

    if any(check.status == "CONTRADICTED" and not check.repairable for check in checks):
        return "REJECT"
    repairable_l1 = any(check.status == "CONTRADICTED" and check.repairable for check in checks)
    dimensions = l2.dimensions
    if any(dimension.status == "FAIL" and not dimension.repairable for dimension in dimensions):
        return "REJECT"
    soft_failure = any(
        dimension.status == "PARTIAL" or (dimension.status == "FAIL" and dimension.repairable)
        for dimension in dimensions
    )
    if repairable_l1 or soft_failure:
        return "REQUEST_REVISION" if revision_attempt == 0 else "REJECT"
    return "ACCEPT"


def gate_proposal(
    proposal: SkillUpdateProposal,
    *,
    session_id: str,
    current_experience_id: str,
    snapshot: SkillSnapshot | None,
    experiences: Iterable[Experience],
    runs: Iterable[TaskRun],
    gate_mode: Literal["naive", "quality_gated"],
    l2_client: LLMClient | None = None,
    l2_prompt_version: str = REVIEWER_PROMPT_VERSION,
    gate_result_id: str | None = None,
    created_at: datetime | None = None,
) -> GateResult:
    """执行共同 L0；Gated 再执行 L1/L2，并返回结构化 GateResult。"""
    if gate_mode not in ("naive", "quality_gated"):
        raise ValueError("gate_mode 必须是 naive 或 quality_gated")
    if gate_result_id is None:
        gate_result_id = f"gate:{uuid.uuid4()}"
    elif not isinstance(gate_result_id, str) or not gate_result_id.startswith("gate:"):
        raise ValueError("gate_result_id 必须以 gate: 开头")
    if created_at is not None and not isinstance(created_at, datetime):
        raise TypeError("created_at 必须是 datetime 或 None")
    now = created_at or datetime.now(timezone.utc)
    l0 = validate_l0(
        proposal, session_id=session_id, current_experience_id=current_experience_id,
        snapshot=snapshot, experiences=experiences, runs=runs,
    )
    revision_attempt = proposal.revision_attempt
    revision_of = proposal.revision_of

    if not l0.passed or gate_mode == "naive" or proposal.operation == "NO_CHANGE":
        decision = decide_gate(
            gate_mode, l0, proposal, revision_attempt=revision_attempt,
        )
        return GateResult(
            gate_result_id=gate_result_id, proposal_id=proposal.proposal_id,
            update_id=proposal.update_id, gate_mode=gate_mode, l0=l0,
            l1=None, l2=None, decision=decision, technical_error=None,
            revision_attempt=revision_attempt, revision_of=revision_of, created_at=now,
        )
    if l2_client is None:
        raise ValueError("Quality-Gated 需要 l2_client")
    l1 = run_l1(proposal, snapshot=snapshot, experiences=experiences, runs=runs)
    try:
        l2 = run_l2(
            l2_client, proposal, snapshot=snapshot, experiences=experiences, runs=runs,
            l1=l1, prompt_version=l2_prompt_version, created_at=now,
        )
    except ReviewerError as error:
        return GateResult(
            gate_result_id=gate_result_id, proposal_id=proposal.proposal_id,
            update_id=proposal.update_id, gate_mode=gate_mode, l0=l0,
            l1=l1, l2=None, decision=None,
            technical_error=GateTechnicalError(code=error.code, message=str(error)),
            revision_attempt=revision_attempt, revision_of=revision_of, created_at=now,
        )
    decision = decide_gate(
        gate_mode, l0, proposal, l1=l1, l2=l2, revision_attempt=revision_attempt,
    )
    return GateResult(
        gate_result_id=gate_result_id, proposal_id=proposal.proposal_id,
        update_id=proposal.update_id, gate_mode=gate_mode, l0=l0,
        l1=l1, l2=l2, decision=decision, technical_error=None,
        revision_attempt=revision_attempt, revision_of=revision_of, created_at=now,
    )


def generate_revision(
    client: LLMClient,
    original: SkillUpdateProposal,
    gate_result: GateResult,
    context: ProposalContext,
    *,
    budget: ProposalBudget | None = None,
    prompt_version: str = PROPOSAL_PROMPT_VERSION,
    proposal_id: str | None = None,
    created_at: datetime | None = None,
) -> SkillUpdateProposal:
    """针对 P0 的 REQUEST_REVISION 生成最多一次定向修订 P1。"""
    if not isinstance(original, SkillUpdateProposal):
        raise TypeError(f"original 必须是 SkillUpdateProposal，实际为 {type(original).__name__}")
    if not isinstance(gate_result, GateResult):
        raise TypeError(f"gate_result 必须是 GateResult，实际为 {type(gate_result).__name__}")
    if not isinstance(context, ProposalContext):
        raise TypeError(f"context 必须是 ProposalContext，实际为 {type(context).__name__}")
    if not hasattr(client, "complete") or not hasattr(client, "description"):
        raise TypeError("client 必须实现 LLMClient.complete/description")
    if original.revision_attempt != 0:
        raise ValueError("每条逻辑提案最多一次质量修订")
    if gate_result.decision != "REQUEST_REVISION":
        raise ValueError("只有 REQUEST_REVISION 才能生成修订")
    if gate_result.proposal_id != original.proposal_id:
        raise ValueError("GateResult 不属于该 Proposal")
    if gate_result.revision_attempt != 0:
        raise ValueError("修订必须基于 P0 的 GateResult")
    if (
        original.base_snapshot_id != context.base_snapshot_id
        or original.base_snapshot_digest != context.base_snapshot_digest
    ):
        raise ValueError("修订上下文与 P0 基线快照不一致")

    active_budget = budget or ProposalBudget()
    if not isinstance(active_budget, ProposalBudget):
        raise TypeError("budget 必须是 ProposalBudget")
    if not isinstance(prompt_version, str) or not prompt_version.strip():
        raise ValueError("prompt_version 不能为空")
    revision_id = proposal_id or f"prop:{uuid.uuid4()}"
    if not revision_id.startswith("prop:"):
        raise ValueError("proposal_id 必须以 prop: 开头")
    if created_at is not None and not isinstance(created_at, datetime):
        raise TypeError("created_at 必须是 datetime 或 None")
    now = created_at or datetime.now(timezone.utc)

    system, user = build_proposal_messages(context, prompt_version=prompt_version)
    payload = json.loads(user.content)
    payload["original_proposal"] = original.model_dump(mode="json")
    payload["gate_result"] = gate_result.model_dump(mode="json")
    payload["revision_instruction"] = (
        "Return a corrected proposal JSON payload for P1. You may correct claims, change the skill content, "
        "or legally change the operation, including NO_CHANGE. Do not add source_experience_ids or "
        "source_run_ids beyond the original proposal."
    )
    messages = [
        Message(
            role="system",
            content=system.content + " You are revising P0 after an independent quality review; "
                                     "do not add new evidence sources.",
        ),
        Message(role="user", content=json.dumps(payload, ensure_ascii=False, sort_keys=True)),
    ]
    revised = _generate_from_messages(
        client, context, messages, budget=active_budget, prompt_version=prompt_version,
        proposal_id=revision_id, update_id=original.update_id, created_at=now,
        revision_attempt=1, revision_of=original.proposal_id,
    )
    if not set(revised.source_experience_ids) <= set(original.source_experience_ids):
        raise ProposalGenerationError(
            "修订不能扩大 Experience 证据集", code="evidence_expansion", attempts=0,
        )
    if not set(revised.source_run_ids) <= set(original.source_run_ids):
        raise ProposalGenerationError(
            "修订不能扩大 TaskRun 证据集", code="evidence_expansion", attempts=0,
        )
    return revised
