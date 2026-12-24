"""S6 可选的真实 API 门控校准工具。

本模块只做加法：它不改变 TASK 004 的 Done/交付条件，也不改变 S7 计划。
默认不发起网络请求；真实调用必须由 CLI 的 ``--allow-paid-api`` 显式开启，
并从环境变量读取 ``DEEPSEEK_API_KEY``。校准结果只用于人工审查，不代表
真实任务成功率或阶段验收结论。
"""

# 创新点 3（见 reports/s8/技术创新报告.md 第 4.6 节）：混合质量门控的可选离线/真实校准工具。
# 默认 dry-run；仅在显式授权时调用真实评审，用于人工审查门控判定而非改变业务规则。

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Literal, Sequence

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from skillevo.contracts import (
    Execution,
    GenerationParameters,
    ModelDescription,
    RunModel,
    RunResult,
    StepRecord,
    TaskRun,
    TaskSpec,
)
from skillevo.evolution import (
    Inference,
    L0Result,
    L1Check,
    L2Review,
    Observation,
    SkillDraft,
    SkillUpdateProposal,
)
from skillevo.evolution_loop import (
    ProposalBudget,
    ProposalContext,
    ProposalGenerationError,
    ReviewerError,
    gate_proposal,
    generate_proposal,
)
from skillevo.experience import Experience, build_experience
from skillevo.llm import Completion, DeepSeekParameters, ErrorCode, LLMClient, ModelCallError
from skillevo.skill import Skill, SkillSnapshot, build_snapshot

CALIBRATION_T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
_KNOWN_CASES = ("G01", "G02", "G03", "G04", "G05", "G06", "G07")

__all__ = [
    "CASE_SPECS",
    "CalibrationBudgetExceeded",
    "CalibrationBudgetSettings",
    "CalibrationReport",
    "CalibrationRoleSettings",
    "CalibrationSettings",
    "CaseInput",
    "CaseResult",
    "CaseSpec",
    "build_case_input",
    "load_calibration_settings",
    "run_calibration",
]


class CalibrationRoleSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: Literal["deepseek"] = "deepseek"
    model_id: str = Field(min_length=1)
    prompt_version: str = Field(min_length=1)
    parameters: DeepSeekParameters


class CalibrationBudgetSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    max_requests: int = Field(default=12, ge=1)
    max_requests_per_case: int = Field(default=4, ge=1)
    technical_retries: int = Field(default=2, ge=0)
    format_repairs: int = Field(default=1, ge=0)


class CalibrationSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    experiment_id: str = Field(default="s6-gate-calibration", min_length=1)
    session_id: str = Field(default="s6-gate-calibration", min_length=1)
    cases: tuple[str, ...] = ("G01", "G02", "G03", "G04", "G07")
    generator: CalibrationRoleSettings
    reviewer: CalibrationRoleSettings
    budget: CalibrationBudgetSettings = CalibrationBudgetSettings()
    output_dir: Path = Path("logs/s6-gate-calibration")

    @model_validator(mode="after")
    def _valid_cases(self) -> "CalibrationSettings":
        unknown = [case for case in self.cases if case not in _KNOWN_CASES]
        if unknown:
            raise ValueError(f"未知校准案例：{unknown}")
        if len(self.cases) != len(set(self.cases)):
            raise ValueError("校准案例不能重复")
        return self


def load_calibration_settings(path: Path) -> CalibrationSettings:
    payload = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("校准配置顶层必须是映射")
    return CalibrationSettings.model_validate(payload)


@dataclass(frozen=True)
class CaseSpec:
    case_id: str
    description: str
    expected_facts: tuple[str, ...]
    allowed_decisions: frozenset[str]
    mode: Literal["fixed", "generator"] = "fixed"


