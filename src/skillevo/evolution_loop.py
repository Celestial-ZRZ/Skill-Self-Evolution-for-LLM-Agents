"""S6 演化服务：配置、Proposal 生成与共同 L0 校验。

公开面见 ``docs/modules/evolution_loop.md``。本模块只通过 ``LLMClient`` 协议调用
可替换的模型；默认离线 Mock，不导入 ALFWorld 实现，也不构造环境。
"""

# 创新点 2、3、4、5、6（见 reports/s8/技术创新报告.md 第 4.6 节）：
# - 创新点 2：Proposal 生成、共同 L0 校验与确定性更新器（模型不分配正式 ID/版本）。
# - 创新点 3：L1 确定性事实核验、L2 五维质量评审、decide_gate 确定性决策与一次定向修订。
# - 创新点 4：PREPARE/COMMIT/RECOVER 更新器、冲突检测/重生成与不可变快照发布。
# - 创新点 5：UpdateBudget 持久计数、熔断、暂停恢复与 LearningSession 闭环。
# - 创新点 6：为当前提案选择同类历史参照，并将命中的经验与原始运行一起传入上下文。

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Literal

import yaml
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, model_validator

from skillevo.agent import PROMPT_VERSION, ActionPromptVersion, AgentLoop
from skillevo.api_budget import BudgetedClient, SessionAPIBudget, SessionAPISettings
from skillevo.contracts import TaskRun, TaskSpec
from skillevo.dynamic_skill import (
    EMPTY_VIEW_DIGEST,
    HistoryHit,
    HistoryRetrievalConfig,
    build_dynamic_context,
    build_history_entry,
    build_run_provenance,
    dynamic_view_id,
    select_history,
)
from skillevo.environment import TaskEnvironment
from skillevo.evolution import (
    ActivePointer,
    CompletionCheck,
    CompletionClaim,
    EvolutionRecord,
    GateDecision,
    GateResult,
    GateTechnicalError,
    Inference,
    L0Issue,
    L0Result,
    L1Check,
    L1Status,
    L2Dimension,
    L2Review,
    Observation,
    PauseCode,
    PauseState,
    PendingPrepare,
    ProposalOperation,
    SessionCheckpoint,
    SkillDraft,
    SkillUpdateProposal,
    SnapshotMeta,
    TaskBudgetState,
)
from skillevo.evolution_store import SessionStore, SessionStoreError
from skillevo.experience import Experience, build_experience
from skillevo.experience_store import ExperienceStore
from skillevo.llm import ErrorCode, LLMClient, Message, ModelCallError
from skillevo.retrieval import RetrievalConfig
from skillevo.runlog import run_logged_task
from skillevo.skill import Skill, SkillSnapshot, build_snapshot

__all__ = [
    "COMPLETION_REVIEWER_PROMPT_VERSION",
    "CONSISTENT_REVIEWER_PROMPT_VERSION",
    "PROPOSAL_PROMPT_VERSION",
    "REVIEWER_PROMPT_VERSION",
    "BudgetSettings",
    "LearningSession",
    "PreparedUpdate",
    "ProposalBudget",
    "ProposalContext",
    "ProposalGenerationError",
    "RecoverResult",
    "RecoverStatus",
    "ReviewerError",
    "RoleSettings",
    "S6Settings",
    "SessionOutcome",
    "SkillUpdater",
    "StageRecord",
    "TaskOutcome",
    "TaskStatus",
    "UpdateBudget",
    "UpdateBudgetExceeded",
    "UpdateConflictError",
    "UpdatePausedError",
    "build_proposal_messages",
    "decide_gate",
    "gate_proposal",
    "generate_conflict_proposal",
    "generate_proposal",
    "generate_revision",
    "load_settings",
    "run_l1",
    "run_l2",
    "validate_l0",
    "prompt_metadata",
]

PROPOSAL_PROMPT_VERSION = "s6-proposal-json-v9"

# Skill 文本中禁止出现的实例级命令字面量（如 'go to desk 1'）。
# 实测：seed-v1 与 C1 快照命中 0 次；C2 快照命中 87 次，后者正是 invalid_action 的来源。
_INSTANCE_COMMAND = re.compile(
    r"""['"][^'"]{0,60}\b(go to|take|move|examine|use|open|close|put)\b[^'"]{0,60}['"]""",
    re.IGNORECASE,
)

REVIEWER_PROMPT_VERSION = "s6-review-v2"
COMPLETION_REVIEWER_PROMPT_VERSION = "s6-review-v3-completion-evidence"
CONSISTENT_REVIEWER_PROMPT_VERSION = "s6-review-v4-consistent-evidence"
_DEFAULT_CONFIG = Path("configs/s6-mock.yaml")
_MAX_SOURCES = 6  # 当前 Experience + 最多 5 条历史

GENERATOR_SYSTEM = (
    "You are the S6 Skill proposal generator. Return exactly one JSON object, with no markdown or extra text, "
    "and follow the exact schema below without adding extra fields. "
    "Top-level fields: operation, target_skill_id, target_version, skill_draft, retire_skill_ids, retire_reason, "
    "source_experience_ids, source_run_ids, observations, inferences, rationale. "
    "operation is one of ADD, REVISE, RETIRE, NO_CHANGE, REVISE_RETIRE. "
    "Field rules per operation are STRICT and enforced by a validator; violating them rejects the whole proposal: "
    "NO_CHANGE -> target_skill_id=null, target_version=null, skill_draft=null, retire_skill_ids=[], "
    "retire_reason=null. Do not attach a draft or a target to NO_CHANGE; if you want to change content, use REVISE. "
    "ADD -> target_skill_id=null, target_version=null, skill_draft required, retire_skill_ids=[], retire_reason=null; "
    "REVISE -> target_skill_id and target_version required, skill_draft required with the same skill_id as the target, "
    "retire_skill_ids=[], retire_reason=null; "
    "RETIRE -> target_skill_id and target_version required, skill_draft=null, retire_skill_ids=[], "
    "retire_reason required; "
    "REVISE_RETIRE -> target_skill_id, target_version and skill_draft required, retire_skill_ids non-empty and not "
    "containing the target, retire_reason required. "
    "skill_draft is required for ADD/REVISE/REVISE_RETIRE and null otherwise. A skill_draft object has exactly these "
    "fields and nothing else: skill_id (string), skill_name (string), description (string), "
    "applicable_conditions (array of strings), procedure (array of strings), pitfalls (array of strings), "
    "keywords (array of strings), task_types (array of strings), source_experience_ids (non-empty array of strings). "
    "Do NOT put version or status inside skill_draft. "
    "Each observation object has exactly: claim_id (string), kind (one of task_result, action_occurred, "
    "environment_feedback, task_requirement, skill_reference), source_ids (non-empty array of strings), "
    "text (string), data (object, optional). kind and source_ids are TOP-LEVEL fields, not inside data. "
    "data holds kind-specific fields: task_result {success, termination_reason, step_count}; "
    "action_occurred {step_index, action} where action MUST be the exact literal command copied verbatim from the "
    "cited run (object numbers included, e.g. \"take apple 2 from countertop 1\"); the role-placeholder form "
    "belongs ONLY in skill_draft, never in observations. Cite exactly one run_id in source_ids for an "
    "action_occurred or environment_feedback observation so the fact can be located unambiguously; "
    "environment_feedback {step_index, observation_after, done, won}; "
    "task_requirement {requirement}; skill_reference {skill_id, version}. If a claim cannot be structured, use data={}. "
    "Each inference object has inference_id, text, based_on_claim_ids (array of observation claim_id values). "
    "Cross-field rules, also enforced by the validator: every operation except NO_CHANGE needs at least one "
    "observation; skill_draft.source_experience_ids must be a non-empty SUBSET of source_experience_ids and must "
    "never introduce an id that is absent from source_experience_ids; every based_on_claim_ids entry must equal a "
    "claim_id you defined in observations; no array may contain duplicate values. "
    "target_version must equal the CURRENT version of target_skill_id exactly as listed in active_snapshot "
    "(the runner will assign the incremented version); do NOT invent a new version number. "
    "Use only the exact experience_id and run_id values that appear in the context for source_experience_ids, "
    "source_run_ids, skill_draft.source_experience_ids, and every observation.source_ids; never invent identifiers. "
    "Canonical shape for an ADD proposal (copy the structure, replace placeholders with real ids): "
    "{\"operation\":\"ADD\",\"target_skill_id\":null,\"target_version\":null,\"skill_draft\":{\"skill_id\":\"kebab-case-id\","
    "\"skill_name\":\"Short name\",\"description\":\"What the skill achieves.\",\"applicable_conditions\":[\"When to use it.\"],"
    "\"procedure\":[\"Step one.\"],\"pitfalls\":[],\"keywords\":[\"term\"],\"task_types\":[\"pick_and_place_simple\"],"
    "\"source_experience_ids\":[\"exp:REAL_ID\"]},\"retire_skill_ids\":[],\"retire_reason\":null,"
    "\"source_experience_ids\":[\"exp:REAL_ID\"],\"source_run_ids\":[\"REAL_RUN_ID\"],"
    "\"observations\":[{\"claim_id\":\"c1\",\"kind\":\"task_result\",\"source_ids\":[\"exp:REAL_ID\"],"
    "\"text\":\"The run succeeded.\",\"data\":{\"success\":true,\"termination_reason\":\"success\",\"step_count\":3}}],"
    "\"inferences\":[{\"inference_id\":\"i1\",\"text\":\"Reusable.\",\"based_on_claim_ids\":[\"c1\"]}],"
    "\"rationale\":\"Why this update is warranted.\"} "
    "Before returning, silently verify: (a) no field contains a \"<name> <number>\" instance; "
    "(b) the skill would still apply to a different room of the same task type; "
    "(c) each procedure step says how to decide, not what this run did. Rewrite if any check fails. "
    "Write the skill as a PROCEDURE FOR A TASK FAMILY, not a report of one episode. Rules: "
    "(1) Name roles, never instances: write \"the target object\", \"the receptacle holding it\", "
    "\"the destination surface\"; never write an object or receptacle with a number (desk 1, mug 3), "
    "and never put instance-level commands inside quotes. "
    "(2) Every procedure step is conditional and role-based, in the form [condition] -> [action on a role]. "
    "Good: \"If the target is not visible, navigate to an unvisited open surface and look.\" "
    "Bad: \"Go to the coffeetable and look.\" "
    "(3) Keep steps executable by using the environment action verbs with role placeholders: "
    "take <target> from <receptacle>, heat <target> with <appliance>, put <target> in <destination>. "
    "(4) applicable_conditions describe TASK STRUCTURE, not the episode: good \"Task requires heating an object "
    "then placing it in a receptacle\"; bad \"The mug was on the countertop in the observed kitchen\". "
    "(5) description states the task family the skill covers and the general goal it achieves. "
    "(6) pitfalls describe recurring failure modes of that family, not this run's single slip. "
    "(7) keywords are concept tokens (verbs, states, object classes) and task_types are ALFWorld task type "
    "ids; neither may contain instance numbers or trial-specific identifiers. "
    "(8) When one flow covers several task types, write ONE broader skill and list all of them in task_types "
    "instead of several near-duplicate skills; prefer fewer, broader, reusable skills. "
    "(9) Derive the skill from the WHOLE evidence set, not just the current run: payload.same_type_instances "
    "lists prior instances of the same task type with their normalized action sequences. State what is COMMON "
    "across them; treat any difference as a condition or a role, never as a fact. "
    "(10) When two or more distinct task instances support the skill, cite them all in source_experience_ids and "
    "source_run_ids (and reference their ids from observations.source_ids); a skill backed by several instances "
    "is judged better than one resting on a single run. "
    "(11) Use payload.task_type_coverage to decide coverage: if the same flow applies to several task types, list "
    "all of them in task_types and keep ONE skill instead of near-duplicates. "
    "(12) If the evidence covers only one episode, still write the most general version this evidence does not "
    "contradict, and do not invent details the evidence cannot support. "
    "Conservative policy: prefer NO_CHANGE when existing active skills already cover the evidence; prefer REVISE for a "
    "minimal improvement; use ADD only for genuinely independent reusable knowledge; RETIRE or REVISE_RETIRE require a "
    "specific locatable problem and at least two distinct task instances. "
    "Keep observations (facts with source_ids) strictly separate from inferences (causal or generalization judgments "
    "that reference observation claim_id values). "
    "Do not include proposal_id, update_id, base_snapshot_id, base_snapshot_digest, generator_model_id, "
    "generator_prompt_version, or timestamps; the deterministic runner adds them. Use only the provided source IDs "
    "and active snapshot skills. If a conflict object is present, active_snapshot is the latest proposal base and "
    "run_snapshot is evidence from the current run; do not add new evidence sources."
)

REVIEWER_SYSTEM = (
    "You are the S6 independent quality reviewer. Return exactly one JSON object with fields d1, d2, d3, d4, d5 "
    "and nothing else. "
    "Each dimension must be {status: PASS|PARTIAL|FAIL, issues: [strings], sources: [strings], repairable: bool, "
    "suggestion: string|null}. d1 is evidence consistency, d2 generalizability, d3 actionability, d4 applicability, "
    "d5 library consistency. "
    "Field rules are STRICT and enforced by a validator; violating them rejects the whole response: "
    "PASS -> issues=[] and repairable=false; if you have any concern to record, use PARTIAL instead of PASS. "
    "PARTIAL or FAIL -> issues must contain at least one item. repairable=true means a targeted revision can fix it. "
    "sources should cite the claim_id or skill_id values you actually relied on. "
    "Canonical shape (copy the structure; PASS carries an empty issues array): "
    "{\"d1\":{\"status\":\"PASS\",\"issues\":[],\"sources\":[],\"repairable\":false,\"suggestion\":null},"
    "\"d2\":{\"status\":\"PARTIAL\",\"issues\":[\"Too specific to one receptacle.\"],\"sources\":[\"c2\"],"
    "\"repairable\":true,\"suggestion\":\"Generalize to the object class.\"}, "
    "\"d3\":{\"status\":\"PASS\",\"issues\":[],\"sources\":[],\"repairable\":false,\"suggestion\":null}, "
    "\"d4\":{\"status\":\"PASS\",\"issues\":[],\"sources\":[],\"repairable\":false,\"suggestion\":null}, "
    "\"d5\":{\"status\":\"PASS\",\"issues\":[],\"sources\":[],\"repairable\":false,\"suggestion\":null}} "
    "Base your judgment on the provided TaskRun/Experience/environment facts, the frozen "
    "snapshot, and the L1 checks. The proposal's observations, inferences, and rationale are claims, not facts; do not "
    "treat the generator's explanation as independent evidence. UNVERIFIED L1 checks are not automatically PASS or "
    "FAIL. PASS means quality review passed, not that future task success is proven."
)


COMPLETION_REVIEWER_SYSTEM = REVIEWER_SYSTEM.replace(
    " and nothing else.", ", completion_claims and nothing else.", 1,
).replace(
    '"suggestion":null}} ', '"suggestion":null},"completion_claims":[]} ', 1,
) + (
    " In addition to scoring the five dimensions, list each procedure step that says or strongly implies that "
    "a specific action itself completes the task in a stated state. Each completion_claims entry contains "
    "procedure_index (zero-based index into skill_draft.procedure) and evidence (null, or an object "
    "{run_id, step_index, action}). Use a cited TaskRun with the same task type and relevant preconditions. "
    "The action must instantiate the procedure's action, match the exact executed action at that zero-based "
    "step, appear in its admissible_actions, and lead directly to won=true. A different successful action "
    "does not support the asserted action, even if it wins the same task. If no cited transition supports "
    "the assertion, record it with evidence=null. Do not infer a rejected command from a missing action. "
    "Search, recovery, avoiding a known loop, and checking the environment's goal status do not by themselves "
    "assert completion. Return completion_claims=[] when there are no such assertions or no skill_draft."
)


