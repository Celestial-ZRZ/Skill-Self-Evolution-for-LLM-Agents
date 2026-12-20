"""Offline preflight for the no-gate Top-k (K=1,3,5) plan.

No model calls and no ALFWorld actions are made here. The manifests are pinned
so later analysis can verify that the evaluation pools were not swapped.
"""

import csv
import hashlib
import unittest
from pathlib import Path

from scripts.build_topk_v1_pools import HISTORY, _historical
from skillevo.experiment import load_s7_settings
from skillevo.taskpool import TaskPool


class TopkPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot = load_s7_settings("configs/s7-topk-v1-pilot.example.yaml")
        cls.main = load_s7_settings("configs/s7-topk-v1-main.example.yaml")
        cls.learn = TaskPool.model_validate_json(Path("data/s7/pool-train-course-48.json").read_text())
        cls.validation = TaskPool.model_validate_json(
            Path("data/s7/pool-topk-v1-validation-12.json").read_text()
        )
        cls.test = TaskPool.model_validate_json(
            Path("data/s7/pool-topk-v1-test-60.json").read_text()
        )

    def test_no_quality_gate_and_fixed_course_conditions(self):
        for settings in (self.pilot, self.main):
            self.assertFalse(settings.allow_paid_api)
            self.assertEqual(settings.gate_mode, "naive")
            self.assertEqual(settings.reviewer_model.provider, "mock_reviewer")
            self.assertEqual(settings.action_prompt_version, "s4-actions-json-v1")
            self.assertFalse(settings.forbid_instance_commands)
            self.assertEqual(settings.budget.quality_revisions, 0)
            self.assertEqual(settings.retrieval.top_k, 3)
            self.assertEqual(settings.history.limit, 5)
        self.assertEqual(self.pilot.train_pool, Path("data/s7/pool-train-course-48.json"))
        self.assertEqual(self.pilot.test_pool, Path("data/s7/pool-topk-v1-validation-12.json"))
        self.assertEqual(self.main.train_pool, Path("data/s7/pool-train-course-48.json"))
        self.assertEqual(self.main.test_pool, Path("data/s7/pool-topk-v1-test-60.json"))

    def test_manifest_hashes_are_frozen(self):
        expected = {
            "data/s7/pool-topk-v1-validation-12.json": "aa8cbff6d52b2b7329831bd7fea7a4abaaea23a16af932da1183d8556dfb3d86",
            "data/s7/pool-topk-v1-test-60.json": "51d9949478b796274c59697fa856515e1bbe728f54d0aa690dde233d4f47cceb",
        }
        for name, digest in expected.items():
            self.assertEqual(hashlib.sha256(Path(name).read_bytes()).hexdigest(), digest)

    def test_balanced_blocks_and_disjoint_rooms(self):
        types = {
            "look_at_obj_in_light", "pick_and_place_simple", "pick_clean_then_place_in_recep",
            "pick_cool_then_place_in_recep", "pick_heat_then_place_in_recep", "pick_two_obj_and_place",
        }
        learning_rooms = {
            entry.trial_dir.parent.name.rsplit("-", 1)[1] for entry in self.learn.entries
        }
        validation_rooms = {
            entry.trial_dir.parent.name.rsplit("-", 1)[1] for entry in self.validation.entries
        }
        test_rooms = {
            entry.trial_dir.parent.name.rsplit("-", 1)[1] for entry in self.test.entries
        }
        self.assertEqual(len(self.validation.entries), 12)
        self.assertEqual(len(self.test.entries), 60)
        self.assertTrue(learning_rooms.isdisjoint(validation_rooms))
        self.assertTrue(learning_rooms.isdisjoint(test_rooms))
        self.assertTrue(validation_rooms.isdisjoint(test_rooms))
        for pool, size in ((self.validation, 2), (self.test, 10)):
            for offset in range(0, len(pool.entries), 6):
                self.assertEqual({e.task.task_type for e in pool.entries[offset:offset + 6]}, types)
            self.assertEqual(
                {type_name: sum(e.task.task_type == type_name for e in pool.entries) for type_name in types},
                {type_name: size for type_name in types},
            )
            pairs = set()
            trials = set()
            for entry in pool.entries:
                self.assertEqual(entry.task.dataset_split, "test")
                self.assertEqual(entry.trial_dir.parts[:5], ("data", "alfworld", "full", "json_2.1.1", "train"))
                self.assertEqual(entry.trial_dir, Path("data/alfworld/full") / entry.task.game_id)
                self.assertEqual(entry.trial_dir.parent.name.split("-", 1)[0], entry.task.task_type)
                room = entry.trial_dir.parent.name.rsplit("-", 1)[1]
                self.assertNotIn((entry.task.task_type, room), pairs)
                pairs.add((entry.task.task_type, room))
                self.assertNotIn(entry.trial_dir.name, trials)
                trials.add(entry.trial_dir.name)

    def test_pools_exclude_every_historical_manifest_and_smoke_trial(self):
        # The base commit, 13 manifest checksums and smoke YAML hash are pinned together.
        self.assertEqual(hashlib.sha256(HISTORY.read_bytes()).hexdigest(),
                         "d93c39ac34f81d2f4a6ed98d9ebdad1d17d226ff775105054e9a2e8ff8057589")
        past_trials, past_scenarios, past_hashes = _historical()
        self.assertIn("pick_and_place_simple-AlarmClock-None-Desk-307", past_scenarios)
        for pool in (self.validation, self.test):
            for entry in pool.entries:
                self.assertNotIn(entry.trial_dir.name, past_trials)
                self.assertNotIn(entry.trial_dir.parent.name, past_scenarios)
                game = entry.trial_dir / "game.tw-pddl"
                if game.is_file():
                    self.assertNotIn(hashlib.sha256(game.read_bytes()).hexdigest(), past_hashes)

    def test_parallel_expansion_matches_disclosed_overlap(self):
        with Path("docs/reviews/S7-TOPK-V1-OVERLAP.tsv").open(encoding="utf-8") as stream:
            expected = list(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(len(expected), 10)
        self.assertEqual(sum(r["topk_trial"] == r["expansion_trial"] for r in expected), 4)
        pools = Path("data/s7")
        expansion = sorted(pools.glob("pool-*-gate-expansion-*.json"))
        if not expansion:  # Before PR #7 lands, check the Top-k side of every registered pair.
            for r in expected:
                pool = TaskPool.model_validate_json((pools / r["topk_pool"]).read_bytes())
                trial = pool.entries[int(r["topk_index"]) - 1].trial_dir
                self.assertEqual((trial.parent.name, trial.name), (r["template"], r["topk_trial"]))
            return
        self.assertEqual({p.name for p in expansion}, {r["expansion_pool"] for r in expected})
        actual = []
        for path in sorted(pools.glob("pool-topk-v1-*.json")):
            topk = TaskPool.model_validate_json(path.read_bytes())
            for other in expansion:
                pool = TaskPool.model_validate_json(other.read_bytes())
                for i, left in enumerate(topk.entries, 1):
                    for j, right in enumerate(pool.entries, 1):
                        a, b = left.trial_dir, right.trial_dir
                        if a.parent.name == b.parent.name or a.name == b.name:
                            actual.append((path.name, str(i), other.name, str(j), a.parent.name, a.name, b.name))
        self.assertCountEqual(actual, [tuple(r.values()) for r in expected])


if __name__ == "__main__":
    unittest.main()
