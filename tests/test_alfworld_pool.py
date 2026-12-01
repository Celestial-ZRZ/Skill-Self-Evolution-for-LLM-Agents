"""S7 多任务池测试：发现/路由逻辑离线可测；真实 ALFWorld 部分在容器内运行。"""

import importlib.util
import tempfile
import unittest
from pathlib import Path

from skillevo.alfworld_pool import PooledAlfworldEnvironment, discover_trials
from skillevo.taskpool import PoolEntry, TaskPool
from tests.s5_helpers import make_task

HAS_ALFWORLD = importlib.util.find_spec("alfworld") is not None

CONFIG = Path("configs/alfworld-smoke.yaml")
SMOKE_TRIAL = Path(
    "data/alfworld/smoke/json_2.1.1/train/"
    "pick_and_place_simple-AlarmClock-None-Desk-307/trial_T20190907_072303_146844"
)


def _fake_pool(task_id: str = "alfworld:train/x/1") -> TaskPool:
    return TaskPool(entries=(PoolEntry(task=make_task(task_id=task_id), trial_dir=Path("/tmp/x")),))


class DiscoverTrialsTests(unittest.TestCase):
    def test_finds_only_dirs_with_both_files_and_sorted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("trial_1", "trial_2", "trial_3"):
                (root / name).mkdir(parents=True)
                (root / name / "game.tw-pddl").write_text("{}", encoding="utf-8")
            (root / "trial_1" / "traj_data.json").write_text("{}", encoding="utf-8")
            (root / "trial_2" / "traj_data.json").write_text("{}", encoding="utf-8")
            # trial_3 缺 traj_data.json，不应被发现
            found = discover_trials(root)
            self.assertEqual(found, tuple(sorted(found)))
            self.assertEqual([p.name for p in found], ["trial_1", "trial_2"])


class PooledEnvTests(unittest.TestCase):
    def test_rejects_non_pool(self):
        with self.assertRaises(TypeError):
            PooledAlfworldEnvironment(CONFIG, "not a pool")

    def test_missing_task_raises_keyerror(self):
        env = PooledAlfworldEnvironment(CONFIG, _fake_pool())
        with self.assertRaises(KeyError):
            env.reset(make_task(task_id="alfworld:train/nope/1"))

    def test_step_before_reset_raises(self):
        env = PooledAlfworldEnvironment(CONFIG, _fake_pool())
        with self.assertRaises(RuntimeError):
            env.step("look")


@unittest.skipUnless(HAS_ALFWORLD, "需要 ALFWorld 与冒烟数据（容器内运行）")
class PooledEnvRealTests(unittest.TestCase):
    def test_probe_and_reset_smoke_trial(self):
        from skillevo.alfworld_pool import build_pool_from_dir

        pool = build_pool_from_dir(CONFIG, SMOKE_TRIAL, dataset_split="train")
        self.assertEqual(len(pool.entries), 1)
        task = pool.tasks("train")[0]
        self.assertEqual(task.task_text, "put a alarmclock in desk.")
        self.assertEqual(task.task_type, "pick_and_place_simple")

        env = PooledAlfworldEnvironment(CONFIG, pool)
        self.addCleanup(env.close)
        state = env.reset(task)
        self.assertIn(task.task_text, state.text)
        self.assertFalse(state.won)


if __name__ == "__main__":
    unittest.main()