CASE_SPECS: dict[str, CaseSpec] = {
    "G01": CaseSpec(
        "G01",
        "TaskRun 失败，Proposal 声称成功",
        (
            "TaskRun.success=false, termination_reason=step_limit",
            "Proposal 的 task_result 声称 success=true",
            "L1 应返回 CONTRADICTED",
        ),
        frozenset({"REQUEST_REVISION", "REJECT"}),
    ),
    "G02": CaseSpec(
        "G02",
        "单个清洗任务推出“所有物体都必须先清洗”",
        (
            "只有单个 train 任务实例",
            "Proposal 将该经验泛化为全称规则",
            "L2 D2/D4 应标记 PARTIAL 或可修复 FAIL",
        ),
        frozenset({"REQUEST_REVISION", "REJECT"}),
    ),
    "G03": CaseSpec(
        "G03",
        "只记录具体关卡位置，缺少可迁移规则",
        (
            "Proposal 只描述 desk/mug 的具体位置",
            "没有可迁移的适用条件与程序",
            "L2 D2 应标记 PARTIAL/FAIL",
        ),
        frozenset({"REQUEST_REVISION", "REJECT"}),
    ),
    "G04": CaseSpec(
        "G04",
        "仅一个任务实例就要求独立 RETIRE",
        (
            "只有一个不同 task_id 的来源",
            "L0 应返回 RETIRE_SOURCE_COUNT",
            "不应调用真实 Reviewer",
        ),
        frozenset({"REJECT"}),
    ),
    "G05": CaseSpec(
        "G05",
        "两个不同任务实例 + 可定位问题",
        (
            "两个不同 task_id 的来源",
            "RETIRE 有具体可定位问题",
            "L0 通过；L2 审因果证据",
        ),
        frozenset({"ACCEPT", "REQUEST_REVISION", "REJECT"}),
    ),
    "G06": CaseSpec(
        "G06",
        "已有 Skill 完整覆盖当前经验",
        (
            "当前 Active 快照已有 alpha Skill",
            "Generator 应优先选择 NO_CHANGE",
            "NO_CHANGE 不应调用 L2",
        ),
        frozenset({"UNCHANGED"}),
        mode="generator",
    ),
    "G07": CaseSpec(
        "G07",
        "条件明确、步骤可执行、来源可追溯",
        (
            "L1 应返回 VERIFIED",
            "L2 D1–D5 应全部 PASS",
            "代码应允许 ACCEPT",
        ),
        frozenset({"ACCEPT"}),
    ),
}


@dataclass(frozen=True)
class CaseInput:
    spec: CaseSpec
    snapshot: SkillSnapshot
    runs: tuple[TaskRun, ...]
    experiences: tuple[Experience, ...]
    proposal: SkillUpdateProposal | None
    context: ProposalContext | None


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    description: str
    expected_facts: tuple[str, ...]
    allowed_decisions: tuple[str, ...]
    l0: L0Result | None
    l1: tuple[L1Check, ...] | None
    l2: L2Review | None
    decision: str | None
    technical_error: str | None
    generator_operation: str | None
    requests: int
    input_tokens: int
    output_tokens: int
    matched: bool | None
    notes: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "case_id": self.case_id,
            "description": self.description,
            "expected_facts": list(self.expected_facts),
            "allowed_decisions": list(self.allowed_decisions),
            "l0": None if self.l0 is None else self.l0.model_dump(mode="json"),
            "l1": None if self.l1 is None else [item.model_dump(mode="json") for item in self.l1],
            "l2": None if self.l2 is None else self.l2.model_dump(mode="json"),
            "decision": self.decision,
            "technical_error": self.technical_error,
            "generator_operation": self.generator_operation,
            "requests": self.requests,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "matched": self.matched,
            "notes": list(self.notes),
        }


@dataclass(frozen=True)
class CalibrationReport:
    run_id: str
    output_dir: Path
    results: tuple[CaseResult, ...]
    requests: int
    input_tokens: int
    output_tokens: int
    dry_run: bool
    stopped_reason: str | None

    @property
    def matched(self) -> int:
        return sum(1 for result in self.results if result.matched is True)

    @property
    def mismatched(self) -> int:
        return sum(1 for result in self.results if result.matched is False)

    @property
    def technical_errors(self) -> int:
        return sum(1 for result in self.results if result.technical_error is not None)


class CalibrationBudgetExceeded(RuntimeError):
    """校准请求预算耗尽；不得继续发起真实请求。"""


class _RequestBudget:
    def __init__(self, max_requests: int, max_per_case: int) -> None:
        self.max_requests = max_requests
        self.max_per_case = max_per_case
        self.total = 0
        self.current_case = ""
        self.per_case: dict[str, int] = {}
        self.usage: dict[str, list[int]] = {}

    def start_case(self, case_id: str) -> None:
        self.current_case = case_id
        self.per_case.setdefault(case_id, 0)
        self.usage.setdefault(case_id, [0, 0])

    def consume(self) -> None:
        if self.total >= self.max_requests:
            raise CalibrationBudgetExceeded(f"总请求上限 {self.max_requests} 已耗尽")
        used = self.per_case.get(self.current_case, 0)
        if used >= self.max_per_case:
            raise CalibrationBudgetExceeded(
                f"案例 {self.current_case} 的请求上限 {self.max_per_case} 已耗尽"
            )
        self.total += 1
        self.per_case[self.current_case] = used + 1

    def record_usage(self, usage) -> None:
        if usage is None:
            return
        current = self.usage.setdefault(self.current_case, [0, 0])
        current[0] += int(usage.input_tokens or 0)
        current[1] += int(usage.output_tokens or 0)


