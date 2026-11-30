"""S6 T6.5：确定性 Skill Updater、PREPARE/COMMIT/RECOVER 与原子快照。"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import tempfile
import unittest
import uuid
from pathlib import Path

from skillevo.dynamic_skill import EMPTY_VIEW_DIGEST, dynamic_view_id
from skillevo.evolution import (
    ActivePointer,
    GateResult,
    Inference,
    L0Issue,
    L0Result,
    Observation,
    SkillDraft,
    SkillUpdateProposal,
)
from skillevo.evolution_loop import (
    PreparedUpdate,
    SkillUpdater,
    UpdateConflictError,
    UpdatePausedError,
)
from skillevo.evolution_store import SessionStore, SessionStoreError
from skillevo.skill_store import load_snapshot
from tests.s5_helpers import T0
from tests.s6_helpers import REPO_ROOT

POSIX_ONLY = unittest.skipUnless(
    importlib.util.find_spec("fcntl") is not None, "T6.5 的跨进程锁需要 POSIX fcntl"
)


def make_proposal(
    store: SessionStore,
    *,
    operation: str = "ADD",
    update_id: str,
    proposal_id: str,
    skill_id: str = "new-skill",
    target_id: str | None = None,
    target_version: int | None = None,
    retire_ids: tuple[str, ...] = (),
    base: tuple[str, str] | None = None,
) -> SkillUpdateProposal:
    active = store.active()
    if base is None:
        if active.snapshot_id is None:
            base_id, base_digest = dynamic_view_id(store.session_id), EMPTY_VIEW_DIGEST
        else:
            base_id, base_digest = active.snapshot_id, active.snapshot_digest
    else:
        base_id, base_digest = base
    draft = None
    if operation in ("ADD", "REVISE", "REVISE_RETIRE"):
        draft = SkillDraft(
            skill_id=target_id or skill_id,
            skill_name=f"Skill {target_id or skill_id}",
            description="Reusable guidance.",
            applicable_conditions=("When the task matches.",),
            procedure=("Do the matching action.",),
            keywords=("mug",),
            task_types=("pick_clean_then_place_in_recep",),
            source_experience_ids=("exp:source",),
        )
    observations = ()
    inferences = ()
    if operation != "NO_CHANGE":
        observations = (Observation(
            claim_id="c1", kind="task_result", source_ids=("exp:source",),
            text="The task succeeded.", data={"success": True},
        ),)
        inferences = (Inference(
            inference_id="i1", text="The action is reusable.", based_on_claim_ids=("c1",),
        ),)
    return SkillUpdateProposal(
        proposal_id=proposal_id,
        update_id=update_id,
        operation=operation,
        base_snapshot_id=base_id,
        base_snapshot_digest=base_digest,
        target_skill_id=target_id,
        target_version=target_version,
        skill_draft=draft,
        retire_skill_ids=retire_ids,
        retire_reason="specific locatable problem" if operation in ("RETIRE", "REVISE_RETIRE") else None,
        source_experience_ids=("exp:source",),
        source_run_ids=("run:source",),
        observations=observations,
        inferences=inferences,
        rationale="Use the evidence.",
        generator_model_id="mock-generator-v1",
        generator_prompt_version="s6-proposal-json-v1",
        created_at=T0,
    )


def make_gate(proposal: SkillUpdateProposal, decision: str = "ACCEPT") -> GateResult:
    return GateResult(
        gate_result_id=f"gate:{uuid.uuid4()}", proposal_id=proposal.proposal_id,
        update_id=proposal.update_id, gate_mode="naive", l0=L0Result(passed=True, issues=()),
        decision=decision, created_at=T0,
    )


@POSIX_ONLY
class UpdaterTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "sessions"
        self.store = SessionStore.create(
            self.root, "s1", library_mode="seed",
            seed_snapshot_dir=Path("skills/seed-v1"), snapshot_base=REPO_ROOT,
        )
        self.updater = SkillUpdater(self.store)

    def tearDown(self):
        self._tmp.cleanup()

    def _add(self, skill_id: str, update: str, proposal: str):
        item = make_proposal(
            self.store, operation="ADD", skill_id=skill_id,
            update_id=update, proposal_id=proposal,
        )
        return self.updater.apply(item, make_gate(item), created_at=T0)

    def test_add_prepare_commit_creates_immutable_snapshot(self):
        seed_digest = load_snapshot(REPO_ROOT / "skills" / "seed-v1").digest
        record = self._add("new-skill", "upd:1", "prop:1")
        self.assertEqual(record.status, "UPDATED")
        active = self.store.active()
        self.assertEqual(active.update_id, "upd:1")
        self.assertEqual(active.parent_snapshot_id, "seed-v1")
        self.assertEqual(active.parent_snapshot_digest, seed_digest)
        self.assertEqual(active.snapshot_dir, f"session:snapshots/{active.snapshot_id}")
        snapshot = self.store.load_active_snapshot()
        self.assertEqual(snapshot.snapshot_id, active.snapshot_id)
        self.assertTrue(any(
            skill.skill_id == "new-skill" and skill.version == 1 and skill.status == "active"
            for skill in snapshot.skills
        ))
        meta = self.store.read_snapshot_meta(active.snapshot_id)
        self.assertEqual(meta.parent_snapshot_id, "seed-v1")
        self.assertEqual(meta.update_id, "upd:1")
        self.assertEqual(meta.operation, "ADD")
        self.assertIsNone(self.store.checkpoint().pending_prepare)
        self.assertEqual(self.store.checkpoint().active_update_id, "upd:1")
        self.assertEqual(self.store.read_updates(), (record,))
        self.assertEqual(load_snapshot(REPO_ROOT / "skills" / "seed-v1").digest, seed_digest)

        reopened = SessionStore.open(self.root, "s1", snapshot_base=REPO_ROOT)
        self.assertEqual(reopened.active().snapshot_id, active.snapshot_id)
        self.assertEqual(reopened.load_active_snapshot().digest, snapshot.digest)

    def test_revise_creates_new_version_and_preserves_old_snapshot(self):
        self._add("alpha", "upd:1", "prop:1")
        first_active = self.store.active()
        first_snapshot = self.store.load_active_snapshot()
        item = make_proposal(
            self.store, operation="REVISE", target_id="alpha", target_version=1,
            update_id="upd:2", proposal_id="prop:2",
        )
        record = self.updater.apply(item, make_gate(item), created_at=T0)
        active = self.store.active()
        self.assertEqual(active.parent_snapshot_id, first_active.snapshot_id)
        self.assertEqual(record.from_snapshot_id, first_active.snapshot_id)
        self.assertEqual(record.to_snapshot_id, active.snapshot_id)
        snapshot = self.store.load_active_snapshot()
        alpha = next(skill for skill in snapshot.skills if skill.skill_id == "alpha")
        self.assertEqual((alpha.version, alpha.status), (2, "active"))
        old = self.store.load_session_snapshot(first_active.snapshot_id)
        self.assertEqual(old.digest, first_snapshot.digest)
        self.assertEqual(next(skill for skill in old.skills if skill.skill_id == "alpha").version, 1)

    def test_retire_marks_skill_retired(self):
        self._add("alpha", "upd:1", "prop:1")
        item = make_proposal(
            self.store, operation="RETIRE", target_id="alpha", target_version=1,
            update_id="upd:2", proposal_id="prop:2",
        )
        self.updater.apply(item, make_gate(item), created_at=T0)
        alpha = next(
            skill for skill in self.store.load_active_snapshot().skills
            if skill.skill_id == "alpha"
        )
        self.assertEqual((alpha.version, alpha.status), (2, "retired"))

    def test_revise_retire_is_atomic_in_one_snapshot(self):
        self._add("alpha", "upd:1", "prop:1")
        self._add("gamma", "upd:2", "prop:2")
        base_active = self.store.active()
        item = make_proposal(
            self.store, operation="REVISE_RETIRE", target_id="alpha", target_version=1,
            retire_ids=("gamma",), update_id="upd:3", proposal_id="prop:3",
        )
        record = self.updater.apply(item, make_gate(item), created_at=T0)
        self.assertEqual(record.operation, "REVISE_RETIRE")
        snapshot = self.store.load_active_snapshot()
        alpha = next(skill for skill in snapshot.skills if skill.skill_id == "alpha")
        gamma = next(skill for skill in snapshot.skills if skill.skill_id == "gamma")
        self.assertEqual((alpha.version, alpha.status), (2, "active"))
        self.assertEqual((gamma.version, gamma.status), (2, "retired"))
        self.assertEqual(self.store.active().parent_snapshot_id, base_active.snapshot_id)

    def test_no_change_and_reject_do_not_create_snapshots(self):
        before = self.store.active()
        unchanged = make_proposal(
            self.store, operation="NO_CHANGE", update_id="upd:1", proposal_id="prop:1",
        )
        record = self.updater.apply(
            unchanged, make_gate(unchanged, "UNCHANGED"), created_at=T0,
        )
        self.assertEqual(record.status, "UNCHANGED")
        rejected = make_proposal(
            self.store, operation="ADD", update_id="upd:2", proposal_id="prop:2",
        )
        reject_record = self.updater.apply(rejected, make_gate(rejected, "REJECT"), created_at=T0)
        self.assertEqual(reject_record.status, "REJECTED")
        self.assertEqual(self.store.active(), before)
        self.assertEqual(tuple(self.store.snapshots_dir.iterdir()), ())
        self.assertEqual([item.status for item in self.store.read_updates()], ["UNCHANGED", "REJECTED"])

    def test_rejected_retire_creates_no_snapshot(self):
        before = self.store.active()
        item = make_proposal(
            self.store, operation="RETIRE", target_id="alpha", target_version=1,
            update_id="upd:retire", proposal_id="prop:retire",
        )
        gate = GateResult(
            gate_result_id="gate:retire", proposal_id=item.proposal_id,
            update_id=item.update_id, gate_mode="quality_gated",
            l0=L0Result(
                passed=False,
                issues=(L0Issue(
                    code="RETIRE_SOURCE_COUNT",
                    message="独立退役至少需要两个不同任务实例的有效来源",
                ),),
            ),
            decision="REJECT", created_at=T0,
        )
        record = self.updater.apply(item, gate, created_at=T0)
        self.assertEqual(record.status, "REJECTED")
        self.assertEqual(self.store.active(), before)
        self.assertEqual(tuple(self.store.snapshots_dir.iterdir()), ())

    def test_prepare_is_idempotent_and_does_not_activate(self):
        item = make_proposal(self.store, operation="ADD", update_id="upd:1", proposal_id="prop:1")
        gate = make_gate(item)
        first = self.updater.prepare(item, gate, created_at=T0)
        self.assertEqual(self.store.active().snapshot_id, "seed-v1")
        self.assertIsNotNone(self.store.checkpoint().pending_prepare)
        second = self.updater.prepare(item, gate, created_at=T0)
        self.assertEqual(first, second)
        self.assertEqual(len([path for path in self.store.snapshots_dir.iterdir() if path.is_dir()]), 1)
        recovered = self.updater.recover(created_at=T0)
        self.assertEqual(recovered.status, "PREPARED")
        self.assertEqual(recovered.active.snapshot_id, "seed-v1")
        record = self.updater.commit(first, created_at=T0)
        self.assertEqual(record.status, "UPDATED")
        self.assertIsNone(self.store.checkpoint().pending_prepare)
        again = self.updater.commit(first, created_at=T0)
        self.assertEqual(again.event_id, record.event_id)
        self.assertEqual(len(self.store.read_updates()), 1)

    def test_apply_after_commit_is_idempotent(self):
        item = make_proposal(self.store, operation="ADD", update_id="upd:1", proposal_id="prop:1")
        gate = make_gate(item)
        first = self.updater.apply(item, gate, created_at=T0)
        second = self.updater.apply(item, gate, created_at=T0)
        self.assertEqual(second.event_id, first.event_id)
        self.assertEqual(len(self.store.read_updates()), 1)

    def test_conflict_does_not_overwrite_active(self):
        first = make_proposal(
            self.store, operation="ADD", skill_id="first", update_id="upd:1", proposal_id="prop:1",
        )
        second = make_proposal(
            self.store, operation="ADD", skill_id="second", update_id="upd:2", proposal_id="prop:2",
        )
        self.updater.apply(second, make_gate(second), created_at=T0)
        active = self.store.active()
        with self.assertRaises(UpdateConflictError):
            self.updater.apply(first, make_gate(first), created_at=T0)
        self.assertEqual(self.store.active(), active)
        self.assertEqual(self.store.read_updates()[-1].status, "CONFLICTED")
        self.assertEqual(self.store.read_updates()[-1].update_id, "upd:1")

    def test_pending_prepare_blocks_other_update(self):
        first = make_proposal(self.store, operation="ADD", update_id="upd:1", proposal_id="prop:1")
        second = make_proposal(self.store, operation="ADD", update_id="upd:2", proposal_id="prop:2")
        prepared = self.updater.prepare(first, make_gate(first), created_at=T0)
        with self.assertRaises(UpdatePausedError):
            self.updater.prepare(second, make_gate(second), created_at=T0)
        with self.assertRaises(UpdatePausedError):
            self.updater.apply(second, make_gate(second), created_at=T0)
        self.assertEqual(self.store.checkpoint().pending_prepare.update_id, prepared.update_id)
        self.assertEqual(self.store.read_updates()[-1].status, "UPDATE_ERROR")

    def test_recover_committed_crash_window(self):
        item = make_proposal(self.store, operation="ADD", update_id="upd:1", proposal_id="prop:1")
        prepared = self.updater.prepare(item, make_gate(item), created_at=T0)
        new_active = ActivePointer(
            session_id="s1", snapshot_id=prepared.snapshot_id,
            snapshot_digest=prepared.snapshot_digest, snapshot_dir=prepared.snapshot_dir,
            update_id=prepared.update_id, parent_snapshot_id=prepared.base_snapshot_id,
            parent_snapshot_digest=prepared.base_snapshot_digest, committed_at=T0,
        )
        (self.store.session_dir / "active.json").write_text(
            json.dumps(new_active.model_dump(mode="json")), encoding="utf-8",
        )
        reopened = SessionStore.open(self.root, "s1", snapshot_base=REPO_ROOT)
        recovered = SkillUpdater(reopened).recover(created_at=T0)
        self.assertEqual(recovered.status, "COMMITTED")
        self.assertIsNone(self.store.checkpoint().pending_prepare)
        self.assertEqual(self.store.checkpoint().active_update_id, prepared.update_id)
        self.assertEqual(self.store.checkpoint().active_snapshot_id, prepared.snapshot_id)
        self.assertEqual(len(self.store.read_updates()), 1)
        self.assertEqual(self.store.read_updates()[0].status, "UPDATED")
        SessionStore.open(self.root, "s1", snapshot_base=REPO_ROOT)

    def test_recover_reports_orphaned_snapshot_without_activating(self):
        item = make_proposal(self.store, operation="ADD", update_id="upd:1", proposal_id="prop:1")
        prepared = self.updater.prepare(item, make_gate(item), created_at=T0)
        checkpoint = self.store.checkpoint()
        self.store.write_checkpoint(checkpoint.model_copy(update={"pending_prepare": None}))
        recovered = self.updater.recover(created_at=T0)
        self.assertEqual(recovered.status, "ORPHANED")
        self.assertIn(prepared.snapshot_id, recovered.orphaned_snapshot_ids)
        self.assertEqual(self.store.active().snapshot_id, "seed-v1")

    def test_tampered_prepared_snapshot_pauses_commit(self):
        item = make_proposal(self.store, operation="ADD", update_id="upd:1", proposal_id="prop:1")
        prepared = self.updater.prepare(item, make_gate(item), created_at=T0)
        skills = self.store.snapshots_dir / prepared.snapshot_id / "skills.jsonl"
        skills.write_text("", encoding="utf-8")
        with self.assertRaises(UpdatePausedError):
            self.updater.commit(prepared, created_at=T0)
        self.assertEqual(self.store.active().snapshot_id, "seed-v1")
        self.assertEqual(self.updater.recover(created_at=T0).status, "PAUSED")

    def test_commit_without_prepare_pauses(self):
        item = make_proposal(self.store, operation="ADD", update_id="upd:1", proposal_id="prop:1")
        prepared = PreparedUpdate(
            update_id=item.update_id, proposal_id=item.proposal_id,
            gate_result_id=f"gate:{uuid.uuid4()}", operation="ADD",
            base_snapshot_id=item.base_snapshot_id, base_snapshot_digest=item.base_snapshot_digest,
            snapshot_id="s6-upd-1", snapshot_digest="0" * 64,
            snapshot_dir="session:snapshots/s6-upd-1", created_at=T0,
        )
        with self.assertRaises(UpdatePausedError):
            self.updater.commit(prepared, created_at=T0)

    def test_session_lock_is_exclusive(self):
        import fcntl

        with (self.store.session_dir / ".session.lock").open("ab") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(SessionStoreError):
                with self.store.session_lock():
                    pass

    def test_empty_library_first_add(self):
        store = SessionStore.create(self.root, "empty", library_mode="empty")
        updater = SkillUpdater(store)
        item = make_proposal(
            store, operation="ADD", skill_id="first-skill",
            update_id="upd:1", proposal_id="prop:1",
        )
        record = updater.apply(item, make_gate(item), created_at=T0)
        self.assertEqual(record.status, "UPDATED")
        active = store.active()
        self.assertEqual(active.parent_snapshot_id, dynamic_view_id("empty"))
        self.assertEqual(active.parent_snapshot_digest, EMPTY_VIEW_DIGEST)
        snapshot = store.load_active_snapshot()
        self.assertEqual([skill.skill_id for skill in snapshot.skills], ["first-skill"])


if __name__ == "__main__":
    unittest.main()
