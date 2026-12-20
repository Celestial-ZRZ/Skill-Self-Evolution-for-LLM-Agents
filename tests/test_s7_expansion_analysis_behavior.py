"""Tests for the new pinned expansion archive, without an environment or API."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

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


if __name__ == '__main__':
    unittest.main()
