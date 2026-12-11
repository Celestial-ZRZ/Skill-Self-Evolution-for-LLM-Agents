# TASK 005 — S7 实验与分析

> **状态：Draft（待项目负责人确认范围、负责人与预算后转 Ready）**。本文件是 S7 的规划草案，**不构成实验执行授权**。

## 1. 基本信息（项目负责人维护）

- 对应 ROADMAP 阶段：S7
- 主负责人：待指定（建议由 S6 之后轮换，或由组长指定）
- 推荐分支：`feat/s7-experiments`
- 前置依赖：TASK 004（S6）已合并验收（`2d167ea`）；实验数据拆分与真实 API 预算已批准
- 开始条件：任务池已就绪、运行器与统计脚本可用、真实 API 预算与模型参数获批准
- 当前状态：Draft

## 2. 背景与目标

S6 已交付完整的"动态 Skill 自进化"工程闭环（Proposal → L0/L1/L2 质量门控 → 原子发布 → 后续 Active 检索），但它只证明了**机制可运行、可恢复、可审计**，并未证明"Skill 是否真的让 Agent 从经验中变强"。课程要求的三组基础实验与对比实验尚未执行。

本阶段要回答两个研究问题：

1. **Skill 是否有用**：在固定基础模型与任务环境的前提下，静态 Skill 与动态演化 Skill 相比无 Skill 基线，能否提高保留测试集上的任务成功率？
2. **质量门控是否有用**（本项目的自进化改进方法）：S6 的 L1 事实核验 + L2 五维质量评审，相比不做门控（Naive）的动态演化，能否带来额外收益？

## 3. 实验设计

### 3.1 实验组（固定其余所有变量）

| 组别 | 历史 Skill | 执行中更新 | gate_mode | 作用 |
|---|---|---|---|---|
| A 无 Skill | 不提供 | 不允许 | — | 基础 Agent 能力基线 |
| B 静态 Skill | 冻结 `skills/seed-v1` 快照 | 不允许 | — | 固定经验复用 |
| C1 动态 Naive | 种子库启动，允许演化 | 允许 | `naive`（仅 L0） | 动态演化，无质量门控 |
| C2 动态 Gated | 种子库启动，允许演化 | 允许 | `quality_gated`（L0+L1+L2） | 动态演化 + 质量门控 |

- A / B / C 满足课程要求的三组基础实验。
- **可控变量 = 质量门控**（C1 vs C2，唯一差异是 `gate_mode`）。这正是课程要求中"Skill 更新阈值（质量门控）"这一列举项，也直接对应 S6 的创新点。
- 四组必须固定：模型 ID 与参数、`max_steps`、prompt 版本、检索 Top-k、历史 Top-5、任务顺序、随机种子、评价标准。**只在 C1/C2 之间改变 gate_mode**。

### 3.2 数据划分（防止测试集泄漏）

| 池 | 用途 | 建议规模 | 约束 |
|---|---|---|---|
| 学习池（train） | 产生经验、演化 Skill | 24–30 关，覆盖 6 种任务类型 | 只用于 A 的对照运行与 C 的演化 |
| 验证池（validation） | 选 Top-k 等超参（如需要） | 10–12 关 | 不得用于最终报告的成功率 |
| 保留测试池（test） | 最终只跑一次，报告成功率 | 24–30 关，类型均衡 | 不得参与 Skill 生成、门控调参或正式库演化 |

- 任务类型覆盖：`pick_and_place_simple`、`pick_two_obj_and_place`、`look_at_obj_in_light`、`pick_clean_then_place_in_recep`、`pick_heat_then_place_in_recep`、`pick_cool_then_place_in_recep`。
- 演化流程（C 组）：**只在学习池上跑完整 `LearningSession` 演化，冻结最终 Skill 快照**；然后四组都在**同一保留测试池**上按固定任务顺序评估，C 组评估时用冻结快照、不再更新。
- 每关可设重复次数（如 3 次）以估计方差；重复用不同随机种子，模型 `temperature=0` 时主要看环境随机性。

### 3.3 指标与日志

必需：任务成功率（总体 + 按任务类型）、完整轨迹、典型成功/失败案例。

建议补充：平均执行步数、平均 Token 与费用、Skill 命中率/注入次数、Skill 新增/修订/淘汰次数、门控 ACCEPT/REVISION/REJECT 计数（C2）。

