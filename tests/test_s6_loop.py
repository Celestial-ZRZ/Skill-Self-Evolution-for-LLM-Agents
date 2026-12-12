"""S6 T6.6：固定任务顺序的 Naive/Gated 多任务学习闭环。"""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from skillevo.contracts import GenerationParameters, ModelDescription, TaskSpec
from skillevo.environment import Observation
from skillevo.evolution_loop import LearningSession, S6Settings
from skillevo.evolution_store import SessionStore
from skillevo.llm import Completion, ErrorCode, ModelCallError
from skillevo.retrieval import RetrievalConfig
from skillevo.skill_store import load_snapshot
from tests.s5_helpers import T0, RecordingClient, TerminalEnvironment
from tests.s6_helpers import REPO_ROOT, make_task

POSIX_ONLY = unittest.skipUnless(
    importlib.util.find_spec("fcntl") is not None, "T6.6 闭环使用 runlog/session fcntl"
)


class PayloadAwareGenerator:
    description = ModelDescription(
        provider="mock", model_id="mock-generator-v1", parameters=GenerationParameters(),
    )

    def __init__(self, scripts):
        self._scripts = list(scripts)
        self.calls = []

    def complete(self, messages):
        self.calls.append(list(messages))
        payload = json.loads(messages[-1].content)
        script = self._scripts.pop(0)
        return Completion(
            content=json.dumps(script(payload), ensure_ascii=False),
            model_id="mock-generator-v1", finish_reason="stop",
        )


class AllPassReviewer:
    description = ModelDescription(
        provider="mock", model_id="mock-reviewer-v1", parameters=GenerationParameters(),
    )

    def __init__(self):
        self.calls = []

    def complete(self, messages):
        self.calls.append(list(messages))
        dim = {"status": "PASS", "issues": [], "sources": [], "repairable": False, "suggestion": None}
        return Completion(
            content=json.dumps({"d1": dim, "d2": dim, "d3": dim, "d4": dim, "d5": dim}),
            model_id="mock-reviewer-v1", finish_reason="stop",
        )


class SequencedActionClient:
    description = ModelDescription(
        provider="mock", model_id="mock-action", parameters=GenerationParameters(),
    )

    def __init__(self, failures=1):
        self.failures = failures
        self.calls = 0

    def complete(self, messages):
        self.calls += 1
        if self.calls <= self.failures:
            raise ModelCallError(ErrorCode.TIMEOUT)
        return Completion(content='{"action":"look"}', model_id="mock-action", finish_reason="stop")


class NonTerminalEnvironment:
    def reset(self, task):
        return Observation(text="You see a room.", admissible_actions=("look",), done=False, won=False)

    def step(self, action):
        return Observation(text="You look around.", admissible_actions=("look",), done=False, won=False)

    def close(self):
        return None


def _current(payload):
    return payload["current_experience"]["experience_id"], payload["current_run"]["run_id"]


def _draft(skill_id, exp_id, description="Reusable guidance."):
    return {
        "skill_id": skill_id,
        "skill_name": f"Skill {skill_id}",
        "description": description,
        "applicable_conditions": ["When the task matches."],
        "procedure": ["Do the matching action."],
        "pitfalls": [],
        "keywords": ["mug", "cabinet"],
        "task_types": ["pick_clean_then_place_in_recep"],
        "source_experience_ids": [exp_id],
    }


def _observation(exp_id):
    return {
        "claim_id": "c1", "kind": "task_result", "source_ids": [exp_id],
        "text": "The task succeeded.",
        "data": {"success": True, "termination_reason": "success", "step_count": 1},
    }


def _inference():
    return {"inference_id": "i1", "text": "The action is reusable.", "based_on_claim_ids": ["c1"]}


def script_add(payload):
    exp_id, run_id = _current(payload)
    assert not any(skill["skill_id"] == "new-skill" for skill in payload["active_snapshot"]["skills"])
    return {
        "operation": "ADD", "target_skill_id": None, "target_version": None,
        "skill_draft": _draft("new-skill", exp_id), "retire_skill_ids": [], "retire_reason": None,
        "source_experience_ids": [exp_id], "source_run_ids": [run_id],
        "observations": [_observation(exp_id)], "inferences": [_inference()],
        "rationale": "Add a reusable skill.",
    }


def script_revise(payload):
    skills = {skill["skill_id"]: skill for skill in payload["active_snapshot"]["skills"]}
    assert skills["new-skill"]["version"] == 1 and skills["new-skill"]["status"] == "active"
    exp_id, run_id = _current(payload)
    return {
        "operation": "REVISE", "target_skill_id": "new-skill", "target_version": 1,
        "skill_draft": _draft("new-skill", exp_id, "Revised guidance."),
        "retire_skill_ids": [], "retire_reason": None,
        "source_experience_ids": [exp_id], "source_run_ids": [run_id],
        "observations": [_observation(exp_id)], "inferences": [_inference()],
        "rationale": "Revise the skill.",
    }


