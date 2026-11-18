# skillevo.evolution

## 1. 职责

S6 演化的纯数据契约：会话元数据、独立 Active 指针、会话检查点、历史索引条目与运行溯源侧车。

- 只依赖 pydantic 与 S4/S5 的纯数据契约；不做持久化、不调用模型、不读取环境。
- 所有模型 `frozen=True`、`extra="forbid"`；学习相关记录只接受 `dataset_split="train"`。
- 不修改 S4 `TaskRun` 或 S5 `Experience`；快照 digest、注入版本等缺口由 `RunProvenance` 侧车补齐。
- 空库会话不在 S5 中构造空 `SkillSnapshot`；`ActivePointer` 的快照字段允许全部为空。

## 2. 数据结构

`EVOLUTION_SCHEMA_VERSION = "1.0"`：本模块所有记录共用的 Schema 版本。

| 模型 | 关键字段 | 说明 |
|---|---|---|
| `InjectedSkill` | `skill_id`、`version` | 一次运行实际注入的 Skill 与版本 |
| `RunProvenance` | `session_id`、`experience_id`、`run_id`、`task_instance_id`、`dataset_split`、`base_snapshot_id`、`base_snapshot_digest`、`injected_skills`、`context_source`、`created_at` | 每任务的侧车溯源；只接受 train |
| `SessionMetadata` | `library_mode`（`seed`/`empty`）、`origin`（`human_seed`/`empty`）、种子快照 ID/digest/目录、`created_at` | 创建时固定库来源；种子内容只读共享 |
| `ActivePointer` | `snapshot_id`、`snapshot_digest`、`snapshot_dir`、`update_id`、父快照 ID/digest、`committed_at` | 每会话独立；空库时三个快照字段均为空 |
| `SessionCheckpoint` | `active_snapshot_id/digest`、`next_task_sequence`、`last_processed_task_sequence`、`processed_task_instance_ids`、`updated_at` | 任务序号单调递增；已处理实例去重后排序 |
| `HistoryEntry` | `task_sequence`、`task_instance_id`、`run_id`、`experience_id`、`task_text`、`task_type`、`dataset_split`、`success`、`termination_reason`、`step_count`、`base_snapshot_id/digest`、`injected_skills`、`committed_at` | 会话历史索引；保留运行当时的快照与注入版本 |

约束：

- `RunProvenance` 与 `HistoryEntry` 的 `injected_skills` 不得重复 `skill_id`。
- `HistoryEntry.success` 必须与 `termination_reason == "success"` 一致。
- `ActivePointer` 的 `snapshot_id/digest/dir` 必须同时存在或同时为空；父快照不能与当前快照相同。
- `SessionCheckpoint.next_task_sequence` 必须大于 `last_processed_task_sequence`；`processed_task_instance_ids` 去重后按字典序保存。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `EVOLUTION_SCHEMA_VERSION` | 当前 Schema 版本 | — | `"1.0"` | — |
| `InjectedSkill` | 注入 Skill 的标识与版本 | `skill_id`；`version` | `InjectedSkill` | `pydantic.ValidationError` |
| `RunProvenance` | 单次运行的溯源侧车 | 见上表 | `RunProvenance` | `pydantic.ValidationError` |
| `SessionMetadata` | 会话库来源 | 见上表 | `SessionMetadata` | `pydantic.ValidationError` |
| `ActivePointer` | 会话 Active 引用 | 见上表 | `ActivePointer` | `pydantic.ValidationError` |
| `SessionCheckpoint` | 会话演化检查点 | 见上表 | `SessionCheckpoint` | `pydantic.ValidationError` |
| `HistoryEntry` | 已提交任务历史条目 | 见上表 | `HistoryEntry` | `pydantic.ValidationError` |

## 4. 最小可运行示例

```python
from datetime import datetime, timezone

from skillevo.evolution import InjectedSkill, RunProvenance

record = RunProvenance(
    session_id="s6-demo",
    experience_id="exp:11111111-1111-4111-8111-111111111111",
    run_id="11111111-1111-4111-8111-111111111111",
    task_instance_id="alfworld:json_2.1.1/train/sample/trial_1",
    dataset_split="train",
    base_snapshot_id="seed-v1",
    base_snapshot_digest="a" * 64,
    injected_skills=(InjectedSkill(skill_id="alfworld-locate-object", version=1),),
    context_source="dynamic-skill-view:seed-v1",
    created_at=datetime.now(timezone.utc),
)
print(record.base_snapshot_id)
```
