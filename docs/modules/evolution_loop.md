# skillevo.evolution_loop

## 1. 职责

S6 演化服务入口：读取离线配置、生成单份 `SkillUpdateProposal`、执行 Naive 与 Quality-Gated 共用的 L0 校验。

- 只通过 `LLMClient` 协议调用可替换模型；默认 Mock，离线配置 `allow_paid_api=false`。
- 不导入 ALFWorld 实现、不构造环境；真实环境动作仍由 S4 调用方负责。
- Generator 每次使用独立的 system/user 请求上下文；不携带 Reviewer 或上一任务的对话历史。
- 正式 `proposal_id`、`update_id`、基线快照、Generator 模型/Prompt 版本和创建时间由运行器补齐，不信任模型编造。
- L0 只校验结构、来源、目标/版本、快照和退役最低实例数；语义因果判断留给 T6.4 的 L1/L2。

## 2. 数据结构

`S6Settings`（`frozen=True`, `extra="forbid"`）：`experiment_id`、`session_id`、`library_mode`（`seed`/`empty`）、`seed_snapshot_dir`、`snapshot_root`、`session_root`、`logs_dir`、`max_steps`、`retrieval`、`history`、`gate_mode`（`naive`/`quality_gated`）、`generator`、`reviewer`、`budget`、`allow_paid_api`。默认路径相对仓库根目录。

`RoleSettings`：`provider`（`mock`/`deepseek`）、`model_id`、`prompt_version`。

`BudgetSettings`：`max_llm_request_attempts_per_task=12`、`technical_retries=2`、`format_repairs=1`、`quality_revisions=1`、`conflict_regenerations=1`、`max_consecutive_update_errors=3`、`max_consecutive_run_errors=2`。持久化计数与熔断恢复由 T6.7 实现。

`ProposalContext`（`frozen=True`）：`session_id`、`current_run`、`current_experience`、`history`（最多 5 条 `HistoryHit`）、`snapshot`（`SkillSnapshot | None`）。校验当前运行与 Experience 一致、只允许 train、history 属于当前会话且不含当前实例。空库时 `snapshot=None`，基线使用 `s6-empty:<session_id>` 与 `EMPTY_VIEW_DIGEST`。

`ProposalBudget`：单次生成的 `max_attempts`、`technical_retries`、`format_repairs`；可由 `BudgetSettings` 构造。

模型返回载荷只包含：`operation`、`target_skill_id`、`target_version`、`skill_draft`、`retire_skill_ids`、`retire_reason`、`source_experience_ids`、`source_run_ids`、`observations`、`inferences`、`rationale`。`observations` 必须带 `source_ids`；`inferences` 只能通过 `based_on_claim_ids` 引用 observation。

L0 问题码（节选）：`BASE_SNAPSHOT_MISMATCH`、`SOURCE_LIMIT`、`CURRENT_EXPERIENCE_MISSING`、`SOURCE_EXPERIENCE_MISSING`、`SOURCE_RUN_MISSING`、`SOURCE_RUN_UNLINKED`、`SOURCE_SPLIT`、`SOURCE_FACT_MISMATCH`、`ADD_TARGET_EXISTS`、`TARGET_NOT_IN_SNAPSHOT`、`TARGET_VERSION_MISMATCH`、`TARGET_NOT_ACTIVE`、`RETIRE_SKILL_NOT_IN_SNAPSHOT`、`RETIRE_SKILL_NOT_ACTIVE`、`RETIRE_SOURCE_COUNT`、`RETIRE_REASON_MISSING`、`OBSERVATION_SOURCE_MISSING`、`INFERENCE_SOURCE_MISSING`。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `PROPOSAL_PROMPT_VERSION` | 默认 Proposal Prompt 版本 | — | `"s6-proposal-json-v1"` | — |
| `BudgetSettings` | 预算与熔断阈值 | `**fields` | `BudgetSettings` | `pydantic.ValidationError` |
| `ProposalBudget` | 单次生成尝试上限 | `max_attempts`；`technical_retries`；`format_repairs` | `ProposalBudget` | `pydantic.ValidationError` |
| `ProposalContext` | Generator 只读上下文 | `session_id`；`current_run`；`current_experience`；`history`；`snapshot` | `ProposalContext` | `pydantic.ValidationError` |
| `ProposalGenerationError` | 生成失败诊断 | `message`；`code`；`attempts`；`last_error` | 异常实例 | — |
| `RoleSettings` | Generator/Reviewer 角色配置 | `provider`；`model_id`；`prompt_version` | `RoleSettings` | `pydantic.ValidationError` |
| `S6Settings` | 离线配置模型 | `**fields` | `S6Settings` | `pydantic.ValidationError` |
| `build_proposal_messages` | 构造独立 Proposal 请求 | `context`；`prompt_version` | `tuple[Message, Message]` | `TypeError`；`ValueError` |
| `generate_proposal` | 生成并校验一份逻辑 Proposal | `client`；`context`；`budget`；`prompt_version`；`proposal_id`；`update_id`；`created_at` | `SkillUpdateProposal` | `TypeError`；`ValueError`；`ProposalGenerationError` |
| `load_settings` | 读取 YAML 配置 | `path: Path` | `S6Settings` | `FileNotFoundError`；`ValueError` |
| `validate_l0` | 共同 L0 校验 | `proposal`；`session_id`；`current_experience_id`；`snapshot`；`experiences`；`runs` | `L0Result` | `TypeError`；`ValueError` |

生成流程：首次请求 → JSON/Schema 校验 → 失败时最多一次格式修复 → 技术故障最多额外两次重试；所有尝试共享 `max_attempts=12` 硬上限。401/403、缺少密钥或付费 API 未启用立即停止；Mock 响应耗尽立即停止。每次请求只包含当前 system/user 上下文，格式修复在同一请求上追加用户纠正消息，不继承 Reviewer 或历史任务对话。

L0 流程：基线快照 → 来源数量/存在性/拆分/事实一致性 → 当前 Experience 必须被引用 → 操作目标/版本/状态 → 退役实例数与具体原因 → observation 来源与 inference claim 引用 → 返回结构化 `L0Result`。Naive 与 Quality-Gated 共用本函数。

## 4. 最小可运行示例

```python
from pathlib import Path

from skillevo.evolution_loop import load_settings

settings = load_settings(Path("configs/s6-mock.yaml"))
print(settings.gate_mode, settings.generator.provider, settings.budget.format_repairs)

# 完整生成需要传入 ProposalContext 与一个可替换的 LLMClient：
# proposal = generate_proposal(client, context)
# result = validate_l0(proposal, session_id=..., current_experience_id=..., snapshot=..., experiences=..., runs=...)
```
