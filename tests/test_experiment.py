"""S7 实验运行器测试：汇总逻辑离线可测；组执行用 Mock + POSIX fcntl（容器内跑）。"""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from skillevo.agent import AgentLoop
from skillevo.contracts import GenerationParameters, ModelDescription, TaskSpec
from skillevo.evolution_loop import S6Settings
from skillevo.evolution_store import SessionStore
from skillevo.experiment import (
    learn_dynamic,
    run_dynamic_eval,
    run_no_skill,
    run_static,
    summarize,
)
from skillevo.llm import Completion
from skillevo.retrieval import RetrievalConfig
from tests.s5_helpers import RecordingClient, TerminalEnvironment, make_run, make_task, step
from tests.s6_helpers import REPO_ROOT, make_snapshot, make_skill

POSIX_ONLY = unittest.skipUnless(
    importlib.util.find_spec("fcntl") is not None, "组执行使用 runlog/session fcntl（容器内运行）"
)


class SummarizeTests(unittest.TestCase):
    def test_rates_and_by_type(self):
        runs = (
            make_run(success=True, task_id="alfworld:train/t1", task_type="pick_and_place_simple"),
            make_run(
                success=False, termination_reason="environment_failure",
                steps=(step(0, "look", done=True, won=False),),
                task_id="alfworld:train/t2", task_type="pick_and_place_simple",
            ),
            make_run(success=True, task_id="alfworld:train/t3", task_type="look_at_obj_in_light"),
        )
        summary = summarize(runs)
        self.assertEqual(summary["n"], 3)
        self.assertEqual(summary["success"], 2)
        self.assertAlmostEqual(summary["success_rate"], 2 / 3)
        self.assertEqual(summary["by_task_type"]["pick_and_place_simple"]["n"], 2)
        self.assertAlmostEqual(summary["by_task_type"]["pick_and_place_simple"]["rate"], 0.5)

    def test_empty_runs(self):
        summary = summarize(())
        self.assertEqual(summary, {
            "n": 0, "success": 0, "success_rate": 0.0, "avg_steps": 0.0,
            "input_tokens": 0, "output_tokens": 0, "by_task_type": {},
        })


class _NoChangeGenerator:
    description = ModelDescription(provider="mock", model_id="mock-generator-v1", parameters=GenerationParameters())

    def complete(self, messages):
        payload = json.loads(messages[-1].content)
        return Completion(
            content=json.dumps({
                "operation": "NO_CHANGE", "target_skill_id": None, "target_version": None,
                "skill_draft": None, "retire_skill_ids": [], "retire_reason": None,
                "source_experience_ids": [payload["current_experience"]["experience_id"]],
                "source_run_ids": [payload["current_run"]["run_id"]],
                "observations": [], "inferences": [], "rationale": "No change.",
            }),
            model_id="mock-generator-v1", finish_reason="stop",
        )


def _make_store(tmp: Path) -> SessionStore:
    return SessionStore.create(
        tmp / "sessions", "s7-test", library_mode="seed",
        seed_snapshot_dir=Path("skills/seed-v1"), snapshot_base=REPO_ROOT,
    )


def _make_s6_settings(tmp: Path, *, gate_mode: str = "naive") -> S6Settings:
    return S6Settings(
        experiment_id="s7-test", session_id="s7-test", gate_mode=gate_mode, max_steps=2,
        logs_dir=tmp / "logs", session_root=tmp / "sessions", retrieval=RetrievalConfig(top_k=10),
    )


@POSIX_ONLY
class GroupRunnerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _loop(self):
        return AgentLoop(
            TerminalEnvironment(), RecordingClient(), max_steps=2, experiment_id="s7-test",
        )

    def test_run_no_skill(self):
        task = make_task(task_id="alfworld:train/x/1")
        runs = run_no_skill(self._loop(), (task,), self.tmp / "logs")
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0].execution.mode, "no_skill")
        self.assertTrue(runs[0].result.success)

    def test_run_static(self):
        snapshot = make_snapshot([make_skill("alpha")], snapshot_id="unit-snapshot")
        task = make_task(task_id="alfworld:train/x/1", task_type="pick_clean_then_place_in_recep")
        runs = run_static(self._loop(), (task,), snapshot, self.tmp / "logs",
                          retrieval=RetrievalConfig(top_k=3))
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0].execution.mode, "static_skill")
        self.assertTrue(runs[0].result.success)

    def test_run_dynamic_eval(self):
        snapshot = make_snapshot([make_skill("alpha")], snapshot_id="unit-snapshot")
        task = make_task(task_id="alfworld:train/x/1", task_type="pick_clean_then_place_in_recep")
        runs = run_dynamic_eval(self._loop(), (task,), snapshot, self.tmp / "logs",
                                session_id="s7-test", retrieval=RetrievalConfig(top_k=3))
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0].execution.mode, "dynamic_skill")
        self.assertTrue(runs[0].result.success)

    def test_learn_dynamic_no_change_loop(self):
        store = _make_store(self.tmp)
        tasks: tuple[TaskSpec, ...] = (
            make_task(task_id="alfworld:train/x/1", task_type="pick_clean_then_place_in_recep"),
            make_task(task_id="alfworld:train/x/2", task_type="pick_clean_then_place_in_recep"),
        )
        outcome = learn_dynamic(
            store, TerminalEnvironment(), RecordingClient(), _NoChangeGenerator(), tasks,
            _make_s6_settings(self.tmp),
        )
        self.assertFalse(outcome.paused, outcome.pause_reason)
        self.assertEqual([item.status for item in outcome.outcomes], ["UNCHANGED", "UNCHANGED"])
        self.assertEqual(store.load_active_snapshot().skill_count, 5)


if __name__ == "__main__":
    unittest.main()