每次运行至少记录：`experiment_id`、`mode`、`gate_mode`、`task_id`、`task_type`、`dataset_split`、`model_id`、`model_parameters`、`prompt_version`、`environment_version`、`code_revision`、`seed`、`max_steps`、`success`、`termination_reason`、`step_count`、`skill_snapshot_id`、`injected_skill_ids`、Token 用量（可获取时）。

## 4. 工作范围及边界

### 必须完成

- [ ] T7.0 数据准备：获取/选择覆盖 6 类任务的学习、验证、保留测试三个任务池，产出可复现的任务清单（`task_id` + `task_text` + `task_type` + `split`）。
- [ ] T7.1 实验运行器：一个统一批运行入口，用同一任务清单与元数据协议跑 A/B/C1/C2，隔离各组快照与日志目录。
- [ ] T7.2 无 Skill 基线（A）在保留测试池运行并归档日志。
- [ ] T7.3 静态 Skill（B）在保留测试池运行并归档日志。
- [ ] T7.4 动态 Skill（C1 Naive、C2 Gated）在学习池演化 → 冻结快照 → 在保留测试池评估。
- [ ] T7.5 统计与分析脚本：成功率表格/曲线、按类型分解、Token/费用统计、Skill 演化统计。
- [ ] T7.6 实验报告底稿与典型成功/失败案例归档；对提升/不变/下降给出原因分析。

### 不包含

- 视觉/机器人/强化学习环境；SFT/RL 后训练。
- 逐候选 ALFWorld 配对实证门控（已在 D016 撤销）。
- S8 的综述报告、演示视频与最终提交打包。

## 5. 接口及依赖

- 上游接口：S4 `TaskSpec/TaskRun/run_logged_task`、S5 `Experience/Skill/SkillSnapshot/检索/证据归档`、S6 `LearningSession`/`SkillUpdater`/`gate_proposal`。
- 对下游交付：成功率与统计结果、冻结快照、完整日志、典型案例 → S8 报告使用。
- **当前缺口（S7 需补齐）**：
  1. `AlfworldEnvironment` 目前硬编码为**单个 train trial**（`pool.name=="train"`、`dataset_split="train"`、`reset` 校验单一 trial）。多任务、多 split 需要新的/泛化的环境适配器，且不能破坏 S3–S6 已验证的单关冒烟。
  2. 缺少**多任务批运行器**：现在 A 走 `baseline`、B 走 `static_skill`、C 走 `LearningSession.run`，三者入口与元数据不统一，需要统一封装。
  3. 缺少**任务池抓取/选择**能力：现只有 `fetch_alfworld_smoke.py` 抓 1 个 trial。
- 允许改动的公共接口：新增实验运行器与多任务环境适配器；**不得改动** S4/S5/S6 已冻结的契约与 `gate_mode` 语义。
- 需要团队讨论的关键决策：样本量、重复次数、模型 ID、Top-k 取值、总预算与真实 API 授权。

## 6. 预算与授权（必须先行批准）

- S7 需要**真实 DeepSeek API 调用**，属于付费动作，须项目负责人明确授权并约定总预算上限。
- 建议先做**小规模 dry-run**（如 1–2 关 × 每组），用真实模型量出单关 Token/费用，再外推总预算；不得直接大规模开跑。
- 正式运行建议：温度 0、`max_steps=20`（沿用 S4/S5）、模型与参数四组一致。

## 7. 验收标准

- [ ] 四组实验在保留测试池上有真实运行结果，成功率表格/曲线可复现。
- [ ] 至少一个可控变量（C1 vs C2 质量门控）有定量对比与原因分析。
- [ ] 学习/验证/测试三池严格隔离，测试集未被用于演化或调参。
- [ ] 完整日志与统计脚本归档，注明模型、参数、seed、code_revision、Token/费用。
- [ ] 相关文档（PROGRESS、ROADMAP、TASK 索引、EXPERIMENT_PLAN）已更新。
- [ ] 无密钥、数据集、缓存被误提交；`git diff --check` 通过。
- [ ] 阶段 PR 经审查合并后才标记 Done。

## 8. 开发记录（阶段负责人 / Coding Agent 更新）

### 子任务与实现记录

