# skillevo.evolution

## 1. 职责

S6 演化的纯数据契约：会话元数据、独立 Active 指针、会话检查点、历史索引条目、运行溯源侧车，以及每任务持久预算与暂停状态。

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
| `SessionCheckpoint` | `active_snapshot_id/digest`、`next_task_sequence`、`last_processed_task_sequence`、`processed_task_instance_ids`、`pending_prepare`、`task_budget`、`consecutive_update_errors`、`consecutive_run_errors`、`api_request_count`、`pause`、`updated_at` | 任务序号单调递增；已处理实例去重后排序；持久保存预算、熔断计数与暂停状态；`api_request_count` 默认 0，与真实 API 预留账本交叉核验 |
| `HistoryEntry` | `task_sequence`、`task_instance_id`、`run_id`、`experience_id`、`task_text`、`task_type`、`dataset_split`、`success`、`termination_reason`、`step_count`、`base_snapshot_id/digest`、`injected_skills`、`committed_at` | 会话历史索引；保留运行当时的快照与注入版本 |
| `SkillDraft` | `skill_id`、名称、描述、适用条件、步骤、陷阱、关键词、任务类型、`source_experience_ids` | Generator 草稿；不含正式 `version`/`status` |
| `Observation` | `claim_id`、`kind`（`task_result`/`action_occurred`/`environment_feedback`/`task_requirement`/`skill_reference`）、`source_ids`、`text`、`data` | 可定位的原始事实声明；`data` 存放 L1 可核验的结构化字段 |
| `Inference` | `inference_id`、`text`、`based_on_claim_ids` | 因果/泛化判断；只能引用 observation claim |
| `SkillUpdateProposal` | `proposal_id`、`update_id`、`revision_attempt/revision_of`、`operation`、`base_snapshot_id/digest`、目标 ID/版本、`skill_draft`、`retire_skill_ids/reason`、来源、observations/inferences、rationale、Generator 元数据 | 每任务最多一份逻辑提案；五操作契约；P1 通过 revision 字段追溯 P0 |
| `L0Issue` | `code`、`message`、`field`、`source_id` | 一条结构化 L0 问题 |
| `L0Result` | `passed`、`issues` | Naive/Gated 共用 L0 结果 |
| `L1Check` | `claim_id`、`kind`、`status`（`VERIFIED`/`CONTRADICTED`/`UNVERIFIED`）、`message`、`source_ids`、`repairable`、`blocking` | 有限事实核验；UNVERIFIED 不机械等同 PASS/FAIL |
| `L2Dimension` | `status`（`PASS`/`PARTIAL`/`FAIL`）、`issues`、`sources`、`repairable`、`suggestion` | 单个质量维度 |
| `L2Review` | `d1`–`d5`、Reviewer 模型/Prompt 版本、`created_at`、可选 `completion_checks` | 五维独立评审。v4 纠正唯一可验证的编号偏移时另存 `reported_procedure_index`，保留评审原编号。未纠正时不写该字段 |
| `GateTechnicalError` | `code`、`message` | 模型/API/解析故障；不得伪装质量结论 |
| `GateResult` | `gate_result_id`、`proposal_id`、`update_id`、`gate_mode`、`l0`、`l1`、`l2`、`decision`、`technical_error`、`revision_attempt/revision_of`、`created_at` | 一次 Gate 的完整证据；P0/P1 各自保留 |
| `PendingPrepare` | `update_id`、`proposal_id`、`snapshot_id`、`snapshot_digest`、`prepared_at` | PREPARE 后的提交意图；Prepared 不等于 Active |
| `SnapshotMeta` | `snapshot_id`、父快照 ID/digest、`update_id`、`proposal_id`、`gate_result_id`、`operation`、`prepared_at` | S6 快照目录的侧车；S5 `load_snapshot` 忽略该文件 |
| `EvolutionRecord` | `event_id`、`update_id`、`proposal_id`、`gate_result_id`、`decision`、`operation`、from/to 快照、`status`、`error`、`created_at` | 每次更新事件；UPDATED 必须有 to，错误状态必须有 error |
| `TaskBudgetState` | `task_index`、`task_sequence`、`task_instance_id`、`llm_request_attempts`、`technical_retries`、`format_repairs`、`quality_revisions`、`conflict_regenerations` | 当前学习任务的累计请求计数；跨重启持久化，恢复不重置 |
| `PauseState` | `code`、`message`、`paused_at` | 需人工核验的暂停；只有显式 `resume` 才清除 |

约束：

