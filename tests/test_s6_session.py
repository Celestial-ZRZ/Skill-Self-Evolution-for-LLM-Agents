"""S6 T6.1：会话初始化、Active 视图、动态注入与运行溯源。"""

from __future__ import annotations

import json
import tempfile
import unittest
import uuid
from pathlib import Path

from skillevo.agent import AgentLoop
from skillevo.contracts import InjectedContext
from skillevo.dynamic_skill import (
    EMPTY_VIEW_DIGEST,
    build_dynamic_context,
    build_history_entry,
    build_run_provenance,
    dynamic_view_id,
)
from skillevo.evolution import InjectedSkill
from skillevo.evolution_store import SessionStore, SessionStoreError
from skillevo.experience import build_experience
from skillevo.retrieval import RetrievalConfig
from tests.s5_helpers import T0, RecordingClient, TerminalEnvironment
from tests.s6_helpers import (
    REPO_ROOT,
    make_dynamic_run,
    make_experience,
    make_history_entry,
    make_injected,
    make_skill,
    make_snapshot,
    make_task,
)


class SessionInitializationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "sessions"

    def tearDown(self):
        self._tmp.cleanup()

    def _seed_session(self, session_id: str = "seed-session") -> SessionStore:
        return SessionStore.create(
            self.root, session_id, library_mode="seed",
            seed_snapshot_dir=Path("skills/seed-v1"), snapshot_base=REPO_ROOT,
        )

    def _empty_session(self, session_id: str = "empty-session") -> SessionStore:
        return SessionStore.create(self.root, session_id, library_mode="empty")

    def test_seed_session_initializes_and_reopens(self):
        store = self._seed_session()
        self.assertEqual(store.metadata().library_mode, "seed")
        self.assertEqual(store.metadata().origin, "human_seed")
        self.assertEqual(store.metadata().seed_snapshot_id, "seed-v1")
        active = store.active()
        self.assertEqual(active.snapshot_id, "seed-v1")
        self.assertEqual(active.snapshot_dir, "skills/seed-v1")
        snapshot = store.load_active_snapshot()
        self.assertEqual(snapshot.skill_count, 5)
        self.assertEqual(snapshot.digest, active.snapshot_digest)
        checkpoint = store.checkpoint()
        self.assertEqual(checkpoint.active_snapshot_id, "seed-v1")
        self.assertEqual(checkpoint.next_task_sequence, 0)
        self.assertEqual(store.read_history(), ())
        self.assertEqual(store.read_provenance(), ())

        reopened = SessionStore.open(self.root, "seed-session", snapshot_base=REPO_ROOT)
        self.assertEqual(reopened.active(), active)
        self.assertEqual(reopened.load_active_snapshot().digest, snapshot.digest)

    def test_empty_session_initializes_without_snapshot(self):
        store = self._empty_session()
        self.assertEqual(store.metadata().library_mode, "empty")
        self.assertEqual(store.metadata().origin, "empty")
        self.assertIsNone(store.active().snapshot_id)
        self.assertIsNone(store.load_active_snapshot())
        self.assertIsNone(store.checkpoint().active_snapshot_id)
        self.assertEqual(store.checkpoint().next_task_sequence, 0)

    def test_loading_missing_run_snapshot_raises_session_error(self):
        store = self._empty_session()
        with self.assertRaisesRegex(SessionStoreError, "运行冻结快照无法读取或校验"):
            store.load_run_snapshot("missing-snapshot")

    def test_create_rejects_nonempty_session_dir(self):
        self._seed_session()
        with self.assertRaises(SessionStoreError):
            self._seed_session()

    def test_duplicate_skill_versions_are_rejected(self):
        with self.assertRaises(ValueError):
            make_snapshot((
                make_skill("same-skill", version=1),
                make_skill("same-skill", version=2),
            ))

    def test_open_rejects_tampered_active_digest(self):
        store = self._seed_session()
        active_path = store.session_dir / "active.json"
        checkpoint_path = store.session_dir / "checkpoint.json"
        active = json.loads(active_path.read_text(encoding="utf-8"))
        checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        active["snapshot_digest"] = "0" * 64
        checkpoint["active_snapshot_digest"] = "0" * 64
        active_path.write_text(json.dumps(active), encoding="utf-8")
        checkpoint_path.write_text(json.dumps(checkpoint), encoding="utf-8")
        with self.assertRaises(SessionStoreError):
            SessionStore.open(self.root, "seed-session", snapshot_base=REPO_ROOT)

    def test_open_rejects_checkpoint_history_mismatch(self):
        store = self._empty_session()
        entry = make_history_entry(
            session_id="empty-session",
            base_snapshot_id="s6-empty:empty-session",
            base_snapshot_digest=EMPTY_VIEW_DIGEST,
        )
        (store.session_dir / "history.jsonl").write_text(
            entry.model_dump_json() + "\n", encoding="utf-8"
        )
        with self.assertRaises(SessionStoreError):
            SessionStore.open(self.root, "empty-session")

    def test_sessions_are_isolated(self):
        seed = self._seed_session("s1")
        empty = self._empty_session("s2")
        entry = make_history_entry(
            session_id="s1", task_sequence=0, base_snapshot_id="seed-v1",
            base_snapshot_digest=seed.active().snapshot_digest,
            injected_skills=(make_injected("alfworld-locate-object", 1),),
        )
        seed.append_history(entry)
        self.assertEqual(seed.checkpoint().next_task_sequence, 1)
        self.assertEqual(empty.checkpoint().next_task_sequence, 0)
        self.assertEqual(empty.read_history(), ())
        reopened_seed = SessionStore.open(self.root, "s1", snapshot_base=REPO_ROOT)
        reopened_empty = SessionStore.open(self.root, "s2")
        self.assertEqual(len(reopened_seed.read_history()), 1)
        self.assertEqual(reopened_empty.read_history(), ())

    def test_append_history_rejects_out_of_order_sequence(self):
        store = self._empty_session()
        entry = make_history_entry(
            session_id="empty-session", task_sequence=1,
            base_snapshot_id="s6-empty:empty-session", base_snapshot_digest=EMPTY_VIEW_DIGEST,
        )
        with self.assertRaises(SessionStoreError):
            store.append_history(entry)

    def test_history_read_respects_max_sequence(self):
        store = self._empty_session()
        first = make_history_entry(
            session_id="empty-session", task_sequence=0, task_instance_id="task-1",
            run_id=uuid.UUID("33333333-3333-4333-8333-333333333333"),
            base_snapshot_id="s6-empty:empty-session", base_snapshot_digest=EMPTY_VIEW_DIGEST,
        )
        second = make_history_entry(
            session_id="empty-session", task_sequence=1, task_instance_id="task-2",
            run_id=uuid.UUID("44444444-4444-4444-8444-444444444444"),
            base_snapshot_id="s6-empty:empty-session", base_snapshot_digest=EMPTY_VIEW_DIGEST,
        )
        store.append_history(first)
        store.append_history(second)
        self.assertEqual(store.read_history(max_task_sequence=0), (first,))
        self.assertEqual(len(store.read_history(max_task_sequence=1)), 2)


