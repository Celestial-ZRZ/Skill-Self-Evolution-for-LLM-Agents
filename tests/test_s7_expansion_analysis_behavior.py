"""Tests for the new pinned expansion archive, without an environment or API."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import patch

from scripts import analyze_s7_expansion as expansion
from scripts.analyze_s7_expansion import analyze_expansion

ROOT = Path(__file__).resolve().parents[1]
R1, R2 = ('s7-gate-expansion-r1', 's7-gate-expansion-r2')


class ExpansionAnalysisBehaviorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = analyze_expansion(ROOT)
        cls.rounds = cls.result['rounds']

    def test_first_evaluation_and_repeat_denominators(self):
        for name, counts in ((R1, [28, 4, 1, 15]), (R2, [24, 4, 5, 15])):
            r = self.rounds[name]
            self.assertEqual(r['comparison']['counts'], counts)
            self.assertEqual(len(r['tasks']), 48)
            self.assertEqual(r['by_source']['valid_seen']['all']['C1']['n'], 39)
            self.assertEqual(r['by_source']['train']['all']['C1']['n'], 9)
        self.assertEqual(sum(self.result['repeated_same_task']['C1'].values()), 48)

    def test_pause_and_ledger_roles_are_not_first_evaluation_failures(self):
        for name, n, pauses in ((R1, 1968, [26]), (R2, 2148, [29, 31, 34])):
            r = self.rounds[name]
            self.assertEqual(r['ledger']['total']['requests'], n)
            self.assertEqual(r['ledger']['total']['unknown'], 0)
            self.assertEqual(r['learning']['C2']['paused_tasks'], pauses)
            self.assertNotIn('reviewer', r['ledger']['roles']['C2-test'])
            self.assertEqual(r['comparison']['no_technical']['C2']['n'], 48)

    def test_failure_stages_and_executed_actions_obey_denominators(self):
        for r in self.rounds.values():
            for g in ('C1', 'C2'):
                total = r['comparison']['all'][g]
                self.assertEqual(sum(total['failure_stages'].values()) + total['success'], 48)
                self.assertEqual(total['success_by_step'][20], total['success'])
                self.assertLessEqual(total['executed']['mean'], total['steps']['mean'])
                self.assertLessEqual(total['repeat_action_runs'], 48)

    def test_incomplete_archive_is_not_accepted(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / 'logs' / R1
            archive.mkdir(parents=True)
            (archive / 'experiment.json').write_text('{}', encoding='utf-8')
            (archive / 'summary.json').write_text(json.dumps({'groups': {'C1': {}}}), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Incomplete expansion'):
                analyze_expansion(root)

    def test_rehashed_settings_drift_is_rejected(self):
        # Even a matching replacement summary must not silently redefine the experiment.
        for field, replacement in (("l2_pass_threshold", 4), ("max_steps", 25), ("action_prompt_version", "v0")):
            manifest = expansion._json(ROOT / "logs" / R1 / "experiment.json")
            summary = expansion._json(ROOT / "logs" / R1 / "summary.json")
            manifest["settings"][field] = replacement
            summary["identity_digest"] = expansion._digest(manifest)
            with self.subTest(field=field), patch.object(expansion, "_json", side_effect=[manifest, summary]):
                with self.assertRaisesRegex(ValueError, "Frozen experiment identity"):
                    analyze_expansion(ROOT)

    def test_mislabelled_control_evidence_is_rejected(self):
        read_lines = expansion._lines

        def wrong_gate(path):
            rows = read_lines(path)
            if path.name == "stages.jsonl" and path.parent.name == "s7-c1":
                for stage in rows:
                    if stage.get("gate_result"):
                        stage["gate_result"]["gate_mode"] = "quality_gated"
            return rows

        with patch.object(expansion, "_lines", wrong_gate):
            with self.assertRaisesRegex(ValueError, "C1.*naive"):
                analyze_expansion(ROOT)

    def test_reviewer_in_c1_learning_ledger_is_rejected(self):
        archive = ROOT / "logs" / R1
        runs = {f"{g}-{phase}": [expansion._json(p) for p in base.glob("*/run.jsonl")]
                for g in ("C1", "C2")
                for phase, base in (("test", archive / g), ("learn", archive / g / "learn"))}
        ledger = archive / "_runtime/s7-budget"
        attempts = expansion._lines(ledger / "api_budget.jsonl")
        next(row for row in attempts if row["role"] == "generator")["role"] = "reviewer"
        responses = expansion._lines(ledger / "api_usage.jsonl")
        with patch.object(expansion, "_lines", side_effect=[attempts, responses]):
            with self.assertRaisesRegex(ValueError, "Unexpected API role in C1-learn"):
                expansion._ledger(archive, runs)


if __name__ == '__main__':
    unittest.main()
