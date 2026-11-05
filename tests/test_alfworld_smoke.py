"""Replay one published training walkthrough against the real ALFWorld backend."""

import hashlib
import json
import os
import unittest
from pathlib import Path

import yaml
from alfworld.agents.environment import get_environment


class ALFWorldSmokeTest(unittest.TestCase):
    def setUp(self):
        self.config = yaml.safe_load(Path("configs/alfworld-smoke.yaml").read_text(encoding="utf-8"))
        trial = Path(os.path.expandvars(self.config["dataset"]["data_path"]))
        for name, source in self.config["smoke_files"].items():
            path = trial / name
            hint = f"Prepare {name} with scripts/fetch_alfworld_smoke.py"
            self.assertTrue(path.is_file(), hint)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), source["sha256"], hint)
        self.game_file = trial / "game.tw-pddl"
        self.walkthrough = json.loads(self.game_file.read_text(encoding="utf-8"))["walkthrough"]
        self.assertTrue(self.walkthrough, "The published training walkthrough must contain actions")

    def reset_trial(self):
        backend = get_environment(self.config["env"]["type"])(self.config, train_eval="train")
        self.assertEqual(backend.num_games, 1)
        env = backend.init_env(batch_size=1)
        self.addCleanup(env.close)
        env.seed(0)
        observations, infos = env.reset()
        self.assertEqual(Path(infos["extra.gamefile"][0]), self.game_file)
        self.assertTrue(observations[0].strip())
        self.assertFalse(infos["won"][0])
        return env, observations, infos

    def test_training_trial_reaches_goal(self):
        env, observations, infos = self.reset_trial()
        print(f"reset: {observations[0].strip()}")
        for step, action in enumerate(self.walkthrough, start=1):
            self.assertIn(action, infos["admissible_commands"][0], f"Invalid action at step {step}")
            observations, scores, dones, infos = env.step([action])
            won = infos["won"][0]
            print(
                f"{step}. {action} -> {observations[0].strip()} "
                f"(score={scores[0]}, done={dones[0]}, won={won})"
            )
            self.assertTrue(observations[0].strip())
            final_step = step == len(self.walkthrough)
            self.assertEqual(dones[0], final_step)
            self.assertEqual(won, final_step)
            self.assertEqual(scores[0], int(final_step))

    def test_step_limit_ends_unsolved_trial(self):
        self.config["rl"]["training"]["max_nb_steps_per_episode"] = 1
        env, _, infos = self.reset_trial()
        action = self.walkthrough[0]
        self.assertIn(action, infos["admissible_commands"][0])
        observations, scores, dones, infos = env.step([action])
        self.assertTrue(observations[0].strip())
        self.assertTrue(dones[0])
        self.assertFalse(infos["won"][0])
        self.assertEqual(scores[0], 0)
        print(f"step limit: score={scores[0]}, done={dones[0]}, won={infos['won'][0]}")


if __name__ == "__main__":
    unittest.main()
