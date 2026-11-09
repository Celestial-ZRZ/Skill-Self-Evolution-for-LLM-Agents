"""S5 静态模式端到端（Mock 环境 + Mock 模型）与无 Skill 回归测试。"""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

from skillevo.agent import AgentLoop
from skillevo.retrieval import RetrievalConfig
from skillevo.runlog import read_task_runs
from skillevo.skill_store import load_snapshot
from skillevo.static_skill import load_settings, run_static_task
from tests.s5_helpers import RecordingClient, TerminalEnvironment, make_task

REPO_ROOT = Path(__file__).resolve().parents[1]
SEED_SNAPSHOT = REPO_ROOT / "skills" / "seed-v1"
POSIX_ONLY = unittest.skipUnless(
    importlib.util.find_spec("fcntl") is not None, "S4 runlog 使用 fcntl 文件锁，需在 Linux 容器内运行"
)


class StaticSkillRunTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.output_dir = Path(self._tmp.name)
        self.snapshot = load_snapshot(SEED_SNAPSHOT)

    def tearDown(self):
        self._tmp.cleanup()

    def test_static_run_records_snapshot_and_skill_ids(self):
        client = RecordingClient()
        loop = AgentLoop(TerminalEnvironment(), client, max_steps=2)
        run = run_static_task(loop, make_task(), self.snapshot, self.output_dir, log=False)

        self.assertEqual(run.execution.mode, "static_skill")
        self.assertEqual(run.execution.skill_snapshot_id, "seed-v1")
        self.assertTrue(run.execution.injected_skill_ids)
        self.assertEqual(run.execution.context_source, "skill-snapshot:seed-v1")
        self.assertTrue(run.result.success)
        self.assertIn("Retrieved skills (snapshot seed-v1)", client.prompts[0])

    @POSIX_ONLY
    def test_static_run_writes_readable_log(self):
        loop = AgentLoop(TerminalEnvironment(), RecordingClient(), max_steps=2)
        run = run_static_task(loop, make_task(), self.snapshot, self.output_dir)
        logged = tuple(read_task_runs(self.output_dir))
        self.assertEqual(len(logged), 1)
        self.assertEqual(logged[0].run_id, run.run_id)

    def test_snapshot_is_not_mutated(self):
        before = self.snapshot.digest
        loop = AgentLoop(TerminalEnvironment(), RecordingClient(), max_steps=2)
        run_static_task(loop, make_task(), self.snapshot, self.output_dir, log=False)
        self.assertEqual(self.snapshot.digest, before)
        self.assertEqual(load_snapshot(SEED_SNAPSHOT).digest, before)

    def test_no_match_injects_fallback_but_keeps_static_mode(self):
        client = RecordingClient()
        loop = AgentLoop(TerminalEnvironment(), client, max_steps=2)
        config = RetrievalConfig(min_score=99.0)
        run = run_static_task(
            loop,
            make_task(task_text="xyzzy plugh", task_type=None),
            self.snapshot,
            self.output_dir,
            config=config,
            log=False,
        )
        self.assertEqual(run.execution.mode, "static_skill")
        self.assertEqual(run.execution.injected_skill_ids, ())
        self.assertIn(config.fallback_text, client.prompts[0])

    def test_no_skill_mode_unchanged(self):
        client = RecordingClient()
        loop = AgentLoop(TerminalEnvironment(), client, max_steps=2)
        run = loop.run_task(make_task())
        self.assertEqual(run.execution.mode, "no_skill")
        self.assertIsNone(run.execution.skill_snapshot_id)
        self.assertIsNone(run.execution.context_source)
        self.assertEqual(run.execution.injected_skill_ids, ())
        self.assertNotIn("Retrieved skills", client.prompts[0])


class SettingsTests(unittest.TestCase):
    def test_repo_config_loads(self):
        settings = load_settings(REPO_ROOT / "configs" / "s5-static.yaml")
        self.assertEqual(settings.snapshot_dir, Path("skills/seed-v1"))
        self.assertEqual(settings.retrieval.top_k, 3)
        self.assertEqual(settings.max_steps, 20)

    def test_unknown_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text("snapshot_dir: skills/seed-v1\ntypo_key: 1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_settings(path)

    def test_non_mapping_config_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text("- just\n- a list\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_settings(path)

    def test_missing_config_raises(self):
        with self.assertRaises(FileNotFoundError):
            load_settings(REPO_ROOT / "configs" / "absent.yaml")


if __name__ == "__main__":
    unittest.main()
