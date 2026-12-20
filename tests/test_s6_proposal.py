"""S6 T6.3：Proposal 生成、格式修复/技术重试与共同 L0。"""

from __future__ import annotations

import json
import tempfile
import unittest
import uuid
from pathlib import Path

from pydantic import ValidationError

from skillevo.contracts import GenerationParameters, ModelDescription
from skillevo.dynamic_skill import (
    EMPTY_VIEW_DIGEST,
    HistoryHit,
    build_dynamic_context,
    dynamic_view_id,
)
from skillevo.evolution import Inference, Observation, SkillDraft, SkillUpdateProposal
from skillevo.evolution_loop import (
    PROPOSAL_PROMPT_VERSION,
    ProposalBudget,
    ProposalContext,
    ProposalGenerationError,
    build_proposal_messages,
    generate_proposal,
    load_settings,
    validate_l0,
)
from skillevo.experience import build_experience
from skillevo.llm import Completion, ErrorCode, ModelCallError
from tests.s5_helpers import T0
from tests.s6_helpers import (
    REPO_ROOT,
    make_dynamic_run,
    make_history_entry,
    make_skill,
    make_snapshot,
    make_task,
)

RUN_ID_1 = uuid.UUID("11111111-1111-4111-8111-111111111111")
RUN_ID_2 = uuid.UUID("22222222-2222-4222-8222-222222222222")


def make_context(snapshot, *, task=None, run_id=None, session_id="s6-test"):
    task = task or make_task()
    injected = build_dynamic_context(task, snapshot, session_id=session_id)
    run = make_dynamic_run(injected, task=task, run_id=run_id)
    return run, build_experience(run, created_at=T0)


class ScriptedClient:
    description = ModelDescription(
        provider="mock", model_id="mock-generator-v1", parameters=GenerationParameters(),
    )

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def complete(self, messages):
        self.calls.append(list(messages))
        if not self._responses:
            raise ModelCallError(ErrorCode.MOCK_EXHAUSTED)
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return Completion(content=item, model_id="mock-generator-v1", finish_reason="stop")


class ProposalGenerationTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = make_snapshot((
            make_skill("alpha", name="Alpha", keywords=("mug",)),
            make_skill("gamma", name="Gamma", keywords=("mug",)),
        ))
        self.run, self.experience = make_context(self.snapshot)
        self.context = ProposalContext(
            session_id="s6-test", current_run=self.run,
            current_experience=self.experience, snapshot=self.snapshot,
        )

    def _draft(self, skill_id="new-skill", sources=None):
        return {
            "skill_id": skill_id,
            "skill_name": f"Skill {skill_id}",
            "description": "Reusable guidance.",
            "applicable_conditions": ["When the task matches."],
            "procedure": ["Do the matching action."],
            "pitfalls": [],
            "keywords": ["mug"],
            "task_types": ["pick_clean_then_place_in_recep"],
            "source_experience_ids": list(sources or (self.experience.experience_id,)),
        }

    def _payload(self, **overrides):
        payload = {
            "operation": "ADD",
            "target_skill_id": None,
            "target_version": None,
            "skill_draft": self._draft(),
            "retire_skill_ids": [],
            "retire_reason": None,
            "source_experience_ids": [self.experience.experience_id],
            "source_run_ids": [str(self.run.run_id)],
            "observations": [{
                "claim_id": "c1", "kind": "task_result",
                "source_ids": [self.experience.experience_id],
                "text": "The task succeeded.",
            }],
            "inferences": [{
                "inference_id": "i1", "text": "The action is reusable.",
                "based_on_claim_ids": ["c1"],
            }],
            "rationale": "Add a reusable skill.",
        }
        payload.update(overrides)
        return payload

    def test_generate_adds_trusted_metadata(self):
        client = ScriptedClient([json.dumps(self._payload())])
        proposal = generate_proposal(
            client, self.context, proposal_id="prop:test", update_id="upd:test", created_at=T0,
        )
        self.assertEqual(proposal.operation, "ADD")
        self.assertEqual(proposal.proposal_id, "prop:test")
        self.assertEqual(proposal.update_id, "upd:test")
        self.assertEqual(proposal.base_snapshot_id, "unit-snapshot")
        self.assertEqual(proposal.base_snapshot_digest, self.snapshot.digest)
        self.assertEqual(proposal.generator_model_id, "mock-generator-v1")
        self.assertEqual(proposal.generator_prompt_version, PROPOSAL_PROMPT_VERSION)
        self.assertEqual(proposal.created_at, T0)
        self.assertEqual(len(client.calls), 1)
        system, user = client.calls[0]
        self.assertEqual(system.role, "system")
        for policy in ("NO_CHANGE", "REVISE", "ADD", "RETIRE", "REVISE_RETIRE"):
            self.assertIn(policy, system.content)
        self.assertIn("Put a clean mug", user.content)

    def _draft_with_text(self, **text):
        base = dict(
            skill_id="new-skill", skill_name="Skill new-skill",
            description="Reusable guidance.", applicable_conditions=("When the task matches.",),
            procedure=("Do the matching action.",), keywords=("mug",),
            task_types=("pick_clean_then_place_in_recep",),
            source_experience_ids=(self.experience.experience_id,),
        )
        base.update(text)
        return SkillDraft(**base)

    def _proposal_from_draft(self, draft):
        return SkillUpdateProposal(
            proposal_id="prop:style", update_id="upd:style", operation="ADD",
            base_snapshot_id=self.snapshot.snapshot_id, base_snapshot_digest=self.snapshot.digest,
            target_skill_id=None, target_version=None, skill_draft=draft,
            retire_skill_ids=(), retire_reason=None,
            source_experience_ids=(self.experience.experience_id,),
            source_run_ids=(str(self.run.run_id),),
            observations=(Observation(
                claim_id="c1", kind="task_result", source_ids=(self.experience.experience_id,),
                text="The task succeeded.",
                data={"success": True, "termination_reason": "success", "step_count": 1},
            ),),
            inferences=(Inference(
                inference_id="i1", text="Reusable.", based_on_claim_ids=("c1",),
            ),),
            rationale="Use the evidence.", generator_model_id="mock-generator-v1",
            generator_prompt_version=PROPOSAL_PROMPT_VERSION, created_at=T0,
        )

    def test_instance_commands_are_rejected_only_when_enabled(self):
        """开关开启时禁止引号包裹的实例级命令；默认关闭以保持历史行为。"""
        draft = self._draft_with_text(procedure=("First 'go to desk 1'.",))
        proposal = self._proposal_from_draft(draft)
        common = dict(session_id="s6-test", current_experience_id=self.experience.experience_id,
                      snapshot=self.snapshot, experiences=(self.experience,), runs=(self.run,))

        enabled = validate_l0(proposal, forbid_instance_commands=True, **common)
        self.assertFalse(enabled.passed)
        self.assertIn("SKILL_INSTANCE_COMMAND", [issue.code for issue in enabled.issues])

        disabled = validate_l0(proposal, **common)
        self.assertTrue(disabled.passed)

    def test_principle_wording_passes_instance_command_rule(self):
        """纯原则描述（与真实 seed 语料一致的写法）不应被误伤。"""
        draft = self._draft_with_text(
            procedure=("Navigate to the receptacle holding the target object.",
                       "Pick up the target object, then apply the required transformation."),
            pitfalls=("Emitting an action that is not in admissible_actions terminates the run.",),
        )
        proposal = self._proposal_from_draft(draft)
        result = validate_l0(
            proposal, session_id="s6-test",
            current_experience_id=self.experience.experience_id, snapshot=self.snapshot,
            experiences=(self.experience,), runs=(self.run,), forbid_instance_commands=True,
        )
        self.assertTrue(result.passed, [issue.code for issue in result.issues])

    def test_payload_carries_normalized_same_type_instances(self):
        """同类历史实例必须以"动词+角色"形式出现，不得泄漏实例编号。"""
        from skillevo.contracts import StepRecord
        snapshot = make_snapshot([make_skill("alpha")])
        current_run, current_exp = make_context(snapshot)
        history_step = StepRecord(
            step_index=0, observation_before="You see a counter.",
            admissible_actions=("go to desk 1",), action="go to desk 1",
            observation_after="You arrive at desk 1.", done=True, won=True,
        )
        history_run = make_dynamic_run(
            build_dynamic_context(
                make_task(task_id="alfworld:train/sample/2"), snapshot, session_id="s6-test"),
            task=make_task(task_id="alfworld:train/sample/2"), run_id=RUN_ID_2, steps=(history_step,),
        )
        history_exp = build_experience(history_run, created_at=T0)
        entry = make_history_entry(
            task_sequence=0, task_instance_id="alfworld:train/sample/2",
            run_id=RUN_ID_2, experience_id=history_exp.experience_id,
            base_snapshot_id=snapshot.snapshot_id, base_snapshot_digest=snapshot.digest,
        )
        context = ProposalContext(
            session_id="s6-test", current_run=current_run, current_experience=current_exp,
            history=(HistoryHit(entry=entry, score=1.0, matched_task_type=True),),
            history_experiences=(history_exp,), history_runs=(history_run,), snapshot=snapshot,
        )
        _, user = build_proposal_messages(context)
        payload = json.loads(user.content)
        instances = payload["same_type_instances"]
        self.assertEqual(len(instances), 1)
        self.assertEqual(instances[0]["action_kinds"], ["go to <receptacle>"])
        self.assertNotIn("desk 1", json.dumps(instances))
        self.assertEqual(payload["task_type_coverage"], {"pick_clean_then_place_in_recep": 1})

    def test_prompt_pool_states_aggregation_rules(self):
        client = ScriptedClient([json.dumps(self._payload())])
        generate_proposal(
            client, self.context, proposal_id="prop:agg", update_id="upd:agg", created_at=T0,
        )
        system = client.calls[0][0].content
        self.assertIn("same_type_instances", system)
        self.assertIn("task_type_coverage", system)
        self.assertIn("cite them all in source_experience_ids", system)

    def test_prompt_locks_conservative_no_change_policy(self):
        client = ScriptedClient([json.dumps(self._payload())])
        generate_proposal(
            client, self.context, proposal_id="prop:policy", update_id="upd:policy", created_at=T0,
        )
        system = client.calls[0][0].content
        self.assertIn(
            "prefer NO_CHANGE when existing active skills already cover the evidence",
            system,
        )

    def test_generate_supports_all_operations(self):
        operations = {
            "ADD": self._payload(),
            "REVISE": self._payload(
                operation="REVISE", target_skill_id="alpha", target_version=1,
                skill_draft=self._draft("alpha"),
            ),
            "RETIRE": self._payload(
                operation="RETIRE", target_skill_id="alpha", target_version=1,
                skill_draft=None, retire_reason="The skill consistently misleads.",
            ),
            "NO_CHANGE": self._payload(
                operation="NO_CHANGE", skill_draft=None, observations=[], inferences=[],
            ),
            "REVISE_RETIRE": self._payload(
                operation="REVISE_RETIRE", target_skill_id="alpha", target_version=1,
                skill_draft=self._draft("alpha"), retire_skill_ids=["gamma"],
                retire_reason="Gamma conflicts with alpha.",
            ),
        }
        for operation, payload in operations.items():
            with self.subTest(operation=operation):
                client = ScriptedClient([json.dumps(payload)])
                proposal = generate_proposal(
                    client, self.context,
                    proposal_id=f"prop:{operation}", update_id=f"upd:{operation}", created_at=T0,
                )
                self.assertEqual(proposal.operation, operation)

    def test_one_format_repair(self):
        client = ScriptedClient(["not-json", json.dumps(self._payload())])
        proposal = generate_proposal(
            client, self.context, proposal_id="prop:repair", update_id="upd:repair", created_at=T0,
        )
        self.assertEqual(proposal.operation, "ADD")
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(len(client.calls[1]), 3)
        self.assertIn("Previous response", client.calls[1][-1].content)

    def test_format_repair_budget_is_one(self):
        client = ScriptedClient(["bad", "still-bad"])
        with self.assertRaises(ProposalGenerationError) as raised:
            generate_proposal(
                client, self.context,
                budget=ProposalBudget(max_attempts=12, technical_retries=2, format_repairs=1),
                proposal_id="prop:bad", update_id="upd:bad", created_at=T0,
            )
        self.assertEqual(raised.exception.code, "format_error")
        self.assertEqual(raised.exception.attempts, 2)
        self.assertEqual(len(client.calls), 2)

    def test_repair_message_restates_operation_field_contract(self):
        """真实模型会给出 NO_CHANGE + skill_draft；修复消息必须重申各操作字段规则。"""
        invalid = self._payload(
            operation="NO_CHANGE", target_skill_id="alpha", target_version=1,
            skill_draft=self._draft("alpha"),
        )
        client = ScriptedClient([json.dumps(invalid), json.dumps(self._payload())])
        proposal = generate_proposal(
            client, self.context, proposal_id="prop:strict", update_id="upd:strict", created_at=T0,
        )
        self.assertEqual(proposal.operation, "ADD")
        repair = client.calls[1][-1].content
        self.assertIn("schema validator", repair)
        for rule in ("NO_CHANGE ->", "ADD ->", "REVISE ->", "RETIRE ->", "REVISE_RETIRE ->"):
            self.assertIn(rule, repair)

    def test_system_prompt_states_operation_field_contract(self):
        client = ScriptedClient([json.dumps(self._payload())])
        generate_proposal(
            client, self.context, proposal_id="prop:contract", update_id="upd:contract", created_at=T0,
        )
        system = client.calls[0][0].content
        self.assertIn("Do not attach a draft or a target to NO_CHANGE", system)
        for rule in ("ADD ->", "REVISE ->", "RETIRE ->", "REVISE_RETIRE ->"):
            self.assertIn(rule, system)
        self.assertIn("SUBSET of source_experience_ids", system)
        self.assertIn("at least one observation", system)
        self.assertIn("Canonical shape for an ADD proposal", system)
        self.assertIn("PROCEDURE FOR A TASK FAMILY", system)
        self.assertIn("take <target> from <receptacle>", system)  # 角色占位符
        self.assertIn("prefer fewer, broader, reusable skills", system)  # 鼓励综合型 Skill
        self.assertIn("silently verify", system)  # 输出前自查
        self.assertIn("desk 1, mug 3", system)  # 反例必须出现在提示词里

    def test_technical_retries_are_bounded(self):
        client = ScriptedClient([
            ModelCallError(ErrorCode.TIMEOUT),
            ModelCallError(ErrorCode.TIMEOUT),
            json.dumps(self._payload()),
        ])
        proposal = generate_proposal(
            client, self.context, proposal_id="prop:retry", update_id="upd:retry", created_at=T0,
        )
        self.assertEqual(proposal.operation, "ADD")
        self.assertEqual(len(client.calls), 3)

    def test_auth_error_stops_immediately(self):
        client = ScriptedClient([ModelCallError(ErrorCode.MISSING_KEY)])
        with self.assertRaises(ProposalGenerationError) as raised:
            generate_proposal(
                client, self.context, proposal_id="prop:auth", update_id="upd:auth", created_at=T0,
            )
        self.assertEqual(raised.exception.code, "auth_error")
        self.assertEqual(raised.exception.attempts, 1)
        self.assertEqual(len(client.calls), 1)

    def test_hard_attempt_cap(self):
        client = ScriptedClient(["bad", "bad", "bad"])
        with self.assertRaises(ProposalGenerationError) as raised:
            generate_proposal(
                client, self.context,
                budget=ProposalBudget(max_attempts=2, technical_retries=2, format_repairs=1),
                proposal_id="prop:cap", update_id="upd:cap", created_at=T0,
            )
        self.assertEqual(raised.exception.code, "budget_exhausted")
        self.assertEqual(raised.exception.attempts, 2)
        self.assertEqual(len(client.calls), 2)

    def test_empty_library_uses_synthetic_base(self):
        run, experience = make_context(None, task=make_task(task_id="empty-task"))
        context = ProposalContext(
            session_id="s6-test", current_run=run, current_experience=experience, snapshot=None,
        )
        payload = self._payload(
            source_experience_ids=[experience.experience_id],
            source_run_ids=[str(run.run_id)],
            skill_draft=self._draft("new-skill", sources=(experience.experience_id,)),
            observations=[{
                "claim_id": "c1", "kind": "task_result",
                "source_ids": [experience.experience_id], "text": "The task succeeded.",
            }],
        )
        client = ScriptedClient([json.dumps(payload)])
        proposal = generate_proposal(
            client, context, proposal_id="prop:empty", update_id="upd:empty", created_at=T0,
        )
        self.assertEqual(proposal.base_snapshot_id, dynamic_view_id("s6-test"))
        self.assertEqual(proposal.base_snapshot_digest, EMPTY_VIEW_DIGEST)