def script_retire(payload):
    skills = {skill["skill_id"]: skill for skill in payload["active_snapshot"]["skills"]}
    assert skills["new-skill"]["version"] == 2 and skills["new-skill"]["status"] == "active"
    exp_id, run_id = _current(payload)
    history = payload["history"]
    assert history
    historical = history[0]["entry"]
    sources = [exp_id, historical["experience_id"]]
    runs = [run_id, historical["run_id"]]
    return {
        "operation": "RETIRE", "target_skill_id": "new-skill", "target_version": 2,
        "skill_draft": None, "retire_skill_ids": [],
        "retire_reason": "The skill consistently gives a wrong action.",
        "source_experience_ids": sources, "source_run_ids": runs,
        "observations": [_observation(exp_id)], "inferences": [_inference()],
        "rationale": "Retire the misleading skill.",
    }


def script_no_change(payload):
    skills = {skill["skill_id"]: skill for skill in payload["active_snapshot"]["skills"]}
    assert skills["new-skill"]["version"] == 3 and skills["new-skill"]["status"] == "retired"
    exp_id, run_id = _current(payload)
    return {
        "operation": "NO_CHANGE", "target_skill_id": None, "target_version": None,
        "skill_draft": None, "retire_skill_ids": [], "retire_reason": None,
        "source_experience_ids": [exp_id], "source_run_ids": [run_id],
        "observations": [], "inferences": [], "rationale": "No useful new knowledge.",
    }


def script_no_change_seed(payload):
    exp_id, run_id = _current(payload)
    return {
        "operation": "NO_CHANGE", "target_skill_id": None, "target_version": None,
        "skill_draft": None, "retire_skill_ids": [], "retire_reason": None,
        "source_experience_ids": [exp_id], "source_run_ids": [run_id],
        "observations": [], "inferences": [], "rationale": "No change for the failed task.",
    }


def tasks() -> tuple[TaskSpec, ...]:
    return tuple(
        make_task(
            task_id=f"task-{index}",
            task_text="Put a clean mug in the cabinet.",
            task_type="pick_clean_then_place_in_recep",
        )
        for index in range(1, 5)
    )


def make_store(tmp: Path, session_id: str = "s1") -> SessionStore:
    return SessionStore.create(
        tmp / "sessions", session_id, library_mode="seed",
        seed_snapshot_dir=Path("skills/seed-v1"), snapshot_base=REPO_ROOT,
    )


def make_settings(tmp: Path, *, gate_mode: str = "naive", max_steps: int = 2) -> S6Settings:
    return S6Settings(
        experiment_id="s6-loop", session_id="s1", gate_mode=gate_mode, max_steps=max_steps,
        logs_dir=tmp / "logs", session_root=tmp / "sessions",
        retrieval=RetrievalConfig(top_k=10),
    )


