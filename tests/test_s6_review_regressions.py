"""独立 PR 审查回归：运行权限、预算、故障隔离与持久恢复。"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from skillevo.evolution import TaskBudgetState
from skillevo.evolution_loop import BudgetSettings, ProposalBudget, SkillUpdater, UpdateBudget
from skillevo.evolution_store import SessionStore, SessionStoreError
from skillevo.llm import ErrorCode, ModelCallError
from tests.s5_helpers import T0, RecordingClient
from tests.s6_helpers import REPO_ROOT
from tests.test_s6_budget import (
    AllPassReviewer, PayloadAwareGenerator, add_payload, make_session,
    make_settings, make_store, tasks,
)
from tests.test_s6_updater import make_gate, make_proposal


class ReviewRegressions(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self.tmpdir.name)
        self.store = make_store(self.tmp)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_config_cannot_raise_approved_caps(self):
        for field, maximum in (
            ('max_llm_request_attempts_per_task', 12), ('technical_retries', 2),
            ('format_repairs', 1), ('quality_revisions', 1), ('conflict_regenerations', 1),
            ('max_consecutive_update_errors', 3), ('max_consecutive_run_errors', 2),
        ):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                BudgetSettings(**{field: maximum + 1})
        with self.assertRaises(ValidationError):
            ProposalBudget(max_attempts=13)

    def test_generator_auth_failure_pauses_first_task(self):
        generator = PayloadAwareGenerator([ModelCallError(ErrorCode.HTTP, http_status=401), add_payload])
        session = make_session(self.store, generator, tasks_list=tasks(2), settings=make_settings(self.tmp))
        result = session.run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(len(result.outcomes), 1)
        self.assertEqual(len(generator.calls), 1)
        self.assertEqual(self.store.checkpoint().pause.code, 'CONFIG_ERROR')

    def test_reviewer_auth_failure_pauses_first_task(self):
        reviewer = PayloadAwareGenerator([ModelCallError(ErrorCode.HTTP, http_status=403)])
        session = make_session(self.store, PayloadAwareGenerator([add_payload, add_payload]),
                               tasks_list=tasks(2), settings=make_settings(self.tmp, gate_mode='quality_gated'),
                               reviewer=reviewer)
        result = session.run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(len(result.outcomes), 1)
        self.assertEqual(len(reviewer.calls), 1)

    def test_stale_budget_handles_cannot_erase_attempts(self):
        state = TaskBudgetState(task_index=0, task_sequence=0, task_instance_id='task-0')
        a = UpdateBudget(self.store, state, BudgetSettings())
        b = UpdateBudget(self.store, state, BudgetSettings())
        a.request()
        b.request()
        self.assertEqual(self.store.checkpoint().task_budget.llm_request_attempts, 2)

    def test_reviewer_retries_and_repairs_share_task_budget(self):
        from tests.test_s6_gate import ScriptedClient, l2_json
        reviewer = ScriptedClient([ModelCallError(ErrorCode.TIMEOUT), 'bad-json', l2_json()])
        session = make_session(self.store, PayloadAwareGenerator([add_payload]),
                               tasks_list=tasks(1), settings=make_settings(self.tmp, gate_mode='quality_gated'),
                               reviewer=reviewer)
        result = session.run(created_at=T0)
        self.assertFalse(result.paused, result.pause_reason)
        self.assertEqual(result.outcomes[0].status, 'UPDATED')
        self.assertEqual(result.outcomes[0].budget.llm_request_attempts, 4)
        self.assertEqual(result.outcomes[0].budget.technical_retries, 1)
        self.assertEqual(result.outcomes[0].budget.format_repairs, 1)

    def test_offline_session_refuses_paid_client_before_action(self):
        generator = PayloadAwareGenerator([add_payload])
        generator.description = generator.description.model_copy(update={'provider': 'deepseek'})
        action = RecordingClient()
        session = make_session(self.store, generator, tasks_list=tasks(1),
                               settings=make_settings(self.tmp), action_client=action)
        result = session.run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(generator.calls, [])
        self.assertEqual(self.store.read_history(), ())

    def test_missing_active_sidecar_is_not_accepted(self):
        proposal = make_proposal(self.store, update_id='upd:one', proposal_id='prop:one')
        SkillUpdater(self.store).apply(proposal, make_gate(proposal), created_at=T0)
        (self.store.snapshots_dir / self.store.active().snapshot_id / 's6_meta.json').unlink()
        with self.assertRaises(SessionStoreError):
            self.store.load_active_snapshot()

    def test_recover_after_checkpoint_before_commit_event(self):
        proposal = make_proposal(self.store, update_id='upd:one', proposal_id='prop:one')
        updater = SkillUpdater(self.store)
        prepared = updater.prepare(proposal, make_gate(proposal), created_at=T0)
        with patch.object(self.store, 'append_update', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                updater.commit(prepared, created_at=T0)
        result = updater.recover(created_at=T0)
        self.assertEqual(result.status, 'COMMITTED')
        self.assertEqual(len(self.store.read_updates()), 1)
        updater.recover(created_at=T0)
        self.assertEqual(len(self.store.read_updates()), 1)

    def test_restart_continues_saved_proposal_without_replaying_action(self):
        session = make_session(self.store, PayloadAwareGenerator([add_payload]),
                               tasks_list=tasks(1), settings=make_settings(self.tmp))
        append = session._append_stage
        def crash(*args, **kwargs):
            result = append(*args, **kwargs)
            if result.stage == 'PROPOSAL':
                raise KeyboardInterrupt
            return result
        with patch.object(session, '_append_stage', side_effect=crash):
            with self.assertRaises(KeyboardInterrupt):
                session.run(created_at=T0)
        reopened = SessionStore.open(self.tmp / 'sessions', 's1', snapshot_base=REPO_ROOT)
        generator = PayloadAwareGenerator([])
        restart = make_session(reopened, generator, tasks_list=tasks(1), settings=make_settings(self.tmp))
        with patch('skillevo.evolution_loop.run_logged_task', side_effect=AssertionError('replayed action')):
            result = restart.run(created_at=T0)
        self.assertFalse(result.paused, result.pause_reason)
        self.assertEqual(result.outcomes[0].status, 'UPDATED')
        self.assertEqual(result.outcomes[0].budget.llm_request_attempts, 1)
        self.assertEqual(generator.calls, [])


if __name__ == '__main__':
    unittest.main()
