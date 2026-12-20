"""Replay real C2 proposals with frozen evidence and scripted reviewer outputs."""

import json
import unittest
from pathlib import Path

from skillevo.evolution_loop import (
    COMPLETION_REVIEWER_PROMPT_VERSION,
    CONSISTENT_REVIEWER_PROMPT_VERSION,
    StageRecord,
    run_l2,
)
from skillevo.evolution_store import SessionStore
from skillevo.experiment import MockReviewerClient
from tests.s6_helpers import make_skill, make_snapshot
from tests.test_s6_gate import l2_json, make_evidence, make_proposal
from tests.test_s7_completion_evidence import claim, review


class ConsistentReviewTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = make_snapshot((make_skill("alpha"),))
        self.run, self.experience = make_evidence(self.snapshot)
        self.proposal = make_proposal(self.snapshot, self.run, self.experience)

    def check(self, procedure, *responses):
        draft = self.proposal.skill_draft.model_copy(update={"procedure": procedure})
        return review(
            self.proposal.model_copy(update={"skill_draft": draft}), self.snapshot, self.experience,
            (self.run,), (self.experience,), responses, version=CONSISTENT_REVIEWER_PROMPT_VERSION,
        )

    def test_ordinary_search_recovery_and_explicit_environment_confirmation(self):
        result, _ = self.check((
            "Do not stop.", "If stuck, stop searching this surface.",
            "Stop only when the environment reports success.", "If won=true, stop.",
            "If still running, take the target and inspect it.",
        ), l2_json(completion_claims=[], d1={"status": "PARTIAL", "issues": ["limited evidence"]},
                   d5={"status": "PARTIAL", "issues": ["overlap"]}))
        self.assertEqual(result.l2.completion_checks, ())
        self.assertEqual(result.decision, "ACCEPT")  # 3/5, no blocking dimension

    def test_unrelated_winning_action_cannot_support_a_stop(self):
        for step, issue in (
            ("If the item is in position, stop.", "state_only_stop"),
            ("If the item is in position, use <lamp> and stop.", "wrong_completion_action"),
        ):
            with self.subTest(step=step):
                result, _ = self.check((step,), l2_json(completion_claims=[claim(0, self.run)]))
                self.assertEqual(result.l2.completion_checks[0].issue, issue)
                self.assertEqual(result.decision, "REQUEST_REVISION")

    def test_duplicate_index_uses_existing_format_repair(self):
        good = claim(0, self.run)
        result, client = self.check(
            ("Look and stop.",), l2_json(completion_claims=[good, claim(0)]),
            l2_json(completion_claims=[good]),
        )
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(result.decision, "ACCEPT")

    def test_no_index_correction_for_ambiguous_or_unverified_citation(self):
        for procedure, evidence in (
            (("Look and stop.", "Look around."), claim(1, self.run)),
            (("Look and stop.", "Search."), claim(1)),
            (("Use <lamp> and stop.", "Search."), claim(1, self.run)),
            (("Look and stop.", "Search.", "Stop."), claim(1, self.run)),
        ):
            with self.subTest(procedure=procedure):
                result, _ = self.check(procedure, l2_json(completion_claims=[evidence]))
                self.assertEqual(result.decision, "REQUEST_REVISION")
                self.assertIsNone(result.l2.completion_checks[0].reported_procedure_index)

    def test_offline_mock_implements_both_completion_schemas(self):
        for version in (COMPLETION_REVIEWER_PROMPT_VERSION, CONSISTENT_REVIEWER_PROMPT_VERSION):
            result = run_l2(
                MockReviewerClient(), self.proposal, snapshot=self.snapshot, l1=(),
                runs=(self.run,), experiences=(self.experience,), prompt_version=version,
            )
            self.assertEqual(result.completion_checks, ())


class PairedReviewReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1] / "data/s7-completion-paired-r1/sessions"
        cls.store = SessionStore.open(root, "s7-c2")
        path = cls.store.session_dir / "stages.jsonl"
        stages = [StageRecord.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines()]
        cls.episodes = {s.task_index: s for s in stages if s.stage == "EVIDENCE"}
        cls.reviews = {(s.task_index, s.stage): s for s in stages if s.gate_result and s.gate_result.l2}

    def replay(self, index, stage, *, corrected_claims=None, version=CONSISTENT_REVIEWER_PROMPT_VERSION):
        event = self.reviews[index, stage]
        proposal = event.proposal
        prior = event.gate_result.l2
        reply = prior.model_dump(mode="json", include={"d1", "d2", "d3", "d4", "d5"})
        reply["completion_claims"] = corrected_claims if corrected_claims is not None else [
            c.model_dump(mode="json", exclude={"issue"}) for c in prior.completion_checks
        ]
        snapshot = self.store.load_run_snapshot(proposal.base_snapshot_id) if index else None
        episodes = [s for i, s in self.episodes.items() if i <= index]
        result, client = review(
            proposal, snapshot, self.episodes[index].experience, tuple(s.run for s in episodes),
            tuple(s.experience for s in episodes), [json.dumps(reply)], session_id=self.store.session_id,
            version=version, loader=self.store.load_run_snapshot,
        )
        self.assertEqual(result.l2.dimensions, prior.dimensions)
        self.assertEqual(len(client.calls), 1)
        return result, json.loads(client.calls[0][1].content)

    def test_same_lamp_stop_is_checked_even_if_omitted(self):
        prior, payload = self.replay(2, "REVISION_GATE", version=COMPLETION_REVIEWER_PROMPT_VERSION)
        self.assertEqual(prior.decision, "ACCEPT")
        self.assertNotIn("review_index", payload)
        revised, a = self.replay(2, "REVISION_GATE")
        original, b = self.replay(3, "GATE")
        self.assertEqual(a["review_index"]["required_stops"], b["review_index"]["required_stops"])
        for result in (revised, original):
            self.assertIn((6, "missing_evidence"), [(c.procedure_index, c.issue) for c in result.l2.completion_checks])
        self.assertEqual((revised.decision, original.decision), ("REJECT", "REQUEST_REVISION"))
        self.assertEqual(self.replay(0, "GATE")[0].decision, "REQUEST_REVISION")

    def test_replay_all_saved_scores_without_changing_the_learning_history(self):
        changed, aligned = set(), set()
        self.assertEqual(len(self.reviews), 21)
        for key, event in self.reviews.items():
            result, _ = self.replay(*key)
            if result.decision != event.gate_result.decision:
                changed.add(key)
            if any(c.reported_procedure_index is not None for c in result.l2.completion_checks):
                aligned.add(key)
        self.assertEqual(changed, {
            (0, "GATE"), (2, "REVISION_GATE"), (4, "GATE"), (5, "REVISION_GATE"),
            (10, "REVISION_GATE"), (12, "GATE"),
        })
        self.assertEqual(aligned, {
            (7, "REVISION_GATE"), (8, "GATE"), (9, "GATE"), (9, "REVISION_GATE"),
            (11, "GATE"), (13, "GATE"),
        })

    def test_history_has_its_own_scope_and_actual_winning_transition(self):
        _, payload = self.replay(3, "REVISION_GATE")
        guide = payload["review_index"]
        ref = next(x for x in guide["skill_references"] if x["claim_id"] == "c13")
        run = self.episodes[1].run
        self.assertEqual((ref["claimed_version"], ref["l1_status"]), (1, "VERIFIED"))
        self.assertEqual(ref["snapshot_id"], run.execution.skill_snapshot_id)
        self.assertNotEqual(ref["snapshot_id"], payload["proposal"]["base_snapshot_id"])
        self.assertEqual(payload["proposal"]["target_version"], 2)
        self.assertEqual(guide["winning_transitions"], [claim(0, run)["evidence"]])
        self.assertEqual(run.steps[-1].action, "take statue 4 from sidetable 1")
        self.assertEqual(guide["required_stops"], [])

    def test_clean_win_must_be_cited_at_the_placement_not_the_search_instruction(self):
        result, payload = self.replay(9, "REVISION_GATE")
        self.assertEqual(result.decision, "ACCEPT")
        self.assertEqual(payload["review_index"]["required_stops"][0]["procedure_index"], 8)
        check, = result.l2.completion_checks
        self.assertEqual((check.procedure_index, check.reported_procedure_index, check.issue), (8, 9, None))
        self.assertEqual(check.evidence.action, "move soapbar 2 to countertop 1")
        corrected = check.model_dump(mode="json", include={"procedure_index", "evidence"})
        fixed, _ = self.replay(9, "REVISION_GATE", corrected_claims=[corrected])
        self.assertEqual(fixed.decision, result.decision)
        self.assertIsNone(fixed.l2.completion_checks[0].reported_procedure_index)
