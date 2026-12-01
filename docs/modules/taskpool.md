# skillevo.taskpool

## 1. 职责

把 S7 实验用到的每个 ALFWorld 关卡映射为可复现的 `TaskSpec` 与磁盘 `trial_dir`，并支持按 `dataset_split` 过滤出学习 / 验证 / 测试三个任务池。只做纯数据组织，不读取环境、不 import ALFWorld。

## 2. 数据结构

- `PoolEntry`（`frozen=True`, `extra="forbid"`）：`task: TaskSpec`、`trial_dir: Path`（含 `game.tw-pddl` 与 `traj_data.json` 的目录）。当 `task.game_id` 非空时，校验其等于 `task_id` 去掉 `"alfworld:"` 前缀。
- `TaskPool`（`frozen=True`, `extra="forbid"`）：`entries: tuple[PoolEntry, ...]`。校验 `task_id` 全局唯一。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `PoolEntry` | 单个关卡数据契约 | `task`；`trial_dir` | `PoolEntry` | `pydantic.ValidationError` |
| `TaskPool` | 一次实验的关卡集合 | `entries` | `TaskPool` | `pydantic.ValidationError` |
| `TaskPool.for_split` | 按 split 过滤子池 | `split` | `TaskPool` | `pydantic.ValidationError` |
| `TaskPool.tasks` | 返回 TaskSpec 列表（保持声明顺序） | `split`（可选） | `tuple[TaskSpec, ...]` | — |
| `TaskPool.entry_for` | 按 task_id 查条目 | `task_id` | `PoolEntry` | `KeyError` |
| `build_pool` | 构造非空任务池 | `entries` | `TaskPool` | `ValueError`；`pydantic.ValidationError` |

## 4. 最小可运行示例

```python
from pathlib import Path
from skillevo.contracts import TaskSpec
from skillevo.taskpool import PoolEntry, TaskPool

entry = PoolEntry(
    task=TaskSpec(
        task_id="alfworld:train/pick_and_place_simple-AlarmClock-None-Desk-307/trial_T20190907_072303_146844",
        task_text="put a alarmclock in desk.",
        environment="alfworld-text",
        dataset_split="train",
        seed=0,
        game_id="train/pick_and_place_simple-AlarmClock-None-Desk-307/trial_T20190907_072303_146844",
        task_type="pick_and_place_simple",
    ),
    trial_dir=Path("/workspace/data/alfworld/pool/train/pick_and_place_simple-AlarmClock-None-Desk-307/trial_T20190907_072303_146844"),
)
pool = TaskPool(entries=(entry,))
print(pool.tasks("train")[0].task_id)
```
