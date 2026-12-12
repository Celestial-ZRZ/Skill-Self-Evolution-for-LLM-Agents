"""Offline checks of the opt-in completion-evidence gate."""

import unittest
import uuid
from pathlib import Path

from skillevo.evolution_loop import (
    COMPLETION_REVIEWER_PROMPT_VERSION,
    REVIEWER_PROMPT_VERSION,
    StageRecord,
    gate_proposal,
)
from skillevo.evolution_store import SessionStore
from tests.s5_helpers import T0
from tests.s6_helpers import make_skill, make_snapshot, make_task
from tests.test_s6_gate import (
    SESSION,
    ScriptedClient,
    l2_json,
    make_evidence,
    make_observation,
    make_proposal,
)


PILOT_SESSIONS = Path(__file__).resolve().parents[1] / "data/s7-l1-paired-pilot-r1/sessions"


def claim(index, run=None, *, step_index=None, action=None):
    evidence = None
    if run is not None:
        step = run.steps[-1] if step_index is None else run.steps[step_index]
        evidence = {
            "run_id": str(run.run_id),
            "step_index": step.step_index,
            "action": step.action if action is None else action,
        }
    return {"procedure_index": index, "evidence": evidence}


def review(proposal, snapshot, experience, runs, experiences, responses, *,
           session_id=SESSION, version=COMPLETION_REVIEWER_PROMPT_VERSION, loader=None):
    reviewer = ScriptedClient(responses)
    result = gate_proposal(
        proposal, snapshot=snapshot, current_experience_id=experience.experience_id,
        runs=runs, experiences=experiences, session_id=session_id,
        gate_mode="quality_gated", l2_client=reviewer, l2_prompt_version=version,
        l2_pass_threshold=3, load_run_snapshot=loader, created_at=T0,
    )
    return result, reviewer


class CompletionEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = make_snapshot((make_skill("alpha"),))
        self.run, self.experience = make_evidence(self.snapshot)
        self.proposal = make_proposal(self.snapshot, self.run, self.experience)

    def _review(self, responses, *, proposal=None, runs=None, experiences=None, **kwargs):
        return review(
            proposal or self.proposal, self.snapshot, self.experience,
            runs or (self.run,), experiences or (self.experience,), responses, **kwargs,
        )

    def test_empty_claims_preserve_useful_nonterminal_guidance(self):
        result, reviewer = self._review([l2_json(
            completion_claims=[],
            d3={"status": "PARTIAL", "issues": ["The search order could be more specific."]},
        )])
        self.assertEqual(result.decision, "ACCEPT")
        self.assertEqual(result.l2.completion_checks, ())
        self.assertEqual(len(reviewer.calls), 1)

    def test_unsupported_claim_blocks_both_attempts_despite_five_passes(self):
        revised = self.proposal.model_copy(update={
            "proposal_id": "prop:p1", "revision_attempt": 1, "revision_of": self.proposal.proposal_id,
        })
        for proposal, decision in ((self.proposal, "REQUEST_REVISION"), (revised, "REJECT")):
            with self.subTest(attempt=proposal.revision_attempt):
                result, _ = self._review([l2_json(completion_claims=[claim(0)])], proposal=proposal)
                self.assertEqual([dim.status for dim in result.l2.dimensions], ["PASS"] * 5)
                self.assertEqual(result.decision, decision)
                self.assertEqual(len(result.l2.completion_checks), 1)
                self.assertIsNotNone(result.l2.completion_checks[0].issue)

    def test_actual_winning_action_supports_completion(self):
        result, _ = self._review([l2_json(completion_claims=[claim(0, self.run)])])
        self.assertEqual(result.decision, "ACCEPT")
        self.assertIsNone(result.l2.completion_checks[0].issue)

    def test_action_must_match_the_recorded_command(self):
        result, _ = self._review([l2_json(completion_claims=[claim(0, self.run, action="inventory")])])
        self.assertEqual(result.decision, "REQUEST_REVISION")
        self.assertEqual(result.l2.completion_checks[0].issue, "action_not_admissible")

    def test_action_only_available_at_winning_step_is_not_evidence(self):
        actual = self.run.steps[0]
        step = actual.model_copy(update={"admissible_actions": (*actual.admissible_actions, "inventory")})
        run = self.run.model_copy(update={"steps": (step,)})
        result, _ = self._review([l2_json(completion_claims=[claim(0, run, action="inventory")])], runs=(run,))
        self.assertEqual(result.decision, "REQUEST_REVISION")
        self.assertEqual(result.l2.completion_checks[0].issue, "action_not_executed")

    def test_success_from_another_skill_task_type_is_not_evidence(self):
        draft = self.proposal.skill_draft.model_copy(update={"task_types": ("look_at_obj_in_light",)})
        proposal = self.proposal.model_copy(update={"skill_draft": draft})
        result, _ = self._review([l2_json(completion_claims=[claim(0, self.run)])], proposal=proposal)
        self.assertEqual(result.decision, "REQUEST_REVISION")
        self.assertEqual(result.l2.completion_checks[0].issue, "wrong_task_type")

    def test_uncited_success_is_not_completion_evidence(self):
        other, other_experience = make_evidence(
            self.snapshot, task=make_task(task_id="alfworld:train/sample/other"),
            run_id=uuid.UUID("11111111-1111-4111-8111-111111111111"),
        )
        for label, runs, experiences in (
            ("in session but not cited", (self.run, other), (self.experience, other_experience)),
            ("absent", (self.run,), (self.experience,)),
        ):
            with self.subTest(label=label):
                result, _ = self._review(
                    [l2_json(completion_claims=[claim(0, other)])], runs=runs, experiences=experiences,
                )
                self.assertEqual(result.decision, "REQUEST_REVISION")
                self.assertIsNotNone(result.l2.completion_checks[0].issue)

    def test_new_prompt_rejects_missing_claims_and_invalid_index_as_format_errors(self):
        for malformed in (l2_json(), l2_json(completion_claims=[claim(1, self.run)])):
            with self.subTest(response=malformed):
                good = l2_json(completion_claims=[claim(0, self.run)])
                result, reviewer = self._review([malformed, good])
                self.assertEqual(len(reviewer.calls), 2)
                self.assertEqual(result.decision, "ACCEPT")
                self.assertIsNone(result.l2.completion_checks[0].issue)

    def test_legacy_reviewers_accept_original_five_dimension_schema(self):
        for version in ("s6-review-v1", REVIEWER_PROMPT_VERSION):
            with self.subTest(version=version):
                result, reviewer = self._review([l2_json()], version=version)
                self.assertEqual(len(reviewer.calls), 1)
                self.assertEqual(result.decision, "ACCEPT")
                self.assertIsNone(result.l2.completion_checks)
                self.assertNotIn("completion_checks", result.l2.model_dump(mode="json"))


class PilotCompletionEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = SessionStore.open(PILOT_SESSIONS, "s7-c2")
        path = cls.store.session_dir / "stages.jsonl"
        cls.stages = tuple(
            StageRecord.model_validate_json(line)
            for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
        )
        cls.episodes = {stage.task_index: stage for stage in cls.stages if stage.stage == "EVIDENCE"}

    def _review_pilot(self, task_index, procedure_prefix, *, evidence_task, evidence_step=None):
        revision = next(
            stage for stage in self.stages if stage.task_index == task_index and stage.stage == "REVISION"
        )
        proposal = revision.proposal
        procedure_index = next(
            index for index, instruction in enumerate(proposal.skill_draft.procedure)
            if instruction.startswith(procedure_prefix)
        )
        episode = self.episodes[evidence_task]
        self.assertIn(str(episode.run.run_id), proposal.source_run_ids)
        all_evidence = tuple(self.episodes.values())
        snapshot = self.store.load_run_snapshot(proposal.base_snapshot_id)
        result, _ = review(
            proposal, snapshot, self.episodes[task_index].experience,
            tuple(stage.run for stage in all_evidence), tuple(stage.experience for stage in all_evidence),
            [l2_json(completion_claims=[claim(procedure_index, episode.run, step_index=evidence_step)])],
            session_id=self.store.session_id, loader=self.store.load_run_snapshot,
        )
        self.assertTrue(result.l0.passed)
        self.assertIsNotNone(result.l2)
        return result

    def test_lamp_revision_cannot_use_legal_but_nonwinning_examine_step(self):
        result = self._review_pilot(1, "If the target is under the lamp", evidence_task=0, evidence_step=3)
        self.assertEqual(result.decision, "REJECT")
        self.assertIsNotNone(result.l2.completion_checks[0].issue)

    def test_cleaning_revision_can_cite_successful_final_placement(self):
        result = self._review_pilot(5, "If the agent is at the destination", evidence_task=5)
        self.assertEqual(result.decision, "ACCEPT")
        self.assertIsNone(result.l2.completion_checks[0].issue)
