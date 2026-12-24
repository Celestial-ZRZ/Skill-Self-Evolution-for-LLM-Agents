"""Public execution records. Consumers need Pydantic, independently of ALFWorld."""

# 创新点 1（见 reports/s8/技术创新报告.md 第 4.6 节）：分层执行事实与经验证据链。
# TaskSpec / StepRecord / TaskRun 只记录可核验的原始执行事实；
# 下游 Experience 与 Skill 通过稳定 task_id、run_id 与快照溯源回这些事实。

from datetime import datetime, timezone
from typing import Annotated, Literal, Self

from pydantic import (
    UUID4, AwareDatetime, BaseModel, ConfigDict, Field, NonNegativeInt, PositiveFloat,
    PositiveInt, StringConstraints, model_validator,
)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, allow_inf_nan=False)


NonEmptyText = Annotated[str, StringConstraints(min_length=1)]
DatasetSplit = Literal["train", "validation", "test"]


class TaskSpec(Record):
    task_id: NonEmptyText
    task_text: NonEmptyText
    environment: NonEmptyText
    dataset_split: DatasetSplit
    seed: int | None = None
    game_id: NonEmptyText | None = None
    task_type: NonEmptyText | None = None


class GenerationParameters(Record):
    temperature: Annotated[float, Field(ge=0, le=2)] | None = None
    thinking: Literal["enabled", "disabled"] | None = None
    max_tokens: PositiveInt | None = None
    timeout_seconds: PositiveFloat | None = None


class ModelDescription(Record):
    provider: NonEmptyText
    model_id: NonEmptyText
    parameters: GenerationParameters


class TokenUsage(Record):
    input_tokens: NonNegativeInt | None = None
    output_tokens: NonNegativeInt | None = None


SkillMode = Literal["static_skill", "dynamic_skill"]
FailureReason = Literal["invalid_output", "invalid_action", "model_error", "environment_error", "interrupted"]
TerminationReason = Literal["success", "environment_failure", "step_limit"] | FailureReason


class InjectedContext(Record):
    content: NonEmptyText
    source: NonEmptyText
    skill_snapshot_id: NonEmptyText
    skill_ids: tuple[NonEmptyText, ...]
    mode: SkillMode = "static_skill"
    matched_task_types: tuple[NonEmptyText, ...] = ()


class Execution(Record):
    mode: Literal["no_skill"] | SkillMode
    max_steps: PositiveInt
    context_source: NonEmptyText | None
    skill_snapshot_id: NonEmptyText | None
    injected_skill_ids: tuple[NonEmptyText, ...]

    @model_validator(mode="after")
    def check_source(self) -> Self:
        if self.mode == "no_skill":
            if self.context_source or self.skill_snapshot_id or self.injected_skill_ids:
                raise ValueError("A no_skill run must have empty context metadata")
        elif not self.context_source or not self.skill_snapshot_id:
            raise ValueError("Injected context requires its source and snapshot")
        return self


class RunModel(ModelDescription):
    requested_model_id: NonEmptyText
    prompt_version: NonEmptyText


class RunError(Record):
    category: FailureReason
    code: NonEmptyText
    http_status: Annotated[int, Field(ge=100, le=599)] | None = None


class StepRecord(Record):
    step_index: NonNegativeInt
    observation_before: NonEmptyText
    admissible_actions: tuple[NonEmptyText, ...]
    action: NonEmptyText | None
    observation_after: NonEmptyText | None
    done: bool | None
    won: bool | None
    truncated: bool | None = None
    score: float | None = None
    attempted_action: NonEmptyText | None = None
    response_model_id: NonEmptyText | None = None
    finish_reason: NonEmptyText | None = None
    usage: TokenUsage | None = None
    error: RunError | None = None

    @model_validator(mode="after")
    def check_feedback(self) -> Self:
        if self.attempted_action is not None:
            if not self.error or self.error.code != "step_failed" or self.attempted_action not in self.admissible_actions:
                raise ValueError("Only an unconfirmed dispatch may carry attempted_action")
        if self.error is not None:
            returned = (self.action, self.observation_after, self.done, self.won, self.truncated, self.score)
            if any(value is not None for value in returned):
                raise ValueError("A failed decision without feedback cannot claim an executed action")
        elif self.action not in self.admissible_actions or None in (self.observation_after, self.done, self.won):
            raise ValueError("An executed action requires its legal command and actual feedback")
        if self.won and not self.done or self.truncated and (not self.done or self.won):
            raise ValueError("Inconsistent environment termination flags")
        return self


