# S6 实施规格 v1.1 — Quality-Gated Skill Self-Evolution

> **状态：设计已确认；T6.1–T6.7 已实施并通过离线回归，T6.8 离线材料完成、人工审查通过，PR #3 已创建（Reviewer 赵睿哲）；S6 尚未验收。** 本文为新版 S6 的唯一详细机制规格；[TASK 004](TASKS/004-S6-SKILL-EVOLUTION.md) 负责授权、实施记录与验收。2026-11-09 的 [旧 S6 讨论稿](reviews/S6-PLANNING-2026-11-09.md) 仅为历史资料，关于逐候选 ALFWorld 配对验证、Probation 强制晋升的方案**已被本稿替代**。
>
> **范围：仅 S6。** TASK 004 进入 **In Review**（PR #3，Reviewer 赵睿哲），由李子坤按任务开展离线开发；T6.0 G1 审查已于 2026-11-18 通过，T6.1–T6.7 已实现并通过离线回归，T6.8 离线验收材料已完成、人工 Golden Cases 审查已于 2026-11-25 通过。S6 离线交付以 0 次真实 API 为基线；2026-11-23 可选门控校准试点另行执行 12 次真实请求，G07 按 A 处理。

## 1. 研究问题与范围

**研究问题：** 哪些来自 Agent 执行历史的经验值得转化为 Skill，哪些应更新、合并或停用既有 Skill？

**方法：** 确定性证据校验（L1）+ LLM 五维语义质量评审（L2），在共同结构和发布安全约束（L0）之外构成可开关的 Quality Gate。目标是可复现的自动更新闭环，**不是**每候选真实 ALFWorld 配对试验或成功率证明。

```text
学习任务固定 Active Snapshot
  → Agent Loop / ALFWorld → 完整 TaskRun → Experience
  → 当前 Experience + 历史相关 Experience（最多 5）+ 相关 Skill
  → SkillUpdateProposal（最多一份逻辑提案）
  → L0 共同校验
       ├─ Naive：不运行额外质量评审
       └─ Quality-Gated：L1 事实校验 → L2 五维评审 → 可选一次定向修订、全量复审
  → 安全更新器 → PREPARE → COMMIT（原子 Active 引用切换）
  → 下一学习任务在新 Active Snapshot 上开始
```

### 1.1 非目标

- 不实现逐候选 ALFWorld 配对成功率门控；不以 Skill 性能提升作为 S6 验收条件。
- 不引入向量数据库、多 Agent 辩论、强制 probation 晋升或同任务多份独立 Proposal；不强制引入更强的指导模型或第二个付费模型。
- 不从 ALFWorld 不确定的中间动作恢复；不执行 S7 正式实验。
- 不把人工编写的 S5 种子或 Mock/oracle 回放描述为自主进化成果或真实模型效果。

## 2. 与 S4/S5 的接口边界

优先复用而非重做：`TaskRun`、`InjectedContext(mode="dynamic_skill")`、`build_experience()`、`ExperienceStore`、`Skill`、`SkillSnapshot`、`skillevo.skill_store` 的 `load_snapshot()` / `save_snapshot()`、`KeywordRetriever` 和 `LLMClient`。现有存储公开接口是这两个函数，不存在已实现的 `SkillStore` 类。S5 原有 `render_context()` 固定静态上下文，S6 在调用层显式构造动态注入上下文；普通动态任务**仅可注入冻结快照的 Active Skill**。

保持原有 `core ← infra ← domains ← service` 依赖方向；新增模块/公共 `__all__` 与 `docs/modules/` 的接口契约在 T6.0 结合真实仓库核对后确定。不能假设未上传的源码已有新的 S6 API。

### 2.1 最小溯源契约

每条有效学习经验必须能关联 `task_instance_id`、`run_id`、`experience_id`、任务拆分（split）、真实执行状态/成功反馈、任务所用 `base_snapshot_id/digest`、**实际注入的 Skill ID 与版本**。这可以通过现有字段映射或独立元数据实现，不应在未核对源码前破坏性修改 S4 模型。

- `task_instance_id` 与 `run_id` 不能混用：同一任务实例的多次 Run 仅计为一个独立实例。
- Skill 曾被注入**不等于** Agent 按其行动，更不等于 Skill 导致失败；须读取具体轨迹才能推断。
- 只有允许学习的数据拆分能更新库；保留测试集反馈不得参与学习或质量门控。
- S4 环境技术故障不等于有效的 `success=false` 任务失败。缺失完整可信的运行记录不能生成正式学习经验。

## 3. 初始库和 Skill 生命周期

