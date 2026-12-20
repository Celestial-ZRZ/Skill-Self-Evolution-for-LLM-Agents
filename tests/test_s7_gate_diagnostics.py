"""Offline evidence analysis and probes of the unchanged current gate settings."""

import tempfile
import unittest
import uuid
from pathlib import Path

from scripts.diagnose_s7_gate import group_metrics, paired_cases, repeated_pairs, snapshot_requirements
from skillevo.experiment import load_s7_settings
from skillevo.evolution_loop import decide_gate
from tests.s5_helpers import make_run, step
from tests.s6_helpers import make_snapshot, make_skill
from tests.test_s6_gate import make_evidence, make_proposal, make_l0, make_dim, make_l2, make_check


class DiagnosticEvidenceTests(unittest.TestCase):
    def test_counts_preserve_technical_failures(self):
        success = make_run()
        error = make_run(run_id=uuid.uuid4(), task_id="second", success=False, termination_reason="model_error")
        metrics = group_metrics((success, error))
        self.assertEqual(metrics["summary"]["n"], 2)
        self.assertEqual(metrics["summary"]["success"], 1)
        self.assertEqual(metrics["termination"]["model_error"], 1)

    def test_same_injection_ids_do_not_imply_same_actions_or_success(self):
        a = make_run()
        b = make_run(run_id=uuid.uuid4(), success=False, termination_reason="invalid_action")
        row, = paired_cases((a,), (b,))
        self.assertTrue(row["same_injected_ids_in_order"])
        self.assertTrue(row["different_success"])
        self.assertFalse(row["decisions_identical"])

    def test_repeated_observation_action_has_explicit_count(self):
        run = make_run(steps=(step(0, "look"), step(1, "look"), step(2, "look", done=True, won=True)))
        self.assertEqual(repeated_pairs(run), 2)
        self.assertEqual(group_metrics((run,))["runs_with_repeated_observation_action"], 1)

    def test_pairing_rejects_changed_text_and_seed(self):
        a = make_run()
        for fields in ({"task_text": "Another goal"}, {"seed": 10}):
            b = make_run(run_id=uuid.uuid4(), **fields)
            with self.assertRaises(ValueError):
                paired_cases((a,), (b,))

    def test_snapshot_paths_use_session_store_layout_and_exclude_empty_view(self):
        a = make_run()
        a = a.model_copy(update={"execution": a.execution.model_copy(update={"skill_snapshot_id": "s6-example"})})
        b = a.model_copy(update={"execution": a.execution.model_copy(update={"skill_snapshot_id": "s6-empty:s7-c1"})})
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp) / "sessions" / "s7-c1"
            found = snapshot_requirements(session, (a, b))
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0]["directory"], (session / "snapshots" / "s6-example").as_posix())
            self.assertFalse(any(found[0]["files"].values()))


class CurrentGateProbeTests(unittest.TestCase):
    """These synthetic cases describe configuration behavior, not Reviewer accuracy."""

    def setUp(self):
        self.settings = load_s7_settings(Path("configs/s7-full.yaml"))
        snapshot = make_snapshot((make_skill("alpha"),))
        run, experience = make_evidence(snapshot)
        self.proposal = make_proposal(snapshot, run, experience)

    def decide(self, l2, *, l1=()):
        return decide_gate("quality_gated", make_l0(), self.proposal, l1=l1, l2=l2,
                           l2_pass_threshold=self.settings.l2_pass_threshold,
                           blocking_dimensions=self.settings.blocking_dimensions)

    def test_three_pass_two_partial_can_accept(self):
        partial = make_dim("PARTIAL", issues=("Synthetic uncertainty",), repairable=True)
        self.assertEqual(self.decide(make_l2(d2=partial, d3=partial)), "ACCEPT")

    def test_three_pass_two_repairable_fail_can_accept(self):
        fail = make_dim("FAIL", issues=("Synthetic repairable defect",), repairable=True)
        self.assertEqual(self.decide(make_l2(d2=fail, d3=fail)), "ACCEPT")

    def test_unrepairable_fail_and_l1_contradiction_still_block(self):
        fail = make_dim("FAIL", issues=("Synthetic unrepairable defect",), repairable=False)
        self.assertEqual(self.decide(make_l2(d2=fail)), "REJECT")
        self.assertEqual(self.decide(make_l2(), l1=(make_check("CONTRADICTED", repairable=True),)),
                         "REQUEST_REVISION")


if __name__ == "__main__":
    unittest.main()
