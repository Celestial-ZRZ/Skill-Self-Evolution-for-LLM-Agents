import json
import unittest
from unittest.mock import Mock

from skillevo.agent import AgentLoop, PROMPT_VERSION
from skillevo.contracts import InjectedContext, TaskSpec, TokenUsage
from skillevo.environment import Observation
from skillevo.llm import Completion, ErrorCode, MockClient, ModelCallError


TASK = TaskSpec(task_id="unit/door", task_text="Open the door.", environment="unit", dataset_split="train", seed=0)


def frame(text, actions=(), *, done=False, won=False, truncated=False):
    return Observation(text=text, admissible_actions=actions, done=done, won=won, truncated=truncated)


class DoorEnvironment:
    """Deterministic unit fixture. It never reads ALFWorld data."""

    def __init__(self, terminal=None):
        self.terminal = terminal or frame("The door is open.", done=True, won=True)
        self.actions = []
        self.closed = False

    def reset(self, task):
        self.actions.clear()
        self.closed = False
        return frame("Door is locked.", ("unlock", "wait"))

    def step(self, action):
        self.actions.append(action)
        if action == "unlock":
            return frame("Door is unlocked.", ("open",))
        if action == "open":
            return self.terminal
        return frame("Still waiting.", ("unlock", "wait"))

    def close(self):
        self.closed = True


