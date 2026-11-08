# skillevo.experience

## 1. 职责

把 S4 的原始执行事实 `TaskRun` 转成一条**可追溯的分析记录** `Experience`：保留 `run_id` 指向原始轨迹，不复制动作序列；明确区分"环境事实"与"规则派生结论"。

- 不访问磁盘、不调用 LLM、不依赖 ALFWorld。
- 同一 `TaskRun` + 同一 `created_at` 输入必须产出完全相同的 `Experience`（确定性）。

## 2. 数据结构

`Experience`（pydantic `BaseModel`，JSON 可序列化）：

| 字段 | 类型 | 约束 | 含义 |
|---|---|---|---|
| `schema_version` | `str` | 固定 `"1.0"` | Experience 格式版本 |
| `experience_id` | `str` | 非空，`exp:<run_id>` | 唯一标识，由 `run_id` 派生 |
| `run_id` | `str` | 非空 | 指向 S4 `TaskRun`，追溯原始轨迹 |
| `task_id` | `str` | 非空 | 同一底层任务的稳定 ID |
| `dataset_split` | `"train"\|"validation"\|"test"` | 必需 | 数据划分，防止测试集泄漏 |
| `task_type` | `str \| None` | 默认 `None` | 任务类型，供检索加权 |
| `success` | `bool` | 必需 | 以环境 `won` 为准 |
| `termination_reason` | S4 终止原因枚举 | 必需 | 保留真实终止类别 |
| `step_count` | `int` | `>= 0` | 决策步数 |
| `summary` | `str` | 非空 | 环境事实摘要 |
| `lessons` | `tuple[str, ...]` | 可为空 | 规则派生的可复用结论 |
| `analysis_source` | `"environment_fact"\|"rule_derived"\|"model_inference"` | 默认 `rule_derived` | 结论的来源类别 |
| `verification_status` | `"environment_confirmed"\|"unverified"\|"validated"` | 默认 `unverified` | 是否已被环境或后续实验验证 |
| `source_run_schema_version` | `str` | 非空 | 记录来源 `TaskRun` 版本，便于迁移 |
| `created_at` | `datetime`（UTC） | 必需 | 生成时间 |

`summary` 只陈述环境事实；`lessons` 是规则派生结论，因此默认 `analysis_source="rule_derived"`、`verification_status="unverified"`。S6 若用 LLM 反思，必须显式改为 `model_inference`。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `EXPERIENCE_SCHEMA_VERSION` | 当前格式版本常量 | — | `str`（`"1.0"`） | — |
| `AnalysisSource` | 结论来源的字面量类型 | — | 类型别名 | — |
| `VerificationStatus` | 验证状态的字面量类型 | — | 类型别名 | — |
| `Experience` | Experience 数据模型 | `**fields` | `Experience` | `pydantic.ValidationError`（字段缺失/非法） |
| `build_experience` | 从 `TaskRun` 确定性派生 Experience | `run: TaskRun`；`created_at: datetime \| None = None`（缺省为当前 UTC） | `Experience` | `TypeError`（`run` 类型不符）；`ValueError`（`run_id` 为空） |

`build_experience` 的派生规则（确定性，不调用模型）：

- `experience_id = "exp:" + run.run_id`；`summary` 由 `success`、`step_count`、`termination_reason` 生成。
- 成功时 `lessons` 记录实际步数与首个有效动作；失败时记录终止类别与对应排查原则。
- 不读取 `steps[*].observation_*` 的完整文本，避免把轨迹复制进分析记录。

## 4. 最小可运行示例

```python
from datetime import datetime, timezone
from pathlib import Path

from skillevo.experience import build_experience
from skillevo.experience_store import ExperienceStore
from skillevo.runlog import read_task_runs

run = next(read_task_runs(Path("logs/s4")))
experience = build_experience(run, created_at=datetime(2026, 11, 9, tzinfo=timezone.utc))

store = ExperienceStore(Path("data/s5/experiences"))
store.append(experience)
print(experience.experience_id, experience.success, len(experience.lessons))
```