class DynamicContextTests(unittest.TestCase):
    def test_only_active_skills_are_injected(self):
        task = make_task()
        snapshot = make_snapshot((
            make_skill("active-skill", status="active", name="clean mug",
                       keywords=("mug", "cabinet"), task_types=(task.task_type,)),
            make_skill("retired-skill", status="retired", name="clean mug",
                       keywords=("mug", "cabinet"), task_types=(task.task_type,)),
            make_skill("candidate-skill", status="candidate", name="clean mug",
                       keywords=("mug", "cabinet"), task_types=(task.task_type,)),
            make_skill("probation-skill", status="probation", name="clean mug",
                       keywords=("mug", "cabinet"), task_types=(task.task_type,)),
        ))
        context = build_dynamic_context(task, snapshot, session_id="session-1")
        self.assertEqual(context.mode, "dynamic_skill")
        self.assertEqual(context.skill_snapshot_id, "unit-snapshot")
        self.assertEqual(context.source, "dynamic-skill-view:unit-snapshot")
        self.assertEqual(context.skill_ids, ("active-skill",))
        self.assertIn("active-skill@v1", context.content)
        for inactive in ("retired-skill", "candidate-skill", "probation-skill"):
            self.assertNotIn(inactive, context.content)

    def test_inactive_skills_do_not_consume_top_k(self):
        task = make_task()
        snapshot = make_snapshot((
            make_skill("inactive-first", status="retired", name="clean mug",
                       keywords=("mug", "cabinet"), task_types=(task.task_type,)),
            make_skill("active-second", status="active", name="clean mug", keywords=("mug", "cabinet")),
            make_skill("active-third", status="active", name="clean mug", keywords=("mug", "cabinet")),
        ))
        context = build_dynamic_context(
            task, snapshot, session_id="session-1", config=RetrievalConfig(top_k=1),
        )
        self.assertEqual(context.skill_ids, ("active-second",))

    def test_zero_active_uses_fallback_and_keeps_dynamic_mode(self):
        snapshot = make_snapshot((
            make_skill("old-skill", status="retired", name="clean mug", keywords=("mug",)),
        ))
        context = build_dynamic_context(make_task(), snapshot, session_id="session-1")
        self.assertEqual(context.mode, "dynamic_skill")
        self.assertEqual(context.skill_snapshot_id, "unit-snapshot")
        self.assertEqual(context.skill_ids, ())
        self.assertEqual(context.content, RetrievalConfig().fallback_text + "\n")

    def test_empty_library_uses_synthetic_view(self):
        context = build_dynamic_context(make_task(), None, session_id="empty-session")
        view_id = dynamic_view_id("empty-session")
        self.assertEqual(context.skill_snapshot_id, view_id)
        self.assertEqual(context.source, f"dynamic-skill-view:{view_id}")
        self.assertEqual(context.skill_ids, ())
        self.assertEqual(context.mode, "dynamic_skill")
        self.assertEqual(len(EMPTY_VIEW_DIGEST), 64)

    def test_dynamic_run_records_dynamic_mode(self):
        task = make_task()
        snapshot = make_snapshot((
            make_skill("active-skill", name="clean mug", keywords=("mug", "cabinet")),
        ))
        context = build_dynamic_context(task, snapshot, session_id="session-1")
        client = RecordingClient()
        run = AgentLoop(TerminalEnvironment(), client, max_steps=2).run_task(task, context)
        self.assertEqual(run.execution.mode, "dynamic_skill")
        self.assertEqual(run.execution.context_source, context.source)
        self.assertEqual(run.execution.skill_snapshot_id, "unit-snapshot")
        self.assertEqual(run.execution.injected_skill_ids, ("active-skill",))
        self.assertIn("active-skill@v1", client.prompts[0])


