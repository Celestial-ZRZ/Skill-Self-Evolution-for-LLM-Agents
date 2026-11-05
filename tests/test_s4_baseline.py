import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

import yaml

from skillevo.baseline import main


class BaselineConfigTest(unittest.TestCase):
    def test_live_config_requires_explicit_opt_in_even_with_key(self):
        config = yaml.safe_load(Path("configs/s4-baseline.yaml").read_text(encoding="utf-8"))
        config["model"] = {"provider": "deepseek", "parameters": {"thinking": "disabled", "max_tokens": 40}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "live.yaml")
            path.write_text(yaml.safe_dump(config), encoding="utf-8")
            with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "offline-test-value", "DEEPSEEK_MODEL": "unit"}):
                with patch("skillevo.baseline.DeepSeekClient") as client, redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as error:
                        main(["--config", str(path)])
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
