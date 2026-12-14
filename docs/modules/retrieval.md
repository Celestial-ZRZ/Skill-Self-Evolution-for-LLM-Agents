# skillevo.retrieval

## 1. 职责

静态 Skill 的检索与注入渲染：对给定任务从冻结快照中选出 Top-k 个 Skill，并把它们渲染成 S4 的 `InjectedContext`。

- 纯函数式、无网络、无随机数、无 Embedding 依赖。
- 相同任务文本、相同快照、相同配置必须得到**完全相同**的顺序和文本（逐字节）。
- 只读快照，不修改 Skill 库。
- `InjectedContext.matched_task_types` 保存实际注入的活跃 Skill 所声明的任务类型，去重排序，默认空元组。此元数据供可选执行提示检查适用范围，不改变原有文本、检索顺序与快照。

## 2. 数据结构

`RetrievalConfig`（`frozen=True`）：

| 字段 | 类型 | 默认 | 含义 |
|---|---|---|---|
| `top_k` | `int` | `3` | 最多返回条数，`>= 1` |
| `min_score` | `float` | `0.0` | 低于该分数不返回 |
| `name_weight` | `float` | `2.0` | 命中 `skill_name` 的权重 |
| `keyword_weight` | `float` | `2.0` | 命中 `keywords` 的权重 |
| `condition_weight` | `float` | `1.5` | 命中 `applicable_conditions` 的权重 |
| `description_weight` | `float` | `1.0` | 命中 `description` 的权重 |
| `task_type_bonus` | `float` | `3.0` | `task_type` 精确匹配的加分 |
| `fallback_text` | `str` | 见下 | 无匹配时注入的固定说明 |

`fallback_text` 默认值：`"No skill matched this task. Plan from the current observation."`。
注入它是为了让"静态组"在零命中时仍记录 `mode=static_skill`（实验分组可归因），同时不携带任何技能内容。

`RetrievalHit`（`frozen=True`）：`skill: Skill`、`score: float`、`matched_terms: tuple[str, ...]`（排序去重后的命中词，便于审计）。

排序规则：`score` 降序 → `skill_id` 升序 → `version` 升序。分数为各字段命中词数乘以对应权重之和，再加 `task_type_bonus`；不做长度归一化，保证可解释。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `RetrievalConfig` | 检索参数 | `**fields` | `RetrievalConfig` | `pydantic.ValidationError`（`top_k < 1` 等） |
| `RetrievalHit` | 一条检索结果 | `skill: Skill`；`score: float`；`matched_terms: tuple[str, ...]` | `RetrievalHit` | `pydantic.ValidationError` |
| `KeywordRetriever` | 确定性关键词检索器 | `config: RetrievalConfig = RetrievalConfig()` | 实例 | — |
| `KeywordRetriever.retrieve` | 返回排序后的命中 | `task: TaskSpec`；`snapshot: SkillSnapshot` | `tuple[RetrievalHit, ...]`（长度 `<= top_k`） | `TypeError`（参数类型不符） |
| `render_context` | 渲染为可注入上下文 | `hits: Sequence[RetrievalHit]`；`snapshot: SkillSnapshot`；`config: RetrievalConfig = RetrievalConfig()` | `InjectedContext` | `ValueError`（`snapshot_id` 为空） |
| `tokenize` | 英文任务文本切词（小写、去停用词） | `text: str` | `tuple[str, ...]` | — |

`render_context` 输出：`content` 为按命中顺序编号的技能块；`source = "skill-snapshot:<snapshot_id>"`；`skill_snapshot_id = snapshot.snapshot_id`；`skill_ids` 为实际注入的 ID 元组；`mode = "static_skill"`。无命中时 `content = fallback_text`、`skill_ids = ()`。

渲染前核对命中 Skill 与快照内对象的完整内容（含 ID、版本和来源）；同 ID 不同版本/内容、快照外 Skill 和重复命中抛出 `ValueError`。相等的反序列化副本可正常渲染，不要求同一对象实例。

## 4. 最小可运行示例

```python
from pathlib import Path

from skillevo.contracts import TaskSpec
from skillevo.retrieval import KeywordRetriever, RetrievalConfig, render_context
from skillevo.skill_store import load_snapshot

task = TaskSpec(
    task_id="alfworld:train/sample/1",
    task_text="Put a clean mug on the desk.",
    environment="alfworld-text",
    dataset_split="train",
    task_type="pick_clean_then_place_in_recep",
)
snapshot = load_snapshot(Path("skills/seed-v1"))
retriever = KeywordRetriever(RetrievalConfig(top_k=2))

hits = retriever.retrieve(task, snapshot)
context = render_context(hits, snapshot)
print([hit.skill.skill_id for hit in hits], context.skill_snapshot_id)
```
