"""Public execution records. Consumers need Pydantic, independently of ALFWorld."""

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
        if self.error is not None:
            returned = (self.action, self.observation_after, self.done, self.won, self.truncated, self.score)
            if any(value is not None for value in returned):
                raise ValueError("A failed decision without feedback cannot claim an executed action")
            if self.attempted_action is not None and self.attempted_action not in self.admissible_actions:
                raise ValueError("Only admissible actions can be dispatched")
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
    steps: tuple[StepRecord, ...] = ()


class TaskRun(RunTrace):
    finished_at: AwareDatetime
    result: RunResult
    usage: TokenUsage | None = None
    cleanup_error: RunError | None = None

    @model_validator(mode="after")
    def validate_trajectory(self) -> Self:
        if self.result.step_count != len(self.steps) or len(self.steps) > self.execution.max_steps:
            raise ValueError("Decision count differs from trajectory or exceeds its budget")
        observation, terminal, won = self.initial_observation, self.initial_done, self.initial_won
        if (observation is None) != (terminal is None) or (terminal is None) != (won is None) or won and not terminal:
            raise ValueError("Inconsistent initial environment feedback")
        for index, step in enumerate(self.steps):
            if terminal or step.step_index != index or step.observation_before != observation:
                raise ValueError("Discontinuous trajectory")
            observation, terminal, won = step.observation_after, step.done, step.won
        reason = self.result.termination_reason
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
        if reason == "environment_failure" and not terminal:
            raise ValueError("Environment failure requires terminal feedback")
        if reason == "step_limit" and len(self.steps) < self.execution.max_steps:
            if not self.steps or not self.steps[-1].truncated:
                raise ValueError("Step limit requires a reached runner or native limit")
        return self
