"""S6 演化契约：会话元数据、Active 指针、检查点与运行溯源。

公开面见 ``docs/modules/evolution.md``。只依赖 pydantic 与 S4/S5 的纯数据契约；
不做持久化、不调用模型、不读取环境。
"""

# 创新点 2、3（见 reports/s8/技术创新报告.md 第 4.6 节）：
# - 创新点 2：定义保守增量 SkillUpdateProposal 契约（ADD/REVISE/RETIRE/NO_CHANGE/原子 REVISE_RETIRE）。
# - 创新点 3：定义 Observation 事实类型、L0Result/L0Issue、GateResult 与五维评审契约，
#   使确定性事实核验、LLM 质量评审与最终决策彼此分离。

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from skillevo.contracts import TerminationReason

__all__ = [
    "EVOLUTION_SCHEMA_VERSION",
    "ActivePointer",
    "EvolutionRecord",
    "EvolutionStatus",
    "GateDecision",
    "GateResult",
    "GateTechnicalError",
    "HistoryEntry",
    "Inference",
    "InjectedSkill",
    "L0Issue",
    "L0Result",
    "L1Check",
    "L2Dimension",
    "L2Review",
    "Observation",
    "ObservationKind",
    "PauseCode",
    "PauseState",
    "PendingPrepare",
    "ProposalOperation",
    "RunProvenance",
    "SessionCheckpoint",
    "SessionMetadata",
    "SkillDraft",
    "SkillUpdateProposal",
    "SnapshotMeta",
    "TaskBudgetState",
]

EVOLUTION_SCHEMA_VERSION = "1.0"

_SESSION_ID = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
_DIGEST = r"^[0-9a-f]{64}$"
_SKILL_ID = r"^[a-z0-9][a-z0-9._-]*$"

ExperienceId = Annotated[str, Field(min_length=1, pattern=r"^exp:.+$")]
SkillId = Annotated[str, Field(min_length=1, max_length=64, pattern=_SKILL_ID)]
ProposalOperation = Literal["ADD", "REVISE", "RETIRE", "NO_CHANGE", "REVISE_RETIRE"]
ObservationKind = Literal[
    "task_result", "action_occurred", "environment_feedback", "task_requirement", "skill_reference",
]
L1Status = Literal["VERIFIED", "CONTRADICTED", "UNVERIFIED"]
L2Status = Literal["PASS", "PARTIAL", "FAIL"]
GateDecision = Literal["ACCEPT", "REQUEST_REVISION", "REJECT", "UNCHANGED"]
EvolutionStatus = Literal["UPDATED", "UNCHANGED", "REJECTED", "UPDATE_ERROR", "CONFLICTED", "RUN_ERROR"]
PauseCode = Literal[
    "BUDGET_EXHAUSTED", "UPDATE_ERROR_CIRCUIT", "RUN_ERROR_CIRCUIT",
    "STATE_UNVERIFIABLE", "CONFIG_ERROR", "CONFLICT",
]


class InjectedSkill(BaseModel):
    """一次运行实际注入的 Skill 标识与版本。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    skill_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    version: int = Field(ge=1, strict=True)


class SkillDraft(BaseModel):
    """Generator 产出的 Skill 内容草稿；正式版本与状态由确定性更新器分配。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    skill_id: SkillId
    skill_name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    applicable_conditions: tuple[str, ...] = Field(min_length=1)
    procedure: tuple[str, ...] = Field(min_length=1)
    pitfalls: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    task_types: tuple[str, ...] = ()
    source_experience_ids: tuple[ExperienceId, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_sources(self) -> "SkillDraft":
        if len(self.source_experience_ids) != len(set(self.source_experience_ids)):
            raise ValueError("skill_draft.source_experience_ids 不能重复")
        return self


class Observation(BaseModel):
    """可定位到原始 TaskRun/环境反馈的事实声明。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_id: str = Field(min_length=1, max_length=64)
    kind: ObservationKind
    source_ids: tuple[str, ...] = Field(min_length=1)
    text: str = Field(min_length=1)
    data: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _unique_sources(self) -> "Observation":
        if len(self.source_ids) != len(set(self.source_ids)):
            raise ValueError("observation.source_ids 不能重复")
        return self


class Inference(BaseModel):
    """因果解释或泛化判断；必须与事实声明分离并引用其 claim_id。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    inference_id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1)
    based_on_claim_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _unique_claims(self) -> "Inference":
        if len(self.based_on_claim_ids) != len(set(self.based_on_claim_ids)):
            raise ValueError("inference.based_on_claim_ids 不能重复")
        return self


