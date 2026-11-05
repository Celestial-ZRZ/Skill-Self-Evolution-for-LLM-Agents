import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pydantic import ValidationError

from skillevo.agent import AgentLoop
from skillevo.contracts import TaskRun, TaskSpec
from skillevo.environment import Observation, TaskEnvironment
from skillevo.llm import Completion, ErrorCode, MockClient, ModelCallError
from skillevo.runlog import read_task_runs, recover_run, run_logged_task


TASK = TaskSpec(task_id="fixture/lamp", task_text="Turn on the lamp.", environment="unit-fixture",
                dataset_split="train", seed=0)
READY = Observation(text="A lamp is off.", admissible_actions=("turn on", "wait"), done=False, won=False)
WON = Observation(text="The lamp is on.", admissible_actions=(), score=1, done=True, won=True)


class RunLogTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = Mock(spec=TaskEnvironment)
        self.env.reset.return_value = READY
        self.env.step.return_value = WON
        self.client = MockClient()
        self.loop = AgentLoop(self.env, self.client, max_steps=3)

    def test_success_failure_and_error_round_trip(self):
        success = run_logged_task(self.loop, TASK, self.root)
        self.env.step.return_value = Observation(text="Lamp broken.", admissible_actions=(), done=True, won=False)
        failure = run_logged_task(self.loop, TASK, self.root)
        self.client.complete = Mock(side_effect=ModelCallError(ErrorCode.HTTP, 503))
        error = run_logged_task(self.loop, TASK, self.root)
        recorded = {r.run_id: r for r in read_task_runs(self.root)}
        self.assertEqual(recorded, {r.run_id: r for r in (success, failure, error)})
        self.assertEqual({r.task.task_id for r in recorded.values()}, {TASK.task_id})
        self.assertEqual({r.result.termination_reason for r in recorded.values()},
                         {"success", "environment_failure", "model_error"})
        self.assertTrue(success.result.success)
        self.assertEqual(error.steps[0].error.http_status, 503)
        self.assertEqual(len(list(self.root.glob("*/run.jsonl"))), 3)
        self.assertEqual(list(self.root.glob("*/pending.json")), [])

        combined = self.root / "combined.jsonl"
        combined.write_bytes(b"".join((self.root / str(r.run_id) / "run.jsonl").read_bytes()
                                      for r in (success, failure, error)))
        self.assertEqual(list(read_task_runs(combined)), [success, failure, error])
        with combined.open("ab") as stream:
            stream.write(b'{"truncated":')
        with self.assertRaisesRegex(ValueError, "line 4"):
            list(read_task_runs(combined))

    def test_reader_independent_of_backend_and_client(self):
        run = run_logged_task(self.loop, TASK, self.root)
        program = (
            "import sys; from pathlib import Path; from skillevo.runlog import read_task_runs; "
            "run, = read_task_runs(Path(sys.argv[1])); "
            "assert not {'alfworld', 'textworld', 'httpx'} & set(sys.modules); print(run.run_id)"
        )
        output = subprocess.check_output([sys.executable, "-c", program, str(self.root)], text=True)
        self.assertEqual(output.strip(), str(run.run_id))

    def test_schema_rejects_inconsistent_facts(self):
        run = run_logged_task(self.loop, TASK, self.root)
        earlier = run.model_dump(mode="json")
        del earlier["initial_truncated"]  # Optional field introduced with the JSONL writer.
        self.assertEqual(TaskRun.model_validate_json(json.dumps(earlier)).result, run.result)
        mutations = [
            (("schema_version",), "9.0"), (("steps", 0, "step_index"), 1),
            (("steps", 0, "observation_before"), "unrelated"), (("steps", 0, "action"), "invented"),
            (("result", "success"), False), (("result", "step_count"), 0),
            (("task", "dataset_split"), "unlabeled"), (("execution", "skill_snapshot_id"), "injected"),
            (("usage",), {"input_tokens": 0}), (("initial_won",), True),
        ]
        for keys, value in mutations:
            with self.subTest(keys=keys):
                data = run.model_dump(mode="json")
                target = data
                for key in keys[:-1]:
                    target = target[key]
                target[keys[-1]] = value
                with self.assertRaises(ValidationError):
                    TaskRun.model_validate_json(json.dumps(data))

    def test_reset_error_is_published_even_without_initial_observation(self):
        self.env.reset.side_effect = OSError("diagnostic-containing-sensitive-value")
        run = run_logged_task(self.loop, TASK, self.root)
        read_back, = read_task_runs(self.root)
        self.assertEqual(read_back.run_id, run.run_id)
        self.assertEqual(read_back.result.error.code, "reset_failed")
        self.assertIsNone(read_back.initial_observation)
        self.assertEqual(read_back.steps, ())
        self.assertNotIn("sensitive-value", read_back.model_dump_json())

    def test_interruption_keeps_confirmed_prefix_and_recovery_does_not_replay(self):
        self.env.step.return_value = READY
        reply = Completion(content='{"action":"wait"}', model_id=self.client.description.model_id, finish_reason="stop")
        self.client.complete = Mock(side_effect=[reply, KeyboardInterrupt()])
        with self.assertRaises(KeyboardInterrupt):
            run_logged_task(self.loop, TASK, self.root)
        self.env.close.assert_called_once()
        directory, = self.root.iterdir()
        self.assertEqual(list(read_task_runs(self.root)), [])
        run = recover_run(directory)
        self.assertEqual(run.result.termination_reason, "interrupted")
        self.assertEqual(run.result.step_count, 1)
        self.assertEqual(run.steps[0].action, "wait")
        self.assertIsNone(run.usage)
        self.assertEqual(recover_run(directory), run)
        self.assertEqual(self.env.step.call_count, 1)
        self.assertEqual(self.client.complete.call_count, 2)
        self.assertFalse((directory / "pending.json").exists())

    def test_final_checkpoint_survives_publication_error(self):
        self.env.close.side_effect = OSError("unavailable")
        with patch("skillevo.runlog._publish", side_effect=OSError("storage unavailable")):
            with self.assertRaises(OSError):
                run_logged_task(self.loop, TASK, self.root)
        directory, = self.root.iterdir()
        self.assertFalse((directory / "run.jsonl").exists())
        recovered = recover_run(directory)
        self.assertEqual(recovered.result.termination_reason, "success")
        self.assertEqual(recovered.cleanup_error.code, "close_failed")
        self.assertTrue(recovered.steps[-1].won)
        self.env.step.assert_called_once()

    def test_corrupt_pending_is_kept_for_inspection(self):
        self.env.reset.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            run_logged_task(self.loop, TASK, self.root)
        directory, = self.root.iterdir()
        pending = directory / "pending.json"
        pending.write_text("null", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid pending"):
            recover_run(directory)
        self.assertTrue(pending.exists())
        self.assertFalse((directory / "run.jsonl").exists())

    def test_recovery_refuses_an_active_writer(self):
        original = self.client.complete

        def inspect_active(messages):
            directory, = self.root.iterdir()
            with self.assertRaisesRegex(RuntimeError, "active writer"):
                recover_run(directory)
            return original(messages)

        self.client.complete = inspect_active
        run = run_logged_task(self.loop, TASK, self.root)
        self.assertEqual(list(read_task_runs(self.root)), [run])

    def test_cli_writes_real_train_record_in_mock_mode(self):
        # Prove that even a populated key cannot activate the live path in the default config.
        env = dict(os.environ, DEEPSEEK_API_KEY="offline-test-value", DEEPSEEK_MODEL="offline-test-id")
        result = subprocess.run([sys.executable, "-m", "skillevo.baseline", "--output-dir", str(self.root)],
                                env=env, text=True, capture_output=True, timeout=60, check=True)
        summary = json.loads(result.stdout.splitlines()[-1])
        run, = read_task_runs(Path(summary["log_file"]))
        self.assertEqual((run.task.dataset_split, run.execution.mode, run.model.provider), ("train", "no_skill", "mock"))
        self.assertEqual(run.result.termination_reason, "step_limit")
        self.assertEqual(run.result.step_count, 4)
        self.assertTrue(all(step.action in step.admissible_actions for step in run.steps))
        self.assertNotIn("offline-test-value", run.model_dump_json())
