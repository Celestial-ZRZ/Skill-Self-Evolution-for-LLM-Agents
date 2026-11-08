"""S5 测试共用的构造器：只用 Mock/假环境，不依赖 ALFWorld。"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from skillevo.contracts import (
    Execution,
    GenerationParameters,
    ModelDescription,
    RunModel,
    RunError,
    RunResult,
    StepRecord,
    TaskRun,
    TaskSpec,
)
from skillevo.environment import Observation
from skillevo.llm import Completion, LLMClient

T0 = datetime(2026, 11, 9, tzinfo=timezone.utc)
RUN_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")


def make_task(**overrides) -> TaskSpec:
    fields = dict(
        task_id="alfworld:train/sample/1",
        task_text="Put a clean mug in the cabinet.",
        environment="alfworld-text",
        dataset_split="train",
        seed=0,
        task_type="pick_clean_then_place_in_recep",
    )
    fields.update(overrides)
    return TaskSpec(**fields)


def make_run(
    *,
    run_id: uuid.UUID | None = None,
    success: bool = True,
    termination_reason: str = "success",
    steps: tuple[StepRecord, ...] = (),
    mode: str = "no_skill",
    **task_overrides,
) -> TaskRun:
    if success and not steps:
        steps = (step(0, "look", done=True, won=True),)
    task = make_task(**task_overrides)
    return TaskRun(
        schema_version="1.0",
        run_id=run_id or RUN_ID,
        experiment_id="s5-test",
        task=task,
        model=RunModel(
            provider="mock",
            model_id="mock",
            requested_model_id="mock",
            prompt_version="s4-actions-json-v1",
            parameters=GenerationParameters(),
        ),
        execution=Execution(
            mode=mode,
            max_steps=5,
            context_source=None,
            skill_snapshot_id=None,
            injected_skill_ids=(),
        ),
        started_at=T0,
        finished_at=T0,
        initial_observation="You see a counter.",
        initial_done=False,
        initial_won=False,
        initial_truncated=False,
        result=RunResult(
            success=success,
            termination_reason=termination_reason,
            step_count=len(steps),
            error=(
                RunError(category=termination_reason, code="unit_fixture")
                if termination_reason in _ERROR_REASONS
                else None
            ),
        ),
        steps=steps,
    )


_ERROR_REASONS = frozenset({"invalid_output", "invalid_action", "model_error", "environment_error", "interrupted"})


def step(index: int, action: str | None, *, done: bool = False, won: bool = False) -> StepRecord:
    return StepRecord(
        step_index=index,
        observation_before="You see a counter.",
        admissible_actions=("look", "take mug"),
        action=action,
        observation_after="You see a counter." if action else None,
        done=done,
        won=won,
    )


class TerminalEnvironment:
    """第一步后即成功的确定性环境。"""

    def __init__(self) -> None:
        self.actions: list[str] = []

    def reset(self, task: TaskSpec) -> Observation:
        return Observation(
            text="You see a mug on the counter.",
            admissible_actions=("look", "take mug"),
            done=False,
            won=False,
            truncated=False,
        )

    def step(self, action: str) -> Observation:
        self.actions.append(action)
        return Observation(
            text="You put the mug in the cabinet.",
            admissible_actions=("look",),
            done=True,
            won=True,
            truncated=False,
        )

    def close(self) -> None:
        return None


class RecordingClient(LLMClient):
    """记录每步提示，并固定返回一个合法动作。"""

    def __init__(self, reply: str = '{"action":"look"}') -> None:
        self.reply = reply
        self.calls: list[list[object]] = []

    description = ModelDescription(provider="mock", model_id="mock", parameters=GenerationParameters())

    def complete(self, messages) -> Completion:
        self.calls.append(list(messages))
        return Completion(content=self.reply, model_id="mock", finish_reason="stop")

    @property
    def prompts(self) -> list[str]:
        return ["\n".join(message.content for message in call) for call in self.calls]
