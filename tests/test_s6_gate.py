"""S6 T6.4：L1 事实核验、L2 五维评审、决策表、Gate 编排与一次修订。"""

from __future__ import annotations

import json
import unittest
import uuid
from pathlib import Path

from skillevo.contracts import GenerationParameters, ModelDescription
from skillevo.dynamic_skill import build_dynamic_context
from skillevo.evolution import (
    GateResult,
    Inference,
    L0Issue,
    L0Result,
    L1Check,
    L2Dimension,
    L2Review,
    Observation,
    SkillDraft,
    SkillUpdateProposal,
)
from skillevo.evolution_loop import (
    PROPOSAL_PROMPT_VERSION,
    REVIEWER_PROMPT_VERSION,
    ProposalContext,
    ProposalGenerationError,
    ReviewerError,
    decide_gate,
    gate_proposal,
    generate_revision,
    run_l1,
    run_l2,
)
from skillevo.experience import build_experience
from skillevo.evolution_store import SessionStoreError
from skillevo.llm import Completion, ErrorCode, ModelCallError
from tests.s5_helpers import T0
from tests.s6_helpers import make_dynamic_run, make_skill, make_snapshot, make_task

SESSION = "s6-test"


def make_evidence(snapshot, *, task=None, run_id=None, success=True):
    task = task or make_task()
    injected = build_dynamic_context(task, snapshot, session_id=SESSION)
    run = make_dynamic_run(injected, task=task, run_id=run_id, success=success)
    return run, build_experience(run, created_at=T0)


def make_draft(skill_id="new-skill", *, sources):
    return SkillDraft(
        skill_id=skill_id,
        skill_name=f"Skill {skill_id}",
        description="Reusable guidance.",
        applicable_conditions=("When the task matches.",),
        procedure=("Do the matching action.",),
        keywords=("mug",),
        task_types=("pick_clean_then_place_in_recep",),
        source_experience_ids=tuple(sources),
    )


def make_observation(kind="task_result", data=None, *, source_ids, claim_id="c1"):
    return Observation(
        claim_id=claim_id, kind=kind, source_ids=tuple(source_ids),
        text="Structured claim.", data=dict(data or {}),
    )


def make_proposal(snapshot, run, experience, *, operation="ADD", observations=None, **overrides):
    draft = make_draft(sources=(experience.experience_id,)) if operation != "NO_CHANGE" else None
    fields = {
        "proposal_id": "prop:p0",
        "update_id": "upd:p0",
        "operation": operation,
        "base_snapshot_id": snapshot.snapshot_id,
        "base_snapshot_digest": snapshot.digest,
        "target_skill_id": None,
        "target_version": None,
        "skill_draft": draft,
        "retire_skill_ids": (),
        "retire_reason": None,
        "source_experience_ids": (experience.experience_id,),
        "source_run_ids": (str(run.run_id),),
        "observations": observations or (make_observation(
            "task_result",
            {"success": True, "termination_reason": "success", "step_count": 1},
            source_ids=(experience.experience_id,),
        ),),
        "inferences": (Inference(
            inference_id="i1", text="The action is reusable.", based_on_claim_ids=("c1",),
        ),),
        "rationale": "Use the evidence.",
        "generator_model_id": "mock-generator-v1",
        "generator_prompt_version": PROPOSAL_PROMPT_VERSION,
        "created_at": T0,
    }
    fields.update(overrides)
    return SkillUpdateProposal(**fields)


def make_l0(passed=True):
    issues = () if passed else (L0Issue(code="L0_TEST", message="L0 failed"),)
    return L0Result(passed=passed, issues=issues)


def make_dim(status="PASS", *, issues=(), repairable=False):
    return L2Dimension(status=status, issues=tuple(issues), repairable=repairable)


def make_l2(**overrides):
    dims = {
        "d1": make_dim(), "d2": make_dim(), "d3": make_dim(),
        "d4": make_dim(), "d5": make_dim(),
    }
    dims.update(overrides)
    return L2Review(
        **dims, reviewer_model_id="mock-reviewer-v1",
        reviewer_prompt_version=REVIEWER_PROMPT_VERSION, created_at=T0,
    )


def make_check(status, *, repairable=False, blocking=False):
    return L1Check(
        claim_id="c1", kind="task_result", status=status, message="unit check",
        repairable=repairable, blocking=blocking,
    )


def l2_json(**overrides):
    def dim(status="PASS", issues=(), repairable=False):
        return {
            "status": status, "issues": list(issues), "sources": ["unit"],
            "repairable": repairable, "suggestion": None,
        }

    payload = {"d1": dim(), "d2": dim(), "d3": dim(), "d4": dim(), "d5": dim()}
    payload.update(overrides)
    return json.dumps(payload)


