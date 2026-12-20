# skillevo.evolution_loop

## 1. 职责

S6 演化服务入口：读取离线配置、生成单份 `SkillUpdateProposal`、执行共同 L0、Gated L1/L2、确定性决策、一次定向修订，以及确定性 Skill 更新、原子快照提交、持久预算/熔断与检查点恢复。

- 只通过 `LLMClient` 协议调用可替换模型；默认 Mock，离线配置 `allow_paid_api=false`。
- 不导入 ALFWorld 实现、不构造环境；真实环境动作仍由 S4 调用方负责。
- Generator 与 Reviewer 各自使用独立的 system/user 请求上下文；Reviewer 不继承生成阶段对话，也不把 rationale 当作事实。
- 正式 `proposal_id`、`update_id`、基线快照、Generator 模型/Prompt 版本和创建时间由运行器补齐，不信任模型编造。
- L0 只校验结构、来源、目标/版本、快照和退役最低实例数；L1 做有限事实核验；L2 做五维语义评审；最终决策由代码计算。
- 每条逻辑提案最多一次质量修订；P1 不得扩大证据集，需重新执行完整 L0/L1/L2。
- `SkillUpdater` 确定性执行 ADD/REVISE/RETIRE/NO_CHANGE/REVISE+RETIRE；PREPARE 写入不可变快照与 `PendingPrepare`，COMMIT 在单写者锁内复核基线后原子切换 Active；RECOVER 不自动激活孤立 Prepared。
- `LearningSession` 按固定任务顺序执行：任务开始时冻结 Active → 运行动作循环 → 生成 Experience/Provenance/历史 → 检索 Top-5 → 生成/评审/修订 → Updater 提交 → 下一任务读取新 Active。技术失败（model_error/environment_error/interrupted）不进入学习证据；NO_CHANGE 仍记录 UNCHANGED，不创建快照。
- 所有更新相关模型请求先经过 `UpdateBudget` 持久化计数；额度跨重启保留，预算耗尽、连续故障或状态不可核验时暂停，只有人工 `resume` 才继续。基线冲突最多重生成一次并完整重审。
- 获准真实调用还必须配置 `S6Settings.global_api_budget`：动作、Generator、Reviewer 共享请求/Token/费用持久配额，客户端自动包装，预算不因 `resume` 清零。缺失配置默认拒绝，细节见 [api_budget](api_budget.md)。

## 2. 数据结构

`S6Settings`（`frozen=True`, `extra="forbid"`）：`experiment_id`、`session_id`、`library_mode`（`seed`/`empty`）、`seed_snapshot_dir`、`snapshot_root`、`session_root`、`logs_dir`、`max_steps`、`retrieval`、`history`、`gate_mode`（`naive`/`quality_gated`）、`generator`、`reviewer`、`budget`、`allow_paid_api`。默认路径相对仓库根目录。

`RoleSettings`：`provider`（`mock`/`deepseek`）、`model_id`、`prompt_version`。

`BudgetSettings`：`max_llm_request_attempts_per_task=12`、`technical_retries=2`、`format_repairs=1`、`quality_revisions=1`、`conflict_regenerations=1`、`max_consecutive_update_errors=3`、`max_consecutive_run_errors=2`。计数写入 `SessionCheckpoint.task_budget`，由 `UpdateBudget` 在每次请求前持久化；重启、恢复或冲突重生成都不重置。

`UpdateBudget`：持有 `SessionStore`、当前 `TaskBudgetState` 与 `BudgetSettings`；`request()`、`technical_retry()`、`format_repair()`、`quality_revision()`、`conflict_regeneration()` 各自先检查单项上限，再在 `session_lock` 内写检查点，最后才允许发起对应模型请求。任一计数达到上限抛 `UpdateBudgetExceeded`，闭环转为 `BUDGET_EXHAUSTED` 暂停。

`ProposalContext`（`frozen=True`）：`session_id`、`current_run`、`current_experience`、`history`（最多 5 条 `HistoryHit`）、`snapshot`（`SkillSnapshot | None`）。校验当前运行与 Experience 一致、只允许 train、history 属于当前会话且不含当前实例。空库时 `snapshot=None`，基线使用 `s6-empty:<session_id>` 与 `EMPTY_VIEW_DIGEST`。