2026-12-11 第二阶段修复：运行身份与环境种子贯穿学习/评估，独立组汇总，冻结评估快照，以及全实验共用预算（含 Top-k）；16 项新增回归、定向 47 项通过。详见 [运行与补跑说明](../S7_RUN_REPRODUCIBILITY.md)。补跑追踪继续开发，正式任务状态不变。

2026-12-10 负责人另行授权：修复已确认代码问题，保持门控方案、离线测试、本地提交、不 Push。第一阶段修复同类历史排序与 Prompt 版本绑定，新增 8 项回归；定向 97 项通过，真实 API 0。后续修复进度见 PROGRESS；此授权不是阶段验收或真实实验授权。

| 子任务 | 状态 | 实现说明 | Commit |
|---|---|---|---|
| T7.0 数据准备 | 完成 | `taskpool` 契约 + `alfworld_pool` 发现/探测 + `scripts/build_pool.py`；已建 train 36 关、test 48 关两池 | `110b0ef` `53e613f` `2b47967` |
| T7.1 实验运行器 | 完成 | `experiment` 模块四组运行器 + `scripts/run_s7_experiment.py` 编排 | `7be14b2` `5b25cc8` |
| T7.2 无 Skill 基线 | 完成 | 两轮真实运行（30 关 / 48 关） | `f7fa1b7`（记录） |
| T7.3 静态 Skill | 完成 | 同上，冻结 `seed-v1` 快照 | 同上 |
| T7.4 动态 Skill（Naive/Gated） | 完成 | C1 两轮完成；C2 首轮因提示词缺陷无演化，修复后（v4→v5）第二轮完整跑通（36/36 学习 + 48 评估） | `fe71b3f` `ac35b58` |
| T7.5 统计与分析 | 完成 | `scripts/analyze_s7.py` 生成成功率/类型分解/演化统计表（已修正 UPDATED 与 ADD/REVISE 混淆） | `aa80bed` `b9f08fd` |
| T7.6 报告底稿与案例归档 | 部分完成 | 已出两轮结果记录；典型成功/失败案例尚未单独归档 | `f7fa1b7` |

### 测试与验证

| 命令或方法 | 实际结果 | 证据 / 限制 |
|---|---|---|
| `python -m unittest discover -s tests`（容器内） | 328 项通过，0 失败 | 含新增 `test_taskpool`、`test_alfworld_pool`、`test_experiment` |
| `scripts/run_s7_experiment.py`（真实 DeepSeek，第二轮） | A 54.2% / B 58.3% / C1 64.6% / C2 52.1%，四组均 48 关 | 原始日志在 gitignore 的 `logs/s7-deepseek-r2`，结论见 [S7 结果记录](../reviews/S7-EXPERIMENT-RESULT-2026-12-08.md) |

### 已知问题 / 阻塞

- 每组仅一轮，未做多次重复；48 关下单次统计噪声约 ±7pp，本轮 +10.4pp（C1 vs A）与 −12.5pp（C2 vs C1）均接近判别边界。
- 未做显著性检验。
- 课程要求的「典型成功/失败案例」尚未单独归档。
- 提示词在 S7 期间由 v1 迭代到生成器 v5 / Reviewer v2，属 Schema 合规性修复；校准预注册记录保持 v1 不变。

## 9. 最终 PR 与验收（项目负责人确认）

### 2026-12-10 独立诊断补充（非阶段验收）

- 用户要求拉取最新 S7 并检查门控对照问题；核对 `b236935`，在已有禁网容器复跑 338 项全量测试通过（21.057s），真实 API 0。
- 已有实现/真实实验记录与本文件 Draft、负责人待指定的状态不一致；本次保留状态与负责人，等待项目负责人补齐授权记录，不据测试全绿自动验收。
- 当前结论限制、Mock 复现的排序/元数据/汇总问题与原始产物清单见 [独立诊断](../reviews/S7-INDEPENDENT-AUDIT-2026-12-10.md)。本机没有 S7 原始日志，未独立确认成功率或补跑合并结果。
- 旧测试池已参与诊断和方案修改；最终保留集、技术失败规则、正式门控设置、重复次数及预算需在下次真实实验前明确。本次不调整这些设计、不修改 S6/S7 业务代码。

### 验收登记（仍待负责人确认）

- PR 链接：待创建
- 审查者：待指定
- 验收结论：未验收
- 合并后的版本：待记录
- 下一阶段交接：S8 报告与演示