class ScriptedClient:
    def __init__(self, responses, *, model_id="mock-reviewer-v1"):
        self.description = ModelDescription(
            provider="mock", model_id=model_id, parameters=GenerationParameters(),
        )
        self._responses = list(responses)
        self.calls = []

    def complete(self, messages):
        self.calls.append(list(messages))
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return Completion(content=item, model_id=self.description.model_id, finish_reason="stop")


class L1Tests(unittest.TestCase):
    def setUp(self):
        self.snapshot = make_snapshot((make_skill("alpha"),))
        self.run, self.experience = make_evidence(self.snapshot)

    def _l1(self, *observations):
        proposal = make_proposal(self.snapshot, self.run, self.experience, observations=observations)
        return run_l1(
            proposal, snapshot=self.snapshot, experiences=(self.experience,), runs=(self.run,),
        )

    def test_verifies_all_supported_facts(self):
        checks = self._l1(
            make_observation("task_result", {
                "success": True, "termination_reason": "success", "step_count": 1,
            }, source_ids=(self.experience.experience_id,), claim_id="c1"),
            make_observation("action_occurred", {"step_index": 0, "action": "look"},
                             source_ids=(self.experience.experience_id,), claim_id="c2"),
            make_observation("environment_feedback", {
                "step_index": 0, "observation_after": "You see a counter.", "done": True, "won": True,
            }, source_ids=(self.experience.experience_id,), claim_id="c3"),
            make_observation("task_requirement", {"requirement": "Put a clean mug in the cabinet."},
                             source_ids=(self.experience.experience_id,), claim_id="c4"),
            make_observation("skill_reference", {"skill_id": "alpha", "version": 1},
                             source_ids=(self.experience.experience_id,), claim_id="c5"),
        )
        self.assertEqual([check.status for check in checks], ["VERIFIED"] * 5)

    def test_contradicts_false_structured_facts(self):
        checks = self._l1(
            make_observation("task_result", {"success": False},
                             source_ids=(self.experience.experience_id,), claim_id="c1"),
            make_observation("action_occurred", {"step_index": 9, "action": "look"},
                             source_ids=(self.experience.experience_id,), claim_id="c2"),
            make_observation("environment_feedback", {"step_index": 0, "observation_after": "wrong"},
                             source_ids=(self.experience.experience_id,), claim_id="c3"),
            make_observation("skill_reference", {"skill_id": "alpha", "version": 2},
                             source_ids=(self.experience.experience_id,), claim_id="c4"),
        )
        self.assertEqual([check.status for check in checks], ["CONTRADICTED"] * 4)
        self.assertTrue(all(check.repairable for check in checks))

    def test_contradicts_success_claim_after_failed_run(self):
        failed_run, failed_exp = make_evidence(self.snapshot, success=False)
        proposal = make_proposal(
            self.snapshot, failed_run, failed_exp,
            observations=(make_observation(
                "task_result",
                {"success": True, "termination_reason": "success", "step_count": 1},
                source_ids=(failed_exp.experience_id,), claim_id="c1",
            ),),
        )
        checks = run_l1(
            proposal, snapshot=self.snapshot, experiences=(failed_exp,), runs=(failed_run,),
        )
        self.assertEqual([check.status for check in checks], ["CONTRADICTED"])
        self.assertEqual(
            decide_gate("quality_gated", make_l0(True), proposal, l1=checks, l2=make_l2()),
            "REQUEST_REVISION",
        )
        self.assertEqual(
            decide_gate(
                "quality_gated", make_l0(True), proposal, l1=checks, l2=make_l2(),
                revision_attempt=1,
            ),
            "REJECT",
        )

    def test_unverified_without_structured_claim(self):
        checks = self._l1(
            make_observation("task_result", source_ids=(self.experience.experience_id,), claim_id="c1"),
            make_observation("task_requirement", {"requirement": "a paraphrase"},
                             source_ids=(self.experience.experience_id,), claim_id="c2"),
            make_observation("skill_reference", source_ids=(self.experience.experience_id,), claim_id="c3"),
            make_observation("task_result", {"unknown": 1},
                             source_ids=(self.experience.experience_id,), claim_id="c4"),
        )
        self.assertEqual([check.status for check in checks], ["UNVERIFIED"] * 4)

    def test_requires_unique_source_run(self):
        second_run, second_experience = make_evidence(
            self.snapshot, task=make_task(task_id="task-2"),
            run_id=uuid.UUID("33333333-3333-4333-8333-333333333333"),
        )
        proposal = make_proposal(self.snapshot, self.run, self.experience, observations=(
            make_observation("task_result", {"success": True},
                             source_ids=(self.experience.experience_id, second_experience.experience_id)),
        ))
        checks = run_l1(
            proposal, snapshot=self.snapshot,
            experiences=(self.experience, second_experience), runs=(self.run, second_run),
        )
        self.assertEqual(checks[0].status, "UNVERIFIED")

    def test_missing_source_is_unverified(self):
        checks = self._l1(make_observation("task_result", {"success": True},
                                           source_ids=("exp:missing",)))
        self.assertEqual(checks[0].status, "UNVERIFIED")

    def test_historical_claim_checks_the_cited_version(self):
        current = make_snapshot((make_skill("alpha", version=3),), snapshot_id="current")
        historical = make_snapshot((make_skill("alpha", version=2),), snapshot_id="previous")
        run, experience = make_evidence(historical)
        claims = tuple(
            make_observation("skill_reference", {"skill_id": "alpha", "version": version},
                             source_ids=(str(run.run_id),), claim_id=f"c{index}")
            for index, version in enumerate((2, 3), 1)
        )
        proposal = make_proposal(current, run, experience, observations=claims)
        requested = []

        def load_frozen(snapshot_id):
            requested.append(snapshot_id)
            return historical

        checks = run_l1(
            proposal, snapshot=current, experiences=(experience,), runs=(run,), load_run_snapshot=load_frozen,
        )
        self.assertEqual([check.status for check in checks], ["VERIFIED", "CONTRADICTED"])
        self.assertEqual(requested, [historical.snapshot_id])
        self.assertIn("v2", checks[1].message)

    def test_known_empty_run_does_not_inherit_current_skill(self):
        run, experience = make_evidence(None)
        proposal = make_proposal(self.snapshot, run, experience, observations=(
            make_observation("skill_reference", {"skill_id": "alpha", "version": 1},
                             source_ids=(experience.experience_id,)),
        ))
        checks = run_l1(proposal, snapshot=self.snapshot, session_id=SESSION,
                        experiences=(experience,), runs=(run,))
        self.assertEqual(checks[0].status, "CONTRADICTED")
        self.assertTrue(checks[0].repairable)

    def test_explicit_proposal_base_checks_current_library(self):
        current = make_snapshot((make_skill("alpha", version=3),), snapshot_id="current")
        run, experience = make_evidence(self.snapshot)
        proposal = make_proposal(current, run, experience, observations=(
            make_observation("skill_reference", {"skill_id": "alpha", "version": 3, "scope": "proposal_base"},
                             source_ids=(experience.experience_id,)),
        ))
        checks = run_l1(proposal, snapshot=current, experiences=(experience,), runs=(run,))
        self.assertEqual(checks[0].status, "VERIFIED")
        self.assertIn("提案基线", checks[0].message)

    def test_injection_is_checked_only_when_structured_as_an_injection_claim(self):
        run = self.run.model_copy(update={"execution": self.run.execution.model_copy(
            update={"injected_skill_ids": ()},
        )})
        fields = {"skill_id": "alpha", "version": 1}
        proposal = make_proposal(self.snapshot, run, self.experience, observations=(
            make_observation("skill_reference", fields, source_ids=(str(run.run_id),), claim_id="c1"),
            make_observation("skill_reference", {**fields, "scope": "injected"},
                             source_ids=(str(run.run_id),), claim_id="c2"),
        ))
        checks = run_l1(proposal, snapshot=self.snapshot, experiences=(self.experience,), runs=(run,))
        self.assertEqual([check.status for check in checks], ["VERIFIED", "CONTRADICTED"])

    def test_missing_damaged_or_mismatched_run_snapshot_is_unverified(self):
        current = make_snapshot((make_skill("alpha", version=2),), snapshot_id="current")
        proposal = make_proposal(current, self.run, self.experience, observations=(
            make_observation("skill_reference", {"skill_id": "alpha", "version": 2},
                             source_ids=(self.experience.experience_id,)),
        ))

        def damaged_snapshot(_):
            raise SessionStoreError("invalid digest")

        for loader in (None, damaged_snapshot, lambda _: current):
            with self.subTest(loader=loader):
                checks = run_l1(proposal, snapshot=current, experiences=(self.experience,),
                                runs=(self.run,), load_run_snapshot=loader)
                self.assertEqual(checks[0].status, "UNVERIFIED")
                self.assertFalse(checks[0].repairable)

    def test_unrecognized_scope_and_incomplete_source_stay_unverified(self):
        sid = self.experience.experience_id
        checks = self._l1(
            make_observation("skill_reference", {"skill_id": "alpha", "version": 1, "scope": "unknown"},
                             source_ids=(sid,), claim_id="c1"),
            make_observation("skill_reference", {"skill_id": "alpha", "version": 1},
                             source_ids=(sid, "exp:missing"), claim_id="c2"),
        )
        self.assertEqual([check.status for check in checks], ["UNVERIFIED"] * 2)


