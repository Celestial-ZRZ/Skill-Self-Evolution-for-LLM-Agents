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
    Inference,
    L0Issue,
    L0Result,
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
    "BudgetSettings",
    "ProposalBudget",
    "ProposalContext",
    "ProposalGenerationError",
    "RoleSettings",
    "S6Settings",
    "build_proposal_messages",
    "generate_proposal",
    "load_settings",
    "validate_l0",
]

PROPOSAL_PROMPT_VERSION = "s6-proposal-json-v1"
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
    "that reference observation claim_id values). Do not include proposal_id, update_id, base_snapshot_id, "
    "base_snapshot_digest, generator_model_id, generator_prompt_version, or timestamps; the deterministic runner adds "
    "them. Use only the provided source IDs and active snapshot skills."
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


def _snapshot_payload(context: ProposalContext) -> dict[str, object]:
    skills = () if context.snapshot is None else context.snapshot.skills
    return {
        "snapshot_id": context.base_snapshot_id,
        "digest": context.base_snapshot_digest,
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
        "active_snapshot": _snapshot_payload(context),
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
) -> SkillUpdateProposal:
    return SkillUpdateProposal(
        proposal_id=proposal_id,
        update_id=update_id,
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
    created_at = created_at or datetime.now(timezone.utc)
    messages = list(build_proposal_messages(context, prompt_version=prompt_version))

    attempts = 0
    format_repairs = 0
    technical_retries = 0
    last_error: Exception | None = None
    last_code = "format_error"
    while attempts < active_budget.max_attempts:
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
            if technical_retries >= active_budget.technical_retries:
                break
            technical_retries += 1
            continue
        try:
            payload = _parse_payload(completion.content)
            return _build_proposal(
                payload, context, client, proposal_id=proposal_id, update_id=update_id,
                prompt_version=prompt_version, created_at=created_at,
            )
        except (ValueError, ValidationError) as error:
            last_error = error
            last_code = "format_error"
            if format_repairs >= active_budget.format_repairs:
                break
            format_repairs += 1
            messages.append(Message(role="user", content=_repair_message(completion.content, error)))

    code = "budget_exhausted" if attempts >= active_budget.max_attempts else last_code
    raise ProposalGenerationError(
        f"Proposal 生成失败（尝试 {attempts} 次）", code=code, attempts=attempts, last_error=last_error,
    )


def _issue(code: str, message: str, *, field: str | None = None, source_id: str | None = None) -> L0Issue:
    return L0Issue(code=code, message=message, field=field, source_id=source_id)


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