`ProposalBudget`：单次生成的 `max_attempts`、`technical_retries`、`format_repairs`；可由 `BudgetSettings` 构造。

模型返回载荷只包含：`operation`、`target_skill_id`、`target_version`、`skill_draft`、`retire_skill_ids`、`retire_reason`、`source_experience_ids`、`source_run_ids`、`observations`、`inferences`、`rationale`。`observations` 必须带 `source_ids`；`inferences` 只能通过 `based_on_claim_ids` 引用 observation。

L0 问题码（节选）：`BASE_SNAPSHOT_MISMATCH`、`SOURCE_LIMIT`、`CURRENT_EXPERIENCE_MISSING`、`SOURCE_EXPERIENCE_MISSING`、`SOURCE_RUN_MISSING`、`SOURCE_RUN_UNLINKED`、`SOURCE_SPLIT`、`SOURCE_FACT_MISMATCH`、`ADD_TARGET_EXISTS`、`TARGET_NOT_IN_SNAPSHOT`、`TARGET_VERSION_MISMATCH`、`TARGET_NOT_ACTIVE`、`RETIRE_SKILL_NOT_IN_SNAPSHOT`、`RETIRE_SKILL_NOT_ACTIVE`、`RETIRE_SOURCE_COUNT`、`RETIRE_REASON_MISSING`、`OBSERVATION_SOURCE_MISSING`、`INFERENCE_SOURCE_MISSING`。