CONSISTENT_REVIEWER_SYSTEM = COMPLETION_REVIEWER_SYSTEM + (
    " Use review_index for every review. Include each required_stop once, using its exact zero-based "
    "procedure_index, even if another part of the instruction advises against looping. A state alone "
    "cannot justify stopping. For each assertion compare the actual action and preconditions with the "
    "cited winning transition. Never credit an earlier action with a later action's win. A recovery "
    "instruction conditional on the task still running is not itself a claim of success. "
    "For D5 compare target_version to base_snapshot only. Each skill_reference has its own scope. "
    "A VERIFIED historical version may differ from the proposal base without implying a conflict."
)


# Exact legacy prompt bodies from S6 merge 2d167ea; current bodies are unchanged.
_LEGACY_GENERATOR_SYSTEM = 'You are the S6 Skill proposal generator. Return exactly one JSON object, with no markdown or extra text. Required fields: operation, target_skill_id, target_version, skill_draft, retire_skill_ids, retire_reason, source_experience_ids, source_run_ids, observations, inferences, rationale. operation is one of ADD, REVISE, RETIRE, NO_CHANGE, REVISE_RETIRE. Conservative policy: prefer NO_CHANGE when existing active skills already cover the evidence; prefer REVISE for a minimal improvement; use ADD only for genuinely independent reusable knowledge; RETIRE or REVISE_RETIRE require a specific locatable problem and at least two distinct task instances. Keep observations (facts with source_ids) strictly separate from inferences (causal or generalization judgments that reference observation claim_id values). For each observation include a data object with the kind-specific fields: task_result {success, termination_reason, step_count}; action_occurred {step_index, action}; environment_feedback {step_index, observation_after, done, won}; task_requirement {requirement}; skill_reference {skill_id, version}. If a claim cannot be structured, omit data so it is treated as UNVERIFIED. Do not include proposal_id, update_id, base_snapshot_id, base_snapshot_digest, generator_model_id, generator_prompt_version, or timestamps; the deterministic runner adds them. Use only the provided source IDs and active snapshot skills. If a conflict object is present, active_snapshot is the latest proposal base and run_snapshot is evidence from the current run; do not add new evidence sources.'
_LEGACY_REVIEWER_SYSTEM = "You are the S6 independent quality reviewer. Return exactly one JSON object with fields d1, d2, d3, d4, d5. Each dimension must be {status: PASS|PARTIAL|FAIL, issues: [strings], sources: [strings], repairable: bool, suggestion: string|null}. d1 is evidence consistency, d2 generalizability, d3 actionability, d4 applicability, d5 library consistency. Base your judgment on the provided TaskRun/Experience/environment facts, the frozen snapshot, and the L1 checks. The proposal's observations, inferences, and rationale are claims, not facts; do not treat the generator's explanation as independent evidence. UNVERIFIED L1 checks are not automatically PASS or FAIL. PASS means quality review passed, not that future task success is proven."


def _prompt_text(role: str, version: str) -> str:
    registry = {
        "generator": {PROPOSAL_PROMPT_VERSION: GENERATOR_SYSTEM, "s6-proposal-json-v1": _LEGACY_GENERATOR_SYSTEM},
        "reviewer": {
            REVIEWER_PROMPT_VERSION: REVIEWER_SYSTEM,
            "s6-review-v1": _LEGACY_REVIEWER_SYSTEM,
            COMPLETION_REVIEWER_PROMPT_VERSION: COMPLETION_REVIEWER_SYSTEM,
            CONSISTENT_REVIEWER_PROMPT_VERSION: CONSISTENT_REVIEWER_SYSTEM,
        },
    }
    try:
        return registry[role][version]
    except KeyError:
        raise ValueError("Unsupported prompt version; check out the matching historical commit") from None


def prompt_metadata(generator_version: str, reviewer_version: str) -> dict:
    """Return the actual registered prompt versions and content hashes, without changing text."""
    return {
        role: {"version": version, "sha256": hashlib.sha256(_prompt_text(role, version).encode()).hexdigest()}
        for role, version in (("generator", generator_version), ("reviewer", reviewer_version))
    }


