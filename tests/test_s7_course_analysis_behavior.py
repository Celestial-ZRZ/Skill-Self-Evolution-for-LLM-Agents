import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.analyze_s7_course import analyze_course

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = Path("logs/s7-course-r1")
POOL = Path("data/s7/pool-test-course-60.json")


class CourseAnalysisBehaviorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analysis = analyze_course(ROOT)

    def test_first_attempts_and_pair_categories(self):
        groups = self.analysis["groups"]
        self.assertEqual([groups[g]["success"] for g in ("A", "B", "C1", "C2")], [26, 38, 37, 37])
        pairs = self.analysis["pairs"]
        buckets = [pairs[k] for k in ("both_won", "only_c1", "only_c2", "both_failed")]
        self.assertEqual([b["n"] for b in buckets], [32, 5, 5, 18])
        self.assertEqual(sum(b["steps_delta_sum"] for b in buckets), -115)
        self.assertEqual(sum(b["known_tokens_delta_sum"] for b in buckets), -204_566)
        self.assertEqual(pairs["mcnemar_exact_p"], 1)

    def test_technical_retry_and_unknown_are_not_first_success_or_known_usage(self):
        c2_first = self.analysis["tasks"][0]["C2"]
        self.assertEqual((c2_first["end"], c2_first["steps"], c2_first["executed_steps"]),
                         ("model_error", 1, 0))
        self.assertEqual((c2_first["unknown"], c2_first["first_input"]), (1, None))
        pairs = self.analysis["pairs"]["all"]
        self.assertEqual(pairs["first_input_less_equal_more"], [0, 0, 59])
        self.assertEqual(self.analysis["nontechnical"]["n"], 59)
        retry = self.analysis["with_retry"]
        self.assertEqual(retry["group"]["C2"]["success"], 37)
        self.assertEqual(retry["steps_delta_sum"] - pairs["steps_delta_sum"], 19)

    def test_learning_requests_split_by_role(self):
        roles = self.analysis["phase_roles"]
        self.assertNotIn("reviewer", roles["C2"])
        self.assertEqual(roles["C2-learn"]["reviewer"],
                         {"requests": 32, "unknown": 0, "input": 920_290, "output": 8_790})
        self.assertEqual(sum(r["requests"] for phase in roles.values() for r in phase.values()), 4157)
        self.assertEqual(self.analysis["evolution"]["C2"]["accepted_nonpass_count"], {0: 13, 1: 11, 2: 2})

    def test_detects_tampered_first_trace(self):
        with TemporaryDirectory() as temp:
            fixture = Path(temp)
            for path in (POOL, ARCHIVE / "first-summary.json"):
                (fixture / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / path, fixture / path)
            manifest = json.loads((fixture / ARCHIVE / "first-summary.json").read_text(encoding="utf-8"))
            run_id = manifest["groups"]["A"]["run_ids"][0]
            trace = fixture / ARCHIVE / "A" / run_id / "run.jsonl"
            trace.parent.mkdir(parents=True)
            trace.write_text("{}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                analyze_course(fixture)


if __name__ == "__main__":
    unittest.main()
