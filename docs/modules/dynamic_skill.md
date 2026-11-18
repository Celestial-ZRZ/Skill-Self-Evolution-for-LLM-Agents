# skillevo.dynamic_skill

## 1. 职责

S6 动态 Skill 视图的纯函数层：只注入 Active Skill、构造运行溯源、把已提交历史转换为检索结果。

- 复用 S5 `KeywordRetriever` / `render_context`，不修改 S5 快照或检索器。
- 非空快照先全量检索，再按 `status="active"` 过滤，避免 inactive Skill 占用 `top_k`。
- 空库或零 active 命中使用 fallback，但显式记录 `mode="dynamic_skill"`。
- 历史检索只读已提交记录，按任务序号限制可见范围，不依赖墙钟时间。
- 不构造环境、不读写会话目录、不调用模型。

## 2. 数据结构

`HistoryRetrievalConfig`（`frozen=True`）：

| 字段 | 类型 | 默认 | 含义 |
|---|---|---|---|
| `limit` | `int` | `5` | 最多返回条数，`0..5` |
| `skill_overlap_weight` | `float` | `3.0` | 当前注入 Skill 与历史注入 Skill 的交集权重 |
| `task_type_weight` | `float` | `2.0` | `task_type` 精确匹配加分 |
| `text_overlap_weight` | `float` | `1.0` | 任务文本关键词交集权重 |
| `min_score` | `float` | `0.0` | 低于或等于该分数不返回 |

`HistoryHit`（`frozen=True`）：`entry: HistoryEntry`、`score: float`、`matched_task_type: bool`、`matched_skill_ids: tuple[str, ...]`、`matched_terms: tuple[str, ...]`。

历史检索规则：

- 只接受当前会话、`dataset_split="train"`、`task_sequence <= max_task_sequence` 的记录。
- 排除与当前 `Experience.task_id` 相同的任务实例；同一 `task_instance_id` 只保留分数最高的一条。
- 至少命中一个信号（Skill 交集、task_type 或文本词交集）才进入结果，不为凑满 5 条加入无关经验。
- 排序：`score` 降序 → `task_sequence` 升序 → `experience_id` 升序。
- `HistoryEntry` 保留运行当时的 `base_snapshot_id/digest` 与 `injected_skills`，检索不重新解释历史。

空库视图：

- `snapshot=None` 时使用 `dynamic_view_id(session_id) = "s6-empty:<session_id>"` 和 `EMPTY_VIEW_DIGEST = sha256("[]")`。
- 这是 S6 的合成视图标识，不是可加载的 S5 快照；不构造空 `SkillSnapshot`。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `EMPTY_VIEW_DIGEST` | 空库合成视图的固定内容摘要 | — | 64 位十六进制字符串 | — |
| `HistoryHit` | 一条历史检索结果 | `entry`；`score`；命中字段 | `HistoryHit` | `pydantic.ValidationError` |
| `HistoryRetrievalConfig` | 历史检索参数 | `**fields` | `HistoryRetrievalConfig` | `pydantic.ValidationError` |
| `build_dynamic_context` | 构造只含 Active 的动态上下文 | `task: TaskSpec`；`snapshot: SkillSnapshot \| None`；`session_id: str`；`config: RetrievalConfig \| None` | `InjectedContext` | `TypeError`；`ValueError` |
| `build_history_entry` | 把运行与溯源转成历史条目 | `session_id`；`task_sequence`；`run`；`experience`；`provenance`；`committed_at` | `HistoryEntry` | `TypeError`；`ValueError` |
| `build_run_provenance` | 校验并构造运行溯源 | `session_id`；`run`；`experience`；`snapshot`；`context`；`created_at` | `RunProvenance` | `TypeError`；`ValueError` |
| `dynamic_view_id` | 空库合成视图 ID | `session_id: str` | `str` | `ValueError` |
| `select_history` | 确定性历史检索 | `session_id`；`current`；`current_task_text`；`current_injected_skills`；`entries`；`max_task_sequence`；`config` | `tuple[HistoryHit, ...]` | `TypeError`；`ValueError` |

`build_run_provenance` 校验：运行必须为 `dynamic_skill`、只允许 train、Experience 与 TaskRun 的运行事实一致、上下文 ID/来源与 TaskRun 一致、注入 Skill 属于当前快照且为 active。空库时 `base_snapshot_id` 为合成视图 ID，digest 为 `EMPTY_VIEW_DIGEST`。

## 4. 最小可运行示例

```python
from pathlib import Path

from skillevo.contracts import TaskSpec
from skillevo.dynamic_skill import build_dynamic_context
from skillevo.skill_store import load_snapshot

task = TaskSpec(
    task_id="alfworld:json_2.1.1/train/sample/trial_1",
    task_text="Put a clean mug in the cabinet.",
    environment="alfworld-text",
    dataset_split="train",
    task_type="pick_clean_then_place_in_recep",
)
snapshot = load_snapshot(Path("skills/seed-v1"))
context = build_dynamic_context(task, snapshot, session_id="demo")
print(context.mode, context.skill_snapshot_id, context.skill_ids)

empty_context = build_dynamic_context(task, None, session_id="demo")
print(empty_context.skill_snapshot_id, empty_context.skill_ids)
```
