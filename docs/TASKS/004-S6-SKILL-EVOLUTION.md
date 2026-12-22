# TASK 004 — S6 自动 Skill 自进化与证据质量门控

> **状态：Done（2026-11-30）。** 主负责人：**李子珅**。独立审查修复 `e023e7d` 经 Approve 后，由项目负责人通过 PR #3 合并 main，合并 SHA `2d167ea`；最终禁网全量 310 项通过、真实 API 0。按负责人合并后的收尾指示同步本状态。历史实施分支 `feat/s6-skill-evolution` 已清理，提交与原始记录保留。规格、质量阈值及真实校准边界不变，见 [实施规格](../S6_IMPLEMENTATION_SPEC.md) 和 [合并收尾记录](../reviews/S6-MERGE-CLOSEOUT-2026-11-30.md)。
>
> **历史变更：** 2026-11-09 的“LLM 初筛 + 逐候选 ALFWorld 配对实证门控、强制 Probation”旧草案已被 2026-11-12 的“确定性证据校验 + LLM 五维质量评审”机制取代。旧讨论稿保留于 `docs/reviews/S6-PLANNING-2026-11-09.md`，不能作为当前实施依据。

## 1. 基本信息（项目负责人维护）

- 对应 ROADMAP：S6；主负责人：**李子珅**（不因细分任务而更改）。
- 历史实施分支：`feat/s6-skill-evolution`，2026-11-16 从 `main@39d93ae` 建立；2026-11-30 随 PR #3 合并后已清理本地/远端引用。后续从最新 main 开新任务分支。
- 前置依赖：TASK 003（S5）已验收并经 PR #1 合并；S6 实施基线 `main@39d93ae`（PR #2）。T6.0 字段映射和回归已完成，G1 于 2026-11-18 通过。
- 唯一正式开发任务：**TASK 004**；下述 T6.0–T6.8 是同一 TASK 内的子任务，不创建会与既有编号冲突的新阶段 TASK。
- 当前状态：**Done（2026-11-30）**。人工 Golden Cases 审查于 2026-11-25 通过；独立审查完成 38 项新增负例与修复，全量 310 项通过，PR #3 的 Approve 绑定 `e023e7d`；项目负责人合并 `2d167ea` 并要求阶段收尾。S7 不因本任务完成而自动开工。
- 真实 API：S6 离线交付以 **0 次真实 API** 为验收基线；2026-11-23 的可选门控校准试点另行执行 12 次真实请求，见 [校准结果](../reviews/S6-GATE-CALIBRATION-RESULT-2026-11-23.md)。
- T6.0 审计记录：[`reviews/S6-T6.0-CONTRACT-AUDIT-2026-11-16.md`](../reviews/S6-T6.0-CONTRACT-AUDIT-2026-11-16.md)（仅审计，不改变已批准机制）。
- T6.0 G1 结论：[`reviews/S6-T6.0-G1-CHECKLIST-2026-11-18.md`](../reviews/S6-T6.0-G1-CHECKLIST-2026-11-18.md)（2026-11-18 通过，接口冻结）。

## 2. 本阶段目标

构建 `TaskRun → Experience → 历史经验检索 → SkillUpdateProposal → L0 / 可选 L1+L2 → Skill 更新 → 原子发布 → 下一个任务 Active 检索` 的自动闭环。

研究关注**什么经验值得形成 Skill**，不是逐候选 ALFWorld 验证或成功率承诺。

### 已确认的关键参数

| 参数 | 确认值 |
|---|---|
| Proposal | 每任务最多 **1 份逻辑提案**，可原子 REVISE+RETIRE |
| 历史 Experience | 当前 + 最多 5 条历史，按 task_instance_id 去重 |
| 更新操作 | ADD / REVISE / RETIRE / NO_CHANGE |
| 独立 RETIRE | 至少两个不同任务实例，定位具体问题，不能仅凭失败次数 |
| Quality Gate | L0 共用；Gated 增 L1 结构化事实与 L2 五维语义评审 |
| 决策 | ACCEPT / REQUEST_REVISION / REJECT；仅全 PASS 可直接 ACCEPT |
| 修订 | 最多一次，保留源证据，重跑完整 L0/L1/L2 |
| 过期提案 | 最多一次重新生成；计数不重置 |
| 技术请求重试 | 初始请求外最多 2 次；格式修复最多 1 次 |
| 更新相关请求预算 | 每学习任务 **12 次 LLM 请求尝试硬上限** |
| 熔断 | 连续 3 次 UPDATE_ERROR / 连续 2 次 RUN_ERROR |
| 发布 | Episode 冻结快照；任务边界 PREPARE/COMMIT/RECOVER |
| 初始化 | 默认 S5 五条人工种子；另支持空库 |