class RoleSettings(BaseModel):
    """Generator/Reviewer 各自的模型与 Prompt 版本；默认可以使用同一底层模型。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: Literal["mock", "deepseek"] = "mock"
    model_id: str = Field(min_length=1)
    prompt_version: str = Field(min_length=1)


class BudgetSettings(BaseModel):
    """S6 请求预算与熔断阈值；持久化与恢复由 T6.7 实现。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_llm_request_attempts_per_task: int = Field(default=12, ge=1, le=12, strict=True)
    technical_retries: int = Field(default=2, ge=0, le=2, strict=True)
    format_repairs: int = Field(default=1, ge=0, le=1, strict=True)
    quality_revisions: int = Field(default=1, ge=0, le=1, strict=True)
    conflict_regenerations: int = Field(default=1, ge=0, le=1, strict=True)
    max_consecutive_update_errors: int = Field(default=3, ge=1, le=3, strict=True)
    max_consecutive_run_errors: int = Field(default=2, ge=1, le=2, strict=True)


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
    action_prompt_version: ActionPromptVersion = PROMPT_VERSION
    retrieval: RetrievalConfig = RetrievalConfig()
    history: HistoryRetrievalConfig = HistoryRetrievalConfig()
    gate_mode: Literal["naive", "quality_gated"] = "naive"
    l2_pass_threshold: int = Field(default=5, ge=1, le=5)
    blocking_dimensions: tuple[Literal["d1", "d2", "d3", "d4", "d5"], ...] = ()
    forbid_instance_commands: bool = False
    generator: RoleSettings = RoleSettings(
        provider="mock", model_id="mock-generator-v1", prompt_version=PROPOSAL_PROMPT_VERSION,
    )
    reviewer: RoleSettings = RoleSettings(
        provider="mock", model_id="mock-reviewer-v1", prompt_version="s6-review-v2",
    )
    budget: BudgetSettings = BudgetSettings()
    allow_paid_api: bool = False
    global_api_budget: SessionAPISettings | None = None

    @model_validator(mode="after")
    def _blocking_dimensions_unique(self) -> "S6Settings":
        if len(self.blocking_dimensions) != len(set(self.blocking_dimensions)):
            raise ValueError("blocking_dimensions 不能重复")
        return self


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
    """单次 Proposal 生成可用的本地尝试上限；T6.7 的 ``UpdateBudget`` 另持久化累计计数。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_attempts: int = Field(default=12, ge=1, le=12, strict=True)
    technical_retries: int = Field(default=2, ge=0, le=2, strict=True)
    format_repairs: int = Field(default=1, ge=0, le=1, strict=True)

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
    history_experiences: tuple[Experience, ...] = ()
    history_runs: tuple[TaskRun, ...] = ()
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
        experiences = {item.experience_id: item for item in self.history_experiences}
        runs = {str(item.run_id): item for item in self.history_runs}
        if (len(experiences) != len(self.history_experiences) or len(runs) != len(self.history_runs)
                or set(experiences) != {hit.entry.experience_id for hit in self.history}
                or set(runs) != {hit.entry.run_id for hit in self.history}):
            raise ValueError("历史索引必须对应完整且唯一的 Experience/TaskRun，不能附加检索外证据")
        for hit in self.history:
            entry = hit.entry
            exp, run = experiences[entry.experience_id], runs[entry.run_id]
            if (exp.run_id != str(run.run_id) or exp.task_id != entry.task_instance_id
                    or run.task.task_id != entry.task_instance_id
                    or exp.dataset_split != 'train' or run.task.dataset_split != 'train'
                    or exp.success != run.result.success or exp.success != entry.success
                    or exp.termination_reason != run.result.termination_reason
                    or exp.termination_reason != entry.termination_reason
                    or exp.step_count != run.result.step_count or exp.step_count != entry.step_count
                    or run.result.termination_reason in NON_TASK_FAILURES):
                raise ValueError("历史索引、Experience 和 TaskRun 的事实不一致或来源无效")
        return self


def _reserve_same_type_hits(
    hits: tuple[HistoryHit, ...],
    entries: tuple[HistoryEntry, ...],
    *,
    task_type: str | None,
    session_id: str,
    current: Experience,
    current_task_text: str,
    current_injected_skills,
    max_task_sequence: int,
    config: HistoryRetrievalConfig,
    limit: int,
) -> tuple[HistoryHit, ...]:
    """确保最近一条同 task_type 实例留在历史里，让 Generator 有跨实例材料可用。

    若检索结果已包含同类实例则原样返回；否则用最近一条同类实例替换分数最低的一条，
    并为它重算分数（复用 select_history 的打分口径，只放这一条候选）。
    """
    if not task_type or any(hit.entry.task_type == task_type for hit in hits):
        return hits
    same_type_entries = tuple(
        entry for entry in entries
        if entry.task_type == task_type and entry.task_instance_id != current.task_id
        and entry.task_sequence <= max_task_sequence and entry.session_id == session_id
    )
    if not same_type_entries:
        return hits
    newest = max(same_type_entries, key=lambda entry: entry.task_sequence)
    scored = select_history(
        session_id=session_id, current=current, current_task_text=current_task_text,
        current_injected_skills=current_injected_skills, entries=(newest,),
        max_task_sequence=max_task_sequence, config=config,
    )
    if not scored:
        return hits
    reserved = scored[0]
    if len(hits) < limit:
        return (*hits, reserved)
    # select_history already orders by descending score, then stable tie-breaks.
    kept = hits[: max(limit - 1, 0)]
    return (*kept, reserved)


class UpdateBudgetExceeded(RuntimeError):
    """更新相关请求超过每任务硬预算或单项重试上限。"""

    def __init__(self, message: str, *, code: str = "budget_exhausted") -> None:
        super().__init__(message)
        self.code = code


class UpdateBudget:
    """持久化每任务更新请求计数；每次消费先写检查点，再发起模型请求。"""

    def __init__(self, store: SessionStore, state: TaskBudgetState, limits: BudgetSettings) -> None:
        if not isinstance(store, SessionStore):
            raise TypeError("store 必须是 SessionStore")
        if not isinstance(state, TaskBudgetState):
            raise TypeError("state 必须是 TaskBudgetState")
        if not isinstance(limits, BudgetSettings):
            raise TypeError("limits 必须是 BudgetSettings")
        self.store = store
        self.state = state
        self.limits = limits

    def _persist(self, state: TaskBudgetState) -> None:
        with self.store.session_lock():
            checkpoint = self.store.checkpoint()
            updated = SessionCheckpoint.model_validate({
                **checkpoint.model_dump(), "task_budget": state,
                "updated_at": datetime.now(timezone.utc),
            })
            self.store.write_checkpoint(updated)
        self.state = state

    def _increment(self, field: str, *, limit: int) -> None:
        with self.store.session_lock():
            checkpoint = self.store.checkpoint()
            state = checkpoint.task_budget or self.state
            if (state.task_index, state.task_sequence, state.task_instance_id) != (
                self.state.task_index, self.state.task_sequence, self.state.task_instance_id,
            ):
                raise SessionStoreError("预算句柄不属于当前任务")
            current = getattr(state, field)
            if current >= limit:
                raise UpdateBudgetExceeded(f"{field} 已达上限 {limit}")
            updated = state.model_copy(update={field: current + 1})
            self.store.write_checkpoint(SessionCheckpoint.model_validate({
                **checkpoint.model_dump(), "task_budget": updated,
                "updated_at": datetime.now(timezone.utc),
            }))
            self.state = updated

    def request(self) -> None:
        self._increment("llm_request_attempts", limit=self.limits.max_llm_request_attempts_per_task)

    def technical_retry(self) -> None:
        self._increment("technical_retries", limit=self.limits.technical_retries)

    def format_repair(self) -> None:
        self._increment("format_repairs", limit=self.limits.format_repairs)

    def quality_revision(self) -> None:
        self._increment("quality_revisions", limit=self.limits.quality_revisions)

    def conflict_regeneration(self) -> None:
        self._increment("conflict_regenerations", limit=self.limits.conflict_regenerations)


class ProposalGenerationError(RuntimeError):
    """Proposal 生成失败；区分格式、技术、鉴权、Mock 耗尽与预算耗尽。"""

    def __init__(self, message: str, *, code: str, attempts: int, last_error: Exception | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.attempts = attempts
        self.last_error = last_error


_ACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^(go to) (.+)$", re.I), r"\1 <receptacle>"),
    (re.compile(r"^(take) (.+?) (from) (.+)$", re.I), r"\1 <object> \3 <receptacle>"),
    (re.compile(r"^(move) (.+?) (to) (.+)$", re.I), r"\1 <object> \3 <receptacle>"),
    (re.compile(r"^(put) (.+?) (in|on) (.+)$", re.I), r"\1 <object> \3 <receptacle>"),
    (re.compile(r"^(heat|cool|clean) (.+?) (with) (.+)$", re.I), r"\1 <object> \3 <appliance>"),
    (re.compile(r"^(examine) (.+)$", re.I), r"\1 <entity>"),
    (re.compile(r"^(use) (.+)$", re.I), r"\1 <appliance>"),
    (re.compile(r"^(open|close) (.+)$", re.I), r"\1 <receptacle>"),
)


def _normalized_action(action: str) -> str:
    """把具体命令压成"动词 + 角色"形式，供 Generator 做泛化归纳（不泄漏实例编号）。"""
    text = action.strip()
    for pattern, template in _ACTION_PATTERNS:
        if pattern.match(text):
            return pattern.sub(template, text).lower()
    return text.lower() if text.isalpha() else "<other>"


def _same_type_instances(context: "ProposalContext") -> list[dict[str, object]]:
    """同 task_type 的历史实例（按任务序号降序，最多 2 条），只给结果与动作种类序列。"""
    wanted = context.current_run.task.task_type
    runs = {str(item.run_id): item for item in context.history_runs}
    picked: list[dict[str, object]] = []
    for hit in sorted(context.history, key=lambda item: item.entry.task_sequence, reverse=True):
        if hit.entry.task_type != wanted:
            continue
        run = runs.get(hit.entry.run_id)
        if run is None:
            continue
        picked.append({
            "task_instance_id": hit.entry.task_instance_id,
            "experience_id": hit.entry.experience_id,
            "run_id": hit.entry.run_id,
            "outcome": {
                "success": run.result.success,
                "termination_reason": run.result.termination_reason,
                "step_count": run.result.step_count,
            },
            "action_kinds": [_normalized_action(step.action) for step in run.steps if step.action],
        })
        if len(picked) == 2:
            break
    return picked


def _task_type_coverage(context: "ProposalContext") -> dict[str, int]:
    """已提交历史中各 task_type 的实例数，用于判断能否合并成更综合的 Skill。"""
    counts: dict[str, int] = {}
    for hit in context.history:
        key = hit.entry.task_type or "unknown"
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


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
    context: ProposalContext,
    *,
    prompt_version: str = PROPOSAL_PROMPT_VERSION,
    base_snapshot: SkillSnapshot | None = None,
    base_snapshot_id: str | None = None,
    base_snapshot_digest: str | None = None,
    extra_payload: dict[str, object] | None = None,
) -> tuple[Message, Message]:
    """构造一次独立的 Proposal 请求；不携带 Reviewer 或历史对话上下文。

    普通生成使用 ``context.snapshot`` 作为提案基线；冲突重生成可显式传入
    最新 Active（``base_snapshot*``），同时保留 ``run_snapshot`` 作为运行证据。
    """
    if not isinstance(context, ProposalContext):
        raise TypeError(f"context 必须是 ProposalContext，实际为 {type(context).__name__}")
    if not isinstance(prompt_version, str) or not prompt_version.strip():
        raise ValueError("prompt_version 不能为空")
    if (base_snapshot_id is None) != (base_snapshot_digest is None):
        raise ValueError("base_snapshot_id/digest 必须同时提供")
    if base_snapshot is not None and not isinstance(base_snapshot, SkillSnapshot):
        raise TypeError("base_snapshot 必须是 SkillSnapshot 或 None")
    active_snapshot = context.snapshot if base_snapshot_id is None else base_snapshot
    active_id = context.base_snapshot_id if base_snapshot_id is None else base_snapshot_id
    active_digest = context.base_snapshot_digest if base_snapshot_digest is None else base_snapshot_digest
    history_experiences = {item.experience_id: item for item in context.history_experiences}
    history_runs = {str(item.run_id): item for item in context.history_runs}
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
                "experience": history_experiences[hit.entry.experience_id].model_dump(mode="json"),
                "run": history_runs[hit.entry.run_id].model_dump(mode="json"),
                "score": hit.score,
                "matched_task_type": hit.matched_task_type,
                "matched_skill_ids": list(hit.matched_skill_ids),
                "matched_terms": list(hit.matched_terms),
            }
            for hit in context.history
        ],
        "active_snapshot": _snapshot_payload(
            active_snapshot, base_id=active_id, base_digest=active_digest,
        ),
        "run_snapshot": _snapshot_payload(
            context.snapshot, base_id=context.base_snapshot_id,
            base_digest=context.base_snapshot_digest,
        ),
        "same_type_instances": _same_type_instances(context),
        "task_type_coverage": _task_type_coverage(context),
        "allowed_operations": ["ADD", "REVISE", "RETIRE", "NO_CHANGE", "REVISE_RETIRE"],
    }
    if extra_payload is not None:
        if not isinstance(extra_payload, dict):
            raise TypeError("extra_payload 必须是 dict 或 None")
        payload.update(extra_payload)
    return (
        Message(role="system", content=_prompt_text("generator", prompt_version)),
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
    base_snapshot_id: str | None = None,
    base_snapshot_digest: str | None = None,
) -> SkillUpdateProposal:
    return SkillUpdateProposal(
        proposal_id=proposal_id,
        update_id=update_id,
        revision_attempt=revision_attempt,
        revision_of=revision_of,
        operation=payload.operation,
        base_snapshot_id=base_snapshot_id if base_snapshot_id is not None else context.base_snapshot_id,
        base_snapshot_digest=(
            base_snapshot_digest if base_snapshot_digest is not None else context.base_snapshot_digest
        ),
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


_REPAIR_RULES = (
    "Re-emit the COMPLETE corrected JSON object (single object, no markdown fences, no extra keys). "
    "Check the operation field against these strict rules first, because a violation rejects the whole response: "
    "NO_CHANGE -> target_skill_id=null, target_version=null, skill_draft=null, retire_skill_ids=[], "
    "retire_reason=null; "
    "ADD -> target_skill_id=null, target_version=null, skill_draft required, retire_skill_ids=[], retire_reason=null; "
    "REVISE -> target_skill_id and target_version required, skill_draft required (same skill_id as target), "
    "retire_skill_ids=[], retire_reason=null; "
    "RETIRE -> target_skill_id and target_version required, skill_draft=null, retire_skill_ids=[], "
    "retire_reason required; "
    "REVISE_RETIRE -> target_skill_id, target_version, skill_draft required, retire_skill_ids non-empty and "
    "excluding the target, retire_reason required. "
    "Also re-check the STYLE rules: skill_draft must be a task-family procedure, with roles instead of "
    "instances, conditional role-based steps, role placeholders such as take <target> from <receptacle>, "
    "no instance numbers, and no quoted instance commands such as 'go to desk 1'. "
    "Also re-check these cross-field rules: every operation except NO_CHANGE needs at least one observation; "
    "skill_draft.source_experience_ids must be a non-empty subset of source_experience_ids and must not introduce "
    "new ids; every based_on_claim_ids entry must be a claim_id you defined; no array may contain duplicates; "
    "every observation needs TOP-LEVEL claim_id, kind, source_ids and text; skill_draft must contain no version or "
    "status field; and every identifier must be copied from the context rather than invented."
)


def _repair_message(raw: str, error: Exception) -> str:
    previous = raw if len(raw) <= 6000 else raw[:6000] + "\n...[truncated]"
    return (
        f"Your previous response was rejected by the schema validator: {error}\n"
        + _REPAIR_RULES
        + "\nPrevious response:\n"
        + previous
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
    tracker: UpdateBudget | None = None,
    base_snapshot_id: str | None = None,
    base_snapshot_digest: str | None = None,
) -> SkillUpdateProposal:
    attempts = 0
    format_repairs = 0
    technical_retries = 0
    last_error: Exception | None = None
    last_code = "format_error"
    while attempts < budget.max_attempts:
        attempts += 1
        if tracker is not None:
            tracker.request()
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
            if tracker is not None:
                tracker.technical_retry()
            technical_retries += 1
            continue
        try:
            payload = _parse_payload(completion.content)
            return _build_proposal(
                payload, context, client, proposal_id=proposal_id, update_id=update_id,
                prompt_version=prompt_version, created_at=created_at,
                revision_attempt=revision_attempt, revision_of=revision_of,
                base_snapshot_id=base_snapshot_id, base_snapshot_digest=base_snapshot_digest,
            )
        except (ValueError, ValidationError) as error:
            last_error = error
            last_code = "format_error"
            if format_repairs >= budget.format_repairs:
                break
            if tracker is not None:
                tracker.format_repair()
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
    tracker: UpdateBudget | None = None,
    base_snapshot: SkillSnapshot | None = None,
    base_snapshot_id: str | None = None,
    base_snapshot_digest: str | None = None,
    extra_payload: dict[str, object] | None = None,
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
    if (base_snapshot_id is None) != (base_snapshot_digest is None):
        raise ValueError("base_snapshot_id/digest 必须同时提供")
    if base_snapshot is not None and not isinstance(base_snapshot, SkillSnapshot):
        raise TypeError("base_snapshot 必须是 SkillSnapshot 或 None")
    proposal_id, update_id, created_at = _validated_identifiers(proposal_id, update_id, created_at)
    messages = list(build_proposal_messages(
        context, prompt_version=prompt_version, base_snapshot=base_snapshot,
        base_snapshot_id=base_snapshot_id, base_snapshot_digest=base_snapshot_digest,
        extra_payload=extra_payload,
    ))
    return _generate_from_messages(
        client, context, messages, budget=active_budget, prompt_version=prompt_version,
        proposal_id=proposal_id, update_id=update_id, created_at=created_at, tracker=tracker,
        base_snapshot_id=base_snapshot_id, base_snapshot_digest=base_snapshot_digest,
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
    forbid_instance_commands: bool = False,
) -> L0Result:
    """共同 L0：Schema、来源、合法目标/版本、快照、退役实例与合并安全。

    只校验字段和引用，不做语义因果判断；L1/L2 由 T6.4 处理。
    ``forbid_instance_commands`` 开启时额外禁止 Skill 文本携带实例级命令字面量。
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
        if run.result.termination_reason in NON_TASK_FAILURES or run.cleanup_error is not None:
            issues.append(_issue(
                "SOURCE_TECHNICAL_FAILURE", "技术失败不能作为 Skill 学习证据",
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

    if forbid_instance_commands and proposal.skill_draft is not None:
        draft = proposal.skill_draft
        text = " ".join([
            draft.description, *draft.procedure, *draft.applicable_conditions, *draft.pitfalls,
        ])
        found = _INSTANCE_COMMAND.search(text)
        if found:
            issues.append(_issue(
                "SKILL_INSTANCE_COMMAND",
                f"skill_draft 含实例级命令字面量 {found.group(0)[:60]!r}；改为原则描述",
                field="skill_draft",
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
        if run is None:
            return ()
        if str(run.run_id) not in seen:
            seen.add(str(run.run_id))
            runs.append(run)
    return tuple(runs)


def _check_skill_reference(
    observation: Observation,
    run: TaskRun,
    base_snapshot: SkillSnapshot | None,
    resolve_snapshot: Callable[[str], SkillSnapshot | None],
) -> tuple[L1Status, str]:
    data = observation.data
    skill_id, version = data.get("skill_id"), data.get("version")
    scope = data.get("scope", "run_snapshot")
    if (set(data) - {"skill_id", "version", "scope"} or not isinstance(skill_id, str)
            or not skill_id.strip() or type(version) is not int or version < 1):
        return "UNVERIFIED", "Skill 引用缺少合法的结构化字段"
    if scope == "proposal_base":
        reference = base_snapshot
        view = "提案基线"
    elif scope in ("run_snapshot", "injected"):
        snapshot_id = run.execution.skill_snapshot_id
        if snapshot_id is None:
            return "UNVERIFIED", "来源 TaskRun 缺少冻结快照标识"
        try:
            reference = resolve_snapshot(snapshot_id)
        except (KeyError, OSError, SessionStoreError):
            return "UNVERIFIED", f"无法读取或校验来源 TaskRun 的冻结快照 {snapshot_id}"
        view = "来源 TaskRun 的冻结快照"
    else:
        return "UNVERIFIED", "无法识别 Skill 引用的 scope"

    skill = next((item for item in reference.skills if item.skill_id == skill_id), None) if reference else None
    if scope == "injected":
        if skill_id not in run.execution.injected_skill_ids:
            return "CONTRADICTED", "来源 TaskRun 未注入该 Skill"
        if skill is None or skill.status != "active":
            return "UNVERIFIED", "来源 TaskRun 的注入记录与冻结快照不一致"
        view = "来源 TaskRun 的实际注入记录"
    if skill is None:
        return "CONTRADICTED", f"{view}中不存在该 Skill"
    if skill.version != version:
        return "CONTRADICTED", f"{view}记录的版本为 v{skill.version}，与声明的 v{version} 不一致"
    return "VERIFIED", f"{view}中的 Skill 版本一致"


def _check_observation(
    observation: Observation,
    run: TaskRun,
    snapshot: SkillSnapshot | None,
    resolve_snapshot: Callable[[str], SkillSnapshot | None],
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
    elif observation.kind == "skill_reference":
        status, message = _check_skill_reference(observation, run, snapshot, resolve_snapshot)

    return L1Check(
        claim_id=observation.claim_id, kind=observation.kind, status=status, message=message,
        source_ids=observation.source_ids, repairable=status == "CONTRADICTED", blocking=False,
    )


# 创新点 3｜基于历史轨迹与技能版本的确定性事实核验
# 将提案中的事实追溯到被引用的运行、步骤和当时冻结的 Skill 版本。
# 区分证据矛盾与无法核验，避免用今天的版本否定历史记录。
def run_l1(
    proposal: SkillUpdateProposal,
    *,
    snapshot: SkillSnapshot | None,
    experiences: Iterable[Experience],
    runs: Iterable[TaskRun],
    session_id: str | None = None,
    load_run_snapshot: Callable[[str], SkillSnapshot] | None = None,
) -> tuple[L1Check, ...]:
    """只读取真实运行记录，对有限事实做确定性核验；无法判断返回 UNVERIFIED。"""
    if not isinstance(proposal, SkillUpdateProposal):
        raise TypeError(f"proposal 必须是 SkillUpdateProposal，实际为 {type(proposal).__name__}")
    if snapshot is not None and not isinstance(snapshot, SkillSnapshot):
        raise TypeError("snapshot 必须是 SkillSnapshot 或 None")
    exp_map, run_map = _source_maps(experiences, runs)
    snapshots: dict[str, SkillSnapshot | None] = {}
    if snapshot is not None:
        snapshots[snapshot.snapshot_id] = snapshot
    elif proposal.base_snapshot_digest == EMPTY_VIEW_DIGEST:
        snapshots[proposal.base_snapshot_id] = None
    if session_id is not None:
        snapshots[dynamic_view_id(session_id)] = None

    def resolve_snapshot(snapshot_id: str) -> SkillSnapshot | None:
        if snapshot_id not in snapshots:
            if load_run_snapshot is None:
                raise KeyError(snapshot_id)
            historical = load_run_snapshot(snapshot_id)
            if not isinstance(historical, SkillSnapshot) or historical.snapshot_id != snapshot_id:
                raise KeyError(snapshot_id)
            snapshots[snapshot_id] = historical
        return snapshots[snapshot_id]

    checks: list[L1Check] = []
    for observation in proposal.observations:
        claim_runs = _observation_runs(observation, exp_map, run_map)
        if len(claim_runs) != 1:
            checks.append(L1Check(
                claim_id=observation.claim_id, kind=observation.kind, status="UNVERIFIED",
                message="无法唯一确定来源 TaskRun", source_ids=observation.source_ids,
            ))
        else:
            checks.append(_check_observation(observation, claim_runs[0], snapshot, resolve_snapshot))
    return tuple(checks)


class _L2Payload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    d1: L2Dimension
    d2: L2Dimension
    d3: L2Dimension
    d4: L2Dimension
    d5: L2Dimension


class _CompletionL2Payload(_L2Payload):
    completion_claims: tuple[CompletionClaim, ...]


def _parse_l2(text: str, *, check_completion: bool = False) -> _L2Payload | _CompletionL2Payload:
    try:
        raw = json.loads(text, object_pairs_hook=_unique_pairs)
    except (json.JSONDecodeError, ValueError) as error:
        raise ValueError("Reviewer 响应不是合法 JSON 对象") from error
    if not isinstance(raw, dict):
        raise ValueError("Reviewer 响应必须是 JSON 对象")
    response_type = _CompletionL2Payload if check_completion else _L2Payload
    return response_type.model_validate(raw)


def _explicit_stops(procedure: tuple[str, ...]) -> dict[int, str | None]:
    """Index affirmative, standalone stop directives. Leave implicit claims to the Reviewer."""
    stops = {}
    for index, instruction in enumerate(procedure):
        # Match an imperative clause, not "do not stop", "stop searching" or "stop if ...".
        for sentence in re.split(r"[.;!?]", instruction.casefold()):
            stop = re.search(r"(?:^|[:,]|\bthen\b|\band\b)\s*stop(?: immediately)?\s*$", sentence)
            if not stop:
                continue
            if re.search(r"\b(?:if|when|once)\s+(?:won\s*=\s*true|(?:the )?environment "
                         r"(?:reports|confirms) (?:a win|success))\b", sentence):
                continue
            # A state predicate alone has no terminal action a reviewer can cite.
            command = None
            if stop.group().startswith(("and", "then")):
                clause = re.split(r"[:,]|\bthen\b", sentence[:stop.start()].rstrip(" ,"))[-1].strip()
                if clause and not clause.startswith(("if ", "when ", "once ")):
                    command = clause
            stops[index] = command
            break
    return stops


def _review_index(
    proposal: SkillUpdateProposal, checks: tuple[L1Check, ...], cited_experiences: list[Experience],
    cited_runs: list[TaskRun], stops: dict[int, str | None],
) -> dict:
    """Small, reproducible pointers into the cited evidence. No new evidence is retrieved."""
    experiences, runs = _source_maps(cited_experiences, cited_runs)
    statuses = {check.claim_id: check.status for check in checks}
    references = []
    for item in proposal.observations:
        if item.kind != "skill_reference":
            continue
        scope = item.data.get("scope", "run_snapshot")
        sources = _observation_runs(item, experiences, runs)
        snapshot_id = None
        if scope == "proposal_base":
            snapshot_id = proposal.base_snapshot_id
        elif scope in ("run_snapshot", "injected") and len(sources) == 1:
            snapshot_id = sources[0].execution.skill_snapshot_id
        references.append({
            "claim_id": item.claim_id, "scope": scope, "snapshot_id": snapshot_id,
            "claimed_version": item.data.get("version"), "l1_status": statuses.get(item.claim_id),
        })
    draft = proposal.skill_draft
    procedure = draft.procedure if draft else ()
    return {
        "required_stops": [
            {"procedure_index": i, "text": procedure[i]} for i in stops
        ],
        "winning_transitions": [
            {"run_id": str(run.run_id), "step_index": step.step_index, "action": step.action}
            for run in cited_runs if run.result.success and draft
            and (not draft.task_types or run.task.task_type in draft.task_types)
            for step in run.steps if step.won and step.action in step.admissible_actions
        ],
        "skill_references": references,
    }


def _matches_command(template: str, action: str) -> bool:
    """Bind each placeholder to one object name and an optional numeric instance."""
    parts = re.split(r"(<[a-z_]+>)", template)
    pattern = "".join(r"[a-z]+(?: \d+)?" if i % 2 else re.escape(text) for i, text in enumerate(parts))
    return re.fullmatch(pattern, action.casefold()) is not None


def _check_completion_evidence(
    claim: CompletionClaim, cited_runs: dict[str, TaskRun], task_types: tuple[str, ...],
    stops: dict[int, str | None],
) -> CompletionCheck:
    evidence = claim.evidence
    if evidence is None:
        issue = "missing_evidence"
    elif evidence.run_id not in cited_runs:
        issue = "uncited_run"
    else:
        run = cited_runs[evidence.run_id]
        if task_types and run.task.task_type not in task_types:
            issue = "wrong_task_type"
        elif evidence.step_index >= len(run.steps):
            issue = "invalid_step"
        else:
            step = run.steps[evidence.step_index]
            if evidence.action not in step.admissible_actions:
                issue = "action_not_admissible"
            elif evidence.action != step.action:
                issue = "action_not_executed"
            elif not (step.won and run.result.success):
                issue = "no_win"
            elif claim.procedure_index in stops and stops[claim.procedure_index] is None:
                issue = "state_only_stop"
            elif (command := stops.get(claim.procedure_index)) and not _matches_command(command, evidence.action):
                issue = "wrong_completion_action"
            else:
                issue = None
    return CompletionCheck(procedure_index=claim.procedure_index, evidence=evidence, issue=issue)


def _consistent_checks(
    claims: tuple[CompletionClaim, ...], procedure: tuple[str, ...], stops: dict[int, str | None],
    cited: dict[str, TaskRun], task_types: tuple[str, ...],
) -> tuple[CompletionCheck, ...]:
    indexed = {claim.procedure_index: claim for claim in claims}
    if len(indexed) != len(claims):
        raise ValueError("Use each procedure_index at most once")
    # A one-based citation is recoverable only when the one supplied, verified win
    # instantiates the sole stop command and the cited line cannot name that action.
    if len(stops) == len(claims) == 1:
        index, command = next(iter(stops.items()))
        reported = claims[0].procedure_index
        if (command and reported == index + 1
                and not re.search(r"\b" + re.escape(command.split()[0]) + r"\b", procedure[reported].casefold())):
            corrected = claims[0].model_copy(update={"procedure_index": index})
            check = _check_completion_evidence(corrected, cited, task_types, stops)
            if check.issue is None:
                return (check.model_copy(update={"reported_procedure_index": reported}),)
    for index in stops:
        indexed.setdefault(index, CompletionClaim(procedure_index=index, evidence=None))
    return tuple(_check_completion_evidence(indexed[i], cited, task_types, stops) for i in sorted(indexed))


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
    tracker: UpdateBudget | None = None,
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
    consistent = prompt_version == CONSISTENT_REVIEWER_PROMPT_VERSION
    draft = proposal.skill_draft
    procedure = draft.procedure if draft else ()
    stops = _explicit_stops(procedure) if consistent else {}
    if consistent:
        payload["review_index"] = _review_index(proposal, checks, cited_experiences, cited_runs, stops)
    messages = [
        Message(role="system", content=_prompt_text("reviewer", prompt_version)),
        Message(role="user", content=json.dumps(payload, ensure_ascii=False, sort_keys=True)),
    ]
    check_completion = consistent or prompt_version == COMPLETION_REVIEWER_PROMPT_VERSION
    completion_checks = None
    retries, repairs = 0, 0
    while True:
        if tracker is not None:
            tracker.request()
        try:
            completion = client.complete(messages)
        except ModelCallError as error:
            if error.code in (ErrorCode.PAID_API_DISABLED, ErrorCode.MISSING_KEY) or (
                error.code == ErrorCode.HTTP and error.http_status in (401, 403)
            ):
                raise ReviewerError("Reviewer 鉴权或许可失败", code="auth_error", last_error=error) from error
            if error.code == ErrorCode.MOCK_EXHAUSTED:
                raise ReviewerError("Reviewer Mock 响应耗尽", code="mock_exhausted", last_error=error) from error
            if retries >= 2:
                raise ReviewerError("Reviewer 技术故障", code="technical_error", last_error=error) from error
            if tracker is not None:
                tracker.technical_retry()
            retries += 1
            continue
        try:
            parsed = _parse_l2(completion.content, check_completion=check_completion)
            if isinstance(parsed, _CompletionL2Payload):
                claims = parsed.completion_claims
                if any(claim.procedure_index >= len(procedure) for claim in claims):
                    raise ValueError("completion_claims must refer to an existing procedure step")
                cited = {str(run.run_id): run for run in cited_runs}
                task_types = draft.task_types if draft else ()
                if consistent:
                    completion_checks = _consistent_checks(claims, procedure, stops, cited, task_types)
                else:
                    completion_checks = tuple(
                        _check_completion_evidence(claim, cited, task_types, stops) for claim in claims
                    )
            break
        except (ValueError, ValidationError) as error:
            if repairs >= 1:
                raise ReviewerError("Reviewer 响应格式非法", code="format_error", last_error=error) from error
            if tracker is not None:
                tracker.format_repair()
            repairs += 1
            fields = "d1, d2, d3, d4, d5 and completion_claims" if check_completion else "d1, d2, d3, d4, d5"
            messages.append(Message(role="user", content=(
                f"Your previous response was rejected by the schema validator: {error}\n"
                f"Return corrected JSON with only {fields}. Strict rules: PASS requires issues=[] and "
                "repairable=false (use PARTIAL if you have any concern); PARTIAL/FAIL require at least one issue. "
                "Keep the original trusted evidence unchanged. Previous response:\n" + completion.content
            )))
    return L2Review(
        d1=parsed.d1, d2=parsed.d2, d3=parsed.d3, d4=parsed.d4, d5=parsed.d5,
        reviewer_model_id=client.description.model_id,
        reviewer_prompt_version=prompt_version,
        created_at=created_at or datetime.now(timezone.utc),
        completion_checks=completion_checks,
    )


# 创新点 3｜基于证据的三级混合质量门控
# L0 核对提案结构与引用，L1 核对运行事实，L2 提供五维评审。
# 代码先处理不可修复的矛盾和待修订的完成证据，再按配置统计通过维度。
def decide_gate(
    gate_mode: Literal["naive", "quality_gated"],
    l0: L0Result,
    proposal: SkillUpdateProposal,
    *,
    l1: Iterable[L1Check] | None = None,
    l2: L2Review | None = None,
    revision_attempt: int = 0,
    l2_pass_threshold: int = 5,
    blocking_dimensions: tuple[str, ...] = (),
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
    if type(l2_pass_threshold) is not int or not (1 <= l2_pass_threshold <= 5):
        raise ValueError("l2_pass_threshold 必须是 1..5 的整数")
    blocking = tuple(blocking_dimensions)
    if any(item not in ("d1", "d2", "d3", "d4", "d5") for item in blocking):
        raise ValueError("blocking_dimensions 只能包含 d1..d5")
    if len(blocking) != len(set(blocking)):
        raise ValueError("blocking_dimensions 不能重复")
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
    if repairable_l1 or any(check.issue is not None for check in l2.completion_checks or ()):
        return "REQUEST_REVISION" if revision_attempt == 0 else "REJECT"
    if any(getattr(l2, key).status != "PASS" for key in blocking):
        # 阻断维度即使未达 FAIL，也不允许被其余 PASS 求和抵消。
        return "REQUEST_REVISION" if revision_attempt == 0 else "REJECT"
    pass_count = sum(1 for dimension in dimensions if dimension.status == "PASS")
    if pass_count >= l2_pass_threshold:
        return "ACCEPT"
    return "REQUEST_REVISION" if revision_attempt == 0 else "REJECT"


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
    tracker: UpdateBudget | None = None,
    l2_pass_threshold: int = 5,
    blocking_dimensions: tuple[str, ...] = (),
    forbid_instance_commands: bool = False,
    load_run_snapshot: Callable[[str], SkillSnapshot] | None = None,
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
    experiences, runs = tuple(experiences), tuple(runs)
    l0 = validate_l0(
        proposal, session_id=session_id, current_experience_id=current_experience_id,
        snapshot=snapshot, experiences=experiences, runs=runs,
        forbid_instance_commands=forbid_instance_commands,
    )
    revision_attempt = proposal.revision_attempt
    revision_of = proposal.revision_of

    if not l0.passed or gate_mode == "naive" or proposal.operation == "NO_CHANGE":
        decision = decide_gate(
            gate_mode, l0, proposal, revision_attempt=revision_attempt,
            l2_pass_threshold=l2_pass_threshold, blocking_dimensions=blocking_dimensions,
        )
        return GateResult(
            gate_result_id=gate_result_id, proposal_id=proposal.proposal_id,
            update_id=proposal.update_id, gate_mode=gate_mode, l0=l0,
            l1=None, l2=None, decision=decision, technical_error=None,
            revision_attempt=revision_attempt, revision_of=revision_of, created_at=now,
        )
    if l2_client is None:
        raise ValueError("Quality-Gated 需要 l2_client")
    l1 = run_l1(
        proposal, snapshot=snapshot, experiences=experiences, runs=runs,
        session_id=session_id, load_run_snapshot=load_run_snapshot,
    )
    try:
        l2 = run_l2(
            l2_client, proposal, snapshot=snapshot, experiences=experiences, runs=runs,
            l1=l1, prompt_version=l2_prompt_version, created_at=now, tracker=tracker,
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
        l2_pass_threshold=l2_pass_threshold, blocking_dimensions=blocking_dimensions,
    )
    return GateResult(
        gate_result_id=gate_result_id, proposal_id=proposal.proposal_id,
        update_id=proposal.update_id, gate_mode=gate_mode, l0=l0,
        l1=l1, l2=l2, decision=decision, technical_error=None,
        revision_attempt=revision_attempt, revision_of=revision_of, created_at=now,
    )


def _review_fix_hints(gate_result: GateResult) -> str:
    """把 Reviewer 的具体意见与维度状态转成定向改写指令。"""
    lines: list[str] = []
    review = gate_result.l2
    if review is not None:
        for check in review.completion_checks or ():
            if check.issue is not None:
                lines.append(
                    f"Completion assertion in procedure[{check.procedure_index}] has no verified winning "
                    f"transition ({check.issue}). Restrict or remove the unsupported completion instruction. "
                    "Keep the supported search or recovery guidance and use only the same cited evidence."
                )
        for key, label in (
            ("d1", "D1 evidence consistency"), ("d2", "D2 generalizability"),
            ("d3", "D3 actionability"), ("d4", "D4 applicability"), ("d5", "D5 library consistency"),
        ):
            dimension = getattr(review, key)
            if dimension.status == "PASS":
                continue
            issues = "; ".join(dimension.issues[:3])
            lines.append(f"{label} is {dimension.status}: {issues}")
    for check in gate_result.l1 or ():
        if check.status != "VERIFIED":
            lines.append(f"L1 {check.kind} check {check.claim_id} is {check.status}: {check.message}")
    return "\n".join(lines) if lines else "No specific issue was recorded."


_D2_REWRITE_RULES = (
    "If D2 (generalizability) is not PASS, rewrite the skill as follows: replace every concrete object or "
    "receptacle identifier with a role; restate each procedure step as [condition] -> [action on a role]; "
    "use role placeholders such as take <target> from <receptacle>; move episode-specific detail out of the "
    "skill or drop it; widen task_types only where the same flow genuinely applies. "
    "If D3 (actionability) is not PASS, keep the environment action verbs and add the missing preconditions "
    "instead of deleting the step. If D1 is not PASS, fix or remove the unsupported claims without adding "
    "new sources. If D4 is not PASS, state task-structure preconditions rather than episode facts. "
    "If D5 is not PASS, align the content with the existing active skills instead of duplicating them. "
)


# 创新点 3｜初稿被要求修订时，依据门控反馈生成一次定向修订。
# 修订稿保留原提案标识作为来源并重新过门控，质量修订与版本冲突恢复分别计数。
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
    tracker: UpdateBudget | None = None,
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
        "Return a corrected proposal JSON payload for P1. Fix only what the review flagged; you may correct "
        "claims, change the skill content, or legally change the operation, including NO_CHANGE. Do not add "
        "source_experience_ids or source_run_ids beyond the original proposal.\n"
        "Reviewer findings:\n" + _review_fix_hints(gate_result) + "\n" + _D2_REWRITE_RULES
    )
    messages = [
        Message(
            role="system",
            content=system.content + " You are revising P0 after an independent quality review; "
                                     "do not add new evidence sources.",
        ),
        Message(role="user", content=json.dumps(payload, ensure_ascii=False, sort_keys=True)),
    ]
    if tracker is not None:
        tracker.quality_revision()
    revised = _generate_from_messages(
        client, context, messages, budget=active_budget, prompt_version=prompt_version,
        proposal_id=revision_id, update_id=original.update_id, created_at=now,
        revision_attempt=1, revision_of=original.proposal_id, tracker=tracker,
        base_snapshot_id=original.base_snapshot_id,
        base_snapshot_digest=original.base_snapshot_digest,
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


def generate_conflict_proposal(
    client: LLMClient,
    context: ProposalContext,
    *,
    previous_proposal: SkillUpdateProposal,
    conflict: "UpdateConflictError",
    latest_snapshot: SkillSnapshot | None,
    tracker: UpdateBudget,
    budget: ProposalBudget | None = None,
    prompt_version: str = PROPOSAL_PROMPT_VERSION,
    proposal_id: str | None = None,
    created_at: datetime | None = None,
) -> SkillUpdateProposal:
    """冲突后基于最新 Active 重新生成一次；证据集仍来自当前任务与历史。"""
    if not isinstance(previous_proposal, SkillUpdateProposal):
        raise TypeError("previous_proposal 必须是 SkillUpdateProposal")
    if not isinstance(conflict, UpdateConflictError):
        raise TypeError("conflict 必须是 UpdateConflictError")
    if not isinstance(tracker, UpdateBudget):
        raise TypeError("tracker 必须是 UpdateBudget")
    if latest_snapshot is not None and not isinstance(latest_snapshot, SkillSnapshot):
        raise TypeError("latest_snapshot 必须是 SkillSnapshot 或 None")
    tracker.conflict_regeneration()
    base_id = (
        latest_snapshot.snapshot_id if latest_snapshot is not None
        else dynamic_view_id(context.session_id)
    )
    base_digest = (
        latest_snapshot.digest if latest_snapshot is not None else EMPTY_VIEW_DIGEST
    )
    regenerated = generate_proposal(
        client, context, budget=budget, prompt_version=prompt_version,
        proposal_id=proposal_id, update_id=previous_proposal.update_id,
        created_at=created_at, tracker=tracker,
        base_snapshot=latest_snapshot, base_snapshot_id=base_id,
        base_snapshot_digest=base_digest,
        extra_payload={
            "conflict": {
                "expected_base": conflict.expected_base,
                "actual_base": conflict.actual_base,
                "message": str(conflict),
            },
            "previous_proposal": previous_proposal.model_dump(mode="json"),
            "revision_instruction": (
                "The previous proposal is stale. Rebase the proposal on the latest Active snapshot while keeping "
                "the same evidence set."
            ),
        },
    )
    if (not set(regenerated.source_experience_ids) <= set(previous_proposal.source_experience_ids)
            or not set(regenerated.source_run_ids) <= set(previous_proposal.source_run_ids)):
        raise ProposalGenerationError("冲突重生成不能扩大证据集", code="evidence_expansion", attempts=1)
    return SkillUpdateProposal.model_validate({
        **regenerated.model_dump(),
        "revision_attempt": previous_proposal.revision_attempt,
        "revision_of": previous_proposal.revision_of,
    })


RecoverStatus = Literal["ACTIVE_ONLY", "PREPARED", "COMMITTED", "ORPHANED", "PAUSED"]


class PreparedUpdate(BaseModel):
    """PREPARE 的返回；快照已落盘，但 Active 尚未切换。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    update_id: str = Field(min_length=1)
    proposal_id: str = Field(min_length=1)
    gate_result_id: str = Field(min_length=1)
    operation: ProposalOperation
    base_snapshot_id: str = Field(min_length=1)
    base_snapshot_digest: str = Field(min_length=1)
    snapshot_id: str = Field(min_length=1)
    snapshot_digest: str = Field(min_length=1)
    snapshot_dir: str = Field(min_length=1)
    created_at: AwareDatetime


class RecoverResult(BaseModel):
    """RECOVER 的判定结果；孤立 Prepared 不自动激活。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: RecoverStatus
    active: ActivePointer
    checkpoint: SessionCheckpoint
    record: EvolutionRecord | None = None
    orphaned_snapshot_ids: tuple[str, ...] = ()


class UpdateConflictError(RuntimeError):
    """基线 Active 已被其他更新改变；禁止静默覆盖。"""

    def __init__(self, message: str, *, expected_base: str, actual_base: str) -> None:
        super().__init__(message)
        self.expected_base = expected_base
        self.actual_base = actual_base


class UpdatePausedError(RuntimeError):
    """状态无法核验或存在其他 prepared update；立即暂停。"""


def _active_base(active: ActivePointer) -> tuple[str, str]:
    if active.snapshot_id is None:
        return dynamic_view_id(active.session_id), EMPTY_VIEW_DIGEST
    return active.snapshot_id, active.snapshot_digest


def _stable_snapshot_id(update_id: str, base_digest: str) -> str:
    # 同一逻辑更新冲突重生后采用不同物理路径；保留旧 Prepared，避免覆盖。
    return "s6-" + hashlib.sha256(f"{update_id}:{base_digest}".encode()).hexdigest()


def _skill_from_draft(draft: SkillDraft, *, version: int, status: str, sources: Iterable[str]) -> Skill:
    return Skill(
        skill_id=draft.skill_id,
        skill_name=draft.skill_name,
        description=draft.description,
        applicable_conditions=draft.applicable_conditions,
        procedure=draft.procedure,
        pitfalls=draft.pitfalls,
        keywords=draft.keywords,
        task_types=draft.task_types,
        source_experience_ids=tuple(sorted(set(sources))),
        version=version,
        status=status,
    )


def _updated_snapshot(
    base: SkillSnapshot | None, proposal: SkillUpdateProposal, *, created_at: datetime,
) -> SkillSnapshot:
    skills = {skill.skill_id: skill for skill in (() if base is None else base.skills)}
    draft = proposal.skill_draft
    operation = proposal.operation

    if operation == "ADD":
        if draft is None:
            raise ValueError("ADD 缺少 skill_draft")
        if draft.skill_id in skills:
            raise ValueError(f"ADD 的 skill_id 已存在：{draft.skill_id}")
        skills[draft.skill_id] = _skill_from_draft(
            draft, version=1, status="active", sources=draft.source_experience_ids,
        )
    elif operation in ("REVISE", "RETIRE", "REVISE_RETIRE"):
        if base is None:
            raise ValueError("空库不能 REVISE/RETIRE")
        target = skills.get(proposal.target_skill_id or "")
        if target is None:
            raise ValueError(f"目标 Skill 不存在：{proposal.target_skill_id}")
        if target.version != proposal.target_version:
            raise ValueError(f"目标版本不符：{target.version} != {proposal.target_version}")
        if target.status != "active":
            raise ValueError(f"只能更新 active Skill：{target.skill_id}")
        if operation == "RETIRE":
            skills[target.skill_id] = Skill.model_validate({
                **target.model_dump(),
                "version": target.version + 1,
                "status": "retired",
                "source_experience_ids": tuple(sorted(
                    set(target.source_experience_ids) | set(proposal.source_experience_ids)
                )),
            })
        else:
            if draft is None or draft.skill_id != target.skill_id:
                raise ValueError("修订草稿与目标 Skill 不一致")
            skills[target.skill_id] = _skill_from_draft(
                draft, version=target.version + 1, status="active",
                sources=tuple(sorted(set(target.source_experience_ids) | set(draft.source_experience_ids))),
            )
            if operation == "REVISE_RETIRE":
                for retire_id in proposal.retire_skill_ids:
                    if retire_id == target.skill_id:
                        raise ValueError("REVISE_RETIRE 的修订目标不能同时退役")
                    retire_target = skills.get(retire_id)
                    if retire_target is None:
                        raise ValueError(f"待退役 Skill 不存在：{retire_id}")
                    if retire_target.status != "active":
                        raise ValueError(f"只能退役 active Skill：{retire_id}")
                    skills[retire_id] = Skill.model_validate({
                        **retire_target.model_dump(),
                        "version": retire_target.version + 1,
                        "status": "retired",
                        "source_experience_ids": tuple(sorted(
                            set(retire_target.source_experience_ids) | set(proposal.source_experience_ids)
                        )),
                    })
    else:
        raise ValueError(f"操作不产生新快照：{operation}")

    return build_snapshot(
        tuple(skills.values()),
        snapshot_id=_stable_snapshot_id(proposal.update_id, proposal.base_snapshot_digest),
        source=f"s6-evolution:{proposal.update_id}",
        created_at=created_at,
    )


# 创新点 4｜不可变 Skill 快照与原子发布、异常恢复
# PREPARE 留存更新意图，COMMIT 在单写者锁内核对基准并切换活动指针。
# RECOVER 对照待处理记录与活动指针，避免中断后把同一次更新重复发布。
class SkillUpdater:
    """确定性 Skill 更新与原子快照提交；所有写入遵循单写者锁。"""

    def __init__(self, store: SessionStore) -> None:
        if not isinstance(store, SessionStore):
            raise TypeError(f"store 必须是 SessionStore，实际为 {type(store).__name__}")
        self.store = store

    @staticmethod
    def _validate_gate(proposal: SkillUpdateProposal, gate_result: GateResult) -> None:
        if (gate_result.proposal_id != proposal.proposal_id
                or gate_result.update_id != proposal.update_id
                or gate_result.revision_attempt != proposal.revision_attempt):
            raise ValueError("GateResult 与 Proposal 的身份/修订次数不一致")
        if gate_result.decision == "ACCEPT" and not gate_result.l0.passed:
            raise ValueError("L0 未通过不能提交 ACCEPT")

    @staticmethod
    def _event(
        proposal: SkillUpdateProposal,
        gate_result: GateResult,
        status: str,
        *,
        to_snapshot_id: str | None = None,
        to_snapshot_digest: str | None = None,
        error: str | None = None,
        now: datetime,
    ) -> EvolutionRecord:
        return EvolutionRecord(
            event_id=f"evt:{uuid.uuid4()}",
            update_id=proposal.update_id,
            proposal_id=proposal.proposal_id,
            gate_result_id=gate_result.gate_result_id,
            decision=gate_result.decision,
            operation=proposal.operation,
            from_snapshot_id=proposal.base_snapshot_id,
            from_snapshot_digest=proposal.base_snapshot_digest,
            to_snapshot_id=to_snapshot_id,
            to_snapshot_digest=to_snapshot_digest,
            status=status,
            error=error,
            created_at=now,
        )

    def _find_updated(self, update_id: str) -> EvolutionRecord | None:
        return next(
            (record for record in self.store.read_updates()
             if record.update_id == update_id and record.status == "UPDATED"),
            None,
        )

    def _prepared_from_active(
        self, active: ActivePointer, proposal: SkillUpdateProposal, gate_result: GateResult, now: datetime,
    ) -> PreparedUpdate:
        if active.snapshot_id is None or active.update_id != proposal.update_id:
            raise UpdatePausedError("Active 不是该 update_id 的已提交快照")
        meta = self.store.read_snapshot_meta(active.snapshot_id)
        if meta.update_id != proposal.update_id or meta.proposal_id != proposal.proposal_id:
            raise UpdatePausedError("Active 快照侧车与 Proposal 不一致")
        return PreparedUpdate(
            update_id=proposal.update_id, proposal_id=proposal.proposal_id,
            gate_result_id=gate_result.gate_result_id, operation=proposal.operation,
            base_snapshot_id=proposal.base_snapshot_id, base_snapshot_digest=proposal.base_snapshot_digest,
            snapshot_id=active.snapshot_id, snapshot_digest=active.snapshot_digest,
            snapshot_dir=active.snapshot_dir, created_at=now,
        )

    def prepare(
        self, proposal: SkillUpdateProposal, gate_result: GateResult, *,
        created_at: datetime | None = None,
    ) -> PreparedUpdate:
        if not isinstance(proposal, SkillUpdateProposal):
            raise TypeError(f"proposal 必须是 SkillUpdateProposal，实际为 {type(proposal).__name__}")
        if not isinstance(gate_result, GateResult):
            raise TypeError(f"gate_result 必须是 GateResult，实际为 {type(gate_result).__name__}")
        if gate_result.decision != "ACCEPT":
            raise ValueError("只有 ACCEPT 才能 PREPARE")
        self._validate_gate(proposal, gate_result)
        if proposal.operation == "NO_CHANGE":
            raise ValueError("NO_CHANGE 不产生新快照")
        if created_at is not None and not isinstance(created_at, datetime):
            raise TypeError("created_at 必须是 datetime 或 None")
        now = created_at or datetime.now(timezone.utc)

        with self.store.session_lock():
            active = self.store.active()
            checkpoint = self.store.checkpoint()
            if active.update_id == proposal.update_id:
                return self._prepared_from_active(active, proposal, gate_result, now)

            expected_base, expected_digest = _active_base(active)
            if (proposal.base_snapshot_id, proposal.base_snapshot_digest) != (expected_base, expected_digest):
                raise UpdateConflictError(
                    "提案基线已被其他更新改变", expected_base=proposal.base_snapshot_id,
                    actual_base=expected_base,
                )
            if checkpoint.pending_prepare is not None:
                pending = checkpoint.pending_prepare
                if pending.update_id != proposal.update_id or pending.proposal_id != proposal.proposal_id:
                    raise UpdatePausedError("存在另一份未提交的 prepared update")
                try:
                    snapshot = self.store.load_session_snapshot(pending.snapshot_id)
                except (SessionStoreError, RuntimeError) as error:
                    raise UpdatePausedError("prepared 快照无法校验") from error
                if snapshot.digest != pending.snapshot_digest:
                    raise UpdatePausedError("prepared 快照摘要不符")
                return PreparedUpdate(
                    update_id=proposal.update_id, proposal_id=proposal.proposal_id,
                    gate_result_id=gate_result.gate_result_id, operation=proposal.operation,
                    base_snapshot_id=proposal.base_snapshot_id,
                    base_snapshot_digest=proposal.base_snapshot_digest,
                    snapshot_id=pending.snapshot_id, snapshot_digest=pending.snapshot_digest,
                    snapshot_dir=self.store.snapshot_pointer(pending.snapshot_id), created_at=now,
                )

            base_snapshot = self.store.load_active_snapshot()
            new_snapshot = _updated_snapshot(base_snapshot, proposal, created_at=now)
            snapshot_id = new_snapshot.snapshot_id
            snapshot_digest = new_snapshot.digest
            final = self.store.snapshots_dir / snapshot_id
            if final.exists():
                try:
                    meta = self.store.read_snapshot_meta(snapshot_id)
                    existing_snapshot = self.store.load_session_snapshot(snapshot_id)
                except (SessionStoreError, RuntimeError) as error:
                    raise UpdatePausedError("已存在的快照无法校验") from error
                if meta.update_id != proposal.update_id or existing_snapshot.digest != snapshot_digest:
                    raise UpdatePausedError("已存在的快照与该 update_id 的内容不一致")
            else:
                meta = SnapshotMeta(
                    snapshot_id=snapshot_id, parent_snapshot_id=expected_base,
                    parent_snapshot_digest=expected_digest, update_id=proposal.update_id,
                    proposal_id=proposal.proposal_id, gate_result_id=gate_result.gate_result_id,
                    operation=proposal.operation, prepared_at=now,
                )
                staging = self.store.stage_snapshot(new_snapshot, meta)
                self.store.publish_snapshot(
                    staging, snapshot_id,
                    expected_update_id=proposal.update_id, expected_digest=snapshot_digest,
                )
            pending = PendingPrepare(
                update_id=proposal.update_id, proposal_id=proposal.proposal_id,
                snapshot_id=snapshot_id, snapshot_digest=snapshot_digest, prepared_at=now,
            )
            updated_checkpoint = SessionCheckpoint.model_validate({
                **checkpoint.model_dump(), "pending_prepare": pending, "updated_at": now,
            })
            self.store.write_checkpoint(updated_checkpoint)
            return PreparedUpdate(
                update_id=proposal.update_id, proposal_id=proposal.proposal_id,
                gate_result_id=gate_result.gate_result_id, operation=proposal.operation,
                base_snapshot_id=proposal.base_snapshot_id,
                base_snapshot_digest=proposal.base_snapshot_digest,
                snapshot_id=snapshot_id, snapshot_digest=snapshot_digest,
                snapshot_dir=self.store.snapshot_pointer(snapshot_id), created_at=now,
            )

    def commit(self, prepared: PreparedUpdate, *, created_at: datetime | None = None) -> EvolutionRecord:
        if not isinstance(prepared, PreparedUpdate):
            raise TypeError(f"prepared 必须是 PreparedUpdate，实际为 {type(prepared).__name__}")
        if created_at is not None and not isinstance(created_at, datetime):
            raise TypeError("created_at 必须是 datetime 或 None")
        now = created_at or datetime.now(timezone.utc)

        with self.store.session_lock():
            active = self.store.active()
            checkpoint = self.store.checkpoint()
            existing = self._find_updated(prepared.update_id)
            if active.update_id == prepared.update_id:
                try:
                    self.store.load_active_snapshot()
                    meta = self.store.read_snapshot_meta(prepared.snapshot_id)
                except (SessionStoreError, RuntimeError, ValueError, OSError) as error:
                    raise UpdatePausedError("已提交快照无法校验") from error
                if (active.snapshot_id != prepared.snapshot_id
                        or active.snapshot_digest != prepared.snapshot_digest
                        or meta.update_id != prepared.update_id or meta.proposal_id != prepared.proposal_id
                        or meta.gate_result_id != prepared.gate_result_id
                        or meta.operation != prepared.operation
                        or meta.parent_snapshot_id != prepared.base_snapshot_id
                        or meta.parent_snapshot_digest != prepared.base_snapshot_digest):
                    raise UpdatePausedError("幂等提交的身份/侧车/父链不一致")
                if existing is None:
                    existing = EvolutionRecord(
                        event_id=f"evt:{uuid.uuid4()}", update_id=prepared.update_id,
                        proposal_id=prepared.proposal_id, gate_result_id=prepared.gate_result_id,
                        decision="ACCEPT", operation=prepared.operation,
                        from_snapshot_id=prepared.base_snapshot_id,
                        from_snapshot_digest=prepared.base_snapshot_digest,
                        to_snapshot_id=active.snapshot_id, to_snapshot_digest=active.snapshot_digest,
                        status="UPDATED", created_at=now,
                    )
                    self.store.append_update(existing)
                if checkpoint.pending_prepare is not None and (
                    checkpoint.pending_prepare.update_id == prepared.update_id
                ):
                    cleared = SessionCheckpoint.model_validate({
                        **checkpoint.model_dump(),
                        "active_snapshot_id": active.snapshot_id,
                        "active_snapshot_digest": active.snapshot_digest,
                        "active_update_id": active.update_id,
                        "pending_prepare": None,
                        "updated_at": now,
                    })
                    self.store.write_checkpoint(cleared)
                return existing
            if checkpoint.pending_prepare is None:
                raise UpdatePausedError("没有 pending_prepare，无法 COMMIT")
            if (checkpoint.pending_prepare.update_id != prepared.update_id
                    or checkpoint.pending_prepare.proposal_id != prepared.proposal_id
                    or checkpoint.pending_prepare.snapshot_id != prepared.snapshot_id
                    or checkpoint.pending_prepare.snapshot_digest != prepared.snapshot_digest):
                raise UpdatePausedError("pending_prepare 属于其他 update_id")
            expected_base, expected_digest = _active_base(active)
            if (prepared.base_snapshot_id, prepared.base_snapshot_digest) != (expected_base, expected_digest):
                raise UpdateConflictError(
                    "POST-PREPARE 基线已被改变", expected_base=prepared.base_snapshot_id,
                    actual_base=expected_base,
                )
            try:
                meta = self.store.read_snapshot_meta(prepared.snapshot_id)
                snapshot = self.store.load_session_snapshot(prepared.snapshot_id)
            except (SessionStoreError, RuntimeError) as error:
                raise UpdatePausedError("prepared 快照无法校验") from error
            if (
                meta.update_id != prepared.update_id
                or meta.proposal_id != prepared.proposal_id
                or meta.gate_result_id != prepared.gate_result_id
                or meta.operation != prepared.operation
                or meta.parent_snapshot_id != prepared.base_snapshot_id
                or meta.parent_snapshot_digest != prepared.base_snapshot_digest
                or snapshot.digest != prepared.snapshot_digest
            ):
                raise UpdatePausedError("prepared 快照侧车或摘要无法核验")

            new_active = ActivePointer(
                session_id=self.store.session_id, snapshot_id=prepared.snapshot_id,
                snapshot_digest=prepared.snapshot_digest, snapshot_dir=prepared.snapshot_dir,
                update_id=prepared.update_id, parent_snapshot_id=prepared.base_snapshot_id,
                parent_snapshot_digest=prepared.base_snapshot_digest, committed_at=now,
            )
            new_checkpoint = SessionCheckpoint.model_validate({
                **checkpoint.model_dump(),
                "active_snapshot_id": prepared.snapshot_id,
                "active_snapshot_digest": prepared.snapshot_digest,
                "active_update_id": prepared.update_id,
                "pending_prepare": None,
                "updated_at": now,
            })
            self.store.commit_active(new_active, new_checkpoint)
            record = EvolutionRecord(
                event_id=f"evt:{uuid.uuid4()}", update_id=prepared.update_id,
                proposal_id=prepared.proposal_id, gate_result_id=prepared.gate_result_id,
                decision="ACCEPT", operation=prepared.operation,
                from_snapshot_id=prepared.base_snapshot_id,
                from_snapshot_digest=prepared.base_snapshot_digest,
                to_snapshot_id=prepared.snapshot_id,
                to_snapshot_digest=prepared.snapshot_digest,
                status="UPDATED", created_at=now,
            )
            self.store.append_update(record)
            return record

    def apply(
        self, proposal: SkillUpdateProposal, gate_result: GateResult, *,
        created_at: datetime | None = None,
    ) -> EvolutionRecord:
        if not isinstance(proposal, SkillUpdateProposal):
            raise TypeError(f"proposal 必须是 SkillUpdateProposal，实际为 {type(proposal).__name__}")
        if not isinstance(gate_result, GateResult):
            raise TypeError(f"gate_result 必须是 GateResult，实际为 {type(gate_result).__name__}")
        self._validate_gate(proposal, gate_result)
        now = created_at or datetime.now(timezone.utc)
        if gate_result.decision in ("UNCHANGED", "REJECT"):
            status = "UNCHANGED" if gate_result.decision == "UNCHANGED" else "REJECTED"
            with self.store.session_lock():
                prior = next((r for r in self.store.read_updates()
                              if r.update_id == proposal.update_id and r.proposal_id == proposal.proposal_id
                              and r.gate_result_id == gate_result.gate_result_id and r.status == status), None)
                if prior is not None:
                    return prior
                record = self._event(proposal, gate_result, status, now=now)
                self.store.append_update(record)
                return record
        if gate_result.decision != "ACCEPT":
            raise ValueError("只有 ACCEPT/REJECT/UNCHANGED 可以进入更新器")

        prepared: PreparedUpdate | None = None
        try:
            prepared = self.prepare(proposal, gate_result, created_at=now)
            return self.commit(prepared, created_at=now)
        except UpdateConflictError as error:
            if prepared is not None:
                self._abandon(prepared)
            record = self._event(proposal, gate_result, "CONFLICTED", error=str(error), now=now)
            self.store.append_update(record)
            raise
        except Exception as error:
            record = self._event(proposal, gate_result, "UPDATE_ERROR", error=str(error), now=now)
            self.store.append_update(record)
            raise

    def _abandon(self, prepared: PreparedUpdate) -> None:
        """冲突后清除未提交的 pending；快照保留为孤立审计对象。"""
        with self.store.session_lock():
            checkpoint = self.store.checkpoint()
            pending = checkpoint.pending_prepare
            if pending is None or pending.update_id != prepared.update_id:
                return
            cleared = SessionCheckpoint.model_validate({
                **checkpoint.model_dump(), "pending_prepare": None,
                "updated_at": datetime.now(timezone.utc),
            })
            self.store.write_checkpoint(cleared)

    def _orphaned(self) -> tuple[str, ...]:
        if not self.store.snapshots_dir.exists():
            return ()
        active = self.store.active()
        checkpoint = self.store.checkpoint()
        referenced = {active.snapshot_id}
        if checkpoint.pending_prepare is not None:
            referenced.add(checkpoint.pending_prepare.snapshot_id)
        for record in self.store.read_updates():
            referenced.add(record.to_snapshot_id)
            referenced.add(record.from_snapshot_id)
        found: list[str] = []
        for path in sorted(self.store.snapshots_dir.iterdir()):
            if not path.is_dir() or path.name.startswith(".") or not (path / "s6_meta.json").exists():
                continue
            if path.name not in referenced:
                found.append(path.name)
        return tuple(found)

    def recover(self, *, created_at: datetime | None = None) -> RecoverResult:
        """先校验 Active/侧车/摘要，再修复提交事件；绝不激活 Prepared。"""
        if created_at is not None and not isinstance(created_at, datetime):
            raise TypeError("created_at 必须是 datetime 或 None")
        now = created_at or datetime.now(timezone.utc)
        with self.store.session_lock():
            active = self.store.active()
            checkpoint = self.store.checkpoint()
            pending = checkpoint.pending_prepare
            orphaned = self._orphaned()
            def paused():
                return RecoverResult(status="PAUSED", active=active, checkpoint=checkpoint,
                                     orphaned_snapshot_ids=orphaned)
            try:
                self.store.load_active_snapshot()
                matches = (active.snapshot_id, active.snapshot_digest, active.update_id) == (
                    checkpoint.active_snapshot_id, checkpoint.active_snapshot_digest,
                    checkpoint.active_update_id,
                )
                committed_pending = pending is not None and (
                    active.update_id, active.snapshot_id, active.snapshot_digest
                ) == (pending.update_id, pending.snapshot_id, pending.snapshot_digest)
                if not matches and not committed_pending:
                    return paused()
                if pending is not None and not committed_pending:
                    meta = self.store.read_snapshot_meta(pending.snapshot_id)
                    snapshot = self.store.load_session_snapshot(pending.snapshot_id)
                    if (meta.update_id, meta.proposal_id, snapshot.digest) != (
                        pending.update_id, pending.proposal_id, pending.snapshot_digest,
                    ) or (meta.parent_snapshot_id, meta.parent_snapshot_digest) != _active_base(active):
                        return paused()
                    return RecoverResult(status="PREPARED", active=active, checkpoint=checkpoint,
                                         orphaned_snapshot_ids=orphaned)
                existing = self._find_updated(active.update_id) if active.update_id else None
                missing_event = active.update_id is not None and existing is None
                if active.update_id is not None:
                    meta = self.store.read_snapshot_meta(active.snapshot_id)
                    if existing is not None and (
                        existing.to_snapshot_id, existing.to_snapshot_digest, existing.proposal_id
                    ) != (active.snapshot_id, active.snapshot_digest, meta.proposal_id):
                        return paused()
                    if missing_event:
                        existing = EvolutionRecord(
                            event_id=f"evt:{uuid.uuid4()}", update_id=meta.update_id,
                            proposal_id=meta.proposal_id, gate_result_id=meta.gate_result_id,
                            decision="ACCEPT", operation=meta.operation,
                            from_snapshot_id=meta.parent_snapshot_id,
                            from_snapshot_digest=meta.parent_snapshot_digest,
                            to_snapshot_id=active.snapshot_id, to_snapshot_digest=active.snapshot_digest,
                            status="UPDATED", created_at=now,
                        )
                        self.store.append_update(existing)
                if committed_pending:
                    checkpoint = SessionCheckpoint.model_validate({
                        **checkpoint.model_dump(), "active_snapshot_id": active.snapshot_id,
                        "active_snapshot_digest": active.snapshot_digest,
                        "active_update_id": active.update_id, "pending_prepare": None,
                        "updated_at": now,
                    })
                    self.store.write_checkpoint(checkpoint)
                return RecoverResult(
                    status="COMMITTED" if missing_event or committed_pending else (
                        "ORPHANED" if orphaned else "ACTIVE_ONLY"
                    ), active=active, checkpoint=checkpoint, record=existing,
                    orphaned_snapshot_ids=orphaned,
                )
            except (OSError, ValueError, RuntimeError):
                return paused()


NON_TASK_FAILURES = frozenset({"model_error", "environment_error", "interrupted"})
TaskStatus = Literal[
    "UPDATED", "UNCHANGED", "REJECTED", "RUN_ERROR", "UPDATE_ERROR", "CONFLICTED", "PAUSED",
]
StageName = Literal[
    "EVIDENCE", "PROPOSAL", "GATE", "REVISION", "REVISION_GATE", "CONFLICT", "UPDATE",
]


class StageRecord(BaseModel):
    """阶段检查点：TaskRun/Experience/Proposal/Gate/发布结果逐阶段落盘，供崩溃后审计与恢复。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    event_id: str = Field(min_length=1, pattern=r"^evt:.+$")
    task_index: int = Field(ge=0, strict=True)
    task_instance_id: str = Field(min_length=1)
    stage: StageName
    run: TaskRun | None = None
    experience: Experience | None = None
    proposal: SkillUpdateProposal | None = None
    gate_result: GateResult | None = None
    evolution: EvolutionRecord | None = None
    created_at: AwareDatetime

    @model_validator(mode="after")
    def _consistent(self) -> "StageRecord":
        if self.stage in ("EVIDENCE", "PROPOSAL"):
            if self.run is None or self.experience is None:
                raise ValueError(f"{self.stage} 必须记录 TaskRun 与 Experience")
        if self.stage in ("PROPOSAL", "REVISION", "CONFLICT") and self.proposal is None:
            raise ValueError(f"{self.stage} 必须记录 proposal")
        if self.stage in ("GATE", "REVISION_GATE") and self.gate_result is None:
            raise ValueError(f"{self.stage} 必须记录 gate_result")
        if self.stage == "UPDATE" and self.evolution is None:
            raise ValueError("UPDATE 必须记录 evolution")
        if (
            self.run is None and self.experience is None and self.proposal is None
            and self.gate_result is None and self.evolution is None
        ):
            raise ValueError("StageRecord 至少需要一个载荷")
        return self


class TaskOutcome(BaseModel):
    """一个固定顺序学习任务的结果；技术故障不伪装成质量结论。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    task_index: int = Field(ge=0)
    task_id: str = Field(min_length=1)
    status: TaskStatus
    run_id: str | None = None
    experience_id: str | None = None
    proposal_id: str | None = None
    gate_decisions: tuple[GateDecision | None, ...] = ()
    injected_skill_ids: tuple[str, ...] = ()
    history_task_instance_ids: tuple[str, ...] = ()
    active_snapshot_id: str | None = None
    budget: TaskBudgetState | None = None
    error: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> "TaskOutcome":
        if self.status in ("UPDATED", "UNCHANGED", "REJECTED"):
            if self.proposal_id is None or not self.gate_decisions:
                raise ValueError("成功/拒绝结果必须记录 proposal_id 与 Gate 决策")
            if self.error is not None:
                raise ValueError(f"{self.status} 不能记录 error")
        elif not self.error:
            raise ValueError(f"{self.status} 必须记录 error")
        return self


class SessionOutcome(BaseModel):
    """一次固定任务顺序闭环的总结果。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    outcomes: tuple[TaskOutcome, ...]
    paused: bool = False
    pause_reason: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> "SessionOutcome":
        if self.paused and not self.pause_reason:
            raise ValueError("paused 必须给出 pause_reason")
        if not self.paused and self.pause_reason is not None:
            raise ValueError("非 paused 不能给出 pause_reason")
        return self


_UNSET = object()


class LearningSession:
    """固定任务顺序的学习闭环：冻结 Active → 运行 → 证据 → Proposal → Gate → 提交。"""

    def __init__(
        self,
        store: SessionStore,
        environment: TaskEnvironment,
        action_client: LLMClient,
        generator_client: LLMClient,
        tasks: Iterable[TaskSpec],
        *,
        settings: S6Settings,
        output_dir: Path | None = None,
        reviewer_client: LLMClient | None = None,
        code_revision: str | None = None,
        environment_version: str | None = None,
        api_budget: SessionAPIBudget | None = None,
    ) -> None:
        if not isinstance(store, SessionStore):
            raise TypeError(f"store 必须是 SessionStore，实际为 {type(store).__name__}")
        if not isinstance(settings, S6Settings):
            raise TypeError(f"settings 必须是 S6Settings，实际为 {type(settings).__name__}")
        for name, client in (
            ("action_client", action_client), ("generator_client", generator_client),
        ):
            if not hasattr(client, "complete") or not hasattr(client, "description"):
                raise TypeError(f"{name} 必须实现 LLMClient.complete/description")
        if not hasattr(environment, "reset") or not hasattr(environment, "step"):
            raise TypeError("environment 必须实现 reset/step")
        if settings.gate_mode == "quality_gated" and reviewer_client is None:
            raise ValueError("quality_gated 需要 reviewer_client")
        if reviewer_client is not None and (
            not hasattr(reviewer_client, "complete") or not hasattr(reviewer_client, "description")
        ):
            raise TypeError("reviewer_client 必须实现 LLMClient.complete/description")
        items = tuple(tasks)
        if not items:
            raise ValueError("至少需要一个学习任务")
        if any(not isinstance(task, TaskSpec) for task in items):
            raise TypeError("tasks 只能包含 TaskSpec")
        self.store = store
        self.settings = settings
        self.tasks = items
        self.output_dir = Path(output_dir) if output_dir is not None else Path(settings.logs_dir)
        self.generator = generator_client
        self.reviewer = reviewer_client
        self.loop = AgentLoop(
            environment, action_client, max_steps=settings.max_steps,
            action_prompt_version=settings.action_prompt_version,
            experiment_id=settings.experiment_id,
            code_revision=code_revision, environment_version=environment_version,
        )
        self.updater = SkillUpdater(store)
        if api_budget is not None and api_budget.settings != settings.global_api_budget:
            raise ValueError("Shared API budget must match the experiment settings")
        api_budget = api_budget or SessionAPIBudget(store, settings.global_api_budget)
        if settings.allow_paid_api:
            if self.loop.client.description.provider != 'mock':
                self.loop.client = BudgetedClient(self.loop.client, api_budget, role='action')
            if self.generator.description.provider != 'mock':
                self.generator = BudgetedClient(self.generator, api_budget, role='generator')
            if self.reviewer is not None and self.reviewer.description.provider != 'mock':
                self.reviewer = BudgetedClient(self.reviewer, api_budget, role='reviewer')
        self.experience_store = ExperienceStore(store.session_dir)
        self._experiences: dict[str, Experience] = {}
        self._runs: dict[str, TaskRun] = {}
        self._outcomes_file = "outcomes.jsonl"
        self._stages_file = "stages.jsonl"

    def _read_outcomes(self) -> tuple[TaskOutcome, ...]:
        return self.store.read_records(self._outcomes_file, TaskOutcome)

    def _make_outcome(
        self,
        index: int,
        task: TaskSpec,
        status: TaskStatus,
        *,
        run: TaskRun | None = None,
        experience: Experience | None = None,
        proposal_id: str | None = None,
        decisions: Iterable[GateDecision | None] = (),
        history_ids: Iterable[str] = (),
        budget: TaskBudgetState | None = None,
        error: str | None = None,
    ) -> TaskOutcome:
        try:
            active_snapshot_id = self.store.active().snapshot_id
        except Exception:
            active_snapshot_id = None
        return TaskOutcome(
            task_index=index, task_id=task.task_id, status=status,
            run_id=str(run.run_id) if run is not None else None,
            experience_id=experience.experience_id if experience is not None else None,
            proposal_id=proposal_id, gate_decisions=tuple(decisions),
            injected_skill_ids=run.execution.injected_skill_ids if run is not None else (),
            history_task_instance_ids=tuple(history_ids),
            active_snapshot_id=active_snapshot_id, budget=budget, error=error,
        )

    def _write_checkpoint(
        self,
        *,
        task_budget: object = _UNSET,
        consecutive_update_errors: int | None = None,
        consecutive_run_errors: int | None = None,
        pause: object = _UNSET,
        now: datetime,
    ) -> SessionCheckpoint:
        checkpoint = self.store.checkpoint()
        fields = checkpoint.model_dump()
        if task_budget is not _UNSET:
            fields["task_budget"] = task_budget
        if pause is not _UNSET:
            fields["pause"] = pause
        if consecutive_update_errors is not None:
            fields["consecutive_update_errors"] = consecutive_update_errors
        if consecutive_run_errors is not None:
            fields["consecutive_run_errors"] = consecutive_run_errors
        fields["updated_at"] = now
        updated = SessionCheckpoint.model_validate(fields)
        self.store.write_checkpoint(updated)
        return updated

    def _append_stage(
        self,
        index: int,
        task: TaskSpec,
        stage: StageName,
        *,
        run: TaskRun | None = None,
        experience: Experience | None = None,
        proposal: SkillUpdateProposal | None = None,
        gate: GateResult | None = None,
        evolution: EvolutionRecord | None = None,
        now: datetime,
    ) -> StageRecord:
        record = StageRecord(
            event_id=f"evt:{uuid.uuid4()}", task_index=index,
            task_instance_id=task.task_id, stage=stage,
            run=run, experience=experience, proposal=proposal, gate_result=gate,
            evolution=evolution, created_at=now,
        )
        for prior in self.store.read_records(self._stages_file, StageRecord):
            if prior.task_index == index and prior.stage == stage and all(
                getattr(prior, name) == getattr(record, name)
                for name in ("run", "experience", "proposal", "gate_result", "evolution")
            ):
                return prior
        self.store.append_record(self._stages_file, record)
        return record

    def _load_stage_evidence(self) -> None:
        """从阶段检查点恢复已提交任务的 TaskRun/Experience，供后续历史的 Gate 使用。"""
        for record in self.store.read_records(self._stages_file, StageRecord):
            if record.run is not None:
                self._runs[str(record.run.run_id)] = record.run
            if record.experience is not None:
                self._persist_experience(record.experience)
                self._experiences[record.experience.experience_id] = record.experience

    def _persist_experience(self, experience: Experience) -> None:
        prior = self.experience_store.get(experience.experience_id)
        if prior is None:
            self.experience_store.append(experience)
        elif prior != experience:
            raise SessionStoreError("ExperienceStore 与阶段证据不一致")

    def _record_outcome(self, outcome: TaskOutcome, now: datetime) -> SessionCheckpoint:
        existing = self._read_outcomes()
        if not any(item.task_index == outcome.task_index for item in existing):
            self.store.append_record(self._outcomes_file, outcome)
        checkpoint = self.store.checkpoint()
        if outcome.status in ("UPDATED", "UNCHANGED", "REJECTED"):
            update_errors = 0
            run_errors = 0
        elif outcome.status == "RUN_ERROR":
            update_errors = 0
            run_errors = checkpoint.consecutive_run_errors + 1
        elif outcome.status in ("UPDATE_ERROR", "CONFLICTED"):
            update_errors = checkpoint.consecutive_update_errors + 1
            run_errors = 0
        else:
            update_errors = checkpoint.consecutive_update_errors
            run_errors = checkpoint.consecutive_run_errors

        pause: PauseState | None = None
        if update_errors >= self.settings.budget.max_consecutive_update_errors:
            pause = PauseState(
                code="UPDATE_ERROR_CIRCUIT",
                message=f"连续 {update_errors} 次 UPDATE_ERROR，暂停等待人工核验",
                paused_at=now,
            )
        elif run_errors >= self.settings.budget.max_consecutive_run_errors:
            pause = PauseState(
                code="RUN_ERROR_CIRCUIT",
                message=f"连续 {run_errors} 次 RUN_ERROR，暂停等待人工核验",
                paused_at=now,
            )
        return self._write_checkpoint(
            task_budget=None, consecutive_update_errors=update_errors,
            consecutive_run_errors=run_errors, pause=pause, now=now,
        )

    def _pause(
        self,
        index: int,
        task: TaskSpec | None,
        code: PauseCode,
        message: str,
        *,
        run: TaskRun | None = None,
        experience: Experience | None = None,
        proposal_id: str | None = None,
        decisions: Iterable[GateDecision | None] = (),
        history_ids: Iterable[str] = (),
        budget: TaskBudgetState | None = None,
        now: datetime,
    ) -> SessionOutcome:
        existing_pause = self.store.checkpoint().pause
        if existing_pause is not None:
            code, message = existing_pause.code, existing_pause.message
        if task is not None and not any(
            item.task_index == index for item in self._read_outcomes()
        ):
            outcome = self._make_outcome(
                index, task, "PAUSED", run=run, experience=experience,
                proposal_id=proposal_id, decisions=decisions,
                history_ids=history_ids, budget=budget, error=message,
            )
            self.store.append_record(self._outcomes_file, outcome)
        pause = PauseState(code=code, message=message, paused_at=now)
        self._write_checkpoint(task_budget=None, pause=pause, now=now)
        return SessionOutcome(
            outcomes=self._read_outcomes(), paused=True, pause_reason=message,
        )

    def _source_sets(
        self, current_experience: Experience, current_run: TaskRun, hits: Iterable[HistoryHit],
    ) -> tuple[tuple[Experience, ...], tuple[TaskRun, ...]]:
        experiences = {current_experience.experience_id: current_experience}
        runs = {str(current_run.run_id): current_run}
        for hit in hits:
            experience = self._experiences.get(hit.entry.experience_id)
            run = self._runs.get(hit.entry.run_id)
            if experience is None or run is None:
                raise UpdatePausedError("历史来源缺失，需要恢复/索引")
            experiences[experience.experience_id] = experience
            runs[str(run.run_id)] = run
        return tuple(experiences.values()), tuple(runs.values())

    def _gate(
        self,
        proposal: SkillUpdateProposal,
        context: ProposalContext,
        experiences: tuple[Experience, ...],
        runs: tuple[TaskRun, ...],
        tracker: UpdateBudget,
    ) -> GateResult:
        return gate_proposal(
            proposal, session_id=self.store.session_id,
            current_experience_id=context.current_experience.experience_id,
            snapshot=context.snapshot, experiences=experiences, runs=runs,
            gate_mode=self.settings.gate_mode, l2_client=self.reviewer,
            l2_prompt_version=self.settings.reviewer.prompt_version,
            tracker=tracker, l2_pass_threshold=self.settings.l2_pass_threshold,
            blocking_dimensions=self.settings.blocking_dimensions,
            forbid_instance_commands=self.settings.forbid_instance_commands,
            load_run_snapshot=self.store.load_run_snapshot,
        )

    def _budget_for(self, index: int, task: TaskSpec, now: datetime) -> UpdateBudget:
        checkpoint = self.store.checkpoint()
        if checkpoint.task_budget is not None:
            state = checkpoint.task_budget
            if (state.task_index, state.task_instance_id) != (index, task.task_id):
                raise SessionStoreError("未完成任务与输入顺序不一致")
            return UpdateBudget(self.store, state, self.settings.budget)
        state = TaskBudgetState(
            task_index=index, task_sequence=checkpoint.next_task_sequence,
            task_instance_id=task.task_id,
        )
        self._write_checkpoint(task_budget=state, now=now)
        return UpdateBudget(self.store, state, self.settings.budget)

    def resume(
        self, note: str, *, discard_incomplete_task: bool = False,
    ) -> SessionCheckpoint:
        with self.store.learning_lock():
            return self._resume(note, discard_incomplete_task=discard_incomplete_task)

    def _resume(self, note: str, *, discard_incomplete_task: bool = False) -> SessionCheckpoint:
        """人工核验后清除暂停；未完成任务需显式放弃，避免盲重放环境动作。"""
        if not isinstance(note, str) or not note.strip():
            raise ValueError("resume 需要非空的人工核验说明")
        now = datetime.now(timezone.utc)
        checkpoint = self.store.checkpoint()
        if checkpoint.pause is None and checkpoint.task_budget is None:
            raise ValueError("会话没有暂停或未完成任务")
        if checkpoint.task_budget is not None:
            if not discard_incomplete_task:
                raise ValueError("存在未完成任务；确认放弃请传 discard_incomplete_task=True")
            budget = checkpoint.task_budget
            if 0 <= budget.task_index < len(self.tasks):
                task = self.tasks[budget.task_index]
                if not any(item.task_index == budget.task_index for item in self._read_outcomes()):
                    outcome = self._make_outcome(
                        budget.task_index, task, "PAUSED", budget=budget, error=note,
                    )
                    self.store.append_record(self._outcomes_file, outcome)
        return self._write_checkpoint(
            task_budget=None, consecutive_update_errors=0,
            consecutive_run_errors=0, pause=None, now=now,
        )

    def run(self, *, created_at: datetime | None = None) -> SessionOutcome:
        with self.store.learning_lock():
            return self._run(created_at=created_at)

    def _run(self, *, created_at: datetime | None = None) -> SessionOutcome:
        if created_at is not None and not isinstance(created_at, datetime):
            raise TypeError("created_at 必须是 datetime 或 None")
        outcomes = list(self._read_outcomes())
        processed = {item.task_index for item in outcomes}
        stages = self.store.read_records(self._stages_file, StageRecord)
        for item in (*outcomes, *stages):
            if item.task_index >= len(self.tasks) or (
                self.tasks[item.task_index].task_id != (
                    item.task_id if isinstance(item, TaskOutcome) else item.task_instance_id
                )
            ) or (isinstance(item, StageRecord) and item.run is not None
                  and item.run.task != self.tasks[item.task_index]):
                return self._pause(0, None, "CONFIG_ERROR", "恢复时任务顺序或内容发生变化",
                                   now=created_at or datetime.now(timezone.utc))
        checkpoint = self.store.checkpoint()
        clients = (self.loop.client, self.generator, self.reviewer)
        if not self.settings.allow_paid_api and any(
            client is not None and client.description.provider != "mock" for client in clients
        ):
            return self._pause(
                0, None, "CONFIG_ERROR", "S6 未启用付费调用，拒绝真实客户端",
                now=created_at or datetime.now(timezone.utc),
            )
        if checkpoint.pause is not None:
            return SessionOutcome(
                outcomes=tuple(outcomes), paused=True,
                pause_reason=checkpoint.pause.message,
            )
        try:
            for client in clients:
                if isinstance(client, BudgetedClient):
                    client.validate()
        except (ModelCallError, OSError, RuntimeError, ValueError):
            return self._pause(0, None, "CONFIG_ERROR", "真实客户端预算配置或账本无法校验",
                               now=created_at or datetime.now(timezone.utc))
        if checkpoint.task_budget is not None:
            budget = checkpoint.task_budget
            if budget.task_index in processed:
                # outcome 已落盘、计数检查点未写入：恰好应用一次该终局的熔断计数。
                outcome = next(item for item in outcomes if item.task_index == budget.task_index)
                checkpoint = self._record_outcome(outcome, created_at or datetime.now(timezone.utc))
                if checkpoint.pause is not None:
                    return SessionOutcome(outcomes=tuple(outcomes), paused=True,
                                          pause_reason=checkpoint.pause.message)
            elif not any(item.task_index == budget.task_index and item.stage == "EVIDENCE" for item in stages):
                task = (
                    self.tasks[budget.task_index]
                    if 0 <= budget.task_index < len(self.tasks) else None
                )
                return self._pause(
                    budget.task_index, task, "STATE_UNVERIFIABLE",
                    "存在未完成的更新任务，需人工核验后 resume",
                    budget=budget, now=created_at or datetime.now(timezone.utc),
                )

        recovery = self.updater.recover() if isinstance(self.updater, SkillUpdater) else None
        if recovery is not None and recovery.status == "PAUSED":
            return self._pause(0, None, "STATE_UNVERIFIABLE", "提交状态无法核验",
                               now=created_at or datetime.now(timezone.utc))
        try:
            self._load_stage_evidence()
        except (OSError, RuntimeError, ValueError) as error:
            return self._pause(0, None, "STATE_UNVERIFIABLE", str(error),
                               now=created_at or datetime.now(timezone.utc))
        for index, task in enumerate(self.tasks):
            if index in processed:
                continue
            saved = [item for item in stages if item.task_index == index]
            evidence = next((item for item in saved if item.stage == "EVIDENCE"), None)
            now = evidence.created_at if evidence else (created_at or datetime.now(timezone.utc))
            tracker = self._budget_for(index, task, now)
            def saved_stage(stage, proposal_id=None):
                return next((item for item in saved if item.stage == stage and (
                    proposal_id is None or (item.proposal is not None and item.proposal.proposal_id == proposal_id)
                )), None)
            try:
                if evidence is None:
                    frozen_snapshot = self.store.load_active_snapshot()
                elif evidence.run.execution.skill_snapshot_id == dynamic_view_id(self.store.session_id):
                    frozen_snapshot = None
                else:
                    frozen_snapshot = self.store.load_run_snapshot(evidence.run.execution.skill_snapshot_id)
            except Exception as error:
                return self._pause(
                    index, task, "STATE_UNVERIFIABLE", f"无法读取 Active：{error}",
                    budget=tracker.state, now=now,
                )
            try:
                dynamic_context = build_dynamic_context(
                    task, frozen_snapshot, session_id=self.store.session_id,
                    config=self.settings.retrieval,
                )
            except (TypeError, ValueError) as error:
                return self._pause(
                    index, task, "CONFIG_ERROR", f"动态上下文配置失败：{error}",
                    budget=tracker.state, now=now,
                )
            try:
                run = evidence.run if evidence is not None else run_logged_task(
                    self.loop, task, self.output_dir, context=dynamic_context,
                )
            except Exception as error:
                outcome = self._make_outcome(
                    index, task, "RUN_ERROR", budget=tracker.state,
                    error=f"运行失败：{error}",
                )
                checkpoint = self._record_outcome(outcome, now)
                outcomes.append(outcome)
                if checkpoint.pause is not None:
                    return SessionOutcome(
                        outcomes=tuple(outcomes), paused=True,
                        pause_reason=checkpoint.pause.message,
                    )
                continue
            if run.result.termination_reason in NON_TASK_FAILURES or run.cleanup_error is not None:
                error = run.result.error
                if error is not None and (error.http_status in (401, 403) or error.code in (
                    ErrorCode.PAID_API_DISABLED.value, ErrorCode.MISSING_KEY.value,
                )):
                    return self._pause(
                        index, task, "CONFIG_ERROR", "动作模型鉴权或许可失败",
                        run=run, budget=tracker.state, now=now,
                    )
                outcome = self._make_outcome(
                    index, task, "RUN_ERROR", run=run, budget=tracker.state,
                    error=f"技术失败，不作为学习证据：{run.result.termination_reason}",
                )
                checkpoint = self._record_outcome(outcome, now)
                outcomes.append(outcome)
                if checkpoint.pause is not None:
                    return SessionOutcome(
                        outcomes=tuple(outcomes), paused=True,
                        pause_reason=checkpoint.pause.message,
                    )
                continue
            try:
                experience = evidence.experience if evidence is not None else build_experience(run, created_at=now)
                provenance = build_run_provenance(
                    session_id=self.store.session_id, run=run, experience=experience,
                    snapshot=frozen_snapshot, context=dynamic_context, created_at=now,
                )
                checkpoint = self.store.checkpoint()
                history_entries = self.store.read_history(
                    max_task_sequence=tracker.state.task_sequence - 1,
                )
                hits = select_history(
                    session_id=self.store.session_id, current=experience,
                    current_task_text=task.task_text,
                    current_injected_skills=provenance.injected_skills,
                    entries=history_entries,
                    max_task_sequence=tracker.state.task_sequence - 1,
                    config=self.settings.history,
                )
                hits = _reserve_same_type_hits(
                    hits, history_entries, task_type=task.task_type,
                    session_id=self.store.session_id, current=experience,
                    current_task_text=task.task_text,
                    current_injected_skills=provenance.injected_skills,
                    max_task_sequence=tracker.state.task_sequence - 1,
                    config=self.settings.history,
                    limit=self.settings.history.limit,
                )
                entry = build_history_entry(
                    session_id=self.store.session_id,
                    task_sequence=tracker.state.task_sequence,
                    run=run, experience=experience, provenance=provenance,
                    committed_at=now,
                )
                self._append_stage(
                    index, task, "EVIDENCE", run=run, experience=experience, now=now,
                )
                self._persist_experience(experience)
                prior = next((item for item in self.store.read_provenance()
                              if item.run_id == provenance.run_id), None)
                if prior is None:
                    self.store.write_provenance(provenance)
                elif prior != provenance:
                    raise SessionStoreError("已保存的运行溯源与证据不一致")
                self.store.append_history(entry)
            except Exception as error:
                return self._pause(
                    index, task, "STATE_UNVERIFIABLE", f"记录学习证据失败：{error}",
                    run=run, budget=tracker.state, now=now,
                )
            self._experiences[experience.experience_id] = experience
            self._runs[str(run.run_id)] = run
            history_ids = tuple(hit.entry.task_instance_id for hit in hits)
            try:
                gate_experiences, gate_runs = self._source_sets(experience, run, hits)
            except UpdatePausedError as error:
                return self._pause(
                    index, task, "STATE_UNVERIFIABLE", str(error), run=run,
                    experience=experience, history_ids=history_ids,
                    budget=tracker.state, now=now,
                )
            # 创新点 6｜单独保留当前经验，再附上相关历史及其原始运行。
            # 课程配置最多取 5 条历史，和执行动作时检索的 Top-3 Skill 分开计数。
            proposal_context = ProposalContext(
                session_id=self.store.session_id, current_run=run,
                current_experience=experience, history=hits, snapshot=frozen_snapshot,
                history_experiences=tuple(e for e in gate_experiences if e.experience_id != experience.experience_id),
                history_runs=tuple(r for r in gate_runs if r.run_id != run.run_id),
            )
            try:
                prior_proposal = saved_stage("PROPOSAL")
                proposal = prior_proposal.proposal if prior_proposal else generate_proposal(
                    self.generator, proposal_context,
                    budget=ProposalBudget.from_settings(self.settings.budget),
                    prompt_version=self.settings.generator.prompt_version,
                    created_at=now, tracker=tracker,
                )
            except UpdateBudgetExceeded as error:
                return self._pause(
                    index, task, "BUDGET_EXHAUSTED", str(error), run=run,
                    experience=experience, history_ids=history_ids,
                    budget=tracker.state, now=now,
                )
            except Exception as error:
                if isinstance(error, ProposalGenerationError) and error.code == "auth_error":
                    return self._pause(
                        index, task, "CONFIG_ERROR", str(error), run=run,
                        experience=experience, budget=tracker.state, now=now,
                    )
                if isinstance(error, ProposalGenerationError) and error.code == "budget_exhausted":
                    return self._pause(
                        index, task, "BUDGET_EXHAUSTED", str(error), run=run,
                        experience=experience, history_ids=history_ids,
                        budget=tracker.state, now=now,
                    )
                outcome = self._make_outcome(
                    index, task, "UPDATE_ERROR", run=run, experience=experience,
                    history_ids=history_ids, budget=tracker.state,
                    error=f"Proposal 生成失败：{error}",
                )
                checkpoint = self._record_outcome(outcome, now)
                outcomes.append(outcome)
                if checkpoint.pause is not None:
                    return SessionOutcome(
                        outcomes=tuple(outcomes), paused=True,
                        pause_reason=checkpoint.pause.message,
                    )
                continue
            self._append_stage(
                index, task, "PROPOSAL", run=run, experience=experience,
                proposal=proposal, now=now,
            )

            try:
                prior_gate = saved_stage("GATE", proposal.proposal_id)
                gate0 = prior_gate.gate_result if prior_gate else self._gate(
                    proposal, proposal_context, gate_experiences, gate_runs, tracker,
                )
            except UpdateBudgetExceeded as error:
                return self._pause(
                    index, task, "BUDGET_EXHAUSTED", str(error), run=run,
                    experience=experience, proposal_id=proposal.proposal_id,
                    history_ids=history_ids, budget=tracker.state, now=now,
                )
            self._append_stage(
                index, task, "GATE", proposal=proposal, gate=gate0, now=now,
            )
            decisions: list[GateDecision | None] = [gate0.decision]
            final_proposal, final_gate = proposal, gate0
            if gate0.decision == "REQUEST_REVISION":
                try:
                    prior_revision = saved_stage("REVISION")
                    revised = prior_revision.proposal if prior_revision else generate_revision(
                        self.generator, proposal, gate0, proposal_context,
                        budget=ProposalBudget.from_settings(self.settings.budget),
                        prompt_version=self.settings.generator.prompt_version,
                        created_at=now, tracker=tracker,
                    )
                    self._append_stage(
                        index, task, "REVISION", run=run, experience=experience,
                        proposal=revised, now=now,
                    )
                    prior_gate = saved_stage("REVISION_GATE", revised.proposal_id)
                    gate1 = prior_gate.gate_result if prior_gate else self._gate(
                        revised, proposal_context, gate_experiences, gate_runs, tracker,
                    )
                    self._append_stage(
                        index, task, "REVISION_GATE", proposal=revised, gate=gate1, now=now,
                    )
                    decisions.append(gate1.decision)
                    final_proposal, final_gate = revised, gate1
                except UpdateBudgetExceeded as error:
                    return self._pause(
                        index, task, "BUDGET_EXHAUSTED", str(error), run=run,
                        experience=experience, proposal_id=proposal.proposal_id,
                        decisions=decisions, history_ids=history_ids,
                        budget=tracker.state, now=now,
                    )
                except Exception as error:
                    if isinstance(error, ProposalGenerationError) and error.code == "auth_error":
                        return self._pause(
                            index, task, "CONFIG_ERROR", str(error), run=run,
                            experience=experience, budget=tracker.state, now=now,
                        )
                    if isinstance(error, ProposalGenerationError) and error.code == "budget_exhausted":
                        return self._pause(
                            index, task, "BUDGET_EXHAUSTED", str(error), run=run,
                            experience=experience, proposal_id=proposal.proposal_id,
                            decisions=decisions, history_ids=history_ids,
                            budget=tracker.state, now=now,
                        )
                    outcome = self._make_outcome(
                        index, task, "UPDATE_ERROR", run=run, experience=experience,
                        proposal_id=proposal.proposal_id, decisions=decisions,
                        history_ids=history_ids, budget=tracker.state,
                        error=f"修订失败：{error}",
                    )
                    checkpoint = self._record_outcome(outcome, now)
                    outcomes.append(outcome)
                    if checkpoint.pause is not None:
                        return SessionOutcome(
                            outcomes=tuple(outcomes), paused=True,
                            pause_reason=checkpoint.pause.message,
                        )
                    continue
            if final_gate.decision is None:
                if final_gate.technical_error is not None and final_gate.technical_error.code == "auth_error":
                    return self._pause(
                        index, task, "CONFIG_ERROR", final_gate.technical_error.message,
                        run=run, experience=experience, proposal_id=final_proposal.proposal_id,
                        decisions=decisions, budget=tracker.state, now=now,
                    )
                outcome = self._make_outcome(
                    index, task, "UPDATE_ERROR", run=run, experience=experience,
                    proposal_id=final_proposal.proposal_id, decisions=decisions,
                    history_ids=history_ids, budget=tracker.state,
                    error=(
                        final_gate.technical_error.message
                        if final_gate.technical_error is not None else "Gate 没有决策"
                    ),
                )
                checkpoint = self._record_outcome(outcome, now)
                outcomes.append(outcome)
                if checkpoint.pause is not None:
                    return SessionOutcome(
                        outcomes=tuple(outcomes), paused=True,
                        pause_reason=checkpoint.pause.message,
                    )
                continue

            try:
                prior_conflict = saved_stage("CONFLICT")
                if prior_conflict is not None:
                    # 恢复必须从冲突候选继续，不能重用已过期的 P0/P1。
                    raise UpdateConflictError("恢复已保存的冲突候选",
                                              expected_base=prior_conflict.proposal.base_snapshot_id,
                                              actual_base=final_proposal.base_snapshot_id)
                prior_update = saved_stage("UPDATE")
                record = prior_update.evolution if prior_update else self.updater.apply(
                    final_proposal, final_gate, created_at=now,
                )
            except UpdateConflictError as error:
                prior_conflict = saved_stage("CONFLICT")
                if prior_conflict is None and tracker.state.conflict_regenerations >= self.settings.budget.conflict_regenerations:
                    return self._pause(
                        index, task, "CONFLICT", str(error), run=run,
                        experience=experience, proposal_id=final_proposal.proposal_id,
                        decisions=decisions, history_ids=history_ids,
                        budget=tracker.state, now=now,
                    )
                try:
                    latest_snapshot = self.store.load_active_snapshot()
                    if prior_conflict is not None:
                        base_id = prior_conflict.proposal.base_snapshot_id
                        latest_snapshot = (None if base_id == dynamic_view_id(self.store.session_id)
                                           else self.store.load_run_snapshot(base_id))
                    conflict_proposal = prior_conflict.proposal if prior_conflict else generate_conflict_proposal(
                        self.generator, proposal_context,
                        previous_proposal=final_proposal, conflict=error,
                        latest_snapshot=latest_snapshot, tracker=tracker,
                        budget=ProposalBudget.from_settings(self.settings.budget),
                        prompt_version=self.settings.generator.prompt_version,
                        created_at=now,
                    )
                    self._append_stage(
                        index, task, "CONFLICT", run=run, experience=experience,
                        proposal=conflict_proposal, now=now,
                    )
                    prior_gate = saved_stage("GATE", conflict_proposal.proposal_id)
                    conflict_gate = prior_gate.gate_result if prior_gate else gate_proposal(
                        conflict_proposal, session_id=self.store.session_id,
                        current_experience_id=experience.experience_id,
                        snapshot=latest_snapshot, experiences=gate_experiences,
                        runs=gate_runs, gate_mode=self.settings.gate_mode,
                        l2_client=self.reviewer,
                        l2_prompt_version=self.settings.reviewer.prompt_version,
                        created_at=now, tracker=tracker,
                        l2_pass_threshold=self.settings.l2_pass_threshold,
                        blocking_dimensions=self.settings.blocking_dimensions,
                        forbid_instance_commands=self.settings.forbid_instance_commands,
                        load_run_snapshot=self.store.load_run_snapshot,
                    )
                    decisions.append(conflict_gate.decision)
                    self._append_stage(
                        index, task, "GATE", proposal=conflict_proposal,
                        gate=conflict_gate, now=now,
                    )
                    if conflict_gate.decision in ("ACCEPT", "UNCHANGED", "REJECT"):
                        prior_update = saved_stage("UPDATE")
                        record = prior_update.evolution if prior_update else self.updater.apply(
                            conflict_proposal, conflict_gate, created_at=now,
                        )
                        final_proposal = conflict_proposal
                    elif conflict_gate.decision is None:
                        if conflict_gate.technical_error is not None and conflict_gate.technical_error.code == "auth_error":
                            return self._pause(
                                index, task, "CONFIG_ERROR", conflict_gate.technical_error.message,
                                run=run, experience=experience, budget=tracker.state, now=now,
                            )
                        outcome = self._make_outcome(
                            index, task, "UPDATE_ERROR", run=run, experience=experience,
                            proposal_id=conflict_proposal.proposal_id,
                            decisions=decisions, history_ids=history_ids,
                            budget=tracker.state,
                            error=(
                                conflict_gate.technical_error.message
                                if conflict_gate.technical_error is not None else "冲突重生成 Gate 无决策"
                            ),
                        )
                        checkpoint = self._record_outcome(outcome, now)
                        outcomes.append(outcome)
                        if checkpoint.pause is not None:
                            return SessionOutcome(
                                outcomes=tuple(outcomes), paused=True,
                                pause_reason=checkpoint.pause.message,
                            )
                        continue
                    else:
                        return self._pause(
                            index, task, "CONFLICT",
                            "冲突重生成后仍要求修订，停止自动流程",
                            run=run, experience=experience,
                            proposal_id=conflict_proposal.proposal_id,
                            decisions=decisions, history_ids=history_ids,
                            budget=tracker.state, now=now,
                        )
                except UpdateConflictError as second:
                    return self._pause(
                        index, task, "CONFLICT", f"再次冲突：{second}", run=run,
                        experience=experience, proposal_id=final_proposal.proposal_id,
                        decisions=decisions, history_ids=history_ids,
                        budget=tracker.state, now=now,
                    )
                except UpdateBudgetExceeded as error:
                    return self._pause(
                        index, task, "BUDGET_EXHAUSTED", str(error), run=run,
                        experience=experience, proposal_id=final_proposal.proposal_id,
                        decisions=decisions, history_ids=history_ids,
                        budget=tracker.state, now=now,
                    )
                except Exception as error:
                    if isinstance(error, ProposalGenerationError) and error.code == "auth_error":
                        return self._pause(
                            index, task, "CONFIG_ERROR", str(error), run=run,
                            experience=experience, budget=tracker.state, now=now,
                        )
                    if isinstance(error, ProposalGenerationError) and error.code == "budget_exhausted":
                        return self._pause(
                            index, task, "BUDGET_EXHAUSTED", str(error), run=run,
                            experience=experience, proposal_id=final_proposal.proposal_id,
                            decisions=decisions, history_ids=history_ids,
                            budget=tracker.state, now=now,
                        )
                    outcome = self._make_outcome(
                        index, task, "UPDATE_ERROR", run=run, experience=experience,
                        proposal_id=final_proposal.proposal_id, decisions=decisions,
                        history_ids=history_ids, budget=tracker.state,
                        error=f"冲突重生成失败：{error}",
                    )
                    checkpoint = self._record_outcome(outcome, now)
                    outcomes.append(outcome)
                    if checkpoint.pause is not None:
                        return SessionOutcome(
                            outcomes=tuple(outcomes), paused=True,
                            pause_reason=checkpoint.pause.message,
                        )
                    continue
            except UpdatePausedError as error:
                return self._pause(
                    index, task, "STATE_UNVERIFIABLE", str(error), run=run,
                    experience=experience, proposal_id=final_proposal.proposal_id,
                    decisions=decisions, history_ids=history_ids,
                    budget=tracker.state, now=now,
                )
            except Exception as error:
                outcome = self._make_outcome(
                    index, task, "UPDATE_ERROR", run=run, experience=experience,
                    proposal_id=final_proposal.proposal_id, decisions=decisions,
                    history_ids=history_ids, budget=tracker.state,
                    error=f"更新失败：{error}",
                )
                checkpoint = self._record_outcome(outcome, now)
                outcomes.append(outcome)
                if checkpoint.pause is not None:
                    return SessionOutcome(
                        outcomes=tuple(outcomes), paused=True,
                        pause_reason=checkpoint.pause.message,
                    )
                continue

            self._append_stage(index, task, "UPDATE", evolution=record, now=now)
            outcome = self._make_outcome(
                index, task, record.status, run=run, experience=experience,
                proposal_id=final_proposal.proposal_id, decisions=decisions,
                history_ids=history_ids, budget=tracker.state,
            )
            checkpoint = self._record_outcome(outcome, now)
            outcomes.append(outcome)
            if checkpoint.pause is not None:
                return SessionOutcome(
                    outcomes=tuple(outcomes), paused=True,
                    pause_reason=checkpoint.pause.message,
                )
        return SessionOutcome(outcomes=tuple(outcomes))
