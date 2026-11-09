"""S5 执行入口回归：真实 Agent/日志、Mock 环境与客户端，不发网络请求。"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from scripts import run_static_skill as cli
from skillevo.environment import Observation
from skillevo.llm import MockClient
from skillevo.runlog import read_task_runs
from tests.s5_helpers import TerminalEnvironment, make_task

REPO = Path(__file__).resolve().parents[1]


class CLIEnvironment(TerminalEnvironment):
    def __init__(self):
        super().__init__()
        self.close_calls = 0

    def task_spec(self, task_text, seed):
        return make_task(task_text=task_text, seed=seed)

    def close(self):
        self.close_calls += 1


class StaticSkillCLITests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.settings = self.root / "static.yaml"
        self.task_config = self.root / "task.yaml"
        self.settings.write_text(yaml.safe_dump({
            "snapshot_dir": str(REPO / "skills/seed-v1"), "max_steps": 1,
            "experiment_id": "s5-config", "output_dir": str(self.root / "logs"),
        }), encoding="utf-8")
        self.task_config.write_text(yaml.safe_dump({
            "environment_config": "configs/alfworld-smoke.yaml", "task_text": "Put a mug away.",
            "seed": 7, "max_steps": 4, "experiment_id": "s4-ignored", "model": {"provider": "mock"},
        }), encoding="utf-8")

    def tearDown(self):
        self.temporary.cleanup()

    def invoke(self, *extra, environment=None):
        environment = environment or CLIEnvironment()
        with patch.object(cli, "AlfworldEnvironment", return_value=environment), \
                contextlib.redirect_stdout(io.StringIO()) as output, \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            status = cli.main(["--config", str(self.settings), "--task-config", str(self.task_config), *extra])
        payload = json.loads(output.getvalue()) if output.getvalue() else None
        return status, payload, errors.getvalue(), environment

    def test_s5_budget_and_experiment_override_legacy_task_config(self):
        status, payload, _, environment = self.invoke()
        self.assertEqual(status, 0)
        run, = read_task_runs(Path(payload["log_file"]))
        self.assertEqual(run.execution.max_steps, 1)
        self.assertEqual(run.experiment_id, "s5-config")
        self.assertEqual(run.task.seed, 7)
        self.assertEqual(payload["max_steps"], 1)
        self.assertEqual(environment.close_calls, 1)

    def test_explicit_cli_overrides_are_recorded(self):
        status, payload, _, _ = self.invoke("--max-steps", "2", "--experiment-id", "s5-cli", "--seed", "0",
                                            "--code-revision", "abcdef1", "--output-dir", str(self.root / "override"))
        self.assertEqual(status, 0)
        run, = read_task_runs(Path(payload["log_file"]))
        self.assertEqual((run.execution.max_steps, run.experiment_id, run.task.seed), (2, "s5-cli", 0))
        self.assertEqual(run.code_revision, "abcdef1")
        self.assertTrue(Path(payload["log_file"]).is_relative_to(self.root / "override"))

    def test_invalid_overrides_fail_before_environment_or_client_creation(self):
        for extra in (("--max-steps", "0"), ("--max-steps", "-1"), ("--experiment-id", " "),
                      ("--code-revision", "not-a-hash")):
            with self.subTest(extra=extra), patch.object(cli, "AlfworldEnvironment") as env, \
                    patch.object(cli, "build_client") as client, contextlib.redirect_stderr(io.StringIO()):
                status = cli.main(["--config", str(self.settings), "--task-config", str(self.task_config), *extra])
                self.assertEqual(status, 2)
                env.assert_not_called()
                client.assert_not_called()

    def test_model_environment_and_cleanup_errors_return_nonzero_with_logs(self):
        for kind in ("model", "environment", "cleanup"):
            environment = CLIEnvironment()
            client = MockClient([]) if kind == "model" else MockClient()
            if kind == "environment":
                environment.reset = lambda task: (_ for _ in ()).throw(RuntimeError("private-error-detail"))
            elif kind == "cleanup":
                def fail_close():
                    environment.close_calls += 1
                    raise RuntimeError("private-error-detail")
                environment.close = fail_close
            with self.subTest(kind=kind), patch.object(cli, "build_client", return_value=client):
                status, payload, errors, environment = self.invoke(environment=environment)
                self.assertEqual(status, 1)
                self.assertEqual(errors, "")
                run, = read_task_runs(Path(payload["log_file"]))
                if kind == "cleanup":
                    self.assertTrue(run.result.success)
                    self.assertEqual(run.cleanup_error.code, "close_failed")
                    self.assertEqual(payload["cleanup_error"]["code"], "close_failed")
                else:
                    self.assertEqual(run.result.termination_reason, f"{kind}_error")
                    self.assertIsNotNone(payload["error"])
                self.assertEqual(environment.close_calls, 1)
                self.assertNotIn("private-error-detail", Path(payload["log_file"]).read_text(encoding="utf-8"))

    def test_normal_nonwinning_results_return_zero(self):
        for done in (False, True):
            environment = CLIEnvironment()
            environment.step = lambda action: Observation(
                text="Still unfinished.", admissible_actions=("look",), done=done, won=False,
            )
            with self.subTest(done=done):
                status, payload, _, _ = self.invoke(environment=environment)
                self.assertEqual(status, 0)
                self.assertFalse(payload["success"])
                self.assertEqual(payload["termination_reason"], "environment_failure" if done else "step_limit")

    def test_paid_client_requires_explicit_opt_in(self):
        payload = yaml.safe_load(self.task_config.read_text(encoding="utf-8"))
        payload["model"] = {"provider": "deepseek"}
        self.task_config.write_text(yaml.safe_dump(payload), encoding="utf-8")
        with patch.object(cli, "DeepSeekClient") as real_client:
            status, result, errors, _ = self.invoke()
            self.assertEqual(status, 2)
            self.assertIsNone(result)
            self.assertIn("error", json.loads(errors))
            real_client.assert_not_called()

    def test_scripted_mock_is_identified_and_makes_no_real_client(self):
        script = self.root / "script.json"
        script.write_text(json.dumps({"actions": ["look"]}), encoding="utf-8")
        with patch.object(cli, "DeepSeekClient") as real_client:
            status, payload, _, _ = self.invoke("--script", str(script))
            self.assertEqual(status, 0)
            self.assertTrue(payload["policy"].startswith("scripted-oracle:"))
            run, = read_task_runs(Path(payload["log_file"]))
            self.assertEqual(run.model.model_id, "mock-scripted-v1")
            real_client.assert_not_called()

    def test_malformed_config_is_reported_without_raw_values(self):
        self.task_config.write_text("model: [private-configuration-value", encoding="utf-8")
        status, payload, errors, _ = self.invoke()
        self.assertEqual(status, 2)
        self.assertIsNone(payload)
        self.assertNotIn("private-configuration-value", errors)
        self.assertIn("error", json.loads(errors))


if __name__ == "__main__":
    unittest.main()
