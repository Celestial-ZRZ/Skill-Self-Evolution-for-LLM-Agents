"""S7 多任务 ALFWorld 池：发现关卡、探测目标文本、按 task_id 调度单个 trial 环境。

不在模块导入期依赖 ``skillevo.alfworld_env`` 或 ``alfworld``（在函数内延迟导入），
使 Windows 宿主机与离线单测仍能 import 本模块。
"""

# 创新点 7（见 reports/s8/技术创新报告.md 第 4.6 节）：多任务 ALFWorld 关卡发现与按 task_id 调度。
# 延迟导入 ALFWorld，适配统一 Observation 并保留任务身份，供配对评估使用。

from __future__ import annotations

import os
from pathlib import Path

from skillevo.contracts import DatasetSplit, TaskSpec
from skillevo.environment import Observation
from skillevo.taskpool import PoolEntry, TaskPool, build_pool

__all__ = [
    "PooledAlfworldEnvironment",
    "build_pool_from_dir",
    "discover_trials",
    "probe_task_spec",
]

_TRIAL_FILES = ("game.tw-pddl", "traj_data.json")


def discover_trials(pool_dir: Path | str) -> tuple[Path, ...]:
    """扫描目录树，返回所有同时含 ``game.tw-pddl`` 与 ``traj_data.json`` 的目录，按路径排序。"""
    root = Path(pool_dir)
    found: list[Path] = []
    for dirpath, _dirnames, filenames in os.walk(root):
        if all(name in filenames for name in _TRIAL_FILES):
            found.append(Path(dirpath))
    return tuple(sorted(found))


def probe_task_spec(
    config_path: Path | str,
    trial: Path | str,
    *,
    dataset_split: DatasetSplit = "train",
    seed: int | None = 0,
) -> TaskSpec:
    """对一个 trial 探测目标文本并返回完整 TaskSpec（含正确的 task_text）。"""
    from skillevo.alfworld_env import AlfworldEnvironment

    env = AlfworldEnvironment(config_path, trial=trial, dataset_split=dataset_split)
    try:
        goal = env.probe_goal(seed)
        return env.task_spec(goal, seed)
    finally:
        env.close()


def build_pool_from_dir(
    config_path: Path | str,
    pool_dir: Path | str,
    *,
    dataset_split: DatasetSplit = "train",
    seed: int | None = 0,
) -> TaskPool:
    """发现 ``pool_dir`` 下的全部 trial，逐一探测目标文本，构造任务池。

    任意一个 trial 探测失败都会抛错；保证返回的任务池是自洽的。
    """
    trials = discover_trials(pool_dir)
    entries = [PoolEntry(task=probe_task_spec(config_path, trial, dataset_split=dataset_split, seed=seed),
                         trial_dir=trial)
               for trial in trials]
    return build_pool(entries)


class PooledAlfworldEnvironment:
    """按 ``task_id`` 把 ``reset(task)`` 路由到对应 trial 的单个 ALFWorld 环境。

    每次 ``reset`` 创建该 trial 的一个 ``AlfworldEnvironment``（沿用 S3/S4 已验证的
    单关适配器），``step``/``close`` 转发到当前环境。可用于 ``LearningSession`` 的
    多任务闭环，也用于 A/B 组的逐关评估。
    """

    def __init__(self, config_path: Path | str, pool: TaskPool):
        if not isinstance(pool, TaskPool):
            raise TypeError(f"pool 必须是 TaskPool，实际为 {type(pool).__name__}")
        self._config_path = Path(config_path)
        self._entries = {entry.task.task_id: entry for entry in pool.entries}
        self._current = None

    def reset(self, task: TaskSpec) -> Observation:
        entry = self._entries.get(task.task_id)
        if entry is None:
            raise KeyError(f"task_id 不在任务池中：{task.task_id}")
        from skillevo.alfworld_env import AlfworldEnvironment

        if self._current is not None:
            self._current.close()
        env = AlfworldEnvironment(
            self._config_path, trial=entry.trial_dir, dataset_split=task.dataset_split,
        )
        self._current = env
        return env.reset(task)

    def step(self, action: str) -> Observation:
        if self._current is None:
            raise RuntimeError("Reset the trial before taking another action")
        return self._current.step(action)

    def close(self) -> None:
        if self._current is not None:
            self._current.close()
            self._current = None