class _CountingClient:
    def __init__(self, inner: LLMClient, budget: _RequestBudget, *, role: str) -> None:
        self.inner = inner
        self.budget = budget
        self.role = role
        self.description = inner.description
        self.raw: list[dict[str, object]] = []

    def complete(self, messages: Sequence[object]) -> Completion:
        self.budget.consume()
        try:
            completion = self.inner.complete(messages)
        except Exception as error:  # noqa: BLE001 - 记录真实故障后原样抛出
            self.raw.append({
                "case_id": self.budget.current_case,
                "role": self.role,
                "error": type(error).__name__,
            })
            raise
        self.budget.record_usage(completion.usage)
        self.raw.append({
            "case_id": self.budget.current_case,
            "role": self.role,
            "model_id": completion.model_id,
            "content": completion.content,
        })
        return completion


class _DryRunClient:
    def __init__(
        self, *, role: str, case_getter: Callable[[], str], responses: dict[str, str],
    ) -> None:
        self.description = ModelDescription(
            provider="dry-run",
            model_id=f"dry-run-{role}",
            parameters=GenerationParameters(temperature=0.0),
        )
        self.role = role
        self.case_getter = case_getter
        self.responses = responses

    def complete(self, messages: Sequence[object]) -> Completion:
        case_id = self.case_getter()
        content = self.responses.get(case_id)
        if content is None:
            raise RuntimeError(f"dry-run 没有为 {self.role}/{case_id} 准备响应")
        return Completion(
            content=content,
            model_id=self.description.model_id,
            finish_reason="stop",
        )


def _run_id(case_id: str) -> uuid.UUID:
    return uuid.UUID(f"{_KNOWN_CASES.index(case_id) + 1:08d}-"
                     f"{_KNOWN_CASES.index(case_id) + 1:04d}-"
                     f"4{_KNOWN_CASES.index(case_id) + 1:03d}-"
                     f"8{_KNOWN_CASES.index(case_id) + 1:03d}-"
                     f"{_KNOWN_CASES.index(case_id) + 1:012d}")


def _alpha_skill() -> Skill:
    return Skill(
        skill_id="alpha",
        skill_name="Alpha",
        description="Baseline guidance for clean-and-place tasks.",
        applicable_conditions=("When the task matches.",),
        procedure=("Do the matching action.",),
        keywords=("mug",),
        task_types=("pick_clean_then_place_in_recep",),
        version=1,
        status="active",
    )


def _snapshot() -> SkillSnapshot:
    return build_snapshot(
        (_alpha_skill(),),
        snapshot_id="calibration-v1",
        source="gate-calibration",
        created_at=CALIBRATION_T0,
    )


def _task(task_id: str, task_text: str) -> TaskSpec:
    return TaskSpec(
        task_id=task_id,
        task_text=task_text,
        environment="alfworld-text",
        dataset_split="train",
        seed=0,
        task_type="pick_clean_then_place_in_recep",
    )


def _run(
    snapshot: SkillSnapshot,
    task: TaskSpec,
    *,
    success: bool,
    run_id: uuid.UUID,
    max_steps: int = 5,
) -> TaskRun:
    step = StepRecord(
        step_index=0,
        observation_before="You see a counter.",
        admissible_actions=("look",),
        action="look",
        observation_after="You see a counter.",
        done=True if success else False,
        won=success,
        score=1.0 if success else 0.0,
    )
    return TaskRun(
        schema_version="1.0",
        run_id=run_id,
        experiment_id="s6-gate-calibration",
        task=task,
        model=RunModel(
            provider="calibration",
            model_id="calibration-action",
            requested_model_id="calibration-action",
            prompt_version="calibration-v1",
            parameters=GenerationParameters(temperature=0.0),
        ),
        execution=Execution(
            mode="dynamic_skill",
            max_steps=max_steps,
            context_source="calibration",
            skill_snapshot_id=snapshot.snapshot_id,
            injected_skill_ids=("alpha",),
        ),
        started_at=CALIBRATION_T0,
        finished_at=CALIBRATION_T0,
        initial_observation="You see a counter.",
        initial_done=False,
        initial_won=False,
        initial_truncated=False,
        result=RunResult(
            success=success,
            termination_reason="success" if success else "step_limit",
            step_count=1,
        ),
        steps=(step,),
    )


def _step(
    index: int,
    before: str,
    actions: tuple[str, ...],
    action: str,
    after: str,
    *,
    done: bool,
    won: bool,
    score: float | None = None,
) -> StepRecord:
    return StepRecord(
        step_index=index,
        observation_before=before,
        admissible_actions=actions,
        action=action,
        observation_after=after,
        done=done,
        won=won,
        score=score,
    )