class RunResult(Record):
    success: bool
    termination_reason: TerminationReason
    step_count: NonNegativeInt
    error: RunError | None = None


def total_usage(steps: tuple[StepRecord, ...]) -> TokenUsage | None:
    calls = [s.usage for s in steps if not (s.error and s.error.code == "no_admissible_actions")]
    if not any(usage is not None for usage in calls):
        return None

    def total(field: str) -> int | None:
        counts = [getattr(usage, field, None) for usage in calls]
        return sum(counts) if None not in counts else None

    return TokenUsage(input_tokens=total("input_tokens"), output_tokens=total("output_tokens"))


class RunTrace(Record):
    schema_version: Literal["1.0"]
    run_id: UUID4
    experiment_id: NonEmptyText
    task: TaskSpec
    model: RunModel
    execution: Execution
    started_at: AwareDatetime
    environment_version: str | None = None
    code_revision: Annotated[str, Field(pattern=r"^[0-9a-f]{7,64}$")] | None = None
    initial_observation: NonEmptyText | None = None
    initial_done: bool | None = None
    initial_won: bool | None = None
    initial_truncated: bool | None = None
    steps: tuple[StepRecord, ...] = ()


class TaskRun(RunTrace):
    finished_at: AwareDatetime
    result: RunResult
    usage: TokenUsage | None = None
    cleanup_error: RunError | None = None

    @classmethod
    def finish(cls, trace: RunTrace, reason: TerminationReason, error: RunError | None = None) -> Self:
        result = RunResult(success=reason == "success", termination_reason=reason,
                           step_count=len(trace.steps), error=error)
        usage = None if reason == "interrupted" else total_usage(trace.steps)
        return cls(**trace.model_dump(), finished_at=datetime.now(timezone.utc), usage=usage, result=result)

    @model_validator(mode="after")
    def validate_trajectory(self) -> Self:
        if self.result.step_count != len(self.steps) or len(self.steps) > self.execution.max_steps:
            raise ValueError("Decision count differs from trajectory or exceeds its budget")
        reason = self.result.termination_reason
        if self.usage != (None if reason == "interrupted" else total_usage(self.steps)):
            raise ValueError("Run usage differs from reported step usage")
        observation, terminal, won = self.initial_observation, self.initial_done, self.initial_won
        if (observation is None) != (terminal is None) or (terminal is None) != (won is None):
            raise ValueError("Inconsistent initial environment feedback")
        if observation is None and self.initial_truncated is not None:
            raise ValueError("A truncation flag requires an initial observation")
        if (won and not terminal) or (self.initial_truncated and (not terminal or won)):
            raise ValueError("Inconsistent initial termination flags")
        for index, step in enumerate(self.steps):
            if terminal or step.step_index != index or step.observation_before != observation:
                raise ValueError("Discontinuous trajectory")
            observation, terminal, won = step.observation_after, step.done, step.won
        if self.result.success != (won is True) or self.result.success != (reason == "success"):
            raise ValueError("Success requires a witnessed win")
        if self.steps and self.steps[-1].error != self.result.error:
            # An interruption may occur between two recorded decisions.
            if self.steps[-1].error is not None or reason != "interrupted":
                raise ValueError("Final step and run diagnostics disagree")
        if self.result.error:
            if reason != self.result.error.category:
                raise ValueError("Termination reason differs from the reported error")
        elif reason not in ("success", "environment_failure", "step_limit"):
            raise ValueError("An execution error requires diagnostics")
        truncated = self.steps[-1].truncated if self.steps else self.initial_truncated
        if reason == "environment_failure" and (not terminal or truncated):
            raise ValueError("Environment failure requires terminal feedback")
        if reason == "step_limit" and not truncated and (terminal or len(self.steps) < self.execution.max_steps):
            raise ValueError("Step limit requires a reached runner or native limit")
        return self