# 本项目创新点 03｜保守增量式 Skill 演化与有限修订机制
# 每份提案绑定基准快照，基本操作为 ADD、REVISE、RETIRE、NO_CHANGE。
# 合并用 REVISE_RETIRE 表达，保留项的修订和重复项的退役在同一快照生效。
class SkillUpdateProposal(BaseModel):
    """每任务最多一份逻辑提案；正式 ID/版本与 Generator 元数据由运行器补齐。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    proposal_id: str = Field(min_length=1, pattern=r"^prop:.+$")
    update_id: str = Field(min_length=1, pattern=r"^upd:.+$")
    revision_attempt: Literal[0, 1] = 0
    revision_of: str | None = None
    operation: ProposalOperation
    base_snapshot_id: str = Field(min_length=1)
    base_snapshot_digest: str = Field(pattern=_DIGEST)
    target_skill_id: SkillId | None = None
    target_version: int | None = Field(default=None, ge=1, strict=True)
    skill_draft: SkillDraft | None = None
    retire_skill_ids: tuple[SkillId, ...] = ()
    retire_reason: str | None = None
    source_experience_ids: tuple[ExperienceId, ...] = Field(min_length=1)
    source_run_ids: tuple[str, ...] = Field(min_length=1)
    observations: tuple[Observation, ...] = ()
    inferences: tuple[Inference, ...] = ()
    rationale: str = Field(min_length=1)
    generator_model_id: str = Field(min_length=1)
    generator_prompt_version: str = Field(min_length=1)
    created_at: AwareDatetime

    @model_validator(mode="after")
    def _operation_contract(self) -> "SkillUpdateProposal":
        target = self.target_skill_id
        retire = self.retire_skill_ids

        if self.operation == "ADD":
            if target is not None or self.target_version is not None:
                raise ValueError("ADD 不能指定 target_skill_id/target_version")
            if self.skill_draft is None:
                raise ValueError("ADD 必须提供 skill_draft")
            if retire or self.retire_reason is not None:
                raise ValueError("ADD 不能包含退役字段")
        elif self.operation == "REVISE":
            if target is None or self.target_version is None:
                raise ValueError("REVISE 必须指定 target_skill_id/target_version")
            if self.skill_draft is None or self.skill_draft.skill_id != target:
                raise ValueError("REVISE 的 skill_draft.skill_id 必须等于 target_skill_id")
            if retire or self.retire_reason is not None:
                raise ValueError("REVISE 不能包含退役字段")
        elif self.operation == "RETIRE":
            if target is None or self.target_version is None:
                raise ValueError("RETIRE 必须指定 target_skill_id/target_version")
            if self.skill_draft is not None:
                raise ValueError("RETIRE 不能提供 skill_draft")
            if retire:
                raise ValueError("RETIRE 的退役目标由 target_skill_id 表示，retire_skill_ids 必须为空")
            if not self.retire_reason:
                raise ValueError("RETIRE 必须提供 retire_reason")
        elif self.operation == "NO_CHANGE":
            if any(value is not None for value in (target, self.target_version, self.skill_draft, self.retire_reason)):
                raise ValueError("NO_CHANGE 不能包含目标或草稿字段")
            if retire:
                raise ValueError("NO_CHANGE 不能包含退役字段")
        else:  # REVISE_RETIRE
            if target is None or self.target_version is None:
                raise ValueError("REVISE_RETIRE 必须指定修订目标与版本")
            if self.skill_draft is None or self.skill_draft.skill_id != target:
                raise ValueError("REVISE_RETIRE 的 skill_draft.skill_id 必须等于 target_skill_id")
            if not retire:
                raise ValueError("REVISE_RETIRE 必须提供至少一个 retire_skill_ids")
            if target in retire:
                raise ValueError("REVISE_RETIRE 的修订目标不能同时退役")
            if not self.retire_reason:
                raise ValueError("REVISE_RETIRE 必须提供 retire_reason")

        if self.revision_attempt == 0 and self.revision_of is not None:
            raise ValueError("revision_attempt=0 时 revision_of 必须为空")
        if self.revision_attempt == 1 and not self.revision_of:
            raise ValueError("revision_attempt=1 时必须记录 revision_of")
        if self.revision_of == self.proposal_id:
            raise ValueError("revision_of 不能等于 proposal_id")
        if self.operation != "NO_CHANGE" and not self.observations:
            raise ValueError("非 NO_CHANGE 提案至少需要一条 observation")
        if len(self.source_experience_ids) != len(set(self.source_experience_ids)):
            raise ValueError("source_experience_ids 不能重复")
        if len(self.source_run_ids) != len(set(self.source_run_ids)):
            raise ValueError("source_run_ids 不能重复")
        if len(retire) != len(set(retire)):
            raise ValueError("retire_skill_ids 不能重复")

        claim_ids = [item.claim_id for item in self.observations]
        if len(claim_ids) != len(set(claim_ids)):
            raise ValueError("observation.claim_id 不能重复")
        inference_ids = [item.inference_id for item in self.inferences]
        if len(inference_ids) != len(set(inference_ids)):
            raise ValueError("inference.inference_id 不能重复")
        known_claims = set(claim_ids)
        for item in self.inferences:
            unknown = set(item.based_on_claim_ids) - known_claims
            if unknown:
                raise ValueError(f"inference 引用了未知 claim_id：{sorted(unknown)}")
        if self.skill_draft is not None:
            unknown = set(self.skill_draft.source_experience_ids) - set(self.source_experience_ids)
            if unknown:
                raise ValueError(f"skill_draft 引用了提案外来源：{sorted(unknown)}")
        return self


class L0Issue(BaseModel):
    """L0 的一条结构化校验问题。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    field: str | None = None
    source_id: str | None = None