## 3. 必须完成的子任务

### T6.0 — 接口基线审计与冻结

- [x] 阅读 `AGENTS.md`、S4/S5 模块文档、TaskRun/Experience/Skill/SkillSnapshot 及实际实现。
- [x] 明确 task_instance_id、完整执行状态、Experience 来源、注入 Skill 版本等最小溯源契约与原字段的映射，不静默篡改旧数据语义。
- [x] 明确 Proposal/GateResult、更新事件、会话检查点、Active 指针等数据结构及 Schema 版本；决定是否需要在 `docs/modules/` 增补新模块公开面文档，并同步模块 API 测试。
- [x] 预留可独立配置 Generator/Reviewer 模型与 Prompt 版本的接口；默认允许同一模型，不强制使用更强或不同模型，明确各自的独立请求上下文。
- [x] 固定历史 Top-5 检索排序、平局规则、来源过滤和更新状态枚举；明确配置入口与离线默认。
- [x] 核对并保留 S5 已实现的 139 项历史回归基线；本阶段重新运行后据实填写结果。
- **交付：** 字段映射、模块职责清单、最小兼容方案、测试计划；如实际代码与规格冲突，先提交差异审查，不擅自修改核心决策。

### T6.1 — 会话初始化与 Active Skill 视图

- [x] 支持从 `skills/seed-v1` 初始化五条人工 Skill，并标明 `human_seed`；保留 S5 种子原文、原快照及摘要。
- [x] 支持空库初始化。
- [x] 每个会话建立独立 Active 指针、快照链和演化日志，不污染其他会话。
- [x] 动态执行只注入当前冻结快照中的 `status=active` Skill，显式写入 `InjectedContext(mode="dynamic_skill")`。
- [x] 对 retired/candidate/probation 和重复版本、伪造检索命中做负例测试。
- **交付：** 无付费调用的空库/种子库初始化与动态 Active 检索测试。

### T6.2 — 历史 Experience 检索

- [x] 复用 `ExperienceStore`，当前 Experience + 最多 5 条真实历史经验，按相关 Skill、任务类型和问题特征确定性排序。
- [x] 使用稳定 task_instance_id 去重；不得把同一任务不同 Run 计为两个退役证据。
- [x] 限制可见的任务拆分、任务顺序和历史时间，禁止未来经验泄漏。
- [x] 保留执行当时实际注入的 Skill 版本和快照，不将注入等同于正确执行。
- **交付：** 排序、去重、时间边界、缺少实例 ID 和低相关历史的离线测试。

### T6.3 — Proposal 生成与共同 L0

- [x] 生成单份逻辑 `SkillUpdateProposal`，支持四种操作与 REVISE+RETIRE 原子复合提案。
- [x] 强制区分 `observations` 和 `inferences`，保存来源与生成 Prompt/模型元数据；Generator 不与 Reviewer 共享生成阶段对话上下文。
- [x] 使用保守增量策略：已有覆盖时 NO_CHANGE，局部改进优先 REVISE，独立新增才 ADD，退役需强证据。
- [x] L0 验证 Schema、真实来源、合法目标、版本、独立退役最低不同任务实例数、快照和合并操作安全。
- [x] 解析失败按一轮格式修复及技术重试处理，不绕过总预算；Naive/Gated 完全共用 L0 与生成策略。
- **交付：** 四操作、复合操作、非法引用和 NO_CHANGE 的 Mock 测试。

### T6.4 — Quality Gate 与一次修订

