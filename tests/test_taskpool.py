"""S7 任务池契约测试：只用 pydantic 数据，不依赖 ALFWorld。"""

import unittest
from pathlib import Path

from skillevo.taskpool import PoolEntry, TaskPool, build_pool
from tests.s5_helpers import make_task


def make_entry(task_id: str, *, split: str = "train", game_id: str | None = None) -> PoolEntry:
    return PoolEntry(
        task=make_task(task_id=task_id, dataset_split=split, game_id=game_id),
        trial_dir=Path("/data/alfworld") / task_id.split(":")[1],
    )


class PoolEntryTests(unittest.TestCase):
    def test_game_id_must_match_task_id(self):
        with self.assertRaises(ValueError):
            make_entry("alfworld:train/x/1", game_id="train/y/1")

    def test_game_id_may_be_omitted(self):
        entry = make_entry("alfworld:train/x/1")
        self.assertIsNone(entry.task.game_id)


class TaskPoolTests(unittest.TestCase):
    def test_rejects_duplicate_task_ids(self):
        with self.assertRaises(ValueError):
            TaskPool(entries=(make_entry("alfworld:train/x/1"), make_entry("alfworld:train/x/1")))

    def test_for_split_filters(self):
        pool = TaskPool(entries=(
            make_entry("alfworld:train/x/1", split="train"),
            make_entry("alfworld:test/y/2", split="test"),
            make_entry("alfworld:validation/z/3", split="validation"),
        ))
        self.assertEqual(len(pool.for_split("test").entries), 1)
        self.assertEqual(pool.for_split("test").tasks()[0].task_id, "alfworld:test/y/2")

    def test_tasks_preserves_order(self):
        pool = TaskPool(entries=(
            make_entry("alfworld:train/x/2"),
            make_entry("alfworld:train/x/1"),
        ))
        self.assertEqual([t.task_id for t in pool.tasks("train")],
                         ["alfworld:train/x/2", "alfworld:train/x/1"])

    def test_entry_for_and_missing(self):
        pool = TaskPool(entries=(make_entry("alfworld:train/x/1"),))
        self.assertEqual(pool.entry_for("alfworld:train/x/1").task.task_id, "alfworld:train/x/1")
        with self.assertRaises(KeyError):
            pool.entry_for("alfworld:train/nope/9")

    def test_build_pool_rejects_empty(self):
        with self.assertRaises(ValueError):
            build_pool([])


if __name__ == "__main__":
    unittest.main()
