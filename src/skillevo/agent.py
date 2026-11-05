"""A single-task decision loop. All success signals come from the environment."""

import json
from datetime import datetime, timezone
from uuid import uuid4

from pydantic import ValidationError

from skillevo.contracts import (
    Execution, FailureReason, InjectedContext, NonEmptyText, Record, RunError, RunModel,
    RunResult, RunTrace, StepRecord, TaskRun, TaskSpec, TerminationReason, TokenUsage,
)
from skillevo.environment import Observation, TaskEnvironment
from skillevo.llm import Completion, LLMClient, Message, ModelCallError


PROMPT_VERSION = "s4-actions-json-v1"
SYSTEM = (
    'Choose exactly one command from admissible_actions to complete the task. '
    'Return only a JSON object of the form {"action":"<exact command>"}.'
)


class ActionReply(Record):
    action: NonEmptyText


def decision_messages(trace: RunTrace, state: Observation, context: InjectedContext | None) -> tuple[Message, ...]:
    payload = {
        "task": trace.task.task_text,
        "initial_observation": trace.initial_observation,
        "observation": state.text,
        "admissible_actions": state.admissible_actions,
        "history": [{"action": step.action, "feedback": step.observation_after} for step in trace.steps],
    }
    if context is not None:
        payload["additional_context"] = context.content
    return Message(role="system", content=SYSTEM), Message(
        role="user", content=json.dumps(payload, ensure_ascii=False),
    )


def total_usage(steps: tuple[StepRecord, ...]) -> TokenUsage | None:
    calls = [s.usage for s in steps if not (s.error and s.error.code == "no_admissible_actions")]
    if not any(usage is not None for usage in calls):
        return None

    def total(field: str) -> int | None:
        counts = [getattr(usage, field, None) for usage in calls]
        return sum(counts) if None not in counts else None

    return TokenUsage(input_tokens=total("input_tokens"), output_tokens=total("output_tokens"))


def finish_run(trace: RunTrace, reason: TerminationReason, error: RunError | None = None) -> TaskRun:
    return TaskRun(
        **trace.model_dump(), finished_at=datetime.now(timezone.utc), usage=total_usage(trace.steps),
        result=RunResult(success=reason == "success", termination_reason=reason,
                         step_count=len(trace.steps), error=error),
    )


class AgentLoop:
    def __init__(self, environment: TaskEnvironment, client: LLMClient, *, max_steps: int,
                 experiment_id: str = "s4-debug", environment_version: str | None = None,
                 code_revision: str | None = None):
        self.environment = environment
        self.client = client
        self.max_steps = max_steps
        self.experiment_id = experiment_id
        self.environment_version = environment_version
        self.code_revision = code_revision

    def run_task(self, task: TaskSpec, context: InjectedContext | None = None) -> TaskRun:
        info = self.client.description
        trace = RunTrace(
            schema_version="1.0", run_id=uuid4(), experiment_id=self.experiment_id, task=task,
            model=RunModel(**info.model_dump(), requested_model_id=info.model_id, prompt_version=PROMPT_VERSION),
            execution=Execution(mode=context.mode if context else "no_skill", max_steps=self.max_steps,
                                context_source=context.source if context else None,
                                skill_snapshot_id=context.skill_snapshot_id if context else None,
                                injected_skill_ids=context.skill_ids if context else ()),
            started_at=datetime.now(timezone.utc), environment_version=self.environment_version,
            code_revision=self.code_revision,
        )
        cleanup_error = None
        try:
            run = self._execute(trace, context)
        finally:
            try:
                self.environment.close()
            except Exception:
                cleanup_error = RunError(category="environment_error", code="close_failed")
        return run.model_copy(update={"cleanup_error": cleanup_error})

    def _execute(self, trace: RunTrace, context: InjectedContext | None) -> TaskRun:
        try:
            state = self.environment.reset(trace.task)
        except Exception:
            error = RunError(category="environment_error", code="reset_failed")
            return finish_run(trace, error.category, error)
        trace = trace.model_copy(update={
            "initial_observation": state.text, "initial_done": state.done, "initial_won": state.won,
        })
        while True:
            if state.won:
                return finish_run(trace, "success")
            if state.done:
                return finish_run(trace, "step_limit" if state.truncated else "environment_failure")
            if len(trace.steps) >= self.max_steps:
                return finish_run(trace, "step_limit")

            step, next_state = self._step(trace, state, context)
            model = trace.model
            if step.response_model_id is not None:
                model = model.model_copy(update={"model_id": step.response_model_id})
            trace = trace.model_copy(update={"steps": (*trace.steps, step), "model": model})
            if step.error is not None:
                return finish_run(trace, step.error.category, step.error)
            assert next_state is not None
            state = next_state

    def _step(self, trace: RunTrace, state: Observation, context: InjectedContext | None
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
            action = ActionReply.model_validate_json(reply.content).action
        except ValidationError:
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
