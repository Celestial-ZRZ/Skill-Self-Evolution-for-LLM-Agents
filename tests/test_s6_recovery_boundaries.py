"""审查负例：阶段崩溃、历史正文、冲突身份和发布完整性。"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from skillevo.evolution_loop import (
    SkillUpdater, StageRecord, UpdateConflictError, UpdatePausedError,
)
from skillevo.evolution_store import SessionStore, SessionStoreError
from skillevo.experience_store import ExperienceStore
from skillevo.llm import ErrorCode, ModelCallError
from tests.s5_helpers import T0
from tests.s6_helpers import REPO_ROOT
from tests.test_s6_budget import (
    AllPassReviewer, FakeUpdater, PayloadAwareGenerator, add_payload,
    make_session, make_settings, make_store, tasks,
)
from tests.test_s6_updater import make_gate, make_proposal


class RecoveryBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self.tmpdir.name)
        self.store = make_store(self.tmp)

    def tearDown(self):
        self.tmpdir.cleanup()

    def reopen(self):
        return SessionStore.open(self.tmp / 'sessions', 's1', snapshot_base=REPO_ROOT)

    def test_history_contains_full_experience_and_run(self):
        generator = PayloadAwareGenerator([add_payload, lambda p: add_payload(p, 'second')])
        result = make_session(self.store, generator, tasks_list=tasks(2),
                              settings=make_settings(self.tmp)).run(created_at=T0)
        self.assertFalse(result.paused, result.pause_reason)
        history = json.loads(generator.calls[1][1].content)['history']
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]['experience']['experience_id'], result.outcomes[0].experience_id)
        self.assertEqual(history[0]['run']['run_id'], result.outcomes[0].run_id)
        self.assertTrue(history[0]['run']['steps'])
        stored = ExperienceStore(self.store.session_dir).read_all()
        self.assertEqual({exp.experience_id for exp in stored}, {o.experience_id for o in result.outcomes})

    def _crash_and_restart(self, stage, *, revision=False, conflict=False):
        settings = make_settings(self.tmp, gate_mode='quality_gated' if revision else 'naive')
        session = make_session(self.store, PayloadAwareGenerator([add_payload] * 3),
                               tasks_list=tasks(1), settings=settings,
                               reviewer=AllPassReviewer(partial_calls=1) if revision else None)
        if conflict:
            session.updater = FakeUpdater(conflicts=1)
        append = session._append_stage
        def crash(*args, **kwargs):
            record = append(*args, **kwargs)
            if record.stage == stage:
                raise KeyboardInterrupt
            return record
        with patch.object(session, '_append_stage', side_effect=crash):
            with self.assertRaises(KeyboardInterrupt):
                session.run(created_at=T0)
        generator = PayloadAwareGenerator([add_payload] * 2 if stage in ('EVIDENCE', 'GATE') else [])
        reviewer = AllPassReviewer()
        restarted = make_session(self.reopen(), generator, tasks_list=tasks(1), settings=settings,
                                 reviewer=reviewer if revision else None)
        if conflict:
            restarted.updater = FakeUpdater(conflicts=0)
        with patch('skillevo.evolution_loop.run_logged_task', side_effect=AssertionError('action replayed')):
            result = restarted.run(created_at=T0)
        self.assertFalse(result.paused, result.pause_reason)
        self.assertEqual(result.outcomes[0].status, 'UPDATED')
        self.assertEqual(len(self.store.read_history()), 1)
        self.assertEqual(len(self.store.read_provenance()), 1)
        if stage in ('REVISION_GATE', 'UPDATE'):
            self.assertEqual(len(reviewer.calls), 0)
        return result

    def test_resume_evidence(self):
        self._crash_and_restart('EVIDENCE')

    def test_resume_saved_gate(self):
        self._crash_and_restart('GATE')

    def test_resume_saved_revision(self):
        result = self._crash_and_restart('REVISION', revision=True)
        self.assertEqual(result.outcomes[0].budget.quality_revisions, 1)

    def test_resume_saved_revision_gate(self):
        self._crash_and_restart('REVISION_GATE', revision=True)

    def test_resume_saved_update(self):
        self._crash_and_restart('UPDATE')
        self.assertEqual(len(self.store.read_updates()), 1)

    def test_resume_saved_conflict_proposal(self):
        result = self._crash_and_restart('CONFLICT', conflict=True)
        self.assertEqual(result.outcomes[0].budget.conflict_regenerations, 1)
        self.assertEqual(result.outcomes[0].budget.llm_request_attempts, 2)
        stages = self.store.read_records('stages.jsonl', StageRecord)
        final = next(s for s in stages if s.stage == 'CONFLICT').proposal
        self.assertEqual(result.outcomes[0].proposal_id, final.proposal_id)

    def test_history_written_before_checkpoint_can_resume(self):
        session = make_session(self.store, PayloadAwareGenerator([add_payload]),
                               tasks_list=tasks(1), settings=make_settings(self.tmp))
        write = self.store.write_checkpoint
        def crash(checkpoint):
            if checkpoint.last_processed_task_sequence == 0:
                raise KeyboardInterrupt
            write(checkpoint)
        with patch.object(self.store, 'write_checkpoint', side_effect=crash):
            with self.assertRaises(KeyboardInterrupt):
                session.run(created_at=T0)
        restarted = make_session(self.reopen(), PayloadAwareGenerator([add_payload]),
                                 tasks_list=tasks(1), settings=make_settings(self.tmp))
        with patch('skillevo.evolution_loop.run_logged_task', side_effect=AssertionError('action replayed')):
            result = restarted.run(created_at=T0)
        self.assertFalse(result.paused, result.pause_reason)
        self.assertEqual(result.outcomes[0].status, 'UPDATED')

    def test_outcome_before_checkpoint_does_not_lose_error_streak(self):
        failures = [ModelCallError(ErrorCode.TIMEOUT)] * 6
        session = make_session(self.store, PayloadAwareGenerator(failures),
                               tasks_list=tasks(4), settings=make_settings(self.tmp))
        append = self.store.append_record
        def crash(filename, record):
            result = append(filename, record)
            if filename == 'outcomes.jsonl' and record.task_index == 1:
                raise KeyboardInterrupt
            return result
        with patch.object(self.store, 'append_record', side_effect=crash):
            with self.assertRaises(KeyboardInterrupt):
                session.run(created_at=T0)
        generator = PayloadAwareGenerator([ModelCallError(ErrorCode.TIMEOUT)] * 3 + [add_payload])
        result = make_session(self.reopen(), generator, tasks_list=tasks(4),
                              settings=make_settings(self.tmp)).run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(self.store.checkpoint().consecutive_update_errors, 3)
        self.assertEqual(len(result.outcomes), 3)
        self.assertEqual(len(generator.calls), 3)

    def test_revision_metadata_survives_conflict(self):
        session = make_session(self.store, PayloadAwareGenerator([add_payload] * 3),
                               tasks_list=tasks(1), settings=make_settings(self.tmp, gate_mode='quality_gated'),
                               reviewer=AllPassReviewer(partial_calls=1))
        session.updater = FakeUpdater(conflicts=1)
        result = session.run(created_at=T0)
        self.assertFalse(result.paused, result.pause_reason)
        stages = self.store.read_records('stages.jsonl', StageRecord)
        original = next(s for s in stages if s.stage == 'PROPOSAL').proposal
        revised = next(s for s in stages if s.stage == 'REVISION').proposal
        conflict = next(s for s in stages if s.stage == 'CONFLICT').proposal
        self.assertEqual(conflict.update_id, original.update_id)
        self.assertEqual(conflict.revision_attempt, 1)
        self.assertEqual(conflict.revision_of, revised.revision_of)

    def test_updater_rejects_unrelated_gate_update_id(self):
        proposal = make_proposal(self.store, update_id='upd:one', proposal_id='prop:one')
        gate = make_gate(proposal).model_copy(update={'update_id': 'upd:other'})
        with self.assertRaises(ValueError):
            SkillUpdater(self.store).apply(proposal, gate, created_at=T0)
        self.assertIsNone(self.store.checkpoint().pending_prepare)

    def test_idempotent_commit_still_checks_snapshot(self):
        updater = SkillUpdater(self.store)
        proposal = make_proposal(self.store, update_id='upd:one', proposal_id='prop:one')
        prepared = updater.prepare(proposal, make_gate(proposal), created_at=T0)
        updater.commit(prepared, created_at=T0)
        (self.store.snapshots_dir / prepared.snapshot_id / 's6_meta.json').unlink()
        with self.assertRaises((UpdatePausedError, SessionStoreError)):
            updater.commit(prepared, created_at=T0)

    def test_post_prepare_conflict_can_publish_with_same_logical_id(self):
        updater = SkillUpdater(self.store)
        stale = make_proposal(self.store, update_id='upd:one', proposal_id='prop:one')
        prepared = updater.prepare(stale, make_gate(stale), created_at=T0)
        # 模拟另一写者先提交；旧 Prepared 保留作审计，不能被覆盖。
        updater._abandon(prepared)
        other = make_proposal(self.store, update_id='upd:other', proposal_id='prop:other', skill_id='other')
        updater.apply(other, make_gate(other), created_at=T0)
        with self.assertRaises((UpdateConflictError, UpdatePausedError)):
            updater.commit(prepared, created_at=T0)
        rebased = make_proposal(self.store, update_id='upd:one', proposal_id='prop:rebased')
        record = updater.apply(rebased, make_gate(rebased), created_at=T0)
        self.assertEqual(record.update_id, stale.update_id)
        self.assertNotEqual(record.to_snapshot_id, prepared.snapshot_id)
        self.assertTrue((self.store.snapshots_dir / prepared.snapshot_id).is_dir())

    def test_resume_rejected_update_does_not_duplicate_events(self):
        def rejected(payload):
            return add_payload(payload, 'alfworld-locate-object')
        session = make_session(self.store, PayloadAwareGenerator([rejected]),
                               tasks_list=tasks(1), settings=make_settings(self.tmp))
        append = session._append_stage
        def crash(*args, **kwargs):
            record = append(*args, **kwargs)
            if record.stage == 'UPDATE':
                raise KeyboardInterrupt
            return record
        with patch.object(session, '_append_stage', side_effect=crash):
            with self.assertRaises(KeyboardInterrupt):
                session.run(created_at=T0)
        result = make_session(self.reopen(), PayloadAwareGenerator([]), tasks_list=tasks(1),
                              settings=make_settings(self.tmp)).run(created_at=T0)
        self.assertEqual(result.outcomes[0].status, 'REJECTED')
        self.assertEqual(len(self.store.read_updates()), 1)


if __name__ == '__main__':
    unittest.main()