默认从 `skills/seed-v1` 的 **5 条人工种子**启动；加载前校验现有 Manifest、状态、版本和 digest。种子 `origin=human_seed` 可使用兼容性的旁路来源元数据，不要擅自改写原始 S5 快照。支持独立的**空库启动**做冷启动和离线测试。

每个 learning session 拥有独立 Active 引用与更新历史，可共享**不可变**种子内容，但不能共享可变的 Active 指针。

| 操作 | 新快照结果 | 历史约束 |
|---|---|---|
| ADD | 新 Skill 发布为 `active`，版本从合法初始值开始 | 记录真实来源 Experience |
| REVISE | 同 `skill_id` 创建新版本，当前快照仅含该 ID 的当前版本 | 不修改旧版本快照；普通版本替换**不需要**额外 RETIRE |
| RETIRE | 在新快照中停用指定 Skill | 保留全部旧版本、来源与退役理由 |
| NO_CHANGE | 不创建新 Active 快照 | 保留原始决策记录 |
| 原子合并 | 同一个逻辑提案中 `REVISE A + RETIRE B` | 整体成功或失败；保留 `merged_from`、来源及各版本 |

`SkillUpdateProposal` 是与 Skill 实体分离的候选；S6 首版保留已有 `candidate/probation/active/retired` 枚举兼容性，但**不主动产生 candidate/probation 的正式 Skill**。`active` 代表允许注入，不意味着已在真实环境实证有效。候选生成与审计可以读历史/retired Skill，动作执行只能读 Active。

## 4. 历史 Experience 检索

每任务传入**当前 Experience（必选，不占额度）+ 最多 5 条历史 Experience**。固定过滤：仅当前任务之前持久化且允许用于学习的记录；保留关联到任务运行时的快照和注入版本。

轻量、确定性检索：相关 Skill、任务类型、问题特征依优先级匹配，稳定任务顺序/Experience ID 打破平局；不能为了凑满 5 条加入无关经验。同一个 `task_instance_id` 默认仅选择最相关且完整的一条，其他 Run 可供审计但不增加独立 RETIRE 计数。

首次实现的具体评分表达式在 T6.0 冻结并加确定性回归测试；不要求 Embedding。相同的检索配置、排序和数量上限用于 Naive 和 Quality-Gated。

证据不足是正常情况：ADD 可基于可信单次经验提出有条件的行动原则；独立 RETIRE **至少两份来自不同任务实例**的有效来源（其中可以包含当前任务），且必须陈述具体可定位问题。两个失败结果本身不足以证明 Skill 有害；优先考虑 REVISE 或 NO_CHANGE。

## 5. Proposal 契约与保守增量策略

每次有效学习任务**最多一份逻辑 `SkillUpdateProposal`**：`ADD / REVISE / RETIRE / NO_CHANGE` 或同一 Proposal 内的 `REVISE + RETIRE` 原子合并。P0、定向修订 P1 和冲突恢复候选均属于同一逻辑 Proposal，不得借此超出配额。

建议的最低结构：稳定 `proposal_id`、`update_id`、operation、`base_snapshot_id/digest`、目标 Skill ID 与版本（若适用）、待更新 Skill 内容、被合并/停用的 Skill ID 集合、`source_experience_ids`、`source_run_ids`、`observations`、`inferences`、rationale、创建时模型/Prompt 版本。正式 Skill ID 与版本由**确定性更新器**分配，不信任模型自由编造。

- `observations`：可定位到原始 TaskRun/环境反馈的事实声明；允许依可靠原始记录纠正表述，不得改写事实源。
- `inferences`：因果解释、泛化性判断或建议；明确是推断，而非已经实证的成功率。
- 优先 `NO_CHANGE`（已有知识充分）；可用最小修订则 `REVISE`；真正独立且可复用的新知识才 `ADD`；`RETIRE` 必须有具体问题及来源。
- 完全重复不做合并，使用 `NO_CHANGE`；互补且条件兼容才考虑原子合并。

## 6. 分层检查与确定性决策表

### L0：Naive 和 Quality-Gated 共同执行

校验 Schema、枚举、来源存在性、允许的任务拆分、目标 ID/版本、基线快照、合并引用、禁止覆写历史、独立 RETIRE 的**两个不同任务实例**和具体问题字段。L0 验证字段与引用，不代替语义因果判断；普通 Naive 不调用 L1/L2。

### L1：仅 Quality-Gated 的有限确定性事实核对

首版支持能够可靠核验的 `task_result`、`action_occurred`、`environment_feedback`、可结构化的 `task_requirement`、`skill_reference`。按需要读取真实 TaskRun，返回 `VERIFIED / CONTRADICTED / UNVERIFIED`。无法通过结构化规则确定时必须返回 UNVERIFIED，不猜测或把未经证实的因果解释视为事实。

