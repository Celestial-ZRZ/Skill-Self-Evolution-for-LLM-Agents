# skillevo.skill

## 1. 职责

定义 `Skill`（可复用的操作策略）与 `SkillSnapshot`（某一时刻冻结的技能版本集合）。只做数据契约与纯函数校验，不做持久化、不检索、不演化。

- Skill 描述跨任务复用的原则，**不得硬编码具体物体/容器编号**。
- `SkillSnapshot` 不可变：创建后不能增删改；运行期只能读取。
- 状态字段为 S6 预留，S5 只产出 `active`。

## 2. 数据结构

`Skill`（pydantic `BaseModel`，`frozen=True`）：

| 字段 | 类型 | 约束 | 含义 |
|---|---|---|---|
| `schema_version` | `str` | 固定 `"1.0"` | Skill 格式版本 |
| `skill_id` | `str` | `^[a-z0-9][a-z0-9._-]*$` | 稳定标识，不含版本号 |
| `skill_name` | `str` | 非空 | 人类可读名称 |
| `description` | `str` | 非空 | 一句话说明技能做什么 |
| `applicable_conditions` | `tuple[str, ...]` | 至少 1 条 | 何时适用 |
| `procedure` | `tuple[str, ...]` | 至少 1 条 | 通用执行步骤/原则 |
| `pitfalls` | `tuple[str, ...]` | 默认空 | 常见错误与注意事项 |
| `keywords` | `tuple[str, ...]` | 默认空 | 检索用关键词（可选） |
| `task_types` | `tuple[str, ...]` | 默认空 | 适用的任务类型，检索时加权 |
| `source_experience_ids` | `tuple[str, ...]` | 默认空 | 来源 Experience，S6 必填 |
| `version` | `int` | `>= 1` | 同一 `skill_id` 的版本号，单调递增 |
| `status` | `"candidate"\|"probation"\|"active"\|"retired"` | 默认 `active` | 生命周期状态（S6 使用） |

`SkillSnapshot`（`frozen=True`）：

| 字段 | 类型 | 含义 |
|---|---|---|
| `schema_version` | `str` | 快照格式版本，当前 `"1.0"` |
| `snapshot_id` | `str` | 快照标识，如 `seed-v1`；运行时写入 `TaskRun.execution.skill_snapshot_id` |
| `source` | `str` | 构建来源说明（人工整理/某个学习任务池/某个提交） |
| `created_at` | `datetime`（UTC） | 冻结时间 |
| `skills` | `tuple[Skill, ...]` | 冻结的技能集合，按 `skill_id` 排序且不重复 |

派生属性：`digest`（对规范化 JSON 计算 SHA-256，用于检测快照被篡改）、`skill_ids`（按 ID 排序的元组）、`skill_count`。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `SKILL_SCHEMA_VERSION` | 当前 Skill 格式版本 | — | `str` | — |
| `SkillStatus` | 生命周期状态字面量类型 | — | 类型别名 | — |
| `DuplicateSkillError` | 同一快照内 `skill_id` 重复 | — | — | 继承 `ValueError` |
| `Skill` | 技能数据模型 | `**fields` | `Skill` | `pydantic.ValidationError` |
| `SkillSnapshot` | 不可变快照模型 | `**fields` | `SkillSnapshot` | `pydantic.ValidationError`；对已实例化对象赋值抛 `ValidationError` |
| `build_snapshot` | 由技能列表构建冻结快照 | `skills: Iterable[Skill]`；`snapshot_id: str`；`source: str`；`created_at: datetime \| None = None` | `SkillSnapshot` | `DuplicateSkillError`（ID 重复）；`ValueError`（`snapshot_id`/`source` 为空或技能为空） |

`build_snapshot` 会按 `skill_id` 排序，保证相同集合产生相同 `digest`（与输入顺序无关）。

## 4. 最小可运行示例

```python
from skillevo.skill import Skill, build_snapshot

skill = Skill(
    skill_id="alfworld-locate-object",
    skill_name="Locate a target object",
    description="Find the named object before trying to act on it.",
    applicable_conditions=("The task names an object you cannot see yet.",),
    procedure=("Look at the current room.", "Move to receptacles and inspect them."),
    pitfalls=("Do not repeat an action that produced no change.",),
    keywords=("find", "locate", "search"),
    task_types=("pick_and_place_simple",),
    source_experience_ids=("exp:example",),
    version=1,
)

snapshot = build_snapshot([skill], snapshot_id="seed-v1", source="manual-curated")
print(snapshot.snapshot_id, snapshot.digest[:12], snapshot.skill_ids)
```