class SettingsTests(unittest.TestCase):
    def test_repo_config_loads(self):
        settings = load_settings(REPO_ROOT / "configs" / "s6-mock.yaml")
        self.assertEqual(settings.gate_mode, "naive")
        self.assertFalse(settings.allow_paid_api)
        self.assertEqual(settings.budget.max_llm_request_attempts_per_task, 12)
        self.assertEqual(settings.budget.technical_retries, 2)
        self.assertEqual(settings.budget.format_repairs, 1)
        self.assertEqual(settings.generator.provider, "mock")
        self.assertEqual(settings.generator.prompt_version, PROPOSAL_PROMPT_VERSION)
        self.assertEqual(settings.seed_snapshot_dir, Path("skills/seed-v1"))
        self.assertEqual(settings.session_root, Path("data/s6/sessions"))
        self.assertEqual(settings.history.limit, 5)

    def test_unknown_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text("allow_paid_api: false\ntypo_key: 1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_settings(path)

    def test_missing_config_raises(self):
        with self.assertRaises(FileNotFoundError):
            load_settings(REPO_ROOT / "configs" / "absent.yaml")


class L0ValidationTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = make_snapshot((
            make_skill("alpha", name="Alpha", keywords=("mug",)),
            make_skill("gamma", name="Gamma", keywords=("mug",)),
            make_skill("old", status="retired"),
            make_skill("beta", status="candidate"),
        ))
        self.run1, self.exp1 = make_context(
            self.snapshot, task=make_task(task_id="task-1"), run_id=RUN_ID_1,
        )
        self.run2, self.exp2 = make_context(
            self.snapshot, task=make_task(task_id="task-2", task_text="Pick up the mug."),
            run_id=RUN_ID_2,
        )
        self.experiences = (self.exp1, self.exp2)
        self.runs = (self.run1, self.run2)

    def _draft(self, skill_id="new-skill", sources=None):
        return SkillDraft(
            skill_id=skill_id,
            skill_name=f"Skill {skill_id}",
            description="Reusable guidance.",
            applicable_conditions=("When the task matches.",),
            procedure=("Do the matching action.",),
            keywords=("mug",),
            task_types=("pick_clean_then_place_in_recep",),
            source_experience_ids=tuple(sources or (self.exp1.experience_id,)),
        )

    def _observation(self, source_ids=None):
        return Observation(
            claim_id="c1", kind="task_result",
            source_ids=tuple(source_ids or (self.exp1.experience_id,)),
            text="The task succeeded.",
        )

    def _proposal(self, **overrides):
        data = {
            "proposal_id": "prop:test",
            "update_id": "upd:test",
            "operation": "ADD",
            "base_snapshot_id": self.snapshot.snapshot_id,
            "base_snapshot_digest": self.snapshot.digest,
            "target_skill_id": None,
            "target_version": None,
            "skill_draft": self._draft(),
            "retire_skill_ids": (),
            "retire_reason": None,
            "source_experience_ids": (self.exp1.experience_id,),
            "source_run_ids": (str(self.run1.run_id),),
            "observations": (self._observation(),),
            "inferences": (Inference(
                inference_id="i1", text="The action is reusable.", based_on_claim_ids=("c1",),
            ),),
            "rationale": "Use the evidence.",
            "generator_model_id": "mock-generator-v1",
            "generator_prompt_version": PROPOSAL_PROMPT_VERSION,
            "created_at": T0,
        }
        data.update(overrides)
        return SkillUpdateProposal(**data)

    def _l0(self, proposal):
        return validate_l0(
            proposal, session_id="s6-test", current_experience_id=self.exp1.experience_id,
            snapshot=self.snapshot, experiences=self.experiences, runs=self.runs,
        )

    def _codes(self, result):
        return {issue.code for issue in result.issues}

    def test_l0_accepts_all_operations(self):
        cases = {
            "ADD": self._proposal(),
            "REVISE": self._proposal(
                operation="REVISE", target_skill_id="alpha", target_version=1,
                skill_draft=self._draft("alpha"),
            ),
            "RETIRE": self._proposal(
                operation="RETIRE", target_skill_id="alpha", target_version=1,
                skill_draft=None, retire_reason="The skill consistently misleads.",
                source_experience_ids=(self.exp1.experience_id, self.exp2.experience_id),
                source_run_ids=(str(self.run1.run_id), str(self.run2.run_id)),
                observations=(self._observation(
                    (self.exp1.experience_id, self.exp2.experience_id),
                ),),
            ),
            "NO_CHANGE": self._proposal(
                operation="NO_CHANGE", skill_draft=None, observations=(), inferences=(),
            ),
            "REVISE_RETIRE": self._proposal(
                operation="REVISE_RETIRE", target_skill_id="alpha", target_version=1,
                skill_draft=self._draft("alpha"), retire_skill_ids=("gamma",),
                retire_reason="Gamma conflicts with alpha.",
                source_experience_ids=(self.exp1.experience_id, self.exp2.experience_id),
                source_run_ids=(str(self.run1.run_id), str(self.run2.run_id)),
                observations=(self._observation(
                    (self.exp1.experience_id, self.exp2.experience_id),
                ),),
            ),
        }
        for operation, proposal in cases.items():
            with self.subTest(operation=operation):
                result = self._l0(proposal)
                self.assertTrue(result.passed, sorted(self._codes(result)))

    def test_l0_rejects_add_with_existing_skill_id(self):
        result = self._l0(self._proposal(skill_draft=self._draft("alpha")))
        self.assertIn("ADD_TARGET_EXISTS", self._codes(result))

    def test_l0_rejects_missing_version_and_inactive_targets(self):
        checks = {
            "TARGET_VERSION_MISMATCH": self._proposal(
                operation="REVISE", target_skill_id="alpha", target_version=2,
                skill_draft=self._draft("alpha"),
            ),
            "TARGET_NOT_ACTIVE": self._proposal(
                operation="REVISE", target_skill_id="beta", target_version=1,
                skill_draft=self._draft("beta"),
            ),
            "TARGET_NOT_IN_SNAPSHOT": self._proposal(
                operation="REVISE", target_skill_id="missing", target_version=1,
                skill_draft=self._draft("missing"),
            ),
        }
        for expected, proposal in checks.items():
            with self.subTest(expected=expected):
                self.assertIn(expected, self._codes(self._l0(proposal)))

    def test_l0_rejects_missing_current_and_unknown_sources(self):
        missing_current = self._proposal(
            source_experience_ids=(self.exp2.experience_id,),
            source_run_ids=(str(self.run2.run_id),),
            skill_draft=self._draft(sources=(self.exp2.experience_id,)),
            observations=(self._observation((self.exp2.experience_id,)),),
        )
        self.assertIn("CURRENT_EXPERIENCE_MISSING", self._codes(self._l0(missing_current)))

        unknown_experience = self._proposal(
            source_experience_ids=(self.exp1.experience_id, "exp:unknown"),
        )
        self.assertIn("SOURCE_EXPERIENCE_MISSING", self._codes(self._l0(unknown_experience)))

        unknown_run = self._proposal(
            source_run_ids=(str(self.run1.run_id), "run:unknown"),
        )
        self.assertIn("SOURCE_RUN_MISSING", self._codes(self._l0(unknown_run)))

    def test_l0_rejects_split_sources_and_fact_mismatch(self):
        test_run, test_exp = make_context(
            self.snapshot, task=make_task(task_id="task-test", dataset_split="test"),
            run_id=uuid.UUID("33333333-3333-4333-8333-333333333333"),
        )
        split_proposal = self._proposal(
            source_experience_ids=(self.exp1.experience_id, test_exp.experience_id),
            source_run_ids=(str(self.run1.run_id), str(test_run.run_id)),
            observations=(self._observation(
                (self.exp1.experience_id, test_exp.experience_id),
            ),),
        )
        split_result = validate_l0(
            split_proposal, session_id="s6-test", current_experience_id=self.exp1.experience_id,
            snapshot=self.snapshot, experiences=(self.exp1, test_exp),
            runs=(self.run1, test_run),
        )
        self.assertIn("SOURCE_SPLIT", self._codes(split_result))

        modified = self.exp1.model_copy(update={
            "success": False, "termination_reason": "environment_failure",
        })
        mismatch = self._proposal(
            source_experience_ids=(modified.experience_id,),
            observations=(self._observation((modified.experience_id,)),),
        )
        mismatch_result = validate_l0(
            mismatch, session_id="s6-test", current_experience_id=modified.experience_id,
            snapshot=self.snapshot, experiences=(modified,), runs=(self.run1,),
        )
        self.assertIn("SOURCE_FACT_MISMATCH", self._codes(mismatch_result))

    def test_l0_requires_two_instances_for_retire(self):
        proposal = self._proposal(
            operation="RETIRE", target_skill_id="alpha", target_version=1,
            skill_draft=None, retire_reason="The skill consistently misleads.",
        )
        self.assertIn("RETIRE_SOURCE_COUNT", self._codes(self._l0(proposal)))

    def test_l0_does_not_count_same_task_runs_twice_for_retire(self):
        same_task_run, same_task_exp = make_context(
            self.snapshot,
            task=make_task(task_id="task-1"),
            run_id=uuid.UUID("33333333-3333-4333-8333-333333333333"),
        )
        proposal = self._proposal(
            operation="RETIRE", target_skill_id="alpha", target_version=1,
            skill_draft=None, retire_reason="The skill consistently misleads.",
            source_experience_ids=(self.exp1.experience_id, same_task_exp.experience_id),
            source_run_ids=(str(self.run1.run_id), str(same_task_run.run_id)),
            observations=(self._observation(
                (self.exp1.experience_id, same_task_exp.experience_id),
            ),),
        )
        result = validate_l0(
            proposal, session_id="s6-test", current_experience_id=self.exp1.experience_id,
            snapshot=self.snapshot, experiences=(self.exp1, same_task_exp),
            runs=(self.run1, same_task_run),
        )
        self.assertIn("RETIRE_SOURCE_COUNT", self._codes(result))

    def test_l0_rejects_observation_source_outside_proposal(self):
        proposal = self._proposal(observations=(self._observation(("exp:outside",)),))
        self.assertIn("OBSERVATION_SOURCE_MISSING", self._codes(self._l0(proposal)))

    def test_l0_rejects_base_snapshot_mismatch(self):
        for overrides in (
            {"base_snapshot_id": "other"},
            {"base_snapshot_digest": "0" * 64},
        ):
            with self.subTest(overrides=overrides):
                self.assertIn("BASE_SNAPSHOT_MISMATCH", self._codes(self._l0(self._proposal(**overrides))))

    def test_l0_rejects_more_than_six_sources(self):
        pairs = []
        for index in range(7):
            run, experience = make_context(
                self.snapshot, task=make_task(task_id=f"task-{index}", task_text=f"clean mug {index}"),
                run_id=uuid.uuid4(),
            )
            pairs.append((run, experience))
        proposal = self._proposal(
            source_experience_ids=tuple(exp.experience_id for _, exp in pairs),
            source_run_ids=tuple(str(run.run_id) for run, _ in pairs),
            skill_draft=self._draft(sources=(pairs[0][1].experience_id,)),
            observations=(self._observation((pairs[0][1].experience_id,)),),
        )
        result = validate_l0(
            proposal, session_id="s6-test", current_experience_id=pairs[0][1].experience_id,
            snapshot=self.snapshot, experiences=tuple(exp for _, exp in pairs),
            runs=tuple(run for run, _ in pairs),
        )
        self.assertIn("SOURCE_LIMIT", self._codes(result))

    def test_l0_rejects_retire_skill_not_in_snapshot(self):
        proposal = self._proposal(
            operation="REVISE_RETIRE", target_skill_id="alpha", target_version=1,
            skill_draft=self._draft("alpha"), retire_skill_ids=("missing",),
            retire_reason="The missing skill conflicts.",
            source_experience_ids=(self.exp1.experience_id, self.exp2.experience_id),
            source_run_ids=(str(self.run1.run_id), str(self.run2.run_id)),
            observations=(self._observation(
                (self.exp1.experience_id, self.exp2.experience_id),
            ),),
        )
        self.assertIn("RETIRE_SKILL_NOT_IN_SNAPSHOT", self._codes(self._l0(proposal)))

    def test_l0_accepts_empty_library_add(self):
        run, experience = make_context(None, task=make_task(task_id="empty-task"))
        proposal = SkillUpdateProposal(
            proposal_id="prop:empty", update_id="upd:empty", operation="ADD",
            base_snapshot_id=dynamic_view_id("s6-test"),
            base_snapshot_digest=EMPTY_VIEW_DIGEST,
            skill_draft=self._draft("new-skill", (experience.experience_id,)),
            source_experience_ids=(experience.experience_id,),
            source_run_ids=(str(run.run_id),),
            observations=(self._observation((experience.experience_id,)),),
            inferences=(),
            rationale="Cold start.",
            generator_model_id="mock-generator-v1",
            generator_prompt_version=PROPOSAL_PROMPT_VERSION,
            created_at=T0,
        )
        result = validate_l0(
            proposal, session_id="s6-test", current_experience_id=experience.experience_id,
            snapshot=None, experiences=(experience,), runs=(run,),
        )
        self.assertTrue(result.passed, sorted(self._codes(result)))

    def test_model_rejects_invalid_operation_shapes(self):
        with self.assertRaises(ValidationError):
            self._proposal(
                operation="RETIRE", target_skill_id="alpha", target_version=1,
                skill_draft=None, retire_reason=None,
            )
        with self.assertRaises(ValidationError):
            self._proposal(operation="NO_CHANGE", target_skill_id="alpha", target_version=1)
        with self.assertRaises(ValidationError):
            self._proposal(
                operation="REVISE_RETIRE", target_skill_id="alpha", target_version=1,
                skill_draft=self._draft("alpha"), retire_skill_ids=("alpha",),
                retire_reason="Overlap.",
            )
        with self.assertRaises(ValidationError):
            self._proposal(inferences=(Inference(
                inference_id="i1", text="Unknown claim.", based_on_claim_ids=("missing",),
            ),))


if __name__ == "__main__":
    unittest.main()