class LoopTest(unittest.TestCase):
    def setUp(self):
        self.env = DoorEnvironment()

    def run_with(self, client, *, limit=3, context=None):
        return AgentLoop(self.env, client, max_steps=limit).run_task(TASK, context=context)

    def test_success_history_and_distinct_run_ids(self):
        mock = MockClient()
        spy = Mock(wraps=mock.complete)
        mock.complete = spy
        first = self.run_with(mock)
        next_run = self.run_with(mock)
        self.assertNotEqual(first.run_id, next_run.run_id)
        self.assertEqual(first.task.task_id, next_run.task.task_id)
        self.assertTrue(first.result.success)
        self.assertEqual(first.result.termination_reason, "success")
        self.assertEqual(first.result.step_count, 2)
        self.assertEqual([s.step_index for s in first.steps], [0, 1])
        self.assertEqual(first.steps[1].observation_before, first.steps[0].observation_after)
        self.assertIsNone(first.usage)
        self.assertEqual(first.execution.mode, "no_skill")
        self.assertEqual(first.execution.injected_skill_ids, ())
        self.assertIsNone(first.execution.skill_snapshot_id)
        self.assertEqual(first.model.prompt_version, PROMPT_VERSION)
        self.assertTrue(self.env.closed)
        prompt = json.loads(spy.call_args_list[1].args[0][-1].content)
        self.assertEqual(prompt["history"], [{"action": "unlock", "feedback": "Door is unlocked."}])
        self.assertEqual(prompt["task"], TASK.task_text)
        self.assertEqual(prompt["admissible_actions"], ["open"])
        self.assertEqual(prompt["observation"], first.steps[1].observation_before)
        self.assertNotIn("additional_context", prompt)
        self.assertEqual(json.loads(spy.call_args_list[2].args[0][-1].content)["history"], [])

    def test_context_extension_only_in_selected_run(self):
        client = MockClient()
        client.complete = Mock(wraps=client.complete)
        context = InjectedContext(content="A synthetic test hint", source="unit-provider",
                                  skill_snapshot_id="snap-unit", skill_ids=("id-1",))
        run = self.run_with(client, context=context)
        msg = json.loads(client.complete.call_args.args[0][-1].content)
        self.assertEqual(msg["additional_context"], context.content)
        self.assertEqual(run.execution.context_source, "unit-provider")
        self.assertEqual(run.execution.skill_snapshot_id, "snap-unit")
        self.assertEqual(run.execution.injected_skill_ids, ("id-1",))
        self.assertEqual(run.execution.mode, "static_skill")
        self.assertEqual(self.run_with(client).execution.mode, "no_skill")

    def test_failure_limits_and_win_on_final_step(self):
        self.assertEqual(self.run_with(MockClient(), limit=1).result.termination_reason, "step_limit")
        self.assertTrue(self.env.closed)
        self.assertTrue(self.run_with(MockClient(), limit=2).result.success)
        for truncated, reason in [(True, "step_limit"), (False, "environment_failure")]:
            with self.subTest(reason=reason):
                self.env = DoorEnvironment(frame("Closed.", done=True, truncated=truncated))
                run = self.run_with(MockClient())
                self.assertFalse(run.result.success)
                self.assertEqual(run.result.termination_reason, reason)
                self.assertTrue(run.steps[-1].done)

    def test_parse_and_illegal_action_never_reach_environment(self):
        for response, reason in [('not JSON', 'invalid_output'), ('{"x":"unlock"}', 'invalid_output'),
                                 ('{"action":"wait","action":"unlock"}', 'invalid_output'),
                                 ('{"action":"invented"}', 'invalid_action')]:
            with self.subTest(reason=reason):
                run = self.run_with(MockClient([response]))
                self.assertEqual(self.env.actions, [])
                self.assertEqual(run.result.termination_reason, reason)
                self.assertIsNone(run.steps[0].action)
                self.assertIsNone(run.steps[0].done)
                self.assertIsNone(run.steps[0].observation_after)
                self.assertEqual(run.steps[0].error, run.result.error)

    def test_model_exceptions_keep_history_and_sanitize_diagnostics(self):
        client = MockClient()
        for exc, code in [(ModelCallError(ErrorCode.HTTP, 429), "http_error"),
                          (TimeoutError(), "timeout"), (RuntimeError("sensitive-diagnostic"), "client_error")]:
            with self.subTest(code=code):
                client.complete = Mock(side_effect=[
                    Completion(content='{"action":"unlock"}', model_id="served-model",
                               finish_reason="stop", usage=TokenUsage(input_tokens=8, output_tokens=2)), exc,
                ])
                run = self.run_with(client)
                self.assertEqual(len(run.steps), 2)
                self.assertEqual(self.env.actions, ["unlock"])
                self.assertEqual(run.result.termination_reason, "model_error")
                self.assertEqual(run.result.error.code, code)
                self.assertNotIn("sensitive-diagnostic", run.model_dump_json())
                self.assertEqual(run.model.model_id, "served-model")
                self.assertEqual(run.model.requested_model_id, client.description.model_id)
                self.assertEqual(run.steps[0].usage.input_tokens, 8)
                self.assertIsNone(run.usage.input_tokens)

    def test_incomplete_reply_preserves_usage_without_applying_action(self):
        client = MockClient()
        client.complete = Mock(return_value=Completion(
            content='{"action":"unlock"}', model_id="served", finish_reason="length",
            usage=TokenUsage(input_tokens=10, output_tokens=3),
        ))
        run = self.run_with(client)
        self.assertEqual(run.result.error.code, "incomplete_response")
        self.assertEqual(run.usage, TokenUsage(input_tokens=10, output_tokens=3))
        self.assertEqual(self.env.actions, [])

    def test_reset_step_and_close_failures(self):
        self.env.reset = Mock(side_effect=RuntimeError("sensitive-diagnostic"))
        run = self.run_with(MockClient())
        self.assertIsNone(run.initial_observation)
        self.assertEqual(run.result.step_count, 0)
        self.assertEqual(run.result.error.code, "reset_failed")
        self.assertTrue(self.env.closed)
        self.env = DoorEnvironment()
        self.env.step = Mock(side_effect=RuntimeError("sensitive-diagnostic"))
        self.env.close = Mock(side_effect=RuntimeError("another-diagnostic"))
        run = self.run_with(MockClient())
        self.assertEqual(run.steps[0].attempted_action, "unlock")
        self.assertIsNone(run.steps[0].action)
        self.assertEqual(run.result.error.code, "step_failed")
        self.assertEqual(run.cleanup_error.code, "close_failed")
        self.assertNotIn("diagnostic", run.model_dump_json())

    def test_empty_actions_and_terminal_reset(self):
        self.env.reset = Mock(return_value=frame("No commands."))
        client = MockClient()
        client.complete = Mock(side_effect=AssertionError("No model call expected"))
        self.assertEqual(self.run_with(client).result.error.code, "no_admissible_actions")
        self.env.reset = Mock(return_value=frame("Goal observed.", done=True, won=True))
        run = self.run_with(client)
        self.assertTrue(run.result.success)
        self.assertEqual(run.result.step_count, 0)
        client.complete.assert_not_called()