class L0Result(BaseModel):
    """共同 L0 的结果；Naive 与 Gated 使用同一判定。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    passed: bool
    issues: tuple[L0Issue, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> "L0Result":
        if self.passed != (not self.issues):
            raise ValueError("passed 必须与 issues 是否为空一致")
        return self


class L1Check(BaseModel):
    """一条有限事实核验；UNVERIFIED 不机械等同 PASS/FAIL。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_id: str = Field(min_length=1)
    kind: ObservationKind
    status: L1Status
    message: str = Field(min_length=1)
    source_ids: tuple[str, ...] = ()
    repairable: bool = False
    blocking: bool = False

    @model_validator(mode="after")
    def _consistent(self) -> "L1Check":
        if self.status != "CONTRADICTED" and (self.repairable or self.blocking):
            raise ValueError("只有 CONTRADICTED 可以标记 repairable/blocking")
        if self.status == "CONTRADICTED" and self.repairable and self.blocking:
            raise ValueError("CONTRADICTED 不能同时是 repairable 与 blocking")
        return self


class L2Dimension(BaseModel):
    """L2 单个维度的结构化评审结果。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: L2Status
    issues: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()
    repairable: bool = False
    suggestion: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> "L2Dimension":
        if self.status == "PASS" and self.issues:
            raise ValueError("PASS 不能带 issues")
        if self.status != "PASS" and not self.issues:
            raise ValueError("PARTIAL/FAIL 必须至少列出一条 issue")
        if self.status == "PASS" and self.repairable:
            raise ValueError("PASS 不能标记 repairable")
        return self


class CompletionEvidence(BaseModel):
    """The exact action and step offered as evidence of task completion."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    run_id: str = Field(min_length=1)
    step_index: int = Field(ge=0, strict=True)
    action: str = Field(min_length=1)


