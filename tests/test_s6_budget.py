"""S6 T6.7：持久预算、熔断、检查点恢复与冲突重生成。"""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from skillevo.contracts import GenerationParameters, ModelDescription, TaskSpec
from skillevo.evolution import EvolutionRecord, SessionCheckpoint, TaskBudgetState
from skillevo.evolution_loop import (
    LearningSession,
    S6Settings,
    StageRecord,
    TaskOutcome,
    UpdateBudget,
    UpdateBudgetExceeded,
    UpdateConflictError,
)
from skillevo.evolution_store import SessionStore
from skillevo.llm import Completion, ErrorCode, ModelCallError
from skillevo.retrieval import RetrievalConfig
from tests.s5_helpers import T0, RecordingClient, TerminalEnvironment
from tests.s6_helpers import REPO_ROOT, make_task

POSIX_ONLY = unittest.skipUnless(
    importlib.util.find_spec("fcntl") is not None, "T6.7 使用 runlog/session fcntl"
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
        if not self._scripts:
            raise ModelCallError(ErrorCode.MOCK_EXHAUSTED)
        script = self._scripts.pop(0)
        if isinstance(script, Exception):
            raise script
        if isinstance(script, str):
            content = script
        else:
            payload = json.loads(messages[1].content)
            content = json.dumps(script(payload), ensure_ascii=False)
        return Completion(
            content=content, model_id="mock-generator-v1", finish_reason="stop",
        )


class AllPassReviewer:
    description = ModelDescription(
        provider="mock", model_id="mock-reviewer-v1", parameters=GenerationParameters(),
    )

    def __init__(self, partial_calls=0):
        self.partial_calls = partial_calls
        self.calls = []

    def complete(self, messages):
        self.calls.append(list(messages))
        def dim(status="PASS", issues=()):
            return {
                "status": status, "issues": list(issues), "sources": [],
                "repairable": status != "PASS", "suggestion": None,
            }
        partial = len(self.calls) <= self.partial_calls
        payload = {
            "d1": dim("PARTIAL", ("needs revision",)) if partial else dim(),
            "d2": dim(), "d3": dim(), "d4": dim(), "d5": dim(),
        }
        return Completion(
            content=json.dumps(payload), model_id="mock-reviewer-v1", finish_reason="stop",
        )


class SequencedActionClient:
    description = ModelDescription(
        provider="mock", model_id="mock-action", parameters=GenerationParameters(),
    )

    def __init__(self, failures=0):
        self.failures = failures
        self.calls = 0

    def complete(self, messages):
        self.calls += 1
        if self.calls <= self.failures:
            raise ModelCallError(ErrorCode.TIMEOUT)
        return Completion(content='{"action":"look"}', model_id="mock-action", finish_reason="stop")


class FakeUpdater:
    def __init__(self, conflicts=1):
        self.remaining = conflicts

    def apply(self, proposal, gate_result, *, created_at=None):
        if self.remaining > 0:
            self.remaining -= 1
            raise UpdateConflictError(
                "stale base", expected_base="expected", actual_base="actual",
            )
        return EvolutionRecord(
            event_id=f"evt:{uuid.uuid4()}", update_id=proposal.update_id,
            proposal_id=proposal.proposal_id, gate_result_id=gate_result.gate_result_id,
            decision="ACCEPT", operation=proposal.operation,
            from_snapshot_id=proposal.base_snapshot_id,
            from_snapshot_digest=proposal.base_snapshot_digest,
            to_snapshot_id="s6-conflict", to_snapshot_digest="0" * 64,
            status="UPDATED", created_at=created_at or T0,
        )


def _current(payload):
    return payload["current_experience"]["experience_id"], payload["current_run"]["run_id"]


def _draft(skill_id, exp_id):
    return {
        "skill_id": skill_id, "skill_name": f"Skill {skill_id}",
        "description": "Reusable guidance.",
        "applicable_conditions": ["When the task matches."],
        "procedure": ["Do the matching action."],
        "pitfalls": [], "keywords": ["mug", "cabinet"],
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
    return {"inference_id": "i1", "text": "Reusable.", "based_on_claim_ids": ["c1"]}


def add_payload(payload, skill_id="new-skill"):
    exp_id, run_id = _current(payload)
    return {
        "operation": "ADD", "target_skill_id": None, "target_version": None,
        "skill_draft": _draft(skill_id, exp_id), "retire_skill_ids": [],
        "retire_reason": None, "source_experience_ids": [exp_id],
        "source_run_ids": [run_id], "observations": [_observation(exp_id)],
        "inferences": [_inference()], "rationale": "Add.",
    }


def existing_add_payload(payload):
    return add_payload(payload, "alfworld-locate-object")


def tasks(count: int) -> tuple[TaskSpec, ...]:
    return tuple(
        make_task(
            task_id=f"task-{index}", task_text="Put a clean mug in the cabinet.",
            task_type="pick_clean_then_place_in_recep",
        )
        for index in range(count)
    )


def make_store(tmp: Path) -> SessionStore:
    return SessionStore.create(
        tmp / "sessions", "s1", library_mode="seed",
        seed_snapshot_dir=Path("skills/seed-v1"), snapshot_base=REPO_ROOT,
    )


def make_settings(tmp: Path, *, gate_mode="naive") -> S6Settings:
    return S6Settings(
        experiment_id="s6-budget", session_id="s1", gate_mode=gate_mode,
        max_steps=2, logs_dir=tmp / "logs", session_root=tmp / "sessions",
        retrieval=RetrievalConfig(top_k=10),
    )


def make_session(store, generator, *, tasks_list, settings, reviewer=None, action_client=None):
    return LearningSession(
        store, TerminalEnvironment(), action_client or RecordingClient(), generator,
        tasks_list, settings=settings, output_dir=Path(settings.logs_dir),
        reviewer_client=reviewer,
    )


@POSIX_ONLY
class BudgetTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_hard_cap_and_persistence(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp)
        state = TaskBudgetState(
            task_index=0, task_sequence=0, task_instance_id="task-0",
        )
        checkpoint = store.checkpoint()
        store.write_checkpoint(SessionCheckpoint.model_validate({
            **checkpoint.model_dump(), "task_budget": state, "updated_at": T0,
        }))
        tracker = UpdateBudget(store, state, settings.budget)
        for _ in range(12):
            tracker.request()
        with self.assertRaises(UpdateBudgetExceeded):
            tracker.request()

        reopened = SessionStore.open(self.tmp / "sessions", "s1", snapshot_base=REPO_ROOT)
        persisted = reopened.checkpoint().task_budget
        self.assertEqual(persisted.llm_request_attempts, 12)
        restarted = UpdateBudget(reopened, persisted, settings.budget)
        with self.assertRaises(UpdateBudgetExceeded):
            restarted.request()

    def test_specific_retry_limits(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp)
        state = TaskBudgetState(task_index=0, task_sequence=0, task_instance_id="task-0")
        tracker = UpdateBudget(store, state, settings.budget)
        tracker.technical_retry()
        tracker.technical_retry()
        with self.assertRaises(UpdateBudgetExceeded):
            tracker.technical_retry()
        tracker.format_repair()
        with self.assertRaises(UpdateBudgetExceeded):
            tracker.format_repair()
        tracker.quality_revision()
        with self.assertRaises(UpdateBudgetExceeded):
            tracker.quality_revision()
        tracker.conflict_regeneration()
        with self.assertRaises(UpdateBudgetExceeded):
            tracker.conflict_regeneration()

    def test_cross_call_format_repair_pauses_and_resumes(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp, gate_mode="quality_gated")
        generator = PayloadAwareGenerator(["bad-json", add_payload, "bad-json", add_payload])
        reviewer = AllPassReviewer(partial_calls=1)
        session = make_session(
            store, generator, tasks_list=tasks(2), settings=settings,
            reviewer=reviewer, action_client=RecordingClient(),
        )
        outcome = session.run(created_at=T0)
        self.assertTrue(outcome.paused)
        self.assertIn("format_repairs", outcome.pause_reason)
        self.assertEqual(outcome.outcomes[0].status, "PAUSED")
        pause = store.checkpoint().pause
        self.assertIsNotNone(pause)
        self.assertEqual(pause.code, "BUDGET_EXHAUSTED")
        self.assertIsNone(store.checkpoint().task_budget)
        self.assertEqual(len(generator.calls), 3)
        self.assertEqual(len(reviewer.calls), 1)

        session.resume("人工核验：修复器额度已用尽，任务 0 放弃")
        continued = session.run(created_at=T0)
        self.assertFalse(continued.paused, continued.pause_reason)
        self.assertEqual(
            [item.status for item in continued.outcomes], ["PAUSED", "UPDATED"],
        )

    def test_update_error_circuit_and_resume(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp)
        failures = [ModelCallError(ErrorCode.TIMEOUT) for _ in range(9)]
        generator = PayloadAwareGenerator([*failures, add_payload])
        session = make_session(
            store, generator, tasks_list=tasks(4), settings=settings,
        )
        outcome = session.run(created_at=T0)
        self.assertTrue(outcome.paused)
        self.assertEqual([item.status for item in outcome.outcomes], ["UPDATE_ERROR"] * 3)
        self.assertEqual(store.checkpoint().pause.code, "UPDATE_ERROR_CIRCUIT")
        self.assertEqual(store.checkpoint().consecutive_update_errors, 3)

        session.resume("人工核验：上游超时已恢复")
        continued = session.run(created_at=T0)
        self.assertFalse(continued.paused, continued.pause_reason)
        self.assertEqual(
            [item.status for item in continued.outcomes],
            ["UPDATE_ERROR", "UPDATE_ERROR", "UPDATE_ERROR", "UPDATED"],
        )

    def test_run_error_circuit_and_resume(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp)
        generator = PayloadAwareGenerator([add_payload])
        session = make_session(
            store, generator, tasks_list=tasks(3), settings=settings,
            action_client=SequencedActionClient(failures=2),
        )
        outcome = session.run(created_at=T0)
        self.assertTrue(outcome.paused)
        self.assertEqual([item.status for item in outcome.outcomes], ["RUN_ERROR", "RUN_ERROR"])
        self.assertEqual(store.checkpoint().pause.code, "RUN_ERROR_CIRCUIT")
        self.assertEqual(store.checkpoint().consecutive_run_errors, 2)

        session.resume("人工核验：动作模型超时已恢复")
        continued = session.run(created_at=T0)
        self.assertFalse(continued.paused, continued.pause_reason)
        self.assertEqual(
            [item.status for item in continued.outcomes],
            ["RUN_ERROR", "RUN_ERROR", "UPDATED"],
        )

    def test_reject_resets_update_error_streak(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp)
        timeouts = [ModelCallError(ErrorCode.TIMEOUT) for _ in range(3)]
        script = [
            *timeouts, *timeouts, existing_add_payload, *timeouts, *timeouts,
        ]
        session = make_session(
            store, PayloadAwareGenerator(script), tasks_list=tasks(5),
            settings=settings,
        )
        outcome = session.run(created_at=T0)
        self.assertFalse(outcome.paused, outcome.pause_reason)
        self.assertEqual(
            [item.status for item in outcome.outcomes],
            ["UPDATE_ERROR", "UPDATE_ERROR", "REJECTED", "UPDATE_ERROR", "UPDATE_ERROR"],
        )
        self.assertEqual(store.checkpoint().consecutive_update_errors, 2)

    def test_conflict_regeneration_once(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp)
        generator = PayloadAwareGenerator([add_payload, add_payload])
        session = make_session(
            store, generator, tasks_list=tasks(1), settings=settings,
        )
        session.updater = FakeUpdater(conflicts=1)
        outcome = session.run(created_at=T0)
        self.assertFalse(outcome.paused, outcome.pause_reason)
        self.assertEqual(outcome.outcomes[0].status, "UPDATED")
        self.assertEqual(outcome.outcomes[0].budget.conflict_regenerations, 1)
        self.assertEqual(len(generator.calls), 2)
        stages = store.read_records("stages.jsonl", StageRecord)
        self.assertEqual(
            [item.stage for item in stages],
            ["EVIDENCE", "PROPOSAL", "GATE", "CONFLICT", "GATE", "UPDATE"],
        )

    def test_second_conflict_pauses(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp)
        generator = PayloadAwareGenerator([add_payload, add_payload])
        session = make_session(
            store, generator, tasks_list=tasks(1), settings=settings,
        )
        session.updater = FakeUpdater(conflicts=2)
        outcome = session.run(created_at=T0)
        self.assertTrue(outcome.paused)
        self.assertEqual(outcome.outcomes[0].status, "PAUSED")
        self.assertEqual(store.checkpoint().pause.code, "CONFLICT")
        self.assertEqual(outcome.outcomes[0].budget.conflict_regenerations, 1)

    def test_exhausting_all_twelve_attempts_pauses(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp)
        timeouts = [ModelCallError(ErrorCode.TIMEOUT) for _ in range(12)]
        session = make_session(
            store, PayloadAwareGenerator(timeouts), tasks_list=tasks(1),
            settings=settings,
        )
        budget_for = session._budget_for
        def nearly_exhausted(*args, **kwargs):
            tracker = budget_for(*args, **kwargs)
            for _ in range(11):
                tracker.request()
            return tracker
        with patch.object(session, '_budget_for', side_effect=nearly_exhausted):
            outcome = session.run(created_at=T0)
        self.assertTrue(outcome.paused)
        self.assertEqual(outcome.outcomes[0].status, "PAUSED")
        self.assertEqual(outcome.outcomes[0].budget.llm_request_attempts, 12)
        self.assertEqual(store.checkpoint().pause.code, "BUDGET_EXHAUSTED")

    def test_final_update_error_is_not_retried_after_restart(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp)
        task_list = tasks(1)
        session = make_session(
            store, PayloadAwareGenerator([]), tasks_list=task_list, settings=settings,
        )
        outcome = session.run(created_at=T0)
        self.assertFalse(outcome.paused)
        self.assertEqual([item.status for item in outcome.outcomes], ["UPDATE_ERROR"])

        reopened = SessionStore.open(self.tmp / "sessions", "s1", snapshot_base=REPO_ROOT)
        generator = PayloadAwareGenerator([add_payload])
        restarted = make_session(
            reopened, generator, tasks_list=task_list, settings=settings,
        )
        second = restarted.run(created_at=T0)
        self.assertFalse(second.paused)
        self.assertEqual([item.status for item in second.outcomes], ["UPDATE_ERROR"])
        self.assertEqual(generator.calls, [])

    def test_config_error_pauses(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp)
        session = make_session(
            store, PayloadAwareGenerator([]), tasks_list=tasks(1), settings=settings,
        )
        with patch(
            "skillevo.evolution_loop.build_dynamic_context",
            side_effect=ValueError("invalid retrieval config"),
        ):
            outcome = session.run(created_at=T0)
        self.assertTrue(outcome.paused)
        self.assertEqual(outcome.outcomes[0].status, "PAUSED")
        self.assertEqual(store.checkpoint().pause.code, "CONFIG_ERROR")
        self.assertIsNone(store.checkpoint().task_budget)

    def test_partial_task_pauses_until_manual_resume(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp)
        task_list = tasks(1)
        state = TaskBudgetState(
            task_index=0, task_sequence=0, task_instance_id=task_list[0].task_id,
        )
        checkpoint = store.checkpoint()
        store.write_checkpoint(SessionCheckpoint.model_validate({
            **checkpoint.model_dump(), "task_budget": state, "updated_at": T0,
        }))
        generator = PayloadAwareGenerator([])
        session = make_session(store, generator, tasks_list=task_list, settings=settings)
        outcome = session.run(created_at=T0)
        self.assertTrue(outcome.paused)
        self.assertEqual(store.checkpoint().pause.code, "STATE_UNVERIFIABLE")
        self.assertEqual(outcome.outcomes[0].status, "PAUSED")

        session.resume("人工核验：放弃未完成任务")
        continued = session.run(created_at=T0)
        self.assertFalse(continued.paused)
        self.assertEqual([item.status for item in continued.outcomes], ["PAUSED"])
        self.assertEqual(generator.calls, [])

    def test_restart_skips_processed_tasks_and_keeps_stage_records(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp)
        task_list = tasks(1)
        session = make_session(
            store, PayloadAwareGenerator([add_payload]), tasks_list=task_list,
            settings=settings,
        )
        outcome = session.run(created_at=T0)
        self.assertEqual(outcome.outcomes[0].status, "UPDATED")
        stages = store.read_records("stages.jsonl", StageRecord)
        self.assertIn("EVIDENCE", [item.stage for item in stages])
        self.assertIn("UPDATE", [item.stage for item in stages])

        reopened = SessionStore.open(self.tmp / "sessions", "s1", snapshot_base=REPO_ROOT)
        generator = PayloadAwareGenerator([])
        restarted = make_session(reopened, generator, tasks_list=task_list, settings=settings)
        second = restarted.run(created_at=T0)
        self.assertFalse(second.paused)
        self.assertEqual([item.status for item in second.outcomes], ["UPDATED"])
        self.assertEqual(generator.calls, [])

    def test_restart_reloads_prior_task_evidence_for_next_task(self):
        store = make_store(self.tmp)
        settings = make_settings(self.tmp)
        task_list = tasks(2)
        first = make_session(
            store, PayloadAwareGenerator([add_payload]), tasks_list=task_list[:1],
            settings=settings,
        )
        initial = first.run(created_at=T0)
        self.assertEqual([item.status for item in initial.outcomes], ["UPDATED"])

        reopened = SessionStore.open(self.tmp / "sessions", "s1", snapshot_base=REPO_ROOT)
        generator = PayloadAwareGenerator([
            lambda payload: add_payload(payload, "second-skill"),
        ])
        restarted = make_session(
            reopened, generator, tasks_list=task_list, settings=settings,
        )
        second = restarted.run(created_at=T0)
        self.assertFalse(second.paused, second.pause_reason)
        self.assertEqual(
            [item.status for item in second.outcomes], ["UPDATED", "UPDATED"],
        )
        self.assertEqual(len(generator.calls), 1)
        proposal_stage = next(
            item for item in reopened.read_records("stages.jsonl", StageRecord)
            if item.task_index == 0 and item.stage == "PROPOSAL"
        )
        self.assertIsNotNone(proposal_stage.run)
        self.assertIsNotNone(proposal_stage.experience)


if __name__ == "__main__":
    unittest.main()