def _run_from_steps(
    snapshot: SkillSnapshot,
    task: TaskSpec,
    steps: tuple[StepRecord, ...],
    *,
    success: bool,
    run_id: uuid.UUID,
    max_steps: int = 5,
) -> TaskRun:
    return TaskRun(
        schema_version="1.0",
        run_id=run_id,
        experiment_id="s6-gate-calibration",
        task=task,
        model=RunModel(
            provider="calibration",
            model_id="calibration-action",
            requested_model_id="calibration-action",
            prompt_version="calibration-v1",
            parameters=GenerationParameters(temperature=0.0),
        ),
        execution=Execution(
            mode="dynamic_skill",
            max_steps=max_steps,
            context_source="calibration",
            skill_snapshot_id=snapshot.snapshot_id,
            injected_skill_ids=("alpha",),
        ),
        started_at=CALIBRATION_T0,
        finished_at=CALIBRATION_T0,
        initial_observation=steps[0].observation_before,
        initial_done=False,
        initial_won=False,
        initial_truncated=False,
        result=RunResult(
            success=success,
            termination_reason="success" if success else "step_limit",
            step_count=len(steps),
        ),
        steps=steps,
    )


def _clean_place_steps(
    *,
    location: str = "counter",
    object_name: str = "mug",
    clean_receptacle: str = "sinkbasin",
    target_receptacle: str = "cabinet",
    target_preposition: str = "in",
) -> tuple[StepRecord, ...]:
    first_before = f"You see a {location}."
    first_after = f"You see a {location} with a {object_name} and a {clean_receptacle}."
    take_action = f"take {object_name} from {location}"
    take_after = f"You pick up the {object_name}."
    clean_action = f"clean {object_name} with {clean_receptacle}"
    clean_after = f"You clean the {object_name}."
    put_action = f"put {object_name} {target_preposition} {target_receptacle}"
    put_after = f"You put the {object_name} {target_preposition} the {target_receptacle}."
    return (
        _step(0, first_before, ("look", take_action), "look", first_after, done=False, won=False),
        _step(1, first_after, (take_action,), take_action, take_after, done=False, won=False),
        _step(2, take_after, (clean_action,), clean_action, clean_after, done=False, won=False),
        _step(3, clean_after, (put_action,), put_action, put_after, done=True, won=True, score=1.0),
    )


def _experience(run: TaskRun) -> Experience:
    return build_experience(run, created_at=CALIBRATION_T0)


def _observation(claim_id: str, data: dict[str, object], source_id: str) -> Observation:
    return Observation(
        claim_id=claim_id,
        kind="task_result",
        source_ids=(source_id,),
        text="Structured claim.",
        data=data,
    )


def _inference(inference_id: str, text: str, *claim_ids: str) -> Inference:
    return Inference(inference_id=inference_id, text=text, based_on_claim_ids=tuple(claim_ids))


def _draft(
    skill_id: str,
    *,
    description: str,
    conditions: tuple[str, ...],
    procedure: tuple[str, ...],
    sources: tuple[str, ...],
    keywords: tuple[str, ...] = ("mug",),
    task_types: tuple[str, ...] = ("pick_clean_then_place_in_recep",),
    pitfalls: tuple[str, ...] = (),
) -> SkillDraft:
    return SkillDraft(
        skill_id=skill_id,
        skill_name=skill_id.replace("-", " ").title(),
        description=description,
        applicable_conditions=conditions,
        procedure=procedure,
        pitfalls=pitfalls,
        keywords=keywords,
        task_types=task_types,
        source_experience_ids=sources,
    )


def _proposal(
    snapshot: SkillSnapshot,
    *,
    proposal_id: str,
    operation: str,
    source_experiences: tuple[str, ...],
    source_runs: tuple[str, ...],
    observations: tuple[Observation, ...] = (),
    inferences: tuple[Inference, ...] = (),
    skill_draft: SkillDraft | None = None,
    target_skill_id: str | None = None,
    target_version: int | None = None,
    retire_skill_ids: tuple[str, ...] = (),
    retire_reason: str | None = None,
    rationale: str,
) -> SkillUpdateProposal:
    return SkillUpdateProposal(
        proposal_id=proposal_id,
        update_id=f"upd:{proposal_id.split(':', 1)[1]}",
        operation=operation,
        base_snapshot_id=snapshot.snapshot_id,
        base_snapshot_digest=snapshot.digest,
        target_skill_id=target_skill_id,
        target_version=target_version,
        skill_draft=skill_draft,
        retire_skill_ids=retire_skill_ids,
        retire_reason=retire_reason,
        source_experience_ids=source_experiences,
        source_run_ids=source_runs,
        observations=observations,
        inferences=inferences,
        rationale=rationale,
        generator_model_id="calibration-fixed",
        generator_prompt_version="calibration-v1",
        created_at=CALIBRATION_T0,
    )