class ProvenanceTests(unittest.TestCase):
    def test_provenance_matches_dynamic_run(self):
        snapshot = make_snapshot((
            make_skill("active-skill", name="clean mug", keywords=("mug",)),
        ))
        context = build_dynamic_context(make_task(), snapshot, session_id="s1")
        run = make_dynamic_run(context)
        experience = build_experience(run, created_at=T0)
        provenance = build_run_provenance(
            session_id="s1", run=run, experience=experience, snapshot=snapshot,
            context=context, created_at=T0,
        )
        self.assertEqual(provenance.base_snapshot_id, "unit-snapshot")
        self.assertEqual(provenance.base_snapshot_digest, snapshot.digest)
        self.assertEqual(provenance.injected_skills, (make_injected("active-skill", 1),))
        self.assertEqual(provenance.task_instance_id, run.task.task_id)
        self.assertEqual(provenance.context_source, context.source)

    def test_provenance_rejects_non_dynamic_and_test_split(self):
        snapshot = make_snapshot((make_skill("active-skill", name="clean mug", keywords=("mug",)),))
        context = build_dynamic_context(make_task(), snapshot, session_id="s1")
        run = make_dynamic_run(context)
        experience = build_experience(run, created_at=T0)

        no_skill_run = AgentLoop(
            TerminalEnvironment(), RecordingClient(), max_steps=2,
        ).run_task(make_task())
        no_skill_experience = build_experience(no_skill_run, created_at=T0)
        with self.assertRaisesRegex(ValueError, "dynamic_skill"):
            build_run_provenance(
                session_id="s1", run=no_skill_run, experience=no_skill_experience,
                snapshot=snapshot, context=context,
            )

        test_task = make_task(dataset_split="test")
        test_context = build_dynamic_context(test_task, snapshot, session_id="s1")
        test_run = make_dynamic_run(test_context, task=test_task)
        test_experience = build_experience(test_run, created_at=T0)
        with self.assertRaisesRegex(ValueError, "train"):
            build_run_provenance(
                session_id="s1", run=test_run, experience=test_experience,
                snapshot=snapshot, context=test_context,
            )

    def test_provenance_rejects_forged_or_inactive_skill(self):
        snapshot = make_snapshot((
            make_skill("active-skill"),
            make_skill("retired-skill", status="retired"),
        ))
        forged_context = InjectedContext(
            content="forged", source="dynamic-skill-view:unit-snapshot",
            skill_snapshot_id="unit-snapshot", skill_ids=("missing",), mode="dynamic_skill",
        )
        forged_run = make_dynamic_run(forged_context)
        forged_experience = build_experience(forged_run, created_at=T0)
        with self.assertRaisesRegex(ValueError, "不在当前快照"):
            build_run_provenance(
                session_id="s1", run=forged_run, experience=forged_experience,
                snapshot=snapshot, context=forged_context,
            )

        inactive_context = InjectedContext(
            content="inactive", source="dynamic-skill-view:unit-snapshot",
            skill_snapshot_id="unit-snapshot", skill_ids=("retired-skill",), mode="dynamic_skill",
        )
        inactive_run = make_dynamic_run(inactive_context)
        inactive_experience = build_experience(inactive_run, created_at=T0)
        with self.assertRaisesRegex(ValueError, "active"):
            build_run_provenance(
                session_id="s1", run=inactive_run, experience=inactive_experience,
                snapshot=snapshot, context=inactive_context,
            )

    def test_provenance_rejects_context_and_experience_mismatch(self):
        first = make_snapshot((make_skill("active-skill", keywords=("mug",)),), snapshot_id="first")
        second = make_snapshot((make_skill("active-skill", keywords=("mug",)),), snapshot_id="second")
        context = build_dynamic_context(make_task(), first, session_id="s1")
        run = make_dynamic_run(context)
        experience = build_experience(run, created_at=T0)
        with self.assertRaisesRegex(ValueError, "当前快照"):
            build_run_provenance(
                session_id="s1", run=run, experience=experience, snapshot=second, context=context,
            )

        other_run = make_dynamic_run(
            context, run_id=uuid.UUID("55555555-5555-4555-8555-555555555555"),
        )
        other_experience = build_experience(other_run, created_at=T0)
        with self.assertRaisesRegex(ValueError, "run_id"):
            build_run_provenance(
                session_id="s1", run=run, experience=other_experience, snapshot=first, context=context,
            )

    def test_history_entry_matches_run_and_provenance(self):
        snapshot = make_snapshot((make_skill("active-skill", keywords=("mug",)),))
        context = build_dynamic_context(make_task(), snapshot, session_id="s1")
        run = make_dynamic_run(context)
        experience = build_experience(run, created_at=T0)
        provenance = build_run_provenance(
            session_id="s1", run=run, experience=experience, snapshot=snapshot,
            context=context, created_at=T0,
        )
        entry = build_history_entry(
            session_id="s1", task_sequence=0, run=run, experience=experience,
            provenance=provenance, committed_at=T0,
        )
        self.assertEqual(entry.task_text, run.task.task_text)
        self.assertEqual(entry.task_instance_id, run.task.task_id)
        self.assertEqual(entry.base_snapshot_id, "unit-snapshot")
        self.assertEqual(entry.base_snapshot_digest, snapshot.digest)
        self.assertEqual(entry.injected_skills, provenance.injected_skills)

    def test_store_records_provenance_and_rejects_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore.create(
                Path(tmp) / "sessions", "s1", library_mode="seed",
                seed_snapshot_dir=Path("skills/seed-v1"), snapshot_base=REPO_ROOT,
            )
            snapshot = store.load_active_snapshot()
            context = build_dynamic_context(make_task(), snapshot, session_id="s1")
            run = make_dynamic_run(context)
            experience = build_experience(run, created_at=T0)
            provenance = build_run_provenance(
                session_id="s1", run=run, experience=experience, snapshot=snapshot,
                context=context, created_at=T0,
            )
            path = store.write_provenance(provenance)
            self.assertTrue(path.exists())
            self.assertEqual(store.read_provenance(), (provenance,))
            with self.assertRaises(SessionStoreError):
                store.write_provenance(provenance)


if __name__ == "__main__":
    unittest.main()