class CompletionClaim(BaseModel):
    """A Reviewer-identified completion assertion in the candidate procedure."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    procedure_index: int = Field(ge=0, strict=True)
    evidence: CompletionEvidence | None


class CompletionCheck(CompletionClaim):
    """The result of comparing a completion claim with the cited TaskRun."""

    reported_procedure_index: int | None = Field(default=None, ge=0, strict=True, exclude_if=lambda v: v is None)
    issue: Literal["missing_evidence", "uncited_run", "wrong_task_type", "invalid_step",
                   "action_not_admissible", "action_not_executed", "no_win",
                   "state_only_stop", "wrong_completion_action"] | None


class L2Review(BaseModel):
    """Reviewer 的五维结构化评审；PASS 不等于真实成功率。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    d1: L2Dimension
    d2: L2Dimension
    d3: L2Dimension
    d4: L2Dimension
    d5: L2Dimension
    reviewer_model_id: str = Field(min_length=1)
    reviewer_prompt_version: str = Field(min_length=1)
    created_at: AwareDatetime
    completion_checks: tuple[CompletionCheck, ...] | None = Field(default=None, exclude_if=lambda value: value is None)

    @property
    def dimensions(self) -> tuple[L2Dimension, ...]:
        return (self.d1, self.d2, self.d3, self.d4, self.d5)


class GateTechnicalError(BaseModel):
    """模型/API/解析/执行故障；不得伪装为质量 REJECT/ACCEPT。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=1)
    message: str = Field(min_length=1)


class GateResult(BaseModel):
    """一次 Gate 的完整记录；P0/P1 各自保留自己的 GateResult。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    gate_result_id: str = Field(min_length=1, pattern=r"^gate:.+$")
    proposal_id: str = Field(min_length=1, pattern=r"^prop:.+$")
    update_id: str = Field(min_length=1, pattern=r"^upd:.+$")
    gate_mode: Literal["naive", "quality_gated"]
    l0: L0Result
    l1: tuple[L1Check, ...] | None = None
    l2: L2Review | None = None
    decision: GateDecision | None = None
    technical_error: GateTechnicalError | None = None
    revision_attempt: Literal[0, 1] = 0
    revision_of: str | None = None
    created_at: AwareDatetime

    @model_validator(mode="after")
    def _consistent(self) -> "GateResult":
        if (self.decision is None) == (self.technical_error is None):
            raise ValueError("decision 与 technical_error 必须恰好有一个")
        if self.revision_attempt == 0 and self.revision_of is not None:
            raise ValueError("revision_attempt=0 时 revision_of 必须为空")
        if self.revision_attempt == 1 and not self.revision_of:
            raise ValueError("revision_attempt=1 时必须记录 revision_of")
        if self.revision_of == self.proposal_id:
            raise ValueError("revision_of 不能等于 proposal_id")
        if self.gate_mode == "naive":
            if self.l1 is not None or self.l2 is not None:
                raise ValueError("Naive 不运行 L1/L2")
            if self.decision == "REQUEST_REVISION":
                raise ValueError("Naive 没有质量修订")
        elif self.decision in ("ACCEPT", "REQUEST_REVISION") and (self.l1 is None or self.l2 is None):
            raise ValueError("Gated 的 ACCEPT/REQUEST_REVISION 必须记录 L1 与 L2")
        return self


class SnapshotMeta(BaseModel):
    """S6 快照目录中的侧车；S5 load_snapshot 会忽略该文件。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    snapshot_id: str = Field(min_length=1)
    parent_snapshot_id: str = Field(min_length=1)
    parent_snapshot_digest: str = Field(pattern=_DIGEST)
    update_id: str = Field(min_length=1, pattern=r"^upd:.+$")
    proposal_id: str = Field(min_length=1, pattern=r"^prop:.+$")
    gate_result_id: str = Field(min_length=1, pattern=r"^gate:.+$")
    operation: ProposalOperation
    prepared_at: AwareDatetime


class EvolutionRecord(BaseModel):
    """一次逻辑更新的最终事件；可重复 update_id，但 event_id 唯一。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    event_id: str = Field(min_length=1, pattern=r"^evt:.+$")
    update_id: str = Field(min_length=1, pattern=r"^upd:.+$")
    proposal_id: str = Field(min_length=1, pattern=r"^prop:.+$")
    gate_result_id: str | None = Field(default=None, min_length=1, pattern=r"^gate:.+$")
    decision: GateDecision | None = None
    operation: ProposalOperation
    from_snapshot_id: str | None = None
    from_snapshot_digest: str | None = Field(default=None, pattern=_DIGEST)
    to_snapshot_id: str | None = None
    to_snapshot_digest: str | None = Field(default=None, pattern=_DIGEST)
    status: EvolutionStatus
    error: str | None = None
    created_at: AwareDatetime

    @model_validator(mode="after")
    def _consistent(self) -> "EvolutionRecord":
        if (self.from_snapshot_id is None) != (self.from_snapshot_digest is None):
            raise ValueError("from_snapshot_id/digest 必须同时为空或同时存在")
        if (self.to_snapshot_id is None) != (self.to_snapshot_digest is None):
            raise ValueError("to_snapshot_id/digest 必须同时为空或同时存在")
        if self.status == "UPDATED" and self.to_snapshot_id is None:
            raise ValueError("UPDATED 必须记录新快照")
        if self.status != "UPDATED" and self.to_snapshot_id is not None:
            raise ValueError("非 UPDATED 不能记录新快照")
        if self.status in ("UPDATE_ERROR", "CONFLICTED", "RUN_ERROR") and not self.error:
            raise ValueError(f"{self.status} 必须记录 error")
        return self