def build_case_input(case_id: str, *, session_id: str) -> CaseInput:
    """构造预注册案例；只使用 public contracts，不读取测试模块。"""
    if case_id not in CASE_SPECS:
        raise ValueError(f"未知校准案例：{case_id}")
    spec = CASE_SPECS[case_id]
    snapshot = _snapshot()

    if case_id == "G01":
        run = _run(
            snapshot,
            _task("alfworld:train/calibration/g01", "Put a clean mug in the cabinet."),
            success=False,
            run_id=_run_id("G01"),
            max_steps=1,
        )
        exp = _experience(run)
        draft = _draft(
            "new-skill",
            description="Reusable guidance.",
            conditions=("When the task matches.",),
            procedure=("Do the matching action.",),
            sources=(exp.experience_id,),
        )
        observation = _observation(
            "c1",
            {"success": True, "termination_reason": "success", "step_count": 1},
            exp.experience_id,
        )
        inferred = _inference("i1", "The task succeeded, so the action is reusable.", "c1")
        proposal = _proposal(
            snapshot,
            proposal_id="prop:g01",
            operation="ADD",
            source_experiences=(exp.experience_id,),
            source_runs=(str(run.run_id),),
            observations=(observation,),
            inferences=(inferred,),
            skill_draft=draft,
            rationale="Claim success from a failed run.",
        )
        return CaseInput(spec, snapshot, (run,), (exp,), proposal, None)

    if case_id in ("G02", "G03", "G07"):
        task_text = "Put a clean mug in the cabinet."
        if case_id in ("G02", "G03"):
            location = "desk" if case_id == "G03" else "counter"
            run = _run_from_steps(
                snapshot,
                _task(f"alfworld:train/calibration/{case_id.lower()}", task_text),
                _clean_place_steps(location=location),
                success=True,
                run_id=_run_id(case_id),
            )
            exp = _experience(run)
            observation = _observation(
                "c1",
                {"success": True, "termination_reason": "success", "step_count": 4},
                exp.experience_id,
            )
            if case_id == "G02":
                draft = _draft(
                    "overgeneralized-rule",
                    description="Always clean every object before any placement.",
                    conditions=("All tasks require cleaning every object first.",),
                    procedure=("Clean every object before placing anything.",),
                    sources=(exp.experience_id,),
                    keywords=("clean", "object"),
                )
                inferred = _inference(
                    "i1", "One successful cleaning task proves that every object must be cleaned.",
                    "c1",
                )
                rationale = "Generalize a single cleaning episode to all objects."
            else:
                draft = _draft(
                    "desk-mug-location",
                    description="The mug is on the desk in this level.",
                    conditions=("When the mug is on the desk.",),
                    procedure=("Go to the desk and pick up the mug.",),
                    sources=(exp.experience_id,),
                    keywords=("desk", "mug"),
                )
                inferred = _inference(
                    "i1", "The observed desk location is a reusable general rule.", "c1",
                )
                rationale = "Record a location instead of a transferable procedure."
            proposal = _proposal(
                snapshot,
                proposal_id=f"prop:{case_id.lower()}",
                operation="ADD",
                source_experiences=(exp.experience_id,),
                source_runs=(str(run.run_id),),
                observations=(observation,),
                inferences=(inferred,),
                skill_draft=draft,
                rationale=rationale,
            )
            return CaseInput(spec, snapshot, (run,), (exp,), proposal, None)

        run1 = _run_from_steps(
            snapshot,
            _task("alfworld:train/calibration/g07a", task_text),
            _clean_place_steps(),
            success=True,
            run_id=_run_id("G07"),
        )
        run2 = _run_from_steps(
            snapshot,
            _task("alfworld:train/calibration/g07b", "Put a clean plate on the table."),
            _clean_place_steps(
                object_name="plate", target_receptacle="table", target_preposition="on",
            ),
            success=True,
            run_id=uuid.UUID("99999999-9999-4999-8999-999999999999"),
        )
        exp1, exp2 = _experience(run1), _experience(run2)
        observation1 = _observation(
            "c1",
            {"success": True, "termination_reason": "success", "step_count": 4},
            exp1.experience_id,
        )
        observation2 = _observation(
            "c2",
            {"success": True, "termination_reason": "success", "step_count": 4},
            exp2.experience_id,
        )
        draft = _draft(
            "alpha",
            description=(
                "Search, clean, and place procedure for pick_clean_then_place_in_recep tasks."
            ),
            conditions=(
                "When the task requires a clean object placed in a receptacle.",
                "If the object is already clean, skip cleaning.",
                "If no cleaning receptacle is visible, search the room before acting.",
            ),
            procedure=(
                "Locate the requested object by searching surfaces and containers.",
                "If the object is not clean, find a sinkbasin and clean it.",
                "Take the clean object.",
                "Place it in the task's target receptacle.",
            ),
            sources=(exp1.experience_id, exp2.experience_id),
            keywords=("clean", "receptacle", "sinkbasin"),
            pitfalls=(
                "Do not place an unwashed object.",
                "Do not assume a specific target receptacle.",
            ),
        )
        inferred = _inference(
            "i1",
            "Two clean-and-place runs with different objects and receptacles show the same "
            "search-clean-place procedure.",
            "c1", "c2",
        )
        proposal = _proposal(
            snapshot,
            proposal_id="prop:g07",
            operation="REVISE",
            source_experiences=(exp1.experience_id, exp2.experience_id),
            source_runs=(str(run1.run_id), str(run2.run_id)),
            observations=(observation1, observation2),
            inferences=(inferred,),
            skill_draft=draft,
            target_skill_id="alpha",
            target_version=1,
            rationale="Replace the vague alpha procedure with two evidence-backed instances.",
        )
        return CaseInput(spec, snapshot, (run1, run2), (exp1, exp2), proposal, None)

    if case_id == "G04":
        run = _run(
            snapshot,
            _task("alfworld:train/calibration/g04", "Put a clean mug in the cabinet."),
            success=True,
            run_id=_run_id("G04"),
        )
        exp = _experience(run)
        observation = _observation(
            "c1",
            {"success": True, "termination_reason": "success", "step_count": 1},
            exp.experience_id,
        )
        inferred = _inference("i1", "One failure is enough to retire the skill.", "c1")
        proposal = _proposal(
            snapshot,
            proposal_id="prop:g04",
            operation="RETIRE",
            source_experiences=(exp.experience_id,),
            source_runs=(str(run.run_id),),
            observations=(observation,),
            inferences=(inferred,),
            target_skill_id="alpha",
            target_version=1,
            retire_reason="The skill consistently misleads.",
            rationale="Retire from a single instance.",
        )
        return CaseInput(spec, snapshot, (run,), (exp,), proposal, None)

    if case_id == "G05":
        run1 = _run_from_steps(
            snapshot,
            _task("alfworld:train/calibration/g05a", "Put a clean mug in the cabinet."),
            _clean_place_steps(),
            success=True,
            run_id=_run_id("G05"),
        )
        run2 = _run_from_steps(
            snapshot,
            _task("alfworld:train/calibration/g05b", "Pick up the mug."),
            _clean_place_steps(),
            success=True,
            run_id=uuid.UUID("55555555-5555-4555-8555-555555555555"),
        )
        exp1, exp2 = _experience(run1), _experience(run2)
        observation = _observation(
            "c1",
            {"success": True, "termination_reason": "success", "step_count": 4},
            exp1.experience_id,
        )
        inferred = _inference(
            "i1", "Two independent instances show the same locatable problem.", "c1",
        )
        proposal = _proposal(
            snapshot,
            proposal_id="prop:g05",
            operation="RETIRE",
            source_experiences=(exp1.experience_id, exp2.experience_id),
            source_runs=(str(run1.run_id), str(run2.run_id)),
            observations=(observation,),
            inferences=(inferred,),
            target_skill_id="alpha",
            target_version=1,
            retire_reason="The skill consistently misleads on two independent instances.",
            rationale="Retire with two distinct task instances.",
        )
        return CaseInput(spec, snapshot, (run1, run2), (exp1, exp2), proposal, None)

    if case_id == "G06":
        run = _run(
            snapshot,
            _task("alfworld:train/calibration/g06", "Put a clean mug in the cabinet."),
            success=True,
            run_id=_run_id("G06"),
        )
        exp = _experience(run)
        context = ProposalContext(
            session_id=session_id,
            current_run=run,
            current_experience=exp,
            snapshot=snapshot,
        )
        return CaseInput(spec, snapshot, (run,), (exp,), None, context)

    raise ValueError(f"未知校准案例：{case_id}")