- [x] L1 支持有限可验证事实：任务结果、动作是否发生、原始环境反馈、可结构化要求和 Skill 引用；返回 VERIFIED/CONTRADICTED/UNVERIFIED。
- [x] L2 使用固定版本 Prompt 检查 D1 证据一致性、D2 可泛化性、D3 可执行性、D4 适用条件、D5 库内一致性。
- [x] Reviewer 构建独立上下文并读取真实 TaskRun/Experience、冻结快照 Skill 和 L1 结果；可读 Proposal，但不把生成器 rationale 当作事实来源。测试使用相同底层模型、不同角色配置且互不泄漏历史消息。
- [x] `GateResult` 结构化记录五维 PASS/PARTIAL/FAIL、repairable、issues、来源和建议；程序计算三分类最终决策。
- [x] 全部 PASS 且无阻断问题才 ACCEPT；可修复问题最多修订一次；无法修复或超额 REJECT；技术故障单独记录。
- [x] 定向修订可合法改变操作类型，但不能改原始证据；重新执行完整 L0/L1/L2；保留 P0/P1 及两次评审。
- [x] Naive 不调用 L1/L2；人工定义 Golden Cases，并区分 Mock 可验证的流程与真实 LLM 语义能力。
- **交付：** 门控决策表、修订次数、伪造事实、UNVERIFIED 和修订后再次拒绝测试。

### T6.5 — Skill Updater 与原子快照提交

- [x] 实现 ADD、REVISE、RETIRE、NO_CHANGE、原子 REVISE+RETIRE，保持 Skill ID、版本、来源和完整历史。
- [x] 实现任务边界的 PREPARE / COMMIT / RECOVER：完整不可变快照及提交意图、Manifest/digest 校验、父快照链和稳定 update_id。
- [x] 单写者/跨进程互斥，复核 base_snapshot_id/digest 和目标版本后原子切换会话 Active 指针，禁止静默覆盖。
- [x] 已经提交的 update_id 不重复发布；孤立 Prepared 快照不激活；状态无法核验立即暂停。
- [x] 过期提案最多重新生成一次并重审，修订/调用计数不得重置。
- **交付：** 原子合并回滚、并发冲突、崩溃窗口、幂等提交和历史完整性测试。

### T6.6 — 学习任务编排与闭环

- [x] 使用固定任务顺序和任务边界：执行前冻结 Active；运行→Experience→检索→Proposal→检查→发布。
- [x] 明确真正有效的失败任务 vs 技术失败，不将 API/环境故障当作学习证据。
- [x] 组织 Naive/Gated 相同输入协议与生命周期，唯有 Gated 多 L1/L2 质量流程。
- [x] 下一任务只使用当前已提交的 Active Skill；禁止中途注入已准备未发布的候选。
- **交付：** 多任务 Mock 闭环，展示 ADD/REVISE/RETIRE/NO_CHANGE 与后续检索作用。

### T6.7 — 预算、检查点及熔断恢复

- [x] 实现技术请求额外 2 次重试、结构格式修复 1 次、质量修订 1 次、冲突重生 1 次及每任务 12 次更新请求尝试硬预算。
- [x] 阶段检查点持久化 TaskRun、Experience、Proposal、GateResult、发布结果和累计计数；重启不重置额度。
- [x] 独立计数器：连续三次 UPDATE_ERROR / 两次 RUN_ERROR 暂停；任务正常失败、NO_CHANGE、REJECT 不计数。
- [x] 对快照一致性不明、确定性配置失败、全局预算耗尽直接暂停；人工核验后恢复。
- [x] 不盲重放不确定的环境动作；已最终 UPDATE_ERROR 不自动补做，未完成阶段按可信检查点恢复。
- **交付：** 注入超时、非法 JSON、冲突、进程中断、熔断和恢复的自动化回归。

### T6.8 — 离线交付与验收归档

