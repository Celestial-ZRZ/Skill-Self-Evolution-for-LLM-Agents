"""A single-task decision loop. All success signals come from the environment."""

import json
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Literal, get_args
from uuid import uuid4

from skillevo.contracts import (
    Execution, FailureReason, InjectedContext, NonEmptyText, Record, RunError, RunModel,
    RunTrace, StepRecord, TaskRun, TaskSpec,
)
from skillevo.environment import Observation, TaskEnvironment
from skillevo.execution_guidance import execution_guidance
from skillevo.llm import Completion, LLMClient, Message, ModelCallError


ActionPromptVersion = Literal["s4-actions-json-v1", "s7-actions-skill-guidance-v2"]
PROMPT_VERSION: ActionPromptVersion = "s4-actions-json-v1"
GUIDED_PROMPT_VERSION: ActionPromptVersion = "s7-actions-skill-guidance-v2"
SYSTEM = (
    'Choose exactly one command from admissible_actions to complete the task. '
    'Return only a JSON object of the form {"action":"<exact command>"}.'
)
GUIDED_SYSTEM = SYSTEM + (
    " Check the skill against execution_guidance and the latest feedback. Prefer the suggested action "
    "when it still fits the goal. Only the environment can confirm success."
)


class ActionReply(Record):
    action: NonEmptyText


def unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def decision_messages(trace: RunTrace, state: Observation, context: InjectedContext | None) -> tuple[Message, ...]:
    system = SYSTEM
    payload = {
        "task": trace.task.task_text,
        "initial_observation": trace.initial_observation,
        "observation": state.text,
        "admissible_actions": state.admissible_actions,
        "history": [{"action": step.action, "feedback": step.observation_after} for step in trace.steps],
    }
    if context is not None:
        payload["additional_context"] = context.content
        if trace.model.prompt_version == GUIDED_PROMPT_VERSION:
            guidance = execution_guidance(trace, state, context)
            if guidance:
                payload["execution_guidance"] = guidance
                system = GUIDED_SYSTEM
    return Message(role="system", content=system), Message(
        role="user", content=json.dumps(payload, ensure_ascii=False),
    )


class AgentLoop:
    def __init__(self, environment: TaskEnvironment, client: LLMClient, *, max_steps: int,
                 experiment_id: str = "s4-debug", environment_version: str | None = None,
                 code_revision: str | None = None, action_prompt_version: ActionPromptVersion = PROMPT_VERSION):
        if action_prompt_version not in get_args(ActionPromptVersion):
            raise ValueError("Unsupported action prompt version")
        self.action_prompt_version = action_prompt_version
        self.environment = environment
        self.client = client
        self.max_steps = max_steps
        self.experiment_id = experiment_id
        self.environment_version = environment_version
        self.code_revision = code_revision

    def run_task(
        self, task: TaskSpec, context: InjectedContext | None = None, *,
        on_checkpoint: Callable[[RunTrace], None] | None = None,
    ) -> TaskRun:
        info = self.client.description
        trace = RunTrace(
            schema_version="1.0", run_id=uuid4(), experiment_id=self.experiment_id, task=task,
            model=RunModel(**info.model_dump(), requested_model_id=info.model_id,
                           prompt_version=self.action_prompt_version),
            execution=Execution(mode=context.mode if context else "no_skill", max_steps=self.max_steps,
                                context_source=context.source if context else None,
                                skill_snapshot_id=context.skill_snapshot_id if context else None,
                                injected_skill_ids=context.skill_ids if context else ()),
            started_at=datetime.now(timezone.utc), environment_version=self.environment_version,
            code_revision=self.code_revision,
        )
        cleanup_error = None
        try:
            if on_checkpoint:
                on_checkpoint(trace)
            run = self._execute(trace, context, on_checkpoint)
            if on_checkpoint:
                on_checkpoint(run)
        finally:
            try:
                self.environment.close()
            except Exception:
                cleanup_error = RunError(category="environment_error", code="close_failed")
        if cleanup_error is not None:
            run = run.model_copy(update={"cleanup_error": cleanup_error})
            if on_checkpoint:
                on_checkpoint(run)
        return run

    def _execute(
        self, trace: RunTrace, context: InjectedContext | None,
        on_checkpoint: Callable[[RunTrace], None] | None,
    ) -> TaskRun:
        try:
            state = self.environment.reset(trace.task)
        except Exception:
            error = RunError(category="environment_error", code="reset_failed")
            return TaskRun.finish(trace, error.category, error)
        trace = trace.model_copy(update={
            "initial_observation": state.text, "initial_done": state.done, "initial_won": state.won,
            "initial_truncated": state.truncated,
        })
        while True:
            if state.won:
                return TaskRun.finish(trace, "success")
            if state.done:
                return TaskRun.finish(trace, "step_limit" if state.truncated else "environment_failure")
            if len(trace.steps) >= self.max_steps:
                return TaskRun.finish(trace, "step_limit")

            if on_checkpoint:
                on_checkpoint(trace)
            step, next_state = self._step(trace, state, context)
            model = trace.model
            if step.response_model_id is not None:
                model = model.model_copy(update={"model_id": step.response_model_id})
            trace = trace.model_copy(update={"steps": (*trace.steps, step), "model": model})
            if step.error is not None:
                return TaskRun.finish(trace, step.error.category, step.error)
            assert next_state is not None
            state = next_state

    def _step(
        self, trace: RunTrace, state: Observation, context: InjectedContext | None,
    ) -> tuple[StepRecord, Observation | None]:
        fields = {"step_index": len(trace.steps), "observation_before": state.text,
                  "admissible_actions": state.admissible_actions}

        def failed(category: FailureReason, code: str, http_status: int | None = None):
            error = RunError(category=category, code=code, http_status=http_status)
            return StepRecord(**fields, action=None, observation_after=None, done=None, won=None, error=error), None

        if not state.admissible_actions:
            return failed("environment_error", "no_admissible_actions")
        messages = decision_messages(trace, state, context)
        try:
            reply = self.client.complete(messages)
        except ModelCallError as exc:
            return failed("model_error", exc.code.value, exc.http_status)
        except TimeoutError:
            return failed("model_error", "timeout")
        except Exception:
            return failed("model_error", "client_error")

        if not isinstance(reply, Completion):
            return failed("model_error", "bad_response")
        fields.update(response_model_id=reply.model_id, usage=reply.usage, finish_reason=reply.finish_reason)
        if reply.finish_reason != "stop":
            return failed("model_error", "incomplete_response")
        try:
            data = json.loads(reply.content, object_pairs_hook=unique_fields)
            action = ActionReply.model_validate(data).action
        except (ValueError, RecursionError):
            return failed("invalid_output", "invalid_action_json")
        if action not in state.admissible_actions:
            return failed("invalid_action", "action_not_admissible")

        try:
            after = self.environment.step(action)
        except Exception:
            fields["attempted_action"] = action
            return failed("environment_error", "step_failed")
        return StepRecord(**fields, action=action, observation_after=after.text, done=after.done,
                          won=after.won, truncated=after.truncated, score=after.score), after