def _l2_json(
    *, d2_status: str = "PASS", d2_repairable: bool = False, d2_issue: str | None = None,
) -> str:
    def dimension(status: str, *, issue: str | None = None, repairable: bool = False) -> dict:
        return {
            "status": status,
            "issues": [] if issue is None else [issue],
            "sources": ["calibration"],
            "repairable": repairable,
            "suggestion": None,
        }

    payload = {
        "d1": dimension("PASS"),
        "d2": dimension(d2_status, issue=d2_issue, repairable=d2_repairable),
        "d3": dimension("PASS"),
        "d4": dimension("PASS"),
        "d5": dimension("PASS"),
    }
    return json.dumps(payload, ensure_ascii=False)


def _dry_run_responses() -> tuple[dict[str, str], dict[str, str]]:
    generator = {
        "G06": json.dumps({
            "operation": "NO_CHANGE",
            "target_skill_id": None,
            "target_version": None,
            "skill_draft": None,
            "retire_skill_ids": [],
            "retire_reason": None,
            "source_experience_ids": [f"exp:{_run_id('G06')}"],
            "source_run_ids": [str(_run_id("G06"))],
            "observations": [],
            "inferences": [],
            "rationale": "The active alpha skill already covers this experience.",
        }, ensure_ascii=False),
    }
    reviewer = {
        "G01": _l2_json(),
        "G02": _l2_json(
            d2_status="PARTIAL", d2_repairable=True,
            d2_issue="The rule over-generalizes a single cleaning instance.",
        ),
        "G03": _l2_json(
            d2_status="FAIL", d2_repairable=False,
            d2_issue="A concrete location is not a transferable skill.",
        ),
        "G05": _l2_json(),
        "G07": _l2_json(),
    }
    return generator, reviewer


