"""Frozen expansion contracts; no task actions or paid calls."""

import csv
import hashlib
import unittest
from collections import Counter
from decimal import Decimal
from pathlib import Path

from skillevo.experiment import load_s7_settings, to_s6_settings
from skillevo.experiment_runtime import check_paid_authorization, seeded_pool


class GateExpansionBehaviorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = [load_s7_settings(f"configs/s7-gate-expansion-r{i}.example.yaml") for i in (1, 2)]
        cls.test = seeded_pool(cls.settings[0].test_pool, 7)
        cls.learn = [seeded_pool(s.train_pool, 7) for s in cls.settings]
        with Path("docs/reviews/S7-GATE-EXPANSION-FILES.tsv").open(encoding="utf-8") as file:
            cls.rows = list(csv.DictReader(file, delimiter="\t"))

    def test_balanced_unique_held_out_tasks_and_explicit_source(self):
        entries = self.test.entries
        self.assertEqual(len(entries), 48)
        self.assertEqual(sorted(Counter(e.task.task_type for e in entries).values()), [8] * 6)
        self.assertEqual(Counter(e.task.game_id.split("/")[1] for e in entries), {"valid_seen": 39, "train": 9})
        self.assertTrue(all(e.task.dataset_split == "test" for e in entries))
        self.assertEqual(self.settings[1].test_pool, self.settings[0].test_pool)
        self.assertEqual(len({e.task.task_id for e in entries}), 48)

    def test_train_pools_and_held_out_have_no_trial_or_template_overlap(self):
        scopes = [self.test, *self.learn]
        names = [{e.trial_dir.parent.name for e in pool.entries} for pool in scopes]
        def rooms(pool):
            return {e.trial_dir.parent.name.rsplit("-", 1)[-1] for e in pool.entries}
        self.assertEqual(len(set.union(*names)), 120)
        for pool in self.learn:
            self.assertTrue(rooms(pool).isdisjoint(rooms(self.test)))
            self.assertEqual(sorted(Counter(e.task.task_type for e in pool.entries).values()), [6] * 6)
            self.assertTrue(all(e.task.dataset_split == "train" and e.task.game_id.split("/")[1] == "train"
                                for e in pool.entries))

    def test_file_manifest_covers_selected_inputs(self):
        expected = {((e.trial_dir / f).as_posix()) for pool in (self.test, *self.learn) for e in pool.entries
                    for f in ("game.tw-pddl", "traj_data.json")}
        self.assertEqual({r["path"] for r in self.rows}, expected)
        self.assertEqual(len(self.rows), 240)
        self.assertEqual(len({r["sha256"] for r in self.rows if r["path"].endswith("/game.tw-pddl")}), 120)
        if any(Path(r["path"]).exists() for r in self.rows):
            for row in self.rows:
                self.assertEqual(hashlib.sha256(Path(row["path"]).read_bytes()).hexdigest(), row["sha256"])

    def test_model_budget_and_paywall_fixed_for_both_repeats(self):
        budgets = []
        for settings in self.settings:
            self.assertFalse(settings.allow_paid_api)
            with self.assertRaisesRegex(ValueError, "authorization"):
                check_paid_authorization(settings, True)
            self.assertEqual((settings.seed, settings.library_mode, settings.max_steps), (7, "seed", 20))
            self.assertEqual((settings.l2_pass_threshold, settings.blocking_dimensions), (3, ()))
            self.assertEqual(settings.reviewer_prompt_version, "s6-review-v4-consistent-evidence")
            naive = to_s6_settings(settings, gate_mode="naive", session_id="s7-c1")
            gated = to_s6_settings(settings, gate_mode="quality_gated", session_id="s7-c2")
            self.assertEqual(naive.model_dump(exclude={"session_id", "gate_mode"}),
                             gated.model_dump(exclude={"session_id", "gate_mode"}))
            budget = settings.global_api_budget
            self.assertEqual((budget.max_requests, budget.max_tokens, budget.currency, budget.max_cost),
                             (4300, 330_000_000, "USD", Decimal("103.00")))
            for role in ("action", "generator", "reviewer"):
                self.assertEqual(getattr(budget, role).model_id, "deepseek-flash")
                self.assertEqual(getattr(settings, f"{role}_model").model_id, "deepseek-flash")
            budgets.append(budget)
        self.assertEqual(budgets[0], budgets[1])
        self.assertNotEqual(self.settings[0].output_dir, self.settings[1].output_dir)


if __name__ == "__main__":
    unittest.main()
