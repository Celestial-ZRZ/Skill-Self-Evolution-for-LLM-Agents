import tempfile
import unittest
from pathlib import Path

import yaml
from pydantic import ValidationError

from skillevo.alfworld_env import AlfworldEnvironment
from skillevo.environment import Observation


CONFIG = Path("configs/alfworld-smoke.yaml")
GOAL = "put a alarmclock in desk."


class TrainingAdapterTest(unittest.TestCase):
    def adapter(self, **settings):
        config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
        config["rl"]["training"].update(settings)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name, "trial.yaml")
        path.write_text(yaml.safe_dump(config), encoding="utf-8")
        env = AlfworldEnvironment(path)
        self.addCleanup(env.close)
        return env

    def test_task_identity_and_real_transition(self):
        env = self.adapter()
        task = env.task_spec(GOAL)
        self.assertEqual(task.task_id, env.task_spec(GOAL, seed=42).task_id)
        self.assertTrue(task.game_id.startswith("json_2.1.1/train/"))
        self.assertEqual(task.dataset_split, "train")
        self.assertEqual(task.task_type, "pick_and_place_simple")
        state = env.reset(task)
        self.assertIn(GOAL, state.text)
        self.assertFalse(state.won)
        with self.assertRaises(ValueError):
            env.step("an illegal action")
        action = next(a for a in state.admissible_actions if a.startswith("go to "))
        after = env.step(action)
        self.assertTrue(after.text)
        self.assertFalse(after.done)
        self.assertEqual(after.score, 0)

    def test_native_limit_and_repeated_reset(self):
        env = self.adapter(max_nb_steps_per_episode=1)
        task = env.task_spec(GOAL)
        first = env.reset(task)
        last = env.step(first.admissible_actions[0])
        self.assertTrue(last.done and last.truncated)
        self.assertFalse(last.won)
        with self.assertRaises(RuntimeError):
            env.step("look")
        self.assertEqual(env.reset(task), first)
        env.close()
        env.close()

    def test_wrong_goal_and_split_are_rejected(self):
        env = self.adapter()
        with self.assertRaisesRegex(ValueError, "goal"):
            env.reset(env.task_spec("A different goal"))
        with self.assertRaisesRegex(ValueError, "TaskSpec"):
            env.reset(env.task_spec(GOAL).model_copy(update={"dataset_split": "test"}))
        with self.assertRaises(RuntimeError):
            env.step("look")

    def test_terminal_contract(self):
        with self.assertRaises(ValidationError):
            Observation(text="state", admissible_actions=(), done=False, won=True)
        with self.assertRaises(ValidationError):
            Observation(text="state", admissible_actions=(), done=True, won=True, truncated=True)
