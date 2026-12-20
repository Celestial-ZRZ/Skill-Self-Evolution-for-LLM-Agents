"""Offline preflight for the frozen course comparison. No inference or task actions."""

import csv
import hashlib
import unittest
from decimal import Decimal
from pathlib import Path

import yaml

from skillevo.experiment import load_s7_settings, to_s6_settings
from skillevo.experiment_runtime import check_paid_authorization, identity, seeded_pool
from skillevo.taskpool import TaskPool


class CoursePlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = load_s7_settings("configs/s7-course-r1.example.yaml")
        cls.train = seeded_pool(cls.settings.train_pool, cls.settings.seed)
        cls.test = seeded_pool(cls.settings.test_pool, cls.settings.seed)
        with Path("docs/reviews/S7-COURSE-DATA-2026-12-14.tsv").open(encoding="utf-8") as f:
            cls.files = list(csv.DictReader(f, delimiter="\t"))

    def test_disjoint_rooms_trials_and_balanced_blocks(self):
        types = {t.task_type for t in self.train.tasks()}
        self.assertEqual(len(types), 6)
        rooms = {}
        trials = set()
        scenarios = set()
        for pool, role, source, count in (
            (self.train, "train", "train", 8), (self.test, "test", "valid_seen", 10),
        ):
            rooms[role] = set()
            pairs = set()
            self.assertEqual(len(pool.entries), count * 6)
            for offset in range(0, len(pool.entries), 6):
                self.assertEqual({t.task_type for t in pool.tasks()[offset:offset + 6]}, types)
            for entry in pool.entries:
                task = entry.task
                self.assertEqual(task.dataset_split, role)
                self.assertEqual(entry.trial_dir, Path("data/alfworld/full") / task.game_id)
                self.assertEqual(Path(task.game_id).parts[:2], ("json_2.1.1", source))
                self.assertEqual(entry.trial_dir.parent.name.split("-", 1)[0], task.task_type)
                scenarios.add(entry.trial_dir.parent.name)
                room = entry.trial_dir.parent.name.rsplit("-", 1)[1]
                self.assertNotIn((task.task_type, room), pairs)
                pairs.add((task.task_type, room))
                rooms[role].add(room)
                self.assertNotIn(entry.trial_dir.name, trials)
                trials.add(entry.trial_dir.name)
        self.assertTrue(rooms["train"].isdisjoint(rooms["test"]))
        self.assertEqual((len(rooms["train"]), len(rooms["test"])), (33, 46))
        # Pin the exclusion set to the 11 earlier manifests and the S3 smoke trial.
        smoke = yaml.safe_load(Path("configs/alfworld-smoke.yaml").read_text(encoding="utf-8"))
        past = {Path(smoke["dataset"]["data_path"])}
        for tag in (
            "test", "test-12", "test-48", "test-tiny", "test-l1-paired-12", "test-completion-paired-20",
            "train", "train-12", "train-36", "train-tiny", "train-completion-paired-16",
        ):
            history = TaskPool.model_validate_json(Path(f"data/s7/pool-{tag}.json").read_bytes())
            past.update(e.trial_dir for e in history.entries)
        self.assertEqual(len({p.name for p in past}), 190)
        self.assertTrue(trials.isdisjoint(p.name for p in past))
        self.assertTrue(scenarios.isdisjoint(p.parent.name for p in past))

    def test_file_manifest_covers_both_pools(self):
        expected = {
            (e.trial_dir / name).as_posix() for e in (*self.train.entries, *self.test.entries)
            for name in ("game.tw-pddl", "traj_data.json")
        }
        self.assertEqual({row["path"] for row in self.files}, expected)
        self.assertEqual(len(self.files), len(expected))
        self.assertEqual(len({row["sha256"] for row in self.files}), len(expected))
        for row in self.files:
            self.assertRegex(row["sha256"], r"^[0-9a-f]{64}$")
            self.assertTrue(0 <= int(row["first_byte"]) <= int(row["last_byte"]))

    def test_local_file_integrity_when_installed(self):
        if not any(Path(row["path"]).is_file() for row in self.files):
            self.skipTest("Course ALFWorld files not installed")
        for row in self.files:
            path = Path(row["path"])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), row["sha256"], path)

    def test_same_seed_library_and_frozen_prompts(self):
        s = self.settings
        meta = identity(s, self.train, self.test, "ee4c0fb")
        self.assertEqual(meta["prompts"]["action"]["version"], "s7-actions-skill-guidance-v2")
        self.assertEqual(meta["prompts"]["reviewer"]["version"], "s6-review-v4-consistent-evidence")
        self.assertEqual(meta["prompts"]["generator"]["version"], "s6-proposal-json-v9")
        self.assertEqual(s.gate_mode, "quality_gated")
        self.assertEqual((s.library_mode, s.seed, s.max_steps), ("seed", 7, 20))
        self.assertEqual((s.l2_pass_threshold, s.blocking_dimensions), (3, ()))
        self.assertEqual((s.retrieval.top_k, s.history.limit), (3, 5))
        self.assertEqual(meta["seed_snapshot"]["digest"],
                         "24fecadc20a1d7282c530cffd8b90bf0cf90144a8f67765ff84a5d9e6997fc34")
        c1 = to_s6_settings(s, gate_mode="naive", session_id="s7-c1")
        c2 = to_s6_settings(s, gate_mode=s.gate_mode, session_id="s7-c2")
        self.assertEqual(c1.model_dump(exclude={"session_id", "gate_mode"}),
                         c2.model_dump(exclude={"session_id", "gate_mode"}))

    def test_no_live_calls_and_reservations_fit_the_planning_envelope(self):
        s = self.settings
        self.assertFalse(s.allow_paid_api)
        with self.assertRaisesRegex(ValueError, "authorization"):
            check_paid_authorization(s, True)
        budget = s.global_api_budget
        self.assertEqual(budget.currency, "USD")
        # An illustrative high-load case, not a guarantee that every retry fits.
        runs = len(self.train.entries) * 2 + len(self.test.entries) * 4
        requests = {"action": runs * s.max_steps, "generator": 144, "reviewer": 96}
        self.assertLessEqual(sum(requests.values()), budget.max_requests)
        tokens, cost = 0, Decimal(0)
        for role, count in requests.items():
            model = getattr(s, role + "_model")
            profile = getattr(budget, role)
            self.assertEqual((model.model_id, profile.model_id), ("deepseek-flash", "deepseek-flash"))
            self.assertEqual(profile.output_token_reservation, model.parameters.max_tokens)
            tokens += count * (profile.input_token_reservation + profile.output_token_reservation)
            cost += count * profile.reserved_cost
        self.assertLessEqual(tokens, budget.max_tokens)
        self.assertLessEqual(cost, budget.max_cost)