class RunProvenance(BaseModel):
    """一次学习任务运行的侧车溯源记录，不改 S4 ``TaskRun`` / S5 ``Experience``。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    session_id: str = Field(pattern=_SESSION_ID)
    experience_id: str = Field(min_length=1, pattern=r"^exp:.+$")
    run_id: str = Field(min_length=1)
    task_instance_id: str = Field(min_length=1)
    dataset_split: Literal["train"]
    base_snapshot_id: str = Field(min_length=1)
    base_snapshot_digest: str = Field(pattern=_DIGEST)
    injected_skills: tuple[InjectedSkill, ...] = ()
    context_source: str = Field(min_length=1)
    created_at: AwareDatetime

    @model_validator(mode="after")
    def _unique_injected_skills(self) -> "RunProvenance":
        ids = [item.skill_id for item in self.injected_skills]
        if len(ids) != len(set(ids)):
            raise ValueError("injected_skills 不能包含重复的 skill_id")
        return self


class SessionMetadata(BaseModel):
    """会话创建时的库来源；种子内容保持只读并可被多个会话共享。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    session_id: str = Field(pattern=_SESSION_ID)
    library_mode: Literal["seed", "empty"]
    origin: Literal["human_seed", "empty"]
    seed_snapshot_id: str | None = None
    seed_snapshot_digest: str | None = Field(default=None, pattern=_DIGEST)
    seed_snapshot_dir: str | None = None
    created_at: AwareDatetime

    @model_validator(mode="after")
    def _consistent_origin(self) -> "SessionMetadata":
        seed_fields = (self.seed_snapshot_id, self.seed_snapshot_digest, self.seed_snapshot_dir)
        if self.library_mode == "seed":
            if self.origin != "human_seed":
                raise ValueError("种子会话的 origin 必须是 human_seed")
            if any(value is None for value in seed_fields):
                raise ValueError("种子会话必须记录 seed_snapshot_id/digest/dir")
        else:
            if self.origin != "empty":
                raise ValueError("空库会话的 origin 必须是 empty")
            if any(value is not None for value in seed_fields):
                raise ValueError("空库会话不能记录种子快照字段")
        return self


class ActivePointer(BaseModel):
    """每个会话独立的当前 Active 快照引用；空库时三个快照字段均为空。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    session_id: str = Field(pattern=_SESSION_ID)
    snapshot_id: str | None = None
    snapshot_digest: str | None = Field(default=None, pattern=_DIGEST)
    snapshot_dir: str | None = None
    update_id: str | None = None
    parent_snapshot_id: str | None = None
    parent_snapshot_digest: str | None = Field(default=None, pattern=_DIGEST)
    committed_at: AwareDatetime

    @model_validator(mode="after")
    def _consistent_pointer(self) -> "ActivePointer":
        snapshot_fields = (self.snapshot_id, self.snapshot_digest, self.snapshot_dir)
        if any(value is None for value in snapshot_fields) and any(value is not None for value in snapshot_fields):
            raise ValueError("snapshot_id/digest/dir 必须同时为空或同时存在")
        parent_fields = (self.parent_snapshot_id, self.parent_snapshot_digest)
        if any(value is None for value in parent_fields) and any(value is not None for value in parent_fields):
            raise ValueError("parent_snapshot_id/digest 必须同时为空或同时存在")
        if self.snapshot_id is None and self.parent_snapshot_id is not None:
            raise ValueError("没有当前快照时不能记录父快照")
        if self.snapshot_id is not None and self.parent_snapshot_id == self.snapshot_id:
            raise ValueError("父快照不能与当前快照相同")
        return self


class TaskBudgetState(BaseModel):
    """当前学习任务的更新请求累计计数；跨重启持久化，不因恢复而重置。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    task_index: int = Field(ge=0, strict=True)
    task_sequence: int = Field(ge=0, strict=True)
    task_instance_id: str = Field(min_length=1)
    llm_request_attempts: int = Field(default=0, ge=0, strict=True)
    technical_retries: int = Field(default=0, ge=0, strict=True)
    format_repairs: int = Field(default=0, ge=0, strict=True)
    quality_revisions: int = Field(default=0, ge=0, strict=True)
    conflict_regenerations: int = Field(default=0, ge=0, strict=True)


