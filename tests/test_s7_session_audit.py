"""Forensic analysis tests; never construct an API client or execute an episode."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from scripts.audit_s7_sessions import (
    audit, historical_reference_checks, learning_requests, main, payload_index, replay_gate,
    retrieval_evidence, review_metrics, revision_delta,
)
from skillevo.dynamic_skill import build_dynamic_context, dynamic_view_id
from skillevo.evolution import GateResult
from skillevo.evolution_loop import run_l1
from skillevo.experiment import load_s7_settings
from skillevo.retrieval import RetrievalConfig
from tests.s5_helpers import T0
from tests.s6_helpers import make_dynamic_run, make_skill, make_snapshot, make_task
from tests.test_s6_gate import make_evidence, make_l0, make_l2, make_dim, make_observation, make_proposal


def gate(proposal, decision="ACCEPT", l2=None, l1=()):
    return GateResult(
        gate_result_id=f"gate:{proposal.proposal_id}", proposal_id=proposal.proposal_id,
        update_id=proposal.update_id, gate_mode="quality_gated", l0=make_l0(),
        l1=l1, l2=l2 or make_l2(), decision=decision,
        revision_attempt=proposal.revision_attempt, revision_of=proposal.revision_of, created_at=T0,
    )


class AuditUnits(unittest.TestCase):
    def setUp(self):
        self.snapshot = make_snapshot((make_skill("alpha"),))
        run, experience = make_evidence(self.snapshot)
        self.original = make_proposal(self.snapshot, run, experience)
        self.revised = self.original.model_copy(update={
            "proposal_id": "prop:p1", "revision_of": self.original.proposal_id, "revision_attempt": 1,
        })

    def test_repeated_stage_payload_is_not_an_extra_candidate(self):
        indexed = payload_index((self.original, self.original), lambda p: p.proposal_id)
        self.assertEqual(len(indexed), 1)
        conflicting = self.original.model_copy(update={"rationale": "Different saved content"})
        with self.assertRaisesRegex(ValueError, "Conflicting evidence"):
            payload_index((self.original, conflicting), lambda p: p.proposal_id)

    def test_review_denominator_includes_revision_but_keeps_each_dimension_equal(self):
        partial = make_dim("PARTIAL", issues=("Needs qualification",), repairable=True)
        initial = gate(self.original, "REQUEST_REVISION", make_l2(d2=partial))
        revised = gate(self.revised)
        report = review_metrics((initial, revised))
        self.assertEqual(report["l2_reviews"], 2)
        self.assertEqual(report["dimensions"]["d2"], {"PARTIAL": 1, "PASS": 1})
        self.assertTrue(all(sum(c.values()) == 2 for c in report["dimensions"].values()))
        self.assertEqual(review_metrics((revised,))["l2_reviews"], 1)

    def test_evidence_only_revision_is_not_reported_as_skill_text_improvement(self):
        revised = self.revised.model_copy(update={"rationale": "Corrected evidence interpretation"})
        delta = revision_delta(self.original, revised, gate(revised))
        self.assertEqual(delta["draft_changes"], {})
        self.assertEqual(delta["rendered_fields_changed"], [])

    def test_description_change_does_not_enter_current_rendered_action_context(self):
        revised = self.revised.model_copy(update={"skill_draft": self.original.skill_draft.model_copy(
            update={"description": "A more cautious description"})})
        delta = revision_delta(self.original, revised, gate(revised))
        self.assertEqual(list(delta["draft_changes"]), ["description"])
        self.assertEqual(delta["rendered_fields_changed"], [])

    def test_revision_text_retention_distinguishes_later_replacement(self):
        revised = self.revised.model_copy(update={"skill_draft": self.original.skill_draft.model_copy(
            update={"procedure": ("A new conditional step.",)})})
        final = make_skill("new-skill", procedure=("Later replacement.",))
        delta = revision_delta(self.original, revised, gate(revised), final)
        self.assertTrue(delta["procedure_changed"])
        self.assertEqual(delta["final_exact_text_retention"]["procedure"]["added_items_still_exactly_present"], [])

    def test_rejected_wording_is_not_counted_as_inherited_from_revision(self):
        revised = self.revised.model_copy(update={"skill_draft": self.original.skill_draft.model_copy(
            update={"procedure": ("Similar wording.",)})})
        later = make_skill("new-skill", procedure=("Similar wording.",))
        delta = revision_delta(self.original, revised, gate(revised, "REJECT"), later)
        self.assertTrue(delta["procedure_changed"])
        self.assertFalse(delta["final_exact_text_retention"])

    def test_learning_ledger_requires_matching_request_ids_even_when_counts_agree(self):
        source = Path("data/s7-full/sessions/s7-c2")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, index in (("api_budget.jsonl", 0), ("api_usage.jsonl", 1)):
                line = (source / name).read_text(encoding="utf-8").splitlines()[index]
                (root / name).write_text(line + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Unmatched API records"):
                learning_requests(root, 1)

    def test_revision_with_wrong_parent_is_rejected(self):
        revised = self.revised.model_copy(update={"revision_of": "prop:unrelated"})
        with self.assertRaisesRegex(ValueError, "parent"):
            revision_delta(self.original, revised, gate(revised))

    def test_current_gate_replay_does_not_treat_partial_as_automatic_failure(self):
        partial = make_dim("PARTIAL", issues=("Synthetic uncertainty",), repairable=True)
        recorded = gate(self.original, l2=make_l2(d2=partial, d3=partial))
        settings = load_s7_settings(Path("configs/s7-full.yaml"))
        self.assertEqual(replay_gate(recorded, self.original, settings), "ACCEPT")

    def test_retrieval_flags_declared_scope_without_claiming_causal_harm(self):
        task = make_task(task_text="Clean a mug", task_type="clean")
        snapshot = make_snapshot((make_skill("clean", name="Clean mug", task_types=("clean",)),
                                  make_skill("heat", name="Heat mug", task_types=("heat",))))
        config = RetrievalConfig(top_k=2)
        context = build_dynamic_context(task, snapshot, session_id="audit", config=config)
        run = make_dynamic_run(context, task=task)
        evidence = retrieval_evidence(run, snapshot, "audit", config)
        self.assertTrue(evidence["selection_matches"])
        self.assertEqual(evidence["selected_declared_type_mismatches"], ["heat"])
        self.assertEqual(evidence["replayed_ids"], ["clean", "heat"])
        changed = run.model_copy(update={"execution": run.execution.model_copy(update={"injected_skill_ids": ("clean",)})})
        self.assertFalse(retrieval_evidence(changed, snapshot, "audit", config)["selection_matches"])

    def test_historical_version_is_kept_separate_from_current_base(self):
        old = make_snapshot((make_skill("alpha", version=2, keywords=("mug",)),), snapshot_id="old")
        current = make_snapshot((make_skill("alpha", version=3, keywords=("mug",)),), snapshot_id="current")
        run, experience = make_evidence(old)
        observation = make_observation("skill_reference", {"skill_id": "alpha", "version": 2},
                                       source_ids=(str(run.run_id),))
        proposal = make_proposal(current, run, experience, observations=(observation,))
        snapshots = {"old": old, "current": current}
        checks = run_l1(proposal, snapshot=current, runs=(run,), experiences=(experience,),
                        load_run_snapshot=snapshots.__getitem__)
        self.assertEqual(checks[0].status, "VERIFIED")
        records = historical_reference_checks(proposal, gate(proposal, l1=checks),
            {str(run.run_id): run}, {experience.experience_id: experience},
            snapshots, dynamic_view_id("audit"))
        self.assertEqual(records[0]["claimed_version"], records[0]["cited_run_version"])
        self.assertEqual(records[0]["proposal_base_version"], 3)
        self.assertTrue(records[0]["cited_run_injected"])

    def test_cli_refuses_existing_output_and_historical_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "existing.json"
            target.write_text("keep me", encoding="utf-8")
            for path in (target, Path("data/s7-full/sessions/audit-output.json")):
                with self.assertRaises(SystemExit) as raised, contextlib.redirect_stderr(io.StringIO()):
                    main(["--out", str(path)])
                self.assertEqual(raised.exception.code, 2)
            self.assertEqual(target.read_text(encoding="utf-8"), "keep me")


class HistoricalFullEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path("configs/s7-full.yaml")
        cls.report = audit(load_s7_settings(path), path)

    def test_complete_audit_validates_publication_and_retrieval_without_source_mutation(self):
        report = self.report
        self.assertEqual(len(report["source_files_sha256"]), 386)  # 205 session + 180 raw + config
        for group, expected in (("C1", 27), ("C2", 34)):
            item = report["session_analysis"][group]
            self.assertEqual(item["snapshot_count"], expected)
            self.assertTrue(all(r["l0_matches"] and r["decision_matches"] for r in item["replay"]))
            self.assertTrue(all(c["kind"] == "skill_reference" for r in item["replay"]
                                for c in r["l1_verdict_changes"]))
            self.assertTrue(all(r["selection_matches"] and r["source_matches"] for r in item["retrieval"]))
            self.assertTrue(all(r["saved_equals_after_reservation"] for r in item["history_replay"]))
        gated = report["session_analysis"]["C2"]
        self.assertEqual(gated["learning_requests"]["reviewer"]["attempts"], 50)
        self.assertEqual(gated["learning_requests"]["reviewer"]["errors"], {"transport_error": 7})
        self.assertEqual(gated["reviews"]["all"]["l2_reviews"], 43)
        self.assertEqual(gated["reviews"]["p0"]["l2_reviews"], 35)
        self.assertEqual(gated["accepted_revision_effect"], {
            "total": 7, "draft_unchanged": 4, "rendered_fields_changed": 2, "procedure_changed": 1,
        })

    def test_cooling_revision_is_rechecked_without_revising_saved_reviewer_output(self):
        replay = self.report["session_analysis"]["C2"]["replay"]
        initial, revised = (next(row for row in replay if row["task_1based"] == 22
                                 and row["revision_attempt"] == attempt) for attempt in (0, 1))
        self.assertEqual([row["decision"] for row in (initial, revised)], ["REQUEST_REVISION", "ACCEPT"])
        self.assertEqual([row["decision_with_rechecked_l1"] for row in (initial, revised)], ["ACCEPT", "REJECT"])
        self.assertEqual(initial["l2_pass_count"], 3)
        self.assertEqual({c["claim_id"]: c["rechecked_status"] for c in initial["l1_verdict_changes"]},
                         {"c26": "VERIFIED"})
        self.assertEqual({c["claim_id"]: c["rechecked_status"] for c in revised["l1_verdict_changes"]},
                         {"c26": "CONTRADICTED"})

    def test_paired_results_keep_technical_failures_and_retries_distinguishable(self):
        pairs = self.report["paired_contexts"]
        clean = [p for p in pairs if not p["initial_technical_failures"]]
        retried = [p for p in pairs if p["C2"]["run_id"] != p["C2"]["original_run_id"]]
        self.assertEqual(len(clean), 35)
        self.assertEqual([sum(p[g]["success"] for p in clean) for g in ("C1", "C2")], [25, 22])
        self.assertEqual(sorted(p["C2"]["original"]["sequence_1based"] for p in retried), list(range(37, 49)))
        self.assertEqual(sum(p["C2"]["success"] and not p["C1"]["success"] for p in retried), 3)
        self.assertTrue(all(p["initial_technical_failures"] == ["C2"] for p in retried))


if __name__ == "__main__":
    unittest.main()