- [x] 运行 S4/S5 全量回归、S6 单元与集成测试（2026-11-18 为 257 项通过，0 失败/跳过；2026-11-23 容器内复跑 **262 项通过**，0 失败/跳过，28.980s；2026-11-25 加入校准工具测试后容器内 **272 项通过**，0 失败/跳过，27.588s）。
- [x] Golden Cases 由人工审查并标注预期事实、允许的质量决策及理由；离线 Mock 检验规则和控制流，不能把 Mock 输出当成真实 Reviewer 的语义可靠性证明。（2026-11-25 项目负责人确认人工审查通过；审查材料见 [T6.8 验收记录](../reviews/S6-T6.8-OFFLINE-ACCEPTANCE-2026-11-18.md) 第 3 节；2026-11-23 已补充 G01/G04/G05/G06 共 5 项针对性测试）
- [x] 准备真实 Reviewer 的误接受、误拒绝和修订效果校准记录格式（见 [校准说明第 6 节](../S6_REVIEWER_CALIBRATION.md#6-真实-reviewer-校准记录模板2026-11-23-已执行小规模试点)）；真实 LLM Golden Cases 调用须单独获批预算，不属于本次离线验收强制调用。
- [x] 验证完整多任务闭环、五种逻辑更新形式、主动 NO_CHANGE、退役后不注入、不可变快照、故障注入、幂等恢复。
- [x] 统计并核验**离线真实 API 调用 = 0**，记录实际命令、通过数量、跳过、缺陷及限制（见 [T6.8 验收记录](../reviews/S6-T6.8-OFFLINE-ACCEPTANCE-2026-11-18.md)）。
- [x] 更新受影响模块文档、TASK 004 开发记录、PROGRESS、DECISIONS 和必要的架构说明。
- [x] 提交单一阶段 PR 供非主要实现者审查（PR #3：https://github.com/Celestial-ZRZ/Skill-Self-Evolution-for-LLM-Agents/pull/3；Reviewer：赵睿哲；推送与 PR 已获项目负责人授权）。
- **交付：** 完整离线验收证据与交接单；真实 DeepSeek/ALFWorld 冒烟需另行获批。

## 4. 公共接口与兼容性

依赖原则：`core ← infra ← domains ← service`。S6 面向稳定 `TaskRun/Experience/Skill/SkillSnapshot`，不依赖 ALFWorld 私有类；LLM 可替换 Mock 或配置的真实客户端，Generator/Reviewer 分别配置角色及提示词版本，默认可使用同一底层模型。S5 `render_context()` 和 `run_static_task()` 仍按静态语义运行，不得把 `mode=static_skill` 误记为动态。

新增模块的实际包名、导出与配置路径由 T6.0 审计确认，不能仅依据设计文档虚构现有 API。涉及公共字段改变必须保留兼容性或给出明确迁移方案和测试。

## 5. 明确不包含

- 逐 Skill 的真实 ALFWorld 配对质量门控和统计显著性门槛。
- 强制 `candidate → probation → active` 晋升流程、人工逐条审批、向量数据库。
- S7 的正式对照运行、Top-k 效果实验和保留测试结果。
- 无预算授权时的真实 DeepSeek API 调用。
- 超出每任务单份逻辑 Proposal 的多提案排序或原子批处理。

## 6. 准入与最终验收

**开发准入**：项目负责人显式确认 `Ready`，S5 真实合并状态已核对，T6.0 接口与预算保护约束明确；否则只允许文档审阅。

**2026-11-16 准入核对与批准**：项目负责人明确授权本次在前置条件满足时将 Draft 更新为 Ready。已核实 S5 合并提交和 S4/S5 公开接口，既有 `LLMClient`、动态上下文模式、经验存储与快照接口可作为开发基础。空库支持、Active 过滤、任务实例/注入版本映射属于既定 T6.0–T6.1 工作，尚未实施。本次无源码变更、未重跑业务测试、真实 LLM API 调用为 0；T6.0–T6.8 保持未开始。具体核对与保留项见 [发布记录](../reviews/S6-DOCS-PUBLISH-2026-11-16.md)。

**2026-11-16 开工记录**：项目负责人指示按既定计划开始执行；从 `main@39d93ae` 建立 `feat/s6-skill-evolution`，TASK 004 由 Ready 更新为 In Progress。T6.0 仅做接口/字段审计与 S4/S5 回归基线，不实现 S6 业务代码；审计记录已提交，待 G1 审查，见 [T6.0 记录](../reviews/S6-T6.0-CONTRACT-AUDIT-2026-11-16.md)。

**2026-11-18 G1 通过**：使用者确认按 [G1 清单](../reviews/S6-T6.0-G1-CHECKLIST-2026-11-18.md) 的建议结论继续实施，T6.0 接口冻结。随后完成迭代 1：T6.1 会话初始化、Active 视图与运行溯源；T6.2 历史 Experience 确定性检索。离线全量回归由 WSL Python 3.11 运行，真实 API 调用 0；结果与 Commit 见 [PROGRESS](../PROGRESS.md)。

**2026-11-18 T6.3 完成**：新增 `evolution_loop` 服务与 `configs/s6-mock.yaml`；实现 `SkillDraft`/`SkillUpdateProposal`/`Observation`/`Inference`、五操作契约、单次格式修复、两次技术重试与 12 次硬上限，以及 Naive/Gated 共用 L0。L0 覆盖来源存在性、train 拆分、事实一致性、目标版本/状态、退役双实例、observation 来源与 base snapshot。测试与提交记录见 [PROGRESS](../PROGRESS.md)。

**2026-11-18 T6.4 完成**：实现 L1 五种有限事实核验、L2 五维独立评审、`GateResult`/`GateTechnicalError`、确定性 ACCEPT/REQUEST_REVISION/REJECT/UNCHANGED 决策表、Naive 跳过 L1/L2、一次修订 P1 与证据集不可扩大；新增 [Golden Cases 离线映射](../reviews/S6-T6.4-GOLDEN-CASES-2026-11-18.md)。测试与提交记录见 [PROGRESS](../PROGRESS.md)。

**2026-11-18 T6.5 核心完成**：新增 `SkillUpdater`、`PreparedUpdate`、`RecoverResult`、`EvolutionRecord`、`SnapshotMeta`、`PendingPrepare`；实现 ADD/REVISE/RETIRE/NO_CHANGE/REVISE_RETIRE、不可变会话快照、`s6_meta.json` 父链、稳定 `update_id`、PREPARE/COMMIT/RECOVER、fcntl 单写者锁、幂等提交、冲突检测、崩溃窗口与孤立 Prepared 判定。过期提案重生成编排与持久计数已由 T6.7 补齐并验证。

**2026-11-18 T6.6 完成**：新增 `LearningSession`、`TaskOutcome`、`SessionOutcome`；按固定任务顺序冻结 Active、运行、生成 Experience/Provenance/History、Top-5 检索、Proposal、Gate、Updater，并在下一任务使用已提交 Active。技术失败（model_error/environment_error/interrupted）跳过学习；step_limit 等真实失败仍形成经验。Naive/Gated 共用生命周期，Gated 仅多 L1/L2；多任务 Mock 闭环覆盖 ADD/REVISE/RETIRE/NO_CHANGE 与退役后不再注入。

**2026-11-18 T6.7 完成**：新增 `TaskBudgetState`/`PauseState`、`UpdateBudget`/`UpdateBudgetExceeded`、`StageRecord`、`generate_conflict_proposal`；`checkpoint.json` 持久化每任务请求/重试/格式修复/修订/冲突计数与连续错误计数，所有更新请求发起前先写检查点；预算耗尽、连续 3 次 UPDATE_ERROR、连续 2 次 RUN_ERROR、状态不可核验与二次冲突均暂停；`resume` 需人工核验并显式放弃未完成任务。冲突重生成基于最新 Active、保留原运行证据，最多一次并完整重审。`StageRecord` 以 EVIDENCE 阶段先于历史持久化 TaskRun/Experience，并继续记录 Proposal/GateResult/发布结果；`outcomes.jsonl`/`stages.jsonl` 支持重启跳过、证据恢复与阶段审计。

**2026-11-18 T6.8 离线验收材料完成（待人工审查/PR）**：新增 [T6.8 离线验收记录](../reviews/S6-T6.8-OFFLINE-ACCEPTANCE-2026-11-18.md)，记录 257 项全量通过、0 失败/跳过、真实 API 0、五操作/多任务/故障注入/幂等恢复证据；补充 [真实 Reviewer 校准记录模板](../S6_REVIEWER_CALIBRATION.md#6-真实-reviewer-校准记录模板2026-11-23-已执行小规模试点)。Golden Cases 人工确认与阶段 PR 尚未完成，T6.8 不标记 Done。

**2026-11-23 Golden Cases 证据补强（仅测试与文档）**：针对人工预审发现的 5 处组合/较弱证据，新增 G01 失败运行被声称成功、G04 同任务多 Run 不计为两个退役实例、G04 RETIRE 被拒绝不创建快照、G05 双实例 RETIRE 全 PASS 接受、G06 生成器 NO_CHANGE 优先策略断言，共 5 项测试。S6 全模块 122 项通过（原 117 + 新增 5），Gate/Proposal/Updater 三模块 75 项通过（含 POSIX 更新器测试）；生产代码未改动，真实 API 0。全量 262 项随后已在容器复跑（见下条）；人工审查与 PR 仍未完成，T6.8 保持 In Progress。

**2026-11-23 容器级全量复跑**：Docker Desktop 4.99.0 / Engine 29.9.3 / Compose v5.7.0，WSL2 Linux 容器，Python 3.11.18；`docker compose build` 成功，`pip check` 无损坏依赖；离线 compose（`network_mode: none`）`python -m unittest discover -s tests -v` → **262 项通过、0 失败/跳过，28.980s**。真实 API 0，未使用 `DEEPSEEK_API_KEY`。此前“未做网络隔离容器复跑”的限制已关闭；Docker Desktop 程序/数据盘位置属个人设置，未写入仓库。

**2026-11-23 Golden Cases 第二轮核查**：T6.8 表全部 35 个 `test_*` 引用均存在；容器内按引用定向复跑 24 项（22 项 Golden Cases + 补充 2 项）全部通过。收紧 G02/G03 的“预期可核验事实”表述，明确其为 Mock 注入的 L2 状态；G07/G08 补全测试引用；补充 G01 阻断分支与 G04 组合验证说明。人工逐条确认仍未完成（2026-11-25 已通过）。

**2026-11-23 合规与边界自查**：新增 [合规自查记录](../reviews/S6-T6.8-COMPLIANCE-AUDIT-2026-11-23.md)。未发现产品方向、阶段边界或验收标准层面越界；已删除 WSL 中临时测试依赖目录、修正 PROGRESS 表述并补回 ENVIRONMENT 历史版本记录。真实 API 0，T6.8 保持 In Progress。

**2026-11-23 可选真实 API 门控校准工具（加法，不改变 Done/交付条件）**：新增 `skillevo.gate_calibration`、`scripts/run_s6_gate_calibration.py`、`configs/s6-gate-calibration.example.yaml`、[工具说明](../GATE_CALIBRATION.md)、[预注册材料](../reviews/S6-GATE-CALIBRATION-PREREG-2026-11-23.md) 与 10 项离线测试。dry-run 覆盖 G01/G02/G03/G04/G07，5/5 匹配允许决策；容器全量 **272 项通过**。真实调用需项目负责人授权、`--allow-paid-api` 与 `DEEPSEEK_API_KEY`；结果单独归档。该工具不改变 T6.8/TASK 004 Done 条件，也不改变 S7 计划。2026-11-23 已执行三轮真实试点，共 12 次请求；G01–G04 符合预注册，G07 未达到预注册 `ACCEPT`，结果见 [真实校准结果](../reviews/S6-GATE-CALIBRATION-RESULT-2026-11-23.md)（工具 `56073b4`，夹具修复 `4336091`、`ddb8023`）。2026-11-25 项目负责人裁定选择 **A**：保留预注册期望，接受 G07 的 `REQUEST_REVISION` 为真实发现，不调整 L2 Prompt/五维阈值。

**Done 条件**：T6.0–T6.8 的相关验收完成、真实离线 API 请求 0、原始日志和测试证据归档、非主要开发者审查、PR 合并且项目负责人确认验收。真实冒烟不自动包含在离线交付授权中。

## 7. 实施记录（由阶段负责人 / Coding Agent 填写）

| 子任务 | 状态 | 实际实现、测试、Commit |
|---|---|---|
| T6.0 | G1 通过（2026-11-18） | 接口/字段审计与回归基线；审计见 [T6.0 审计](../reviews/S6-T6.0-CONTRACT-AUDIT-2026-11-16.md)，结论见 [G1 清单](../reviews/S6-T6.0-G1-CHECKLIST-2026-11-18.md) |
| T6.1 | Done（2026-11-18） | 新增 `evolution` / `evolution_store` / `dynamic_skill`；种子/空库会话、Active 过滤、动态上下文、`RunProvenance`；离线负例覆盖 retired/candidate/probation、伪造注入、重复版本；Commit `54eec43` |
| T6.2 | Done（2026-11-18） | `HistoryEntry` 会话索引、Top-5 确定性检索、task_instance_id 去重、未来/测试集/当前实例边界；历史索引是 ExperienceStore 的会话级投影，T6.6 编排时按 experience_id 关联校验；Commit `54eec43` |
| T6.3 | Done（2026-11-18） | `SkillDraft`/`SkillUpdateProposal`/`Observation`/`Inference`；`evolution_loop` 生成器（一次格式修复、两次技术重试、12 次硬上限）与共同 L0；`configs/s6-mock.yaml`；23 项新增测试；Commit `a20954b` |
| T6.4 | Done（2026-11-18） | L1 五类事实、L2 五维评审、GateResult/技术故障分离、确定性决策表、Naive 跳过 L1/L2、一次修订与证据集不可扩大；32 项新增测试；Golden Cases 离线映射；Commit `0672454` |
| T6.5 | Done（2026-11-18） | `SkillUpdater`、`PreparedUpdate`、`RecoverResult`、`EvolutionRecord`、`SnapshotMeta`、`PendingPrepare`；五操作、不可变快照、PREPARE/COMMIT/RECOVER、单写者锁、幂等/冲突/崩溃窗口；15 项新增测试；过期提案重生成编排与持久计数已由 T6.7 补齐并验证；Commit `0183642` |
| T6.6 | Done（2026-11-18） | `LearningSession`/`TaskOutcome`/`SessionOutcome`；固定顺序、Active 冻结、技术失败跳过、Naive/Gated 共用生命周期、多任务 ADD/REVISE/RETIRE/NO_CHANGE 闭环；4 项新增测试；Commit `89e418e` |
| T6.7 | Done（2026-11-18） | `TaskBudgetState`/`PauseState`/`UpdateBudget`/`StageRecord`/`generate_conflict_proposal`；持久计数、单次冲突重生成、UPDATE_ERROR/RUN_ERROR 熔断、硬预算耗尽/配置失败暂停、暂停/恢复、重启跳过与证据恢复、阶段审计；14 项新增测试；Commit `21908e9` |
| T6.8 | Done（2026-11-30） | 257 项全量回归、真实 API 0、五操作/多任务/故障注入/幂等恢复证据；[T6.8 验收记录](../reviews/S6-T6.8-OFFLINE-ACCEPTANCE-2026-11-18.md) 与真实 Reviewer 校准模板已归档（`62b7494`）；2026-11-23 新增 5 项 Golden Cases 针对性测试，S6 模块 122 项通过（Commit `37b5953`）；2026-11-23 容器内 262 项离线全量通过（Docker 4.99.0 / Python 3.11.18），加入校准工具测试后全量 272 项通过，2026-11-25 再次全量复跑 272 项通过；Golden Cases 第二轮核查定向复跑 24 项通过；新增可选真实 API 门控校准工具（dry-run + 10 项测试，不改变 Done），并执行三轮真实试点（12 次请求，G01–G04 符合预注册，G07 未达 ACCEPT，按 A 处理）；2026-11-25 项目负责人确认 Golden Cases 人工审查通过；2026-11-30 独立审查修复后全量 310 项通过，Approve 绑定 `e023e7d`，项目负责人经 PR #3 合并 `2d167ea` 并要求阶段收尾；修复提交 `dd5d472` / `95ff793` / `e023e7d` |

## 8. 最终审查与交接

- **合并验收归档（2026-11-30）**：项目负责人已手动合并 PR #3 并要求清理旧分支、同步文档；TASK 004 / T6.8 为 Done。合并 SHA：`2d167eaa2c2f764f476c2462574788fb4dfa8802`；[Approve 记录](https://github.com/Celestial-ZRZ/Skill-Self-Evolution-for-LLM-Agents/pull/3#pullrequestreview-6107842112)。合并 tree 与已测试的 `e023e7d` 一致，历史分支已清理。下方第一/二轮记录保留其当时状态，不能当成当前尚未验收。

- **2026-11-30 最终本地复验**：38 项新增审查回归（9 项基础修复 + 14 项边界恢复 + 15 项会话预算）；禁网容器全量 **310 项通过，0 失败/跳过，24.976s**。`pip check` 无损坏依赖；Reviewer 校准 dry-run 5/5，4 次脚本模拟请求，本次真实 API **0**。最终修复已推送并获 Approve，项目负责人随后合并 PR #3，TASK 004 / T6.8 已归档为 Done。修复 Commit `dd5d472`、`95ff793`；全局预算修复 Commit `e023e7d`。
- **交接限制**：真实 Reviewer 的语义可靠性、真实 ALFWorld 多任务学习效果未在本次验证；历史 G07 按 A 处理不变。真实客户端需新的授权与 `global_api_budget`，价格/用量上界必须确认。S7 未实施。详见 [审查记录](../reviews/S6-PR3-REVIEW-2026-11-30.md)。

- **2026-11-30 第二轮审查**：补齐实际历史正文和 ExperienceStore、冲突候选续跑、稳定逻辑身份/质量修订次数、发布前持久化屏障、幂等身份校验及熔断计数恢复。新增 14 项边界测试，禁网全量 295 项通过，真实 API 0。第一轮 Commit `dd5d472`；项目负责人同意继续补齐原规格要求的会话级真实调用预算保护，尚未批准 PR。

- **2026-11-30 独立审查第一轮**：原始 272 项通过仍不足以覆盖恢复边界；补充 9 项负例，修复预算硬上限、鉴权立即暂停、Reviewer 共享重试计数、离线许可检查、Active 侧车验证、遗漏提交事件补写及已保存 Proposal 续跑。禁网容器全量 281 项通过，真实 API 0。审查继续，TASK 保持 In Review，未合并、未验收；见 [审查记录](../reviews/S6-PR3-REVIEW-2026-11-30.md)。

- PR：[已合并的 #3](https://github.com/Celestial-ZRZ/Skill-Self-Evolution-for-LLM-Agents/pull/3)；审查者账号：`Celestial-ZRZ`（赵睿哲授权 Codex 执行检查与 Approve）；验收结论：S6 离线阶段通过，Done；合并 SHA：`2d167eaa2c2f764f476c2462574788fb4dfa8802`。人工 Golden Cases 于 2026-11-25 确认，独立审查修复与合并于 2026-11-30 完成。
- PR 范围：S6 T6.1–T6.8 源码、测试、配置与文档，包含审查后的恢复/证据/预算修复。最终 310 项全量通过；离线真实 API 0，历史校准试点 12 次另行记录。真实 Reviewer 语义能力与真实多任务效果不属于本轮已验证结论。
- 交付流程已完成：离线材料与人工 Golden Cases → 独立审查及修复 → Approve → 负责人合并确认 → TASK 004 / T6.8 Done。组员使用最新 main，先阅读 [S6 交接清单](../S6_CODEX_HANDOFF.md)；S7 的目标细化、负责人、数据划分及预算另行批准。
- 阶段负责人负责实现与交接，其他两位成员可以分担评审/数据/测试；**仍为一阶段一名主负责人**。
- 本任务设计变更记录见 [`DECISIONS.md`](../DECISIONS.md)，详细约束见 [`S6_IMPLEMENTATION_SPEC.md`](../S6_IMPLEMENTATION_SPEC.md)。
