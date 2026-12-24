"""S7 任务池数据契约：把实验用到的每个 ALFWorld 关卡映射为可复现的 TaskSpec 与磁盘位置。

只依赖 pydantic 与 S4 的 ``TaskSpec``；不 import ALFWorld，便于离线单测。
公开面见 ``docs/modules/taskpool.md``。
"""

# 创新点 7（见 reports/s8/技术创新报告.md 第 4.6 节）：任务池数据契约与学习/评估划分。
# 每个 ALFWorld 关卡映射为可复现 TaskSpec，记录来源划分与磁盘位置用于数据隔离。

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from skillevo.contracts import DatasetSplit, TaskSpec

__all__ = ["PoolEntry", "TaskPool", "build_pool"]


class PoolEntry(BaseModel):
    """一个实验关卡：``TaskSpec`` + 该关卡在磁盘上的 trial 目录。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    task: TaskSpec
    trial_dir: Path = Field(description="含 game.tw-pddl 与 traj_data.json 的目录")

    @model_validator(mode="after")
    def _game_id_consistent(self) -> "PoolEntry":
        if self.task.game_id is not None:
            expected = self.task.task_id.removeprefix("alfworld:")
            if self.task.game_id != expected:
                raise ValueError("task.game_id 应等于 task_id 去掉 'alfworld:' 前缀")
        return self


class TaskPool(BaseModel):
    """一次实验使用的全部关卡；按 split 过滤后可得到学习/验证/测试三个任务池。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    entries: tuple[PoolEntry, ...]

    @model_validator(mode="after")
    def _unique_task_ids(self) -> "TaskPool":
        ids = [entry.task.task_id for entry in self.entries]
        if len(ids) != len(set(ids)):
            raise ValueError("任务池中 task_id 不能重复")
        return self

    def for_split(self, split: DatasetSplit) -> "TaskPool":
        """返回只含指定 split 的子池。"""
        return TaskPool(entries=tuple(e for e in self.entries if e.task.dataset_split == split))

    def tasks(self, split: DatasetSplit | None = None) -> tuple[TaskSpec, ...]:
        """按 split（可选）返回 TaskSpec 列表，保持声明顺序。"""
        entries = self.entries if split is None else tuple(e for e in self.entries if e.task.dataset_split == split)
        return tuple(entry.task for entry in entries)

    def entry_for(self, task_id: str) -> PoolEntry:
        """按 task_id 查找条目；不存在抛 KeyError。"""
        for entry in self.entries:
            if entry.task.task_id == task_id:
                return entry
        raise KeyError(task_id)


def build_pool(entries: list[PoolEntry] | tuple[PoolEntry, ...]) -> TaskPool:
    """构造任务池；重复 task_id 或空池会抛 ValueError。"""
    pool = TaskPool(entries=tuple(entries))
    if not pool.entries:
        raise ValueError("任务池不能为空")
    return pool