`skill_reference` 的 `skill_id/version` 默认锚定 `source_ids` 所指向的唯一 TaskRun，以该运行冻结的快照为证据。需要核对实际注入或提案基线时，分别使用 `scope=injected` 或 `scope=proposal_base`。已知空库和快照缺失分别记录为可核对事实和证据不足。详见 [Observation 契约](modules/evolution.md#2-数据结构)和 [S7 回审证据](reviews/S7-L1-RECHECK-2026-12-12.md)。

### L2：仅 Quality-Gated 的五维 LLM 语义检查

| 维度 | 标准 |
|---|---|
| D1 Evidence Consistency（核心） | 关键声明与事实、证据性质一致 |
| D2 Generalizability（核心） | 规则有明确跨实例适用价值，不是关卡位置记忆 |
| D3 Actionability | 能指导具体行动而非空泛建议 |
| D4 Applicability | 使用条件清楚，不越界泛化 |
| D5 Library Consistency | 无不合理重复/矛盾，更新操作与目标合理 |

LLM 结构化输出五维 `PASS/PARTIAL/FAIL`、issues、来源引用、repairable 与修订建议；L2 的 PASS 是质量评审结果，**不是**真实成功率或实际因果贡献。LLM 可以给出评审建议，但**最终决策由代码按下表计算**。

**同模型生成/评审的风险与隔离：** Generator 与 Reviewer 可以使用相同的底层 LLM，但应使用独立请求上下文与分别版本化的 Prompt；Reviewer 从 TaskRun/Experience 和相关 Skill 重新获得证据，不能将 Generator 的说明当作独立事实。配置上预留不同 `generator_model` 与 `reviewer_model` 的能力，默认允许相同，不要求更强的指导模型。该隔离可减少上下文带来的偏差，但不能消除共同盲点。参见 [Reviewer 校准与角色隔离说明](S6_REVIEWER_CALIBRATION.md)。

| 条件（按优先级） | 最终处理 |
|---|---|
| L0 失败 | 结构/来源/操作非法；不发布；记录明确校验失败，不伪造语义 REJECT |
| L1 存在无法修复的阻断矛盾，或任一维度有不可修复 FAIL | REJECT |
| 有 PARTIAL/可修复 FAIL，尚余一次质量修订 | REQUEST_REVISION |
| 仍有未解决质量问题且修订额度已耗尽 | REJECT |
| D1–D5 全 PASS，且没有未解决的 L1 阻断问题 | ACCEPT |
| 模型/API/解析/评审执行故障 | 技术异常；不得当作 REJECT 或 ACCEPT |
| 原始提案 NO_CHANGE | 通过必要 L0 后正常 UNCHANGED；不生成新快照 |

`UNVERIFIED` 不能机械地视为 PASS 或 FAIL，由 L2 对支持程度进行判断，但不可以凭空提升为已证实事实。模型提供的 `repairable=true` 是可核查的修订建议，不能覆盖缺失的原始证据。

### 一次定向修订

`REQUEST_REVISION` 时给修订器 P0、GateResult 与**相同的允许证据集**，最多生成 P1 一次。可修正 Skill 内容或合法改变操作类型/转 NO_CHANGE；目标和版本重新做 L0，完整重跑 L1/L2。不能修改 TaskRun/Experience、伪造新的来源；需要扩大证据集时应作为后续独立学习事件，不偷偷加入一次修订。P0/P1/两次评审和拒绝原因留存。

## 7. 快照与提交协议

Episode 开始时冻结 Active 快照；只有在任务结束、提案处理完成后的**任务边界**才能发布。跨进程单写者保护版本检查和指针切换；每会话独立 Active 引用。

- **PREPARE：** 验证 `base_snapshot_id/digest` 和目标版本，检查稳定 `update_id` 未提交，构建完整新快照、Manifest、内容摘要、父快照引用和提交意图，写入并持久化校验。Prepared 不等于 Active。
- **COMMIT：** 在单写者临界区内重新核验基线，使用符合本地文件系统语义的原子替换切换 Active 引用；**切换成功为逻辑提交点**，随后记录完成事件。
- **RECOVER：** 根据 Active 引用、不可变快照链、Manifest、update_id、检查点判定提交状态。已经提交的更新不能重复执行；Prepared 孤立快照不自动激活；指针/摘要/提交记录无法判定时立即暂停。

快照可共享只读内容，但**不得**修改已参加运行或历史会话的版本；不能用时间戳/目录编号推断 Active。要求稳定序列化与摘要规范、同文件系统原子替换、文件和目录持久化刷新及进程间互斥；实现细节必须依据目标平台验证。

冲突恢复：按固定学习任务顺序、单写者提交，发现过期版本时保留原始 TaskRun/Experience，基于最新 Active 最多重新生成一次提案（可改变操作类型），重跑共同 L0 和适用的 L1/L2；质量修订计数不重置；再次冲突则 `CONFLICTED`，不静默覆盖。

## 8. 请求预算、故障与检查点

| 限额 | 已确认值 |
|---|---|
| LLM 暂时故障重试 | 首次之外最多 2 次 |
| JSON/Schema 格式修复 | 最多 1 次 |
| 质量定向修订 | 最多 1 次 |
| 冲突重新生成 | 最多 1 次 |
| 每任务 Skill 更新相关 LLM 请求**尝试总数** | 12 次硬上限 |
| 连续 `UPDATE_ERROR` | 3 次暂停 |
| 连续 `RUN_ERROR` | 2 次暂停 |

更新生成、评审、修订、格式修复、冲突恢复及其 API 技术重试**共享** 12 次上限，计数跨重启保留。ALFWorld 动作决策的模型调用单独统计；全局真实 API 请求/Token/费用硬预算需可配置，未经单独授权默认为离线禁用。

- 正常任务失败可形成 Experience；API/环境技术故障不能冒充正常失败。
- 质量 `REJECT`、正常 `NO_CHANGE` 不计入技术熔断。更新错误可跳过发布并继续，前提是 Active 一致且未熔断。
- 401/403、确定性配置错误、全局预算耗尽、快照一致性不明等立即暂停相应流程；不盲重试危险环境动作。
- 阶段级持久化检查点依次覆盖 TaskRun、Experience、Proposal、GateResult、发布结果与累计计数；恢复时从最后可靠阶段继续。已最终记录为 UPDATE_ERROR 的任务不自动补做。
- 熔断暂停状态持久化，人工修复后验收环境、API 配置、Active 指针及检查点才能恢复。

任务执行状态与演化状态应分开，演化至少表示 `UPDATED / UNCHANGED / REJECTED / UPDATE_ERROR / CONFLICTED / RUN_ERROR`；区分检查失败与技术执行失败，状态最终由 T6.0 冻结。

## 9. S6 离线验收与非授权操作

必需的离线验收：

1. S4/S5 既有测试全量回归；现有 139 项是历史验证数，非本次文档编辑的实测结果。
2. Skill 初始化（5 条人工种子 / 空库）、隔离、Active 过滤、动态上下文注入。
3. Mock 驱动的连续 TaskRun→Experience→Proposal→检查→发布→下一任务检索闭环。
4. ADD、REVISE、RETIRE、NO_CHANGE、原子 REVISE+RETIRE 与来源/版本/快照历史。
5. 人工定义预期的 Golden Cases；离线 Mock **只验证判定流程及确定性约束**，不能证明真实 LLM 的语义识别能力。另按 [校准说明](S6_REVIEWER_CALIBRATION.md) 准备误接受/误拒绝/修订质量的标注与记录模板；**真实 Reviewer 的 Golden Cases 调用只有在另行授权后才执行**，不作为当前离线零 API 验收的隐含要求。
6. L0、L1、L2、一次修订、Naive 无额外评审、严格请求次数上限。
7. 故障注入：中断重启、提交幂等、过期提案、原子合并回滚、熔断及人工恢复。
8. 离线全部测试 **真实 DeepSeek API 请求 = 0**；真实 ALFWorld/DeepSeek 冒烟只在项目负责人额外授权后执行。

完整测试与成功记录需要 S6 实现后由开发者填写，不允许将本设计批准描述为已通过验收。

## 10. 子任务交付、授权与分工

详见 [`TASKS/004-S6-SKILL-EVOLUTION.md`](TASKS/004-S6-SKILL-EVOLUTION.md) 中 T6.0–T6.8。仍保持团队**一阶段一名主负责人**（李子坤），其他两名成员可协助，不能因工作划分擅自更改负责人/PR 流程。

本稿于 2026-11-12 整理新版 S6 决策，2026-11-16 增补生成/评审角色隔离与 Golden Cases 校准边界，未改变原核心机制。同日的文档发布核对已满足 Ready 前置条件，按项目负责人明确授权同步任务状态，见 [D020](DECISIONS.md#d020s6-文档发布与-ready-批准2026-11-16) 及 [发布记录](reviews/S6-DOCS-PUBLISH-2026-11-16.md)。**本次仅提交、推送文档并建立 PR，不实现 S6、不调用真实 API、不自动合并 PR。** 后续实际开发、审查、验收和合并仍按 TASK 004 与团队流程记录。