- `RunProvenance` 与 `HistoryEntry` 的 `injected_skills` 不得重复 `skill_id`。
- `HistoryEntry.success` 必须与 `termination_reason == "success"` 一致。
- `ActivePointer` 的 `snapshot_id/digest/dir` 必须同时存在或同时为空；父快照不能与当前快照相同。
- `SessionCheckpoint.next_task_sequence` 必须大于 `last_processed_task_sequence`；`processed_task_instance_ids` 去重后按字典序保存。
- `SkillUpdateProposal` 的操作约束：ADD 不能带目标/退役字段；REVISE 的 `skill_draft.skill_id` 必须等于目标；RETIRE 的退役目标是 `target_skill_id` 且 `retire_skill_ids` 为空；NO_CHANGE 不带目标、草稿或退役字段；REVISE_RETIRE 必须同时有一个修订目标与至少一个不同的退役目标。非 NO_CHANGE 至少一条 observation。
- `Observation.source_ids` 与 `Inference.based_on_claim_ids` 必须可解析；`SkillDraft.source_experience_ids` 必须来自提案来源。
- `Observation.data` 按 kind 存放 L1 字段。任务结果用 `success/termination_reason/step_count`，动作记录用 `step_index/action`，环境反馈用 `step_index/observation_after/done/won`，任务要求用 `requirement`。
- `skill_reference` 用 `skill_id`、正整数 `version` 和可选 `scope`。默认 `run_snapshot` 按 `source_ids` 唯一定位的 TaskRun 核对冻结快照中的版本。`injected` 同时核对该运行的 `execution.injected_skill_ids`。`proposal_base` 核对提案基线中的版本。字段、范围或证据不足时返回 `UNVERIFIED`。L1 的结论只覆盖结构化字段。
- `L1Check` 只有 `CONTRADICTED` 可以标记 `repairable` 或 `blocking`；`UNVERIFIED` 不机械视为 PASS/FAIL。
- `L2Dimension` 的 `PASS` 不得带 issues，`PARTIAL`/`FAIL` 至少一条 issue；`PASS` 只表示质量评审通过，不证明未来成功率。
- `GateResult` 的 `decision` 与 `technical_error` 恰好一个存在；Naive 不运行 L1/L2 且没有质量修订；Gated 的 `ACCEPT`/`REQUEST_REVISION` 必须记录 L1 与 L2；P1 的 `revision_attempt=1` 且 `revision_of` 指向 P0。
- `SessionCheckpoint.pending_prepare` 表示已 PREPARE、未 COMMIT 的更新；RECOVER 前不得把它当作 Active。
- `SessionCheckpoint.task_budget` 表示当前未完成学习任务的持久计数；重启后存在未完成计数时默认按 `STATE_UNVERIFIABLE` 暂停，需人工 `resume` 并显式决定是否放弃该任务。
- `SessionCheckpoint.pause` 非空时闭环不得继续执行；`resume` 是唯一清除入口，同时清零连续错误计数。
- 连续计数只在 `UPDATE_ERROR`/`CONFLICTED` 与 `RUN_ERROR` 分支递增，并在 `UPDATED`/`UNCHANGED`/`REJECTED` 时清零；连续阈值由 `BudgetSettings` 决定。
- `TaskBudgetState` 的各计数非负且为整数；`task_instance_id` 对应当前任务，所有更新相关请求在发起前先持久化计数。
- `SnapshotMeta` 记录父快照链和稳定 `update_id`；快照目录不可变，COMMIT 只切换 Active 指针。
- `EvolutionRecord` 的 `UPDATED` 必须记录 to 快照；非 `UPDATED` 不带 to；`UPDATE_ERROR`/`CONFLICTED`/`RUN_ERROR` 必须记录 `error`；同一 `update_id` 可有多个事件，但 `event_id` 唯一。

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
| `ProposalOperation` | 操作枚举 | — | `ADD`/`REVISE`/`RETIRE`/`NO_CHANGE`/`REVISE_RETIRE` | — |
| `ObservationKind` | 事实类型枚举 | — | 五种 observation 类型 | — |
| `SkillDraft` | 待更新的 Skill 内容草稿 | 见上表 | `SkillDraft` | `pydantic.ValidationError` |
| `Observation` | 事实声明 | 见上表 | `Observation` | `pydantic.ValidationError` |
| `Inference` | 推断声明 | 见上表 | `Inference` | `pydantic.ValidationError` |
| `SkillUpdateProposal` | 单份逻辑提案 | 见上表 | `SkillUpdateProposal` | `pydantic.ValidationError` |
| `L0Issue` | 一条 L0 问题 | 见上表 | `L0Issue` | `pydantic.ValidationError` |
| `L0Result` | L0 汇总结果 | 见上表 | `L0Result` | `pydantic.ValidationError` |
| `L1Check` | 有限事实核验结果 | 见上表 | `L1Check` | `pydantic.ValidationError` |
| `L2Dimension` | 单个质量维度 | 见上表 | `L2Dimension` | `pydantic.ValidationError` |
| `L2Review` | 五维评审结果 | 见上表 | `L2Review` | `pydantic.ValidationError` |
| `GateTechnicalError` | 技术故障 | 见上表 | `GateTechnicalError` | `pydantic.ValidationError` |
| `GateDecision` | 确定性决策枚举 | — | `ACCEPT`/`REQUEST_REVISION`/`REJECT`/`UNCHANGED` | — |
| `GateResult` | 一次 Gate 记录 | 见上表 | `GateResult` | `pydantic.ValidationError` |
| `PendingPrepare` | 提交意图 | 见上表 | `PendingPrepare` | `pydantic.ValidationError` |
| `SnapshotMeta` | 快照侧车 | 见上表 | `SnapshotMeta` | `pydantic.ValidationError` |
| `EvolutionStatus` | 演化事件状态枚举 | — | `UPDATED`/`UNCHANGED`/`REJECTED`/`UPDATE_ERROR`/`CONFLICTED`/`RUN_ERROR` | — |
| `EvolutionRecord` | 演化事件记录 | 见上表 | `EvolutionRecord` | `pydantic.ValidationError` |
| `TaskBudgetState` | 每任务持久请求计数 | 见上表 | `TaskBudgetState` | `pydantic.ValidationError` |
| `PauseCode` | 暂停原因枚举 | — | `BUDGET_EXHAUSTED`/`UPDATE_ERROR_CIRCUIT`/`RUN_ERROR_CIRCUIT`/`STATE_UNVERIFIABLE`/`CONFIG_ERROR`/`CONFLICT` | — |
| `PauseState` | 人工核验暂停状态 | 见上表 | `PauseState` | `pydantic.ValidationError` |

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
