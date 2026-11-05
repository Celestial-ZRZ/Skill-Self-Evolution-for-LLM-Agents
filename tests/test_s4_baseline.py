import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import httpx
import yaml

from skillevo.baseline import main
from skillevo.llm import DeepSeekClient
from skillevo.runlog import read_task_runs


class BaselineConfigTest(unittest.TestCase):
    def test_live_config_requires_explicit_opt_in_even_with_key(self):
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "offline-test-value", "DEEPSEEK_MODEL": "unit"}):
            with patch("skillevo.baseline.DeepSeekClient") as client, redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    main(["--config", "configs/s4-deepseek.example.yaml"])
            self.assertEqual(error.exception.code, 2)
            client.assert_not_called()

    def test_config_rejects_embedded_credentials_without_echo(self):
        config = yaml.safe_load(Path("configs/s4-baseline.yaml").read_text(encoding="utf-8"))
        config["model"]["api_key"] = "sensitive-config-test"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "bad.yaml")
            path.write_text(yaml.safe_dump(config), encoding="utf-8")
            stderr = io.StringIO()
            with redirect_stderr(stderr), self.assertRaises(SystemExit):
                main(["--config", str(path)])
            self.assertNotIn("sensitive-config-test", stderr.getvalue())

    def test_live_example_end_to_end_with_offline_transport(self):
        calls = []

        def respond(request):
            messages = json.loads(request.content)["messages"]
            prompt = json.loads(messages[-1]["content"])
            calls.append(prompt)
            action = prompt["admissible_actions"][0]
            return httpx.Response(200, json={
                "model": "served-offline-id", "choices": [{"finish_reason": "stop",
                    "message": {"content": json.dumps({"action": action})}}],
                "usage": {"prompt_tokens": 30, "completion_tokens": 7},
            })

        def offline_client(model_id, parameters, *, allow_paid_api):
            self.assertTrue(allow_paid_api)
            return DeepSeekClient(model_id, parameters, transport=httpx.MockTransport(respond))

        with tempfile.TemporaryDirectory() as output, patch.dict(os.environ, {
            "DEEPSEEK_MODEL": "requested-offline-id", "DEEPSEEK_API_KEY": "offline-test-value",
        }, clear=False):
            with patch("skillevo.baseline.DeepSeekClient", side_effect=offline_client), redirect_stdout(io.StringIO()):
                status = main(["--config", "configs/s4-deepseek.example.yaml", "--output-dir", output,
                               "--allow-paid-api"])
            run, = read_task_runs(Path(output))
        self.assertEqual(status, 0)
        self.assertEqual(len(calls), 2)
        self.assertEqual(run.result.termination_reason, "step_limit")
        self.assertEqual((run.model.requested_model_id, run.model.model_id), ("requested-offline-id", "served-offline-id"))
        self.assertEqual((run.usage.input_tokens, run.usage.output_tokens), (60, 14))
        self.assertTrue(all(step.action in step.admissible_actions and step.observation_after for step in run.steps))
