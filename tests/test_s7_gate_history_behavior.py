from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import analyze_s7_history as history
from scripts.analyze_s7_history import analyze_gate_history

ROOT = Path(__file__).resolve().parents[1]


class GateHistoryBehaviorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history = analyze_gate_history(ROOT)
        cls.rounds = cls.history["rounds"]

    def test_active_rounds_include_both_directions_and_same_pool(self):
        paired = [r for name, r in self.rounds.items() if r["category"] == "paired"
                  and not name.startswith("s7-gate-expansion-")]
        self.assertEqual(len(paired), 10)
        self.assertEqual(sum(r["paired"]["all"]["groups"]["C1"]["n"] for r in paired), 242)
        self.assertEqual(len({t for r in paired for t in r["evaluation_task_ids"]}), 148)
        a, b = (self.rounds[n] for n in ("s7-v7", "s7-v7b"))
        self.assertEqual(a["evaluation_task_ids"], b["evaluation_task_ids"])
        self.assertEqual(a["paired"]["all"]["only_c1"], 2)
        self.assertEqual(b["paired"]["all"]["only_c2"], 2)

    def test_gated_only_and_configured_but_never_scored(self):
        v7c = self.rounds["s7-v7c"]
        self.assertEqual(v7c["category"], "gated_only")
        self.assertIsNone(v7c["paired"])
        self.assertEqual(v7c["groups"]["C2"]["gate"]["l2_results"], 20)
        early = self.rounds["s7-deepseek"]
        self.assertEqual(early["category"], "gate_not_reached")
        c2 = early["groups"]["C2"]
        self.assertEqual((c2["first"]["n"], c2["extra_attempts"]["n"]), (30, 30))
        self.assertNotIn("reviewer", c2["learning_roles"])

    def test_full_retries_do_not_replace_first_eval(self):
        full = self.rounds["s7-full"]["paired"]
        self.assertEqual(full["all"]["groups"]["C2"]["success"], 22)
        self.assertEqual(full["all"]["groups"]["C2"]["unknown"], 12)
        self.assertEqual(full["after_c2_technical_retry"]["groups"]["C2"]["success"], 27)
        self.assertEqual(full["no_technical_failures"]["groups"]["C2"]["n"], 35)
        self.assertEqual(full["c2_retry_attempts"]["n"], 12)

    def test_shared_ledger_leaves_evaluation_out_of_learning_usage(self):
        l1 = self.rounds["s7-l1-paired-pilot-r1"]["groups"]
        self.assertEqual(l1["C2"]["learning_roles"]["action"]["requests"], 144)
        self.assertEqual(l1["C2"]["first"]["requests"], 151)
        self.assertEqual(l1["C2"]["learning_roles"]["reviewer"]["known_tokens"], 309875)

    def test_no_evaluation_archive_is_not_an_empty_success(self):
        with TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "No archived S7 C2"):
                analyze_gate_history(Path(temp))

    def test_reject_wrong_control_mixed_gate_and_reviewer_in_control(self):
        archive = ROOT / "logs/s7-small"
        gate, roles = history._gate, history._learn_roles
        for name, modes in (("s7-c1", ["quality_gated"]), ("s7-c2", ["naive", "quality_gated"])):
            def swapped(path):
                result = gate(path)
                if path.name == name:
                    result["gate_modes"] = modes
                return result

            with self.subTest(name=name), patch.object(history, "_gate", swapped):
                with self.assertRaisesRegex(ValueError, name[-2:].upper()):
                    history._round(ROOT, archive)

        def unexpected_reviewer(*args, **kwargs):
            return dict(roles(*args, **kwargs), reviewer={"requests": 1})

        with patch.object(history, "_learn_roles", unexpected_reviewer):
            with self.assertRaisesRegex(ValueError, "C1.*Reviewer"):
                history._round(ROOT, archive)


if __name__ == "__main__":
    unittest.main()