class L2Tests(unittest.TestCase):
    def setUp(self):
        self.snapshot = make_snapshot((make_skill("alpha"),))
        self.run, self.experience = make_evidence(self.snapshot)
        self.proposal = make_proposal(self.snapshot, self.run, self.experience)

    def _run(self, client, l1=()):
        return run_l2(
            client, self.proposal, snapshot=self.snapshot, experiences=(self.experience,),
            runs=(self.run,), l1=l1, created_at=T0,
        )

    def test_all_pass_review(self):
        client = ScriptedClient([l2_json()])
        review = self._run(client)
        self.assertEqual([dimension.status for dimension in review.dimensions], ["PASS"] * 5)
        self.assertEqual(review.reviewer_model_id, "mock-reviewer-v1")
        self.assertEqual(review.reviewer_prompt_version, REVIEWER_PROMPT_VERSION)
        self.assertEqual(len(client.calls), 1)
        system, user = client.calls[0]
        self.assertIn("independent quality reviewer", system.content)
        self.assertIn("not facts", system.content)
        self.assertIn("cited_runs", user.content)
        self.assertIn("l1", user.content)

    def test_invalid_json_is_format_error(self):
        with self.assertRaises(ReviewerError) as raised:
            self._run(ScriptedClient(["not-json", "not-json"]))
        self.assertEqual(raised.exception.code, "format_error")

    def test_technical_and_auth_errors_are_distinct(self):
        with self.assertRaises(ReviewerError) as raised:
            self._run(ScriptedClient([ModelCallError(ErrorCode.TIMEOUT)] * 3))
        self.assertEqual(raised.exception.code, "technical_error")
        with self.assertRaises(ReviewerError) as raised:
            self._run(ScriptedClient([ModelCallError(ErrorCode.MISSING_KEY)]))
        self.assertEqual(raised.exception.code, "auth_error")

    def test_partial_without_issue_is_rejected(self):
        with self.assertRaises(ReviewerError) as raised:
            self._run(ScriptedClient([l2_json(d1={
                "status": "PARTIAL", "issues": [], "sources": [], "repairable": True, "suggestion": None,
            })] * 2))
        self.assertEqual(raised.exception.code, "format_error")


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = make_snapshot((make_skill("alpha"),))
        self.run, self.experience = make_evidence(self.snapshot)
        self.proposal = make_proposal(self.snapshot, self.run, self.experience)
        self.no_change = make_proposal(
            self.snapshot, self.run, self.experience, operation="NO_CHANGE",
            observations=(), inferences=(),
        )

    def test_l0_failure_rejects(self):
        self.assertEqual(
            decide_gate("naive", make_l0(False), self.proposal), "REJECT",
        )

    def test_no_change_is_unchanged(self):
        self.assertEqual(
            decide_gate("quality_gated", make_l0(True), self.no_change), "UNCHANGED",
        )

    def test_naive_accepts_without_quality_review(self):
        self.assertEqual(decide_gate("naive", make_l0(True), self.proposal), "ACCEPT")

    def test_gated_all_pass_accepts(self):
        self.assertEqual(
            decide_gate(
                "quality_gated", make_l0(True), self.proposal,
                l1=(make_check("VERIFIED"),), l2=make_l2(),
            ),
            "ACCEPT",
        )

    def test_blocking_dimension_blocks_even_when_pass_count_reached(self):
        """D2 为 PARTIAL 时，即使其余四维 PASS 达阈值，也必须先修订。"""
        l2 = make_l2(d2=make_dim("PARTIAL", issues=("Too specific to one receptacle.",), repairable=True))
        self.assertEqual(
            decide_gate(
                "quality_gated", make_l0(True), self.proposal, l1=(make_check("VERIFIED"),),
                l2=l2, l2_pass_threshold=3, blocking_dimensions=("d2",),
            ),
            "REQUEST_REVISION",
        )
        self.assertEqual(
            decide_gate(
                "quality_gated", make_l0(True), self.proposal, l1=(make_check("VERIFIED"),),
                l2=l2, l2_pass_threshold=3, blocking_dimensions=("d2",), revision_attempt=1,
            ),
            "REJECT",
        )

    def test_blocking_dimensions_default_keeps_previous_decision(self):
        """默认不设阻断维度时，D2=PARTIAL 仍按阈值放行（回归保护）。"""
        l2 = make_l2(d2=make_dim("PARTIAL", issues=("Too specific.",), repairable=True))
        self.assertEqual(
            decide_gate(
                "quality_gated", make_l0(True), self.proposal, l1=(make_check("VERIFIED"),),
                l2=l2, l2_pass_threshold=3,
            ),
            "ACCEPT",
        )

    def test_blocking_dimensions_must_be_valid_and_unique(self):
        l2 = make_l2()
        with self.assertRaises(ValueError):
            decide_gate("quality_gated", make_l0(True), self.proposal,
                        l1=(make_check("VERIFIED"),), l2=l2, blocking_dimensions=("d6",))
        with self.assertRaises(ValueError):
            decide_gate("quality_gated", make_l0(True), self.proposal,
                        l1=(make_check("VERIFIED"),), l2=l2, blocking_dimensions=("d2", "d2"))

    def test_repairable_l1_requests_revision_then_rejects(self):
        check = make_check("CONTRADICTED", repairable=True)
        self.assertEqual(
            decide_gate("quality_gated", make_l0(True), self.proposal, l1=(check,), l2=make_l2()),
            "REQUEST_REVISION",
        )
        self.assertEqual(
            decide_gate(
                "quality_gated", make_l0(True), self.proposal, l1=(check,), l2=make_l2(),
                revision_attempt=1,
            ),
            "REJECT",
        )

    def test_blocking_l1_rejects(self):
        check = make_check("CONTRADICTED", blocking=True)
        self.assertEqual(
            decide_gate("quality_gated", make_l0(True), self.proposal, l1=(check,), l2=make_l2()),
            "REJECT",
        )

    def test_gated_partial_requests_revision_then_rejects(self):
        l2 = make_l2(d1=make_dim("PARTIAL", issues=("needs work",), repairable=True))
        self.assertEqual(
            decide_gate("quality_gated", make_l0(True), self.proposal, l1=(), l2=l2),
            "REQUEST_REVISION",
        )
        self.assertEqual(
            decide_gate(
                "quality_gated", make_l0(True), self.proposal, l1=(), l2=l2, revision_attempt=1,
            ),
            "REJECT",
        )

    def test_gated_repairable_failure_requests_revision(self):
        l2 = make_l2(d1=make_dim("FAIL", issues=("fixable",), repairable=True))
        self.assertEqual(
            decide_gate("quality_gated", make_l0(True), self.proposal, l1=(), l2=l2),
            "REQUEST_REVISION",
        )

    def test_gated_unrepairable_failure_rejects(self):
        l2 = make_l2(d1=make_dim("FAIL", issues=("bad",)))
        self.assertEqual(
            decide_gate("quality_gated", make_l0(True), self.proposal, l1=(), l2=l2),
            "REJECT",
        )

    def test_unverified_is_not_automatically_fail(self):
        check = make_check("UNVERIFIED")
        self.assertEqual(
            decide_gate("quality_gated", make_l0(True), self.proposal, l1=(check,), l2=make_l2()),
            "ACCEPT",
        )

    def test_gated_requires_l1_and_l2(self):
        with self.assertRaises(ValueError):
            decide_gate("quality_gated", make_l0(True), self.proposal)