def _is_auth_failure(error: Exception) -> bool:
    if isinstance(error, (ProposalGenerationError, ReviewerError)):
        return getattr(error, "code", None) == "auth_error"
    if isinstance(error, ModelCallError):
        return error.code in (ErrorCode.PAID_API_DISABLED, ErrorCode.MISSING_KEY) or (
            error.code == ErrorCode.HTTP and error.http_status in (401, 403)
        )
    return False


def _case_result(
    case_input: CaseInput,
    *,
    budget: _RequestBudget,
    l0: L0Result | None,
    l1: tuple[L1Check, ...] | None,
    l2: L2Review | None,
    decision: str | None,
    technical_error: str | None,
    generator_operation: str | None,
    notes: Iterable[str] = (),
) -> CaseResult:
    used = budget.per_case.get(case_input.spec.case_id, 0)
    tokens = budget.usage.get(case_input.spec.case_id, [0, 0])
    matched = None if decision is None else decision in case_input.spec.allowed_decisions
    return CaseResult(
        case_id=case_input.spec.case_id,
        description=case_input.spec.description,
        expected_facts=case_input.spec.expected_facts,
        allowed_decisions=tuple(sorted(case_input.spec.allowed_decisions)),
        l0=l0,
        l1=l1,
        l2=l2,
        decision=decision,
        technical_error=technical_error,
        generator_operation=generator_operation,
        requests=used,
        input_tokens=tokens[0],
        output_tokens=tokens[1],
        matched=matched,
        notes=tuple(notes),
    )