@POSIX_ONLY
class LearningSessionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _run_session(self, *, gate_mode="naive", reviewer=None):
        store = make_store(self.tmp)
        generator = PayloadAwareGenerator([script_add, script_revise, script_retire, script_no_change])
        session = LearningSession(
            store, TerminalEnvironment(), RecordingClient(), generator, tasks(),
            settings=make_settings(self.tmp, gate_mode=gate_mode),
            output_dir=self.tmp / "logs", reviewer_client=reviewer,
        )
        return store, generator, session.run(created_at=T0)

    def test_naive_closed_loop_updates_and_retrieval(self):
        store, generator, outcome = self._run_session()
        self.assertFalse(outcome.paused, outcome.pause_reason)
        self.assertEqual(
            [item.status for item in outcome.outcomes],
            ["UPDATED", "UPDATED", "UPDATED", "UNCHANGED"],
        )
        self.assertEqual(len(generator.calls), 4)
        self.assertNotIn("new-skill", outcome.outcomes[0].injected_skill_ids)
        self.assertIn("new-skill", outcome.outcomes[1].injected_skill_ids)
        self.assertIn("new-skill", outcome.outcomes[2].injected_skill_ids)
        self.assertNotIn("new-skill", outcome.outcomes[3].injected_skill_ids)
        self.assertTrue(outcome.outcomes[2].history_task_instance_ids)
        self.assertTrue(outcome.outcomes[3].history_task_instance_ids)
        final = store.load_active_snapshot()
        new_skill = next(skill for skill in final.skills if skill.skill_id == "new-skill")
        self.assertEqual((new_skill.version, new_skill.status), (3, "retired"))
        self.assertEqual(
            [record.status for record in store.read_updates()],
            ["UPDATED", "UPDATED", "UPDATED", "UNCHANGED"],
        )
        self.assertEqual([entry.task_sequence for entry in store.read_history()], [0, 1, 2, 3])
        snapshots = [path for path in store.snapshots_dir.iterdir() if path.is_dir()]
        self.assertEqual(len(snapshots), 3)
        self.assertEqual(load_snapshot(REPO_ROOT / "skills" / "seed-v1").skill_count, 5)
        self.assertEqual(store.active().snapshot_id, outcome.outcomes[2].active_snapshot_id)
        self.assertEqual(store.active().parent_snapshot_id, outcome.outcomes[1].active_snapshot_id)

    def test_gated_closed_loop_uses_independent_reviewer(self):
        reviewer = AllPassReviewer()
        store, generator, outcome = self._run_session(
            gate_mode="quality_gated", reviewer=reviewer,
        )
        self.assertFalse(outcome.paused, outcome.pause_reason)
        self.assertEqual(
            [item.status for item in outcome.outcomes],
            ["UPDATED", "UPDATED", "UPDATED", "UNCHANGED"],
        )
        self.assertEqual(len(generator.calls), 4)
        self.assertEqual(len(reviewer.calls), 3)
        self.assertTrue(all(
            "cited_runs" in call[1].content and "l1" in call[1].content
            for call in reviewer.calls
        ))
        final = store.load_active_snapshot()
        new_skill = next(skill for skill in final.skills if skill.skill_id == "new-skill")
        self.assertEqual((new_skill.version, new_skill.status), (3, "retired"))

    def test_gate_loads_historical_injected_version_after_skill_update(self):
        def cite_old_injection(payload):
            proposal = script_retire(payload)
            prior = next(hit["entry"] for hit in payload["history"]
                         if hit["entry"]["task_instance_id"] == "task-2")
            exp_id, run_id = _current(payload)
            proposal["source_experience_ids"] = [exp_id, prior["experience_id"]]
            proposal["source_run_ids"] = [run_id, prior["run_id"]]
            proposal["observations"].append({
                "claim_id": "historical-injection", "kind": "skill_reference",
                "source_ids": [prior["experience_id"]],
                "text": "Task two was run with new-skill version 1.",
                "data": {"skill_id": "new-skill", "version": 1, "scope": "injected"},
            })
            return proposal

        store = make_store(self.tmp)
        reviewer = AllPassReviewer()
        generator = PayloadAwareGenerator([script_add, script_revise, cite_old_injection])
        session = LearningSession(
            store, TerminalEnvironment(), RecordingClient(), generator, tasks()[:3],
            settings=make_settings(self.tmp, gate_mode="quality_gated"), reviewer_client=reviewer,
            output_dir=self.tmp / "logs",
        )
        outcome = session.run(created_at=T0)
        self.assertFalse(outcome.paused, outcome.pause_reason)
        self.assertEqual([item.status for item in outcome.outcomes], ["UPDATED"] * 3)
        review_input = json.loads(reviewer.calls[2][1].content)
        base_skill = next(s for s in review_input["base_snapshot"]["skills"] if s["skill_id"] == "new-skill")
        self.assertEqual(base_skill["version"], 2)
        claim = next(c for c in review_input["l1"] if c["claim_id"] == "historical-injection")
        self.assertEqual(claim["status"], "VERIFIED")

    def test_technical_action_failure_is_not_learning_evidence(self):
        store = make_store(self.tmp)
        generator = PayloadAwareGenerator([script_add])
        session = LearningSession(
            store, TerminalEnvironment(), SequencedActionClient(failures=1),
            generator, tasks()[:2], settings=make_settings(self.tmp),
            output_dir=self.tmp / "logs",
        )
        outcome = session.run(created_at=T0)
        self.assertFalse(outcome.paused, outcome.pause_reason)
        self.assertEqual([item.status for item in outcome.outcomes], ["RUN_ERROR", "UPDATED"])
        self.assertIn("技术失败", outcome.outcomes[0].error)
        self.assertEqual(len(store.read_history()), 1)
        self.assertEqual(store.read_history()[0].task_instance_id, "task-2")
        self.assertEqual(store.read_history()[0].task_sequence, 0)

    def test_valid_step_limit_failure_is_learning_evidence(self):
        store = make_store(self.tmp)
        generator = PayloadAwareGenerator([script_no_change_seed])
        session = LearningSession(
            store, NonTerminalEnvironment(), RecordingClient(), generator, tasks()[:1],
            settings=make_settings(self.tmp, max_steps=1), output_dir=self.tmp / "logs",
        )
        outcome = session.run(created_at=T0)
        self.assertFalse(outcome.paused, outcome.pause_reason)
        self.assertEqual(outcome.outcomes[0].status, "UNCHANGED")
        history = store.read_history()
        self.assertEqual(len(history), 1)
        self.assertFalse(history[0].success)
        self.assertEqual(history[0].termination_reason, "step_limit")
        self.assertEqual(store.read_updates()[0].status, "UNCHANGED")
        self.assertEqual(store.active().snapshot_id, "seed-v1")


if __name__ == "__main__":
    unittest.main()