class RevisionInstructionTests(unittest.TestCase):
    """修订指令必须把 Reviewer 的具体意见转成定向改写动作。"""

    def setUp(self):
        self.snapshot = make_snapshot((make_skill("alpha"),))
        self.run, self.experience = make_evidence(self.snapshot)
        self.proposal = make_proposal(self.snapshot, self.run, self.experience)
        self.context = ProposalContext(
            session_id=SESSION, current_run=self.run,
            current_experience=self.experience, history=(), snapshot=self.snapshot,
        )

    def _gate_with_d2_partial(self):
        dims = dict(
            d1=make_dim(), d2=make_dim("PARTIAL", issues=("single instance only",), repairable=True),
            d3=make_dim(), d4=make_dim(), d5=make_dim(),
        )
        return GateResult(
            gate_result_id="gate:rev", proposal_id=self.proposal.proposal_id,
            update_id=self.proposal.update_id, gate_mode="quality_gated",
            l0=make_l0(True), l1=(make_check("VERIFIED"),), l2=make_l2(**dims),
            decision="REQUEST_REVISION", technical_error=None,
            revision_attempt=0, revision_of=None, created_at=T0,
        )

    def test_revision_instruction_carries_issue_and_rewrite_rules(self):
        client = ScriptedClient([json.dumps({
            "operation": "ADD", "target_skill_id": None, "target_version": None,
            "skill_draft": {
                "skill_id": "new-skill", "skill_name": "Skill new-skill",
                "description": "Reusable guidance.", "applicable_conditions": ["When the task matches."],
                "procedure": ["Do the matching action."], "pitfalls": [], "keywords": ["mug"],
                "task_types": ["pick_clean_then_place_in_recep"],
                "source_experience_ids": [self.experience.experience_id],
            },
            "retire_skill_ids": [], "retire_reason": None,
            "source_experience_ids": [self.experience.experience_id],
            "source_run_ids": [str(self.run.run_id)],
            "observations": [{
                "claim_id": "c1", "kind": "task_result",
                "source_ids": [self.experience.experience_id], "text": "The run succeeded.",
                "data": {"success": True, "termination_reason": "success", "step_count": 1},
            }],
            "inferences": [{"inference_id": "i1", "text": "Reusable.", "based_on_claim_ids": ["c1"]}],
            "rationale": "Use it.",
        })])
        revised = generate_revision(
            client, self.proposal, self._gate_with_d2_partial(), self.context,
        )
        self.assertEqual(revised.revision_attempt, 1)
        payload = json.loads(client.calls[0][-1].content)["revision_instruction"]
        self.assertIn("single instance only", payload)          # Reviewer 原文
        self.assertIn("D2 generalizability is PARTIAL", payload)
        self.assertIn("replace every concrete object or receptacle identifier with a role", payload)
        self.assertIn("take <target> from <receptacle>", payload)


class GateOrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = make_snapshot((make_skill("alpha"),))
        self.run, self.experience = make_evidence(self.snapshot)
        self.proposal = make_proposal(self.snapshot, self.run, self.experience)

    def _gate(self, gate_mode, **overrides):
        fields = {
            "session_id": SESSION,
            "current_experience_id": self.experience.experience_id,
            "snapshot": self.snapshot,
            "experiences": (self.experience,),
            "runs": (self.run,),
            "gate_mode": gate_mode,
            "gate_result_id": "gate:test",
            "created_at": T0,
        }
        fields.update(overrides)
        return gate_proposal(self.proposal, **fields)

    def test_naive_skips_l1_l2(self):
        result = self._gate("naive")
        self.assertEqual(result.decision, "ACCEPT")
        self.assertIsNone(result.l1)
        self.assertIsNone(result.l2)
        self.assertIsNone(result.technical_error)

    def test_gated_runs_l1_and_l2(self):
        client = ScriptedClient([l2_json()])
        result = self._gate("quality_gated", l2_client=client)
        self.assertEqual(result.decision, "ACCEPT")
        self.assertEqual(len(result.l1), 1)
        self.assertEqual(result.l1[0].status, "VERIFIED")
        self.assertEqual([dimension.status for dimension in result.l2.dimensions], ["PASS"] * 5)
        self.assertEqual(len(client.calls), 1)

    def test_retire_with_two_instances_all_pass_accepts(self):
        second_run, second_exp = make_evidence(
            self.snapshot,
            task=make_task(task_id="alfworld:train/sample/2", task_text="Pick up the mug."),
            run_id=uuid.UUID("55555555-5555-4555-8555-555555555555"),
        )
        retire = make_proposal(
            self.snapshot, self.run, self.experience,
            operation="RETIRE", target_skill_id="alpha", target_version=1,
            skill_draft=None, retire_reason="The skill consistently misleads.",
            source_experience_ids=(self.experience.experience_id, second_exp.experience_id),
            source_run_ids=(str(self.run.run_id), str(second_run.run_id)),
            observations=(make_observation(
                "task_result",
                {"success": True, "termination_reason": "success", "step_count": 1},
                source_ids=(self.experience.experience_id,), claim_id="c1",
            ),),
        )
        client = ScriptedClient([l2_json()])
        result = gate_proposal(
            retire, session_id=SESSION, current_experience_id=self.experience.experience_id,
            snapshot=self.snapshot, experiences=(self.experience, second_exp),
            runs=(self.run, second_run), gate_mode="quality_gated",
            l2_client=client, gate_result_id="gate:retire", created_at=T0,
        )
        self.assertTrue(result.l0.passed)
        self.assertEqual(result.decision, "ACCEPT")
        self.assertEqual([check.status for check in result.l1], ["VERIFIED"])
        self.assertEqual([dimension.status for dimension in result.l2.dimensions], ["PASS"] * 5)

    def test_l0_failure_skips_review(self):
        bad = make_proposal(
            self.snapshot, self.run, self.experience,
            skill_draft=make_draft("alpha", sources=(self.experience.experience_id,)),
        )
        client = ScriptedClient([l2_json()])
        result = gate_proposal(
            bad, session_id=SESSION, current_experience_id=self.experience.experience_id,
            snapshot=self.snapshot, experiences=(self.experience,), runs=(self.run,),
            gate_mode="quality_gated", l2_client=client, gate_result_id="gate:bad", created_at=T0,
        )
        self.assertEqual(result.decision, "REJECT")
        self.assertIsNone(result.l1)
        self.assertIsNone(result.l2)
        self.assertEqual(client.calls, [])

    def test_no_change_skips_review(self):
        proposal = make_proposal(
            self.snapshot, self.run, self.experience, operation="NO_CHANGE",
            observations=(), inferences=(),
        )
        client = ScriptedClient([l2_json()])
        result = gate_proposal(
            proposal, session_id=SESSION, current_experience_id=self.experience.experience_id,
            snapshot=self.snapshot, experiences=(self.experience,), runs=(self.run,),
            gate_mode="quality_gated", l2_client=client, gate_result_id="gate:unchanged", created_at=T0,
        )
        self.assertEqual(result.decision, "UNCHANGED")
        self.assertIsNone(result.l1)
        self.assertIsNone(result.l2)
        self.assertEqual(client.calls, [])

    def test_reviewer_error_is_technical(self):
        result = self._gate("quality_gated", l2_client=ScriptedClient(["bad-json", "bad-json"]))
        self.assertIsNone(result.decision)
        self.assertIsNotNone(result.technical_error)
        self.assertEqual(result.technical_error.code, "format_error")
        self.assertIsNone(result.l2)

    def test_revision_attempt_one_rejects_remaining_partial(self):
        proposal = make_proposal(
            self.snapshot, self.run, self.experience,
            proposal_id="prop:p1", revision_attempt=1, revision_of="prop:p0",
        )
        client = ScriptedClient([l2_json(d1={
            "status": "PARTIAL", "issues": ["still bad"], "sources": [], "repairable": True,
            "suggestion": None,
        })])
        result = gate_proposal(
            proposal, session_id=SESSION, current_experience_id=self.experience.experience_id,
            snapshot=self.snapshot, experiences=(self.experience,), runs=(self.run,),
            gate_mode="quality_gated", l2_client=client, gate_result_id="gate:p1", created_at=T0,
        )
        self.assertEqual(result.decision, "REJECT")
        self.assertEqual(result.revision_attempt, 1)
        self.assertEqual(result.revision_of, "prop:p0")


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = make_snapshot((make_skill("alpha"), make_skill("gamma")))
        self.run, self.experience = make_evidence(self.snapshot)
        self.context = ProposalContext(
            session_id=SESSION, current_run=self.run, current_experience=self.experience,
            snapshot=self.snapshot,
        )
        self.proposal = make_proposal(self.snapshot, self.run, self.experience)
        self.reviewer = ScriptedClient([l2_json(d1={
            "status": "PARTIAL", "issues": ["needs revision"], "sources": [], "repairable": True,
            "suggestion": "Clarify the condition.",
        })])
        self.gate = gate_proposal(
            self.proposal, session_id=SESSION, current_experience_id=self.experience.experience_id,
            snapshot=self.snapshot, experiences=(self.experience,), runs=(self.run,),
            gate_mode="quality_gated", l2_client=self.reviewer, gate_result_id="gate:p0", created_at=T0,
        )

    def _payload(self, **overrides):
        payload = {
            "operation": "REVISE",
            "target_skill_id": "alpha",
            "target_version": 1,
            "skill_draft": {
                "skill_id": "alpha",
                "skill_name": "Alpha",
                "description": "Revised guidance.",
                "applicable_conditions": ["When the task matches."],
                "procedure": ["Do the matching action."],
                "pitfalls": [],
                "keywords": ["mug"],
                "task_types": ["pick_clean_then_place_in_recep"],
                "source_experience_ids": [self.experience.experience_id],
            },
            "retire_skill_ids": [],
            "retire_reason": None,
            "source_experience_ids": [self.experience.experience_id],
            "source_run_ids": [str(self.run.run_id)],
            "observations": [{
                "claim_id": "c1", "kind": "task_result",
                "source_ids": [self.experience.experience_id],
                "text": "The task succeeded.",
                "data": {"success": True, "termination_reason": "success", "step_count": 1},
            }],
            "inferences": [{
                "inference_id": "i1", "text": "Clarified.",
                "based_on_claim_ids": ["c1"],
            }],
            "rationale": "Address the review.",
        }
        payload.update(overrides)
        return payload

    def test_generate_revision_sets_p1_and_reuses_update_id(self):
        client = ScriptedClient([json.dumps(self._payload())], model_id="mock-generator-v1")
        revised = generate_revision(
            client, self.proposal, self.gate, self.context,
            proposal_id="prop:p1", created_at=T0,
        )
        self.assertEqual(revised.revision_attempt, 1)
        self.assertEqual(revised.revision_of, self.proposal.proposal_id)
        self.assertEqual(revised.update_id, self.proposal.update_id)
        self.assertEqual(revised.operation, "REVISE")
        self.assertIn("original_proposal", client.calls[0][1].content)
        self.assertIn("gate_result", client.calls[0][1].content)

    def test_revision_can_change_operation_to_no_change(self):
        payload = self._payload(operation="NO_CHANGE", target_skill_id=None, target_version=None,
                                skill_draft=None, observations=[], inferences=[])
        client = ScriptedClient([json.dumps(payload)], model_id="mock-generator-v1")
        revised = generate_revision(
            client, self.proposal, self.gate, self.context,
            proposal_id="prop:p1", created_at=T0,
        )
        self.assertEqual(revised.operation, "NO_CHANGE")
        self.assertEqual(revised.revision_attempt, 1)

    def test_revision_cannot_expand_evidence(self):
        extra_run, extra_experience = make_evidence(
            self.snapshot, task=make_task(task_id="task-extra", task_text="Pick up the mug."),
            run_id=uuid.UUID("44444444-4444-4444-8444-444444444444"),
        )
        payload = self._payload(
            source_experience_ids=[self.experience.experience_id, extra_experience.experience_id],
            source_run_ids=[str(self.run.run_id), str(extra_run.run_id)],
            observations=[{
                "claim_id": "c1", "kind": "task_result",
                "source_ids": [self.experience.experience_id],
                "text": "The task succeeded.",
                "data": {"success": True},
            }],
        )
        client = ScriptedClient([json.dumps(payload)], model_id="mock-generator-v1")
        with self.assertRaises(ProposalGenerationError) as raised:
            generate_revision(
                client, self.proposal, self.gate, self.context,
                proposal_id="prop:p1", created_at=T0,
            )
        self.assertEqual(raised.exception.code, "evidence_expansion")

    def test_revision_requires_request_revision(self):
        accepted = GateResult(
            gate_result_id="gate:accepted", proposal_id=self.proposal.proposal_id,
            update_id=self.proposal.update_id, gate_mode="naive", l0=make_l0(True),
            decision="ACCEPT", revision_attempt=0, created_at=T0,
        )
        with self.assertRaises(ValueError):
            generate_revision(
                ScriptedClient(["{}"], model_id="mock-generator-v1"),
                self.proposal, accepted, self.context, proposal_id="prop:p1", created_at=T0,
            )

    def test_second_revision_is_rejected(self):
        revised = generate_revision(
            ScriptedClient([json.dumps(self._payload())], model_id="mock-generator-v1"),
            self.proposal, self.gate, self.context, proposal_id="prop:p1", created_at=T0,
        )
        with self.assertRaises(ValueError):
            generate_revision(
                ScriptedClient([json.dumps(self._payload())], model_id="mock-generator-v1"),
                revised, self.gate, self.context, proposal_id="prop:p2", created_at=T0,
            )

    def test_p1_with_unresolved_partial_is_rejected(self):
        revised = generate_revision(
            ScriptedClient([json.dumps(self._payload())], model_id="mock-generator-v1"),
            self.proposal, self.gate, self.context, proposal_id="prop:p1", created_at=T0,
        )
        reviewer = ScriptedClient([l2_json(d1={
            "status": "PARTIAL", "issues": ["still bad"], "sources": [], "repairable": True,
            "suggestion": None,
        })])
        result = gate_proposal(
            revised, session_id=SESSION, current_experience_id=self.experience.experience_id,
            snapshot=self.snapshot, experiences=(self.experience,), runs=(self.run,),
            gate_mode="quality_gated", l2_client=reviewer, gate_result_id="gate:p1", created_at=T0,
        )
        self.assertEqual(result.decision, "REJECT")


if __name__ == "__main__":
    unittest.main()