L1 按真实 `TaskRun`、`Experience`、冻结快照与结构化 `Observation.data` 核验有限事实。
- `task_result` 核对 success/termination_reason/step_count；
- `action_occurred` 核对 step_index/action；
- `environment_feedback` 核对 step_index/observation_after/done/won；
- `task_requirement` 只做任务文本直接包含检查；
- `skill_reference` 按来源运行的 `execution.skill_snapshot_id` 查找冻结快照，或按声明的 `scope=proposal_base` 查提案基线。`scope=injected` 使用原运行的注入 ID 与同一快照核对。详见 [Observation 契约](evolution.md#2-数据结构)。

学习会话和冲突重生成通过 `SessionStore.load_run_snapshot` 加载种子或会话快照。同一 L1 调用内复用已加载的快照。已知空库来自 `s6-empty:<session_id>`，可核验“当时尚无该 Skill”的事实。加载失败、来源缺失或不唯一、字段不受支持时返回 `UNVERIFIED`。确定的矛盾返回 `CONTRADICTED` 并进入现有修订规则。

L2 Reviewer 输入为 proposal、L1、冻结快照、被引用 Experience/TaskRun；输出 D1 证据一致性、D2 可泛化性、D3 可执行性、D4 适用条件、D5 库内一致性。Reviewer 的 Prompt 明确说明 rationale/inferences 只是声明，不是事实。

S7 可在独立实验配置中设置 `reviewer_prompt_version: s6-review-v3-completion-evidence`。新版评审为声称能直接完成任务的 procedure 步骤提供结构化引用，程序核验引用动作是否合法、是否实际执行并获得 `won=true`。不支持的完成声明在首稿要求修订，修订后仍存在则拒绝。详见 [完成动作证据规则](../reviews/S7-COMPLETION-EVIDENCE-2026-12-13.md)。

可选 `s6-review-v4-consistent-evidence` 在 v3 的输入中增加 `review_index`，列明需要核验的停止指令、同类已引用获胜步骤和历史 Skill 引用的快照范围。按零基步骤编号核对，漏报不再绕过证据检查。显式命令还要匹配动作模板，单凭状态不能借用另一动作的成功。隐含完成声明和前置条件是否匹配仍需 Reviewer 判断。[编号纠正、结果与限制](../reviews/S7-OFFLINE-CONSISTENCY-2026-12-14.md)。v1 至 v3 的原评审规则不变。

确定性决策：
- L0 失败 → `REJECT`；NO_CHANGE 通过 L0 → `UNCHANGED`；Naive 通过 L0 → `ACCEPT`。
- Gated 优先拒绝不可修复的 L1 矛盾或 L2 FAIL。可修复的 L1 矛盾、必过维度未达到 PASS、PASS 总数低于配置阈值，均在初稿触发 `REQUEST_REVISION`，在修订稿触发 `REJECT`。其余提案 `ACCEPT`。默认阈值为 5，归档的 S7 full 和 r2 配置为 3，且未设置必过维度。
- 模型/API/解析故障写入 `technical_error`，`decision` 为空，不伪装 Reject/Accept。
- `UNVERIFIED` 不机械失败；由 L2 判断支持程度。

SkillUpdater：
- `PreparedUpdate` 记录 update/proposal/gate、父快照、新快照 ID/digest/目录；PREPARE 后 Active 不变。
- 新快照 ID 稳定映射自 `update_id`；ADD 生成 v1 active，REVISE 同 ID 版本+1，RETIRE 版本+1/retired，REVISE_RETIRE 在同一快照原子完成。
- 每个新快照带 `s6_meta.json` 父链；S5 `load_snapshot` 仍可读取（忽略侧车）。
- COMMIT 前复核 Active 仍等于提案基线；不一致抛 `UpdateConflictError`，不静默覆盖。
- 已提交的 `update_id` 重复 commit 幂等；同一 `update_id` 重复 prepare 复用同一快照。
- `RecoverResult.status`：`ACTIVE_ONLY`/`PREPARED`/`COMMITTED`/`ORPHANED`/`PAUSED`；孤立 Prepared 不自动激活，摘要/侧车无法核验时暂停。
- 所有 prepare/commit/recover 写入在 `fcntl` 非阻塞单写者锁内；Windows 宿主机需在 WSL/Linux 运行。

`StageRecord`（`frozen=True`，`extra="forbid"`）：`event_id`、`task_index`、`task_instance_id`、`stage`、`run`/`experience`/`proposal`/`gate_result`/`evolution` 载荷、`created_at`。`EVIDENCE`/`PROPOSAL` 必须带 TaskRun 与 Experience，`PROPOSAL`/`REVISION`/`CONFLICT` 必须带 proposal，`GATE`/`REVISION_GATE` 必须带 gate_result，`UPDATE` 必须带 evolution；`EVIDENCE` 在写历史前落盘，用于崩溃后恢复证据，不替代 `pending_prepare`。

LearningSession：
- 可选 `code_revision` / `environment_version` 进入学习 TaskRun；可选 `api_budget` 供 S7 共用实验总账本，必须与 `settings.global_api_budget` 配置相等。省略时保留 S6 原有会话预算行为；不改变每任务更新次数预算或 Gate 规则。
- `tasks` 按传入顺序执行，不重排；每个任务开始前从 `Active` 读取冻结快照，动态上下文只注入该快照的 active Skill。
- 任务运行使用 `run_logged_task`，Experience/Provenance/HistoryEntry 写入会话；历史检索只读已提交序号。
- Naive/Gated 共用同一运行、检索、生成、L0、Updater 生命周期；Gated 仅额外调用 L1/L2。
- `TaskStatus`：`UPDATED`/`UNCHANGED`/`REJECTED`/`RUN_ERROR`/`UPDATE_ERROR`/`CONFLICTED`/`PAUSED`。
- Gate 技术故障记 `UPDATE_ERROR`；更新冲突时基于最新 Active 重生成一次并完整重跑 Gate，二次冲突或重生成预算耗尽则暂停；状态无法核验时抛出 `UpdatePausedError` 并转 `PAUSED`。
- `StageRecord` 逐阶段写入 `stages.jsonl`（EVIDENCE/PROPOSAL/GATE/REVISION/REVISION_GATE/CONFLICT/UPDATE），并在 EVIDENCE/PROPOSAL/REVISION/CONFLICT 保存 TaskRun 与 Experience；`EVIDENCE` 先于历史写入，重启时从这些记录恢复证据。`TaskOutcome` 写入 `outcomes.jsonl`；已处理任务重启后跳过，不重复运行动作。
- `SessionOutcome.outcomes` 保留每个任务的 run/experience/proposal/gate 决策、注入 Skill、历史任务实例、预算计数与结果错误。

## 3. 接口

| 名字 | 作用 |
|---|---|
| `prompt_metadata` | 返回实际注册的 Generator/Reviewer Prompt 版本和 SHA-256；当前 v9/v2 与历史 v1 正文分别绑定，未知版本拒绝。完整历史流程复现仍须检出对应 Git 提交。 |

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `PROPOSAL_PROMPT_VERSION` | 默认 Proposal Prompt 版本 | — | `"s6-proposal-json-v9"` | — |
| `REVIEWER_PROMPT_VERSION` | 默认 Reviewer Prompt 版本 | — | `"s6-review-v2"` | — |
| `COMPLETION_REVIEWER_PROMPT_VERSION` | 可选的完成动作证据评审版本 | — | `"s6-review-v3-completion-evidence"` | — |
| `CONSISTENT_REVIEWER_PROMPT_VERSION` | 可选的停止指令与引用范围核验版本 | — | `"s6-review-v4-consistent-evidence"` | — |
| `BudgetSettings` | 预算与熔断阈值 | `**fields` | `BudgetSettings` | `pydantic.ValidationError` |
| `LearningSession` | 固定顺序多任务学习闭环 | `store`；`environment`；`action_client`；`generator_client`；`tasks`；`settings`；`output_dir`；`reviewer_client`；`code_revision`；`environment_version`；`api_budget` | 实例 | `TypeError`；`ValueError` |
| `ProposalBudget` | 单次生成尝试上限 | `max_attempts`；`technical_retries`；`format_repairs` | `ProposalBudget` | `pydantic.ValidationError` |
| `ProposalContext` | Generator 只读上下文 | `session_id`；`current_run`；`current_experience`；`history`；`history_experiences`；`history_runs`；`snapshot` | `ProposalContext` | `pydantic.ValidationError` |
| `PreparedUpdate` | PREPARE 返回的待提交快照 | `update_id`；`proposal_id`；`gate_result_id`；`operation`；父/新快照字段；`created_at` | `PreparedUpdate` | `pydantic.ValidationError` |
| `ProposalGenerationError` | 生成失败诊断 | `message`；`code`；`attempts`；`last_error` | 异常实例 | — |
| `RecoverResult` | RECOVER 判定结果 | `status`；`active`；`checkpoint`；`record`；`orphaned_snapshot_ids` | `RecoverResult` | `pydantic.ValidationError` |
| `RecoverStatus` | RECOVER 状态枚举 | — | `ACTIVE_ONLY`/`PREPARED`/`COMMITTED`/`ORPHANED`/`PAUSED` | — |
| `SessionOutcome` | 多任务闭环总结果 | `outcomes`；`paused`；`pause_reason` | `SessionOutcome` | `pydantic.ValidationError` |
| `StageRecord` | 阶段检查点审计记录 | `event_id`；`task_index`；`task_instance_id`；`stage`；`run`；`experience`；`proposal`；`gate_result`；`evolution`；`created_at` | `StageRecord` | `pydantic.ValidationError` |
| `TaskOutcome` | 单任务闭环结果 | `task_index`；`task_id`；`status`；run/experience/proposal/gate/注入/历史快照/预算字段；`error` | `TaskOutcome` | `pydantic.ValidationError` |
| `TaskStatus` | 单任务状态枚举 | — | `UPDATED`/`UNCHANGED`/`REJECTED`/`RUN_ERROR`/`UPDATE_ERROR`/`CONFLICTED`/`PAUSED` | — |
| `ReviewerError` | Reviewer 失败诊断 | `message`；`code`；`last_error` | 异常实例 | — |
| `RoleSettings` | Generator/Reviewer 角色配置 | `provider`；`model_id`；`prompt_version` | `RoleSettings` | `pydantic.ValidationError` |
| `S6Settings` | 离线配置模型 | `**fields` | `S6Settings` | `pydantic.ValidationError` |
| `build_proposal_messages` | 构造独立 Proposal 请求 | `context`；`prompt_version` | `tuple[Message, Message]` | `TypeError`；`ValueError` |
| `generate_proposal` | 生成并校验一份逻辑 Proposal | `client`；`context`；`budget`；`prompt_version`；`proposal_id`；`update_id`；`created_at`；`tracker`；`base_snapshot*`；`extra_payload` | `SkillUpdateProposal` | `TypeError`；`ValueError`；`ProposalGenerationError`；`UpdateBudgetExceeded` |
| `generate_conflict_proposal` | 基于最新 Active 重生成过期提案，保留原运行证据 | `client`；`context`；`previous_proposal`；`conflict`；`latest_snapshot`；`tracker`；`budget`；`prompt_version`；`created_at` | `SkillUpdateProposal` | `TypeError`；`ValueError`；`ProposalGenerationError`；`UpdateBudgetExceeded` |
| `load_settings` | 读取 YAML 配置 | `path: Path` | `S6Settings` | `FileNotFoundError`；`ValueError` |
| `validate_l0` | 共同 L0 校验 | `proposal`；`session_id`；`current_experience_id`；`snapshot`；`experiences`；`runs` | `L0Result` | `TypeError`；`ValueError` |
| `run_l1` | 有限事实核验 | `proposal`、`snapshot`、`experiences`、`runs`、可选 `session_id` 与 `load_run_snapshot` | `tuple[L1Check, ...]` | `TypeError`、`ValueError` |
| `run_l2` | 五维独立评审 | `client`；`proposal`；`snapshot`；`experiences`；`runs`；`l1`；`prompt_version`；`created_at`；`tracker` | `L2Review` | `TypeError`；`ValueError`；`ReviewerError`；`UpdateBudgetExceeded` |
| `decide_gate` | 确定性决策表 | `gate_mode`；`l0`；`proposal`；`l1`；`l2`；`revision_attempt` | `GateDecision` | `TypeError`；`ValueError` |
| `gate_proposal` | 执行 L0/L1/L2 并记录 GateResult | `proposal`、`session_id`、`current_experience_id`、`snapshot`、`experiences`、`runs`、`gate_mode`、`l2_client`、`l2_prompt_version`、`gate_result_id`、`created_at`、`tracker`、可选 `load_run_snapshot` | `GateResult` | `TypeError`、`ValueError`、`UpdateBudgetExceeded` |
| `generate_revision` | 生成 P1 定向修订 | `client`；`original`；`gate_result`；`context`；`budget`；`prompt_version`；`proposal_id`；`created_at`；`tracker` | `SkillUpdateProposal` | `TypeError`；`ValueError`；`ProposalGenerationError`；`UpdateBudgetExceeded` |
| `SkillUpdater` | 确定性更新与原子提交入口 | `store: SessionStore` | 实例 | `TypeError` |
| `SkillUpdater.prepare` | 构建/落盘新快照并写 pending | `proposal`；`gate_result`；`created_at` | `PreparedUpdate` | `TypeError`；`ValueError`；`UpdateConflictError`；`UpdatePausedError` |
| `SkillUpdater.commit` | 复核基线并切换 Active | `prepared`；`created_at` | `EvolutionRecord` | `TypeError`；`UpdateConflictError`；`UpdatePausedError` |
| `SkillUpdater.apply` | 按 Gate 决策记录或执行更新 | `proposal`；`gate_result`；`created_at` | `EvolutionRecord` | `TypeError`；`ValueError`；`UpdateConflictError`；`UpdatePausedError` |
| `SkillUpdater.recover` | 判定提交状态，不自动激活孤立 Prepared | `created_at` | `RecoverResult` | `TypeError` |
| `LearningSession.run` | 按固定顺序执行多任务闭环 | `created_at` | `SessionOutcome` | `TypeError` |
| `LearningSession.resume` | 人工核验后清除暂停；未完成任务需显式放弃 | `note`；`discard_incomplete_task` | `SessionCheckpoint` | `TypeError`；`ValueError` |
| `UpdateBudget` | 持久化每任务请求计数并在请求前消费额度 | `store`；`state`；`limits` | 实例 | `TypeError` |
| `UpdateBudget.request` | 消费一次总请求尝试 | — | `None` | `UpdateBudgetExceeded` |
| `UpdateBudget.technical_retry` | 消费一次技术重试 | — | `None` | `UpdateBudgetExceeded` |
| `UpdateBudget.format_repair` | 消费一次格式修复 | — | `None` | `UpdateBudgetExceeded` |
| `UpdateBudget.quality_revision` | 消费一次质量修订 | — | `None` | `UpdateBudgetExceeded` |
| `UpdateBudget.conflict_regeneration` | 消费一次冲突重生成 | — | `None` | `UpdateBudgetExceeded` |
| `UpdateBudgetExceeded` | 单项或总请求预算耗尽 | `message`；`code` | 异常实例 | — |
| `UpdateConflictError` | 基线被改变 | `message`；`expected_base`；`actual_base` | 异常实例 | — |
| `UpdatePausedError` | 状态无法核验/存在其他 prepared | `message` | 异常实例 | — |

生成流程：首次请求 → JSON/Schema 校验 → 失败时最多一次格式修复 → 技术故障最多额外两次重试；所有尝试共享 `max_attempts=12` 硬上限。401/403、缺少密钥或付费 API 未启用立即停止；Mock 响应耗尽立即停止。每次请求只包含当前 system/user 上下文，格式修复在同一请求上追加用户纠正消息，不继承 Reviewer 或历史任务对话。每次请求与重试先经 `UpdateBudget` 写检查点，因此跨阶段、跨调用、跨重启共享同一任务额度。

暂停与恢复：`BUDGET_EXHAUSTED`、`UPDATE_ERROR_CIRCUIT`、`RUN_ERROR_CIRCUIT`、`STATE_UNVERIFIABLE`、`CONFIG_ERROR`、`CONFLICT` 均写 `SessionCheckpoint.pause`，闭环立即停止且不执行后续任务。人工核验后调用 `resume(note)` 清零连续错误计数；若存在未完成任务的 `task_budget`，必须传 `discard_incomplete_task=True` 明确放弃，避免盲重放不确定的环境动作。已完成的 `TaskOutcome` 使任务在重启后跳过。

L0 流程：基线快照 → 来源数量/存在性/拆分/事实一致性 → 当前 Experience 必须被引用 → 操作目标/版本/状态 → 退役实例数与具体原因 → observation 来源与 inference claim 引用 → 返回结构化 `L0Result`。Naive 与 Quality-Gated 共用本函数。

2026-11-30 恢复补充：没有显式暂停且 EVIDENCE 已可靠落盘时，`run()` 复用原 TaskRun/Experience、冻结快照及保存的 Proposal/Gate/Revision，继续尚未完成的更新阶段；不会重做环境动作或清零预算。不存在可信 EVIDENCE 时仍需人工核验。整次 `run()` 持有独立学习锁，Reviewer 的技术重试与格式修复也消费同一任务预算；配置不得提高批准上限。离线配置在动作执行前拒绝非 Mock 客户端。

## 4. 最小可运行示例

历史提示包含所选 Top-5 对应的完整 Experience 与 TaskRun，索引/正文的 ID、实例、拆分和结果必须一致，不允许额外注入未检索的来源。`LearningSession` 在会话目录复用 S5 `ExperienceStore` 保存正文；阶段日志保留原始运行。冲突候选恢复保持逻辑 update_id、修订次数、证据集合和已耗预算；拒绝/NO_CHANGE 事件也幂等。终局已落盘而计数未更新时，重启先补齐熔断计数。恢复算法及旧会话兼容性见 [D029](../DECISIONS.md#d029pr-3-恢复与证据链兼容修复2026-11-30)。

```python
from pathlib import Path

from skillevo.evolution_loop import load_settings

settings = load_settings(Path("configs/s6-mock.yaml"))
print(settings.gate_mode, settings.generator.provider, settings.budget.format_repairs)

# 完整生成需要传入 ProposalContext 与一个可替换的 LLMClient：
# proposal = generate_proposal(client, context)
# result = validate_l0(proposal, session_id=..., current_experience_id=..., snapshot=..., experiences=..., runs=...)
```
