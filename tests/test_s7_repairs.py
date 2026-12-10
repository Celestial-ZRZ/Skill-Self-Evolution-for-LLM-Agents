"""S7 fixes: deterministic retrieval and truthful prompt/experiment identities."""

import unittest
import uuid

from skillevo.dynamic_skill import HistoryHit, HistoryRetrievalConfig
from skillevo.evolution_loop import (
    GENERATOR_SYSTEM, REVIEWER_SYSTEM, ProposalContext, _reserve_same_type_hits,
    build_proposal_messages, prompt_metadata, run_l2,
)
from tests.s6_helpers import make_experience, make_history_entry, make_skill, make_snapshot
from tests.test_s6_gate import ScriptedClient, make_evidence, make_proposal


class HistoryReservationTests(unittest.TestCase):
    def setUp(self):
        self.current = make_experience(task_id="current")
        self.entries = tuple(make_history_entry(
            task_sequence=i, task_instance_id=f"history-{i}", run_id=uuid.UUID(int=i + 1, version=4),
            task_type="look_at_obj_in_light" if i < 3 else self.current.task_type,
        ) for i in range(4))

    def reserve(self, hits, limit=3, entries=None):
        return _reserve_same_type_hits(
            hits, entries or self.entries, task_type=self.current.task_type, session_id="s6-test",
            current=self.current, current_task_text="Put a clean mug in the cabinet.",
            current_injected_skills=(), max_task_sequence=3,
            config=HistoryRetrievalConfig(limit=limit), limit=limit,
        )

    def test_replaces_lowest_ranked_hit(self):
        hits = tuple(HistoryHit(entry=e, score=s) for e, s in zip(self.entries, (9, 5, 1)))
        result = self.reserve(hits)
        self.assertEqual(result[:2], hits[:2])
        self.assertEqual(result[-1].entry, self.entries[3])
        self.assertEqual(len(result), 3)

    def test_preserves_existing_tie_order(self):
        hits = tuple(HistoryHit(entry=e, score=5) for e in self.entries[:3])
        self.assertEqual(self.reserve(hits)[:2], hits[:2])

    def test_matching_hit_no_replacement(self):
        hit = HistoryHit(entry=self.entries[3], score=3)
        self.assertEqual(self.reserve((hit,)), (hit,))

    def test_zero_limit_and_no_history(self):
        self.assertEqual(self.reserve((), limit=0), ())
        self.assertEqual(self.reserve((), entries=self.entries[:3]), ())

    def test_appends_with_room(self):
        hit = HistoryHit(entry=self.entries[0], score=9)
        self.assertEqual(self.reserve((hit,))[0], hit)
        self.assertEqual(len(self.reserve((hit,))), 2)


class PromptIdentityTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = make_snapshot([make_skill()])
        self.run, self.experience = make_evidence(self.snapshot)
        self.context = ProposalContext(
            session_id="s6-test", current_run=self.run, current_experience=self.experience,
            snapshot=self.snapshot,
        )

    def test_legacy_generator_gets_distinct_original_text(self):
        legacy = build_proposal_messages(self.context, prompt_version="s6-proposal-json-v1")[0].content
        self.assertNotEqual(legacy, GENERATOR_SYSTEM)
        self.assertEqual(build_proposal_messages(self.context)[0].content, GENERATOR_SYSTEM)
        self.assertNotIn("same_type_instances", legacy)

    def test_unknown_version_fails_before_reviewer_call(self):
        with self.assertRaises(ValueError):
            build_proposal_messages(self.context, prompt_version="missing")
        client = ScriptedClient([])
        with self.assertRaises(ValueError):
            run_l2(client, make_proposal(self.snapshot, self.run, self.experience),
                   snapshot=self.snapshot, experiences=(self.experience,), runs=(self.run,),
                   l1=(), prompt_version="missing")
        self.assertEqual(client.calls, [])

    def test_metadata_hashes_match_requested_text(self):
        import hashlib
        current = prompt_metadata("s6-proposal-json-v9", "s6-review-v2")
        legacy = prompt_metadata("s6-proposal-json-v1", "s6-review-v1")
        self.assertEqual(current["generator"]["sha256"], hashlib.sha256(GENERATOR_SYSTEM.encode()).hexdigest())
        self.assertEqual(current["reviewer"]["sha256"], hashlib.sha256(REVIEWER_SYSTEM.encode()).hexdigest())
        self.assertNotEqual(current["reviewer"]["sha256"], legacy["reviewer"]["sha256"])


if __name__ == "__main__":
    unittest.main()