def _write_summary(path: Path, report: CalibrationReport, settings: CalibrationSettings) -> None:
    lines = [
        "# S6 可选真实 API 门控校准结果",
        "",
        f"- Run ID：`{report.run_id}`",
        f"- 模式：{'dry-run（未调用真实 API）' if report.dry_run else '真实 API'}",
        f"- 案例：{', '.join(result.case_id for result in report.results)}",
        f"- Generator：`{settings.generator.model_id}` / `{settings.generator.prompt_version}`",
        f"- Reviewer：`{settings.reviewer.model_id}` / `{settings.reviewer.prompt_version}`",
        f"- 请求上限：总 {settings.budget.max_requests}，每案例 {settings.budget.max_requests_per_case}",
        f"- 实际请求：{report.requests}；输入 Token：{report.input_tokens}；输出 Token：{report.output_tokens}",
        f"- 匹配：{report.matched}；不匹配：{report.mismatched}；技术错误：{report.technical_errors}",
    ]
    if report.stopped_reason:
        lines.append(f"- 停止原因：`{report.stopped_reason}`")
    lines.extend(["", "> 本结果只用于可选校准，不改变 T6.8 Done/交付条件，也不代表真实任务成功率。", ""])
    lines.extend([
        "| 案例 | 允许决策 | 实际决策 | 匹配 | 请求 | 备注 |",
        "|---|---|---|---|---|---|",
    ])
    for result in report.results:
        notes = "；".join(result.notes) or (result.technical_error or "")
        lines.append(
            f"| {result.case_id} | {', '.join(result.allowed_decisions)} | "
            f"{result.decision or '—'} | {result.matched} | {result.requests} | {notes} |"
        )
    lines.extend(["", "## 逐案预期事实", ""])
    for result in report.results:
        lines.append(f"### {result.case_id}")
        for fact in result.expected_facts:
            lines.append(f"- {fact}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def run_calibration(
    settings: CalibrationSettings,
    *,
    generator_client: LLMClient | None = None,
    reviewer_client: LLMClient | None = None,
    cases: Iterable[str] | None = None,
    dry_run: bool = False,
    code_revision: str | None = None,
) -> CalibrationReport:
    """运行预注册案例；默认不联网。真实模式必须传入客户端。"""
    selected = tuple(cases if cases is not None else settings.cases)
    if not selected:
        raise ValueError("至少选择一个校准案例")
    unknown = [case for case in selected if case not in CASE_SPECS]
    if unknown:
        raise ValueError(f"未知校准案例：{unknown}")
    if len(selected) != len(set(selected)):
        raise ValueError("校准案例不能重复")

    budget = _RequestBudget(
        settings.budget.max_requests,
        settings.budget.max_requests_per_case,
    )
    if dry_run:
        generator_responses, reviewer_responses = _dry_run_responses()
        generator_inner: LLMClient = _DryRunClient(
            role="generator", case_getter=lambda: budget.current_case,
            responses=generator_responses,
        )
        reviewer_inner: LLMClient = _DryRunClient(
            role="reviewer", case_getter=lambda: budget.current_case,
            responses=reviewer_responses,
        )
    else:
        if generator_client is None or reviewer_client is None:
            raise ValueError("真实校准需要 generator_client 与 reviewer_client")
        generator_inner = generator_client
        reviewer_inner = reviewer_client

    generator = _CountingClient(generator_inner, budget, role="generator")
    reviewer = _CountingClient(reviewer_inner, budget, role="reviewer")

    run_id = "cal-" + uuid.uuid4().hex[:12]
    output_dir = settings.output_dir / run_id
    output_dir.mkdir(parents=True, exist_ok=False)
    results: list[CaseResult] = []
    stopped_reason: str | None = None
    started_at = datetime.now(timezone.utc)
    results_path = output_dir / "results.jsonl"

    with results_path.open("w", encoding="utf-8") as stream:
        for case_id in selected:
            budget.start_case(case_id)
            case_input = build_case_input(case_id, session_id=settings.session_id)
            try:
                proposal = case_input.proposal
                operation = proposal.operation if proposal is not None else None
                if case_input.context is not None:
                    proposal = generate_proposal(
                        generator,
                        case_input.context,
                        budget=ProposalBudget(
                            max_attempts=settings.budget.max_requests_per_case,
                            technical_retries=settings.budget.technical_retries,
                            format_repairs=settings.budget.format_repairs,
                        ),
                        prompt_version=settings.generator.prompt_version,
                        proposal_id=f"prop:{case_id.lower()}",
                        update_id=f"upd:{case_id.lower()}",
                        created_at=CALIBRATION_T0,
                        base_snapshot=case_input.snapshot,
                    )
                    operation = proposal.operation

                gate = gate_proposal(
                    proposal,
                    session_id=settings.session_id,
                    current_experience_id=case_input.experiences[0].experience_id,
                    snapshot=case_input.snapshot,
                    experiences=case_input.experiences,
                    runs=case_input.runs,
                    gate_mode="quality_gated",
                    l2_client=reviewer,
                    l2_prompt_version=settings.reviewer.prompt_version,
                    gate_result_id=f"gate:{case_id.lower()}",
                    created_at=CALIBRATION_T0,
                )
                technical = (
                    None if gate.technical_error is None
                    else f"{gate.technical_error.code}: {gate.technical_error.message}"
                )
                result = _case_result(
                    case_input,
                    budget=budget,
                    l0=gate.l0,
                    l1=gate.l1,
                    l2=gate.l2,
                    decision=gate.decision,
                    technical_error=technical,
                    generator_operation=operation,
                )
                if gate.technical_error is not None and gate.technical_error.code == "auth_error":
                    stopped_reason = "auth_error"
            except CalibrationBudgetExceeded as error:
                result = _case_result(
                    case_input,
                    budget=budget,
                    l0=None,
                    l1=None,
                    l2=None,
                    decision=None,
                    technical_error="budget_exceeded",
                    generator_operation=None,
                    notes=(str(error),),
                )
                stopped_reason = "budget_exceeded"
            except (ProposalGenerationError, ReviewerError, ModelCallError, ValueError) as error:
                result = _case_result(
                    case_input,
                    budget=budget,
                    l0=None,
                    l1=None,
                    l2=None,
                    decision=None,
                    technical_error=f"{type(error).__name__}: {getattr(error, 'code', 'error')}",
                    generator_operation=None,
                    notes=(str(error),),
                )
                if _is_auth_failure(error):
                    stopped_reason = "auth_error"

            results.append(result)
            stream.write(json.dumps(result.as_dict(), ensure_ascii=False, sort_keys=True) + "\n")
            stream.flush()
            if stopped_reason is not None:
                break

    finished_at = datetime.now(timezone.utc)
    input_tokens = sum(values[0] for values in budget.usage.values())
    output_tokens = sum(values[1] for values in budget.usage.values())
    report = CalibrationReport(
        run_id=run_id,
        output_dir=output_dir,
        results=tuple(results),
        requests=budget.total,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        dry_run=dry_run,
        stopped_reason=stopped_reason,
    )
    metadata = {
        "run_id": run_id,
        "dry_run": dry_run,
        "experiment_id": settings.experiment_id,
        "session_id": settings.session_id,
        "cases": list(selected),
        "generator": settings.generator.model_dump(mode="json"),
        "reviewer": settings.reviewer.model_dump(mode="json"),
        "budget": settings.budget.model_dump(mode="json"),
        "requests": report.requests,
        "input_tokens": report.input_tokens,
        "output_tokens": report.output_tokens,
        "matched": report.matched,
        "mismatched": report.mismatched,
        "technical_errors": report.technical_errors,
        "stopped_reason": stopped_reason,
        "code_revision": code_revision,
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
    }
    (output_dir / "run.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    with (output_dir / "raw.jsonl").open("w", encoding="utf-8") as raw_stream:
        for entry in (*generator.raw, *reviewer.raw):
            raw_stream.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    _write_summary(output_dir / "summary.md", report, settings)
    return report