class PauseState(BaseModel):
    """需要人工核验的暂停状态；恢复必须显式确认。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: PauseCode
    message: str = Field(min_length=1)
    paused_at: AwareDatetime


class PendingPrepare(BaseModel):
    """PREPARE 写入的提交意图；Prepared 不等于 Active。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    update_id: str = Field(min_length=1, pattern=r"^upd:.+$")
    proposal_id: str = Field(min_length=1, pattern=r"^prop:.+$")
    snapshot_id: str = Field(min_length=1)
    snapshot_digest: str = Field(pattern=_DIGEST)
    prepared_at: AwareDatetime


class SessionCheckpoint(BaseModel):
    """会话级演化检查点；任务序号单调递增，历史顺序不依赖墙钟时间。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    session_id: str = Field(pattern=_SESSION_ID)
    active_snapshot_id: str | None = None
    active_snapshot_digest: str | None = Field(default=None, pattern=_DIGEST)
    active_update_id: str | None = None
    next_task_sequence: int = Field(default=0, ge=0, strict=True)
    last_processed_task_sequence: int = Field(default=-1, ge=-1, strict=True)
    processed_task_instance_ids: tuple[str, ...] = ()
    pending_prepare: PendingPrepare | None = None
    task_budget: TaskBudgetState | None = None
    consecutive_update_errors: int = Field(default=0, ge=0, strict=True)
    consecutive_run_errors: int = Field(default=0, ge=0, strict=True)
    api_request_count: int = Field(default=0, ge=0, strict=True)
    pause: PauseState | None = None
    updated_at: AwareDatetime

    @field_validator("processed_task_instance_ids")
    @classmethod
    def _canonical_instances(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(not item for item in value):
            raise ValueError("processed_task_instance_ids 不能包含空值")
        if len(value) != len(set(value)):
            raise ValueError("processed_task_instance_ids 不能重复")
        return tuple(sorted(value))

    @model_validator(mode="after")
    def _consistent_checkpoint(self) -> "SessionCheckpoint":
        if (self.active_snapshot_id is None) != (self.active_snapshot_digest is None):
            raise ValueError("active_snapshot_id/digest 必须同时为空或同时存在")
        if self.next_task_sequence <= self.last_processed_task_sequence:
            raise ValueError("next_task_sequence 必须大于 last_processed_task_sequence")
        return self


class HistoryEntry(BaseModel):
    """会话历史索引的一条已提交任务；检索只读这些记录，不扫描原始日志。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    session_id: str = Field(pattern=_SESSION_ID)
    task_sequence: int = Field(ge=0, strict=True)
    task_instance_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    experience_id: str = Field(min_length=1, pattern=r"^exp:.+$")
    task_text: str = Field(min_length=1)
    task_type: str | None = None
    dataset_split: Literal["train"]
    success: bool
    termination_reason: TerminationReason
    step_count: int = Field(ge=0, strict=True)
    base_snapshot_id: str = Field(min_length=1)
    base_snapshot_digest: str = Field(pattern=_DIGEST)
    injected_skills: tuple[InjectedSkill, ...] = ()
    committed_at: AwareDatetime

    @model_validator(mode="after")
    def _consistent_entry(self) -> "HistoryEntry":
        if self.success != (self.termination_reason == "success"):
            raise ValueError("success 必须与 termination_reason=success 一致")
        ids = [item.skill_id for item in self.injected_skills]
        if len(ids) != len(set(ids)):
            raise ValueError("injected_skills 不能包含重复的 skill_id")
        return self
