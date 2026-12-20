"""Replay S7 Top-k from frozen evidence, including failure cases, with no LLM client."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import analyze_s7_topk as topk

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "logs/s7-topk-v1-pilot"
MAIN = ROOT / "logs/s7-topk-v1-main"


class TopkAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = topk.analyze_topk(ROOT)

    def test_validation_and_main_match_the_entire_archived_json(self):
        for name, path in (("validation_gate", PILOT / "topk"), ("topk_report", MAIN)):
            self.assertEqual(self.results[name], json.loads((path / f"{name}.json").read_bytes()))
        self.assertEqual(self.results["same_k3_k5_injection"], 20)

    def test_reservation_includes_output_tokens(self):
        for name, expected in ((PILOT.name, (1040, 87587072, 5094249, 171979)),
                               (MAIN.name, (3632, 182064896, 6270921, 36003))):
            ledger = self.results["budget"][name]
            self.assertEqual(tuple(ledger[k] for k in ("requests", "reserved_tokens", "input_tokens", "output_tokens")),
                             expected)

    def test_error_on_incomplete_pairs_or_different_initial_observations(self):
        left = {"one": {"won": True, "initial": "light"}}
        self.assertEqual(topk._pair(left, left)["mcnemar_exact_p"], 1)
        for right in ({}, {"one": {"won": True, "initial": "shelf"}}):
            with self.assertRaisesRegex(ValueError, "Mismatched tasks"):
                topk._pair(left, right)

    def test_wrong_retrieval_is_rejected_before_reading_traces(self):
        manifest = topk._read(MAIN / "experiment.json")
        contract = topk._read(MAIN / "A/evaluation.json")
        contract["retrieval"]["top_k"] = 5
        with patch.object(topk, "_read", return_value=contract):
            with self.assertRaisesRegex(ValueError, "Evaluation contract"):
                topk._group(MAIN / "A", manifest, None, 3, "no_skill")

    def test_validation_requires_both_gates(self):
        one = {str(i): dict(initial="desk", chars=10, ids=("a",), won=True, first=100, task_type="light")
               for i in range(12)}
        for count, chars, passed in ((8, 20, False), (9, 14, False), (9, 15, True)):
            five = {k: dict(v, ids=("a", "b"), chars=chars) if int(k) < count else v for k, v in one.items()}
            self.assertEqual(topk._validation(one, five)["gate_passed"], passed)

    def test_export_produces_both_reports_and_never_overwrites(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit"
            with patch.object(topk, "analyze_topk", return_value=self.results), \
                    patch("sys.argv", ["analyze_s7_topk.py", "--out", str(out)]):
                topk._main()
                self.assertIn("PASS", (out / "validation_gate.md").read_text(encoding="utf-8"))
                self.assertIn("41/60", (out / "topk_report.md").read_text(encoding="utf-8"))
                for key in ("topk_report", "budget", "validation_gate"):
                    self.assertEqual(json.loads((out / f"{key}.json").read_bytes()), self.results[key])
                with self.assertRaises(FileExistsError):
                    topk._main()
