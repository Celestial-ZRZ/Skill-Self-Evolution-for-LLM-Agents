"""Offline regression checks for the published S8 figures, against the locked S7 archives."""
import csv
import json
import unittest
from collections import Counter
from statistics import median

if __package__:
    from .collect import COURSE, EXPANSIONS, REPORT, TOPK, collect, load_metrics, pair
else:
    from collect import COURSE, EXPANSIONS, REPORT, TOPK, collect, load_metrics, pair

ROOT = REPORT.parents[1]


class TestFigures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.metrics, cls.rows = collect()

    def group(self, name, group):
        return [r for r in self.rows if r["experiment"] == name and r["group"] == group]

    def test_tables_match_archive(self):
        self.assertEqual(self.metrics, load_metrics())
        with (REPORT / "data/first-evaluations.csv").open(encoding="utf-8-sig", newline="") as f:
            self.assertEqual(list(csv.DictReader(f)), [{k: str(v) for k, v in r.items()} for r in self.rows])
        self.assertEqual(len({r["path"] for r in self.rows}), 732)
        self.assertEqual(sum(r["unknown_usage"] for r in self.rows), 1)

    def test_course(self):
        c = self.metrics["groups"][COURSE]
        self.assertEqual([g["wins"] for g in c.values()], [26, 38, 37, 37])
        self.assertEqual([list(g["by_type"].values()) for g in c.values()], [
            [8, 5, 1, 2, 5, 5], [7, 9, 5, 5, 5, 7], [6, 10, 5, 3, 7, 6], [6, 9, 7, 3, 7, 5]])
        self.assertEqual([c[g]["by_step"][5::5] for g in ("C1", "C2")], [[10, 25, 32, 37], [11, 31, 34, 37]])
        left, right = self.group(COURSE, "C1"), self.group(COURSE, "C2")
        self.assertEqual([sum(r["steps"] for r in a) for a in (left, right)], [733, 618])
        deltas = [b["known_input"] + b["known_output"] - a["known_input"] - a["known_output"]
                  for a, b in zip(left, right)]
        self.assertEqual((sum(deltas), median(deltas)), (-204566, 411))
        with self.assertRaises(ValueError):
            pair(left, right[::-1])
        with self.assertRaises(ValueError):
            pair([], [])
        with self.assertRaises(ValueError):
            pair([{"game_id": "example", "won": 2}], [{"game_id": "example", "won": 0}])

    def test_topk_real_injections(self):
        self.assertEqual([g["wins"] for g in self.metrics["groups"][TOPK].values()], [24, 33, 32, 41, 38])
        def ids(group):
            return [json.loads((ROOT / r["path"]).read_bytes())["execution"]["injected_skill_ids"]
                    for r in self.group(TOPK, group)]
        three, five = ids("C-K3"), ids("C-K5")
        self.assertEqual(Counter(map(len, five)), {3: 20, 4: 40})
        self.assertEqual(sum(a == b for a, b in zip(three, five)), 20)

    def test_topk_room_sensitivity_keeps_task_and_room_inference_separate(self):
        self.assertEqual(self.metrics["paired"][TOPK]["C-K1/C-K5"]["p"], 0.03125)
        self.assertEqual(self.metrics["topk_room_sensitivity"], {
            "rooms": 41, "net_successes": 6, "nonzero_room_deltas": {"14": 1, "16": 2, "26": 1, "310": 1, "419": 1},
            "room_sign_flip_two_sided_p": 0.0625,
        })

    def test_course_revision_evidence(self):
        counts = self.metrics["gates"][COURSE]["first_l2_pass_counts"]
        self.assertEqual(counts, {"0": 0, "1": 0, "2": 0, "3": 3, "4": 11, "5": 13})
        stages = [json.loads(line) for line in (ROOT / "data" / COURSE / "sessions/s7-c2/stages.jsonl").read_bytes().splitlines()]
        outcomes = []
        for stage in stages:
            g = stage.get("gate_result")
            if not g or not g["l2"] or (not g["revision_attempt"] and g["decision"] == "ACCEPT"):
                continue
            issues = [q["issue"] for q in g["l2"]["completion_checks"] if q["issue"]]
            contradictions = [q["kind"] for q in g["l1"] if q["status"] == "CONTRADICTED"]
            passes = sum(g["l2"][f"d{i}"]["status"] == "PASS" for i in range(1, 6))
            outcomes.append((stage["task_index"] + 1, g["decision"], passes, issues, contradictions))
        self.assertEqual(outcomes, [
            (15, "REQUEST_REVISION", 3, ["no_win"], []), (15, "ACCEPT", 5, [], []),
            (23, "REQUEST_REVISION", 5, ["missing_evidence"], []), (23, "REJECT", 5, ["missing_evidence"], []),
            (39, "REQUEST_REVISION", 4, [], ["environment_feedback"]), (39, "ACCEPT", 4, [], []),
        ])

    def test_gate_and_failures(self):
        for name, expected, totals in zip(
                (COURSE, *EXPANSIONS), ([32, 5, 5, 18], [28, 4, 1, 15], [24, 4, 5, 15]),
                ((5990845, 7179634), (3468737, 3637946), (4686895, 5332486))):
            self.assertEqual(self.metrics["paired"][name]["C1/C2"]["counts"], expected)
            self.assertEqual(tuple(r["total"] for r in self.metrics["costs"][name].values()), totals)
        gate = self.metrics["gates"][COURSE]
        self.assertEqual(gate["first"], {"ACCEPT": 24, "REJECT": 2, "UNCHANGED": 12, "REQUEST_REVISION": 3})
        self.assertEqual(gate["second"], {"ACCEPT": 2, "REJECT": 1})
        self.assertEqual((gate["approved_l2"], gate["any_nonpass"]), (26, 13))
        self.assertEqual(gate["nonpass_by_dim"], [0, 12, 3, 0, 0])
        self.assertEqual([sum(v[-1]-v[0] for v in lib.values()) for lib in self.metrics["versions"].values()], [27, 26])
        self.assertEqual(sorted(self.metrics["failures"].values()), [1, 3, 4, 8, 15, 43])


if __name__ == "__main__":
    unittest.main()
