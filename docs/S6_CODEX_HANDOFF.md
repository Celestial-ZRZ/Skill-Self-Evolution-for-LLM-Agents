# S6 Codex 交接与开工检查清单（仅文档）

> **TASK 004 进入 In Review（PR #3，Reviewer 赵睿哲）；T6.0 G1 于 2026-11-18 通过，T6.1–T6.7 已完成，T6.8 离线验收材料完成，Golden Cases 人工审查已于 2026-11-25 通过。** 主负责人仍为李子坤。实施分支 `feat/s6-skill-evolution` 从 `main@39d93ae` 建立；T6.0 审计见 [T6.0 记录](reviews/S6-T6.0-CONTRACT-AUDIT-2026-11-16.md)，G1 结论见 [G1 清单](reviews/S6-T6.0-G1-CHECKLIST-2026-11-18.md)。S6 离线交付以 0 次真实 API 为基线；2026-11-23 可选门控校准试点已另行执行 12 次请求（G07 按 A 处理），后续真实调用仍需单独授权，不沿用 S4 许可。唯一正式任务是 [`TASKS/004-S6-SKILL-EVOLUTION.md`](TASKS/004-S6-SKILL-EVOLUTION.md)，准入依据见 [发布记录](reviews/S6-DOCS-PUBLISH-2026-11-16.md)。

## 阅读次序

1. 根目录 `AGENTS.md` 与 `docs/TEAM_WORKFLOW.md`：仓库约束、Git、阶段负责人制。
2. `docs/HANDOFF-S5.md`、`docs/modules/README.md` 与七份 S5 模块公开面文档：仅作已实现基础设施的接口依据。
3. `docs/S6_IMPLEMENTATION_SPEC.md`：**新版 S6 研究与工程机制唯一详细基线**。
4. [`S6_REVIEWER_CALIBRATION.md`](S6_REVIEWER_CALIBRATION.md)：Generator/Reviewer 角色隔离及真实校准授权边界。
5. `docs/DECISIONS.md` D018–D020：新版方案、Reviewer 校准与本次 Ready 批准记录。
6. `docs/TASKS/004-S6-SKILL-EVOLUTION.md`：T6.0–T6.8 子任务、验收、状态与提交记录。

## 给 Codex 的实施边界

- 先做 T6.0：对照真实仓库检查现有模型、接口、测试和数据字段，再冻结兼容的 S6 Schema。若设计与代码不符，报告差异和最小兼容方案，不私自更改已批准决策。
- 保留 **一阶段一名主负责人李子坤**；三人可协作，拆任务不等于多 TASK / 多 PR，阶段内提交清晰的中文 `feat：` / `fix：` / `docs：` / `test：`。
- S6 只新增证据约束候选生成、L0/L1/L2、一次修订、确定性更新、阶段检查点与原子快照发布，不开发逐候选 ALFWorld 配对验证。
- 默认 S5 五条人工种子、可选空库；历史 Top-5 经验、按任务实例去重；每任务最多 1 份逻辑提案，合并由单个 REVISE+RETIRE 原子操作实现。
- Naive 与 Quality-Gated 共用候选生成、检索、L0、版本、更新和发布；仅 Gated 多 L1/L2 质量评审。
- **同一 LLM 双角色不等于独立验证。** Generator/Reviewer 分别使用独立请求上下文和 Prompt/模型配置；Reviewer 必须重读可信证据。保留未来替换 Reviewer 的接口，不强制引入更强模型；见 [`S6_REVIEWER_CALIBRATION.md`](S6_REVIEWER_CALIBRATION.md)。
- 所有离线验证使用 Mock，确保真实 DeepSeek API 请求为 0。未经新授权不得复用 S4 的付费调用许可。
- 设计文件、人工 Golden Cases 和历史 Mock/oracle 记录不得表述为真实模型效果证据；准备 Golden Cases 校准表时必须分离“离线流程验证”与“需要单独授权的真实 Reviewer 判断评估”，不得默默发起 API 请求。

## 建议的最小迭代顺序

| 迭代 | 工作 | 首要离线验收 |
|---|---|---|
| 0 | T6.0 公共契约审计 | S4/S5 回归、真实接口字段映射 |
| 1 | T6.1–T6.2 初始化/历史检索 | Active 过滤、实例去重、快照隔离 |
| 2 | T6.3 候选/L0 | 四操作与复合提案 Mock、来源与版本负例 |
| 3 | T6.4 Gate | 五维决策表、一次修订、UNVERIFIED、Naive 跳过 L1/L2、Reviewer 独立请求上下文 |
| 4 | T6.5 更新器 | 不可变版本、提交幂等、原子合并、崩溃窗口 |
| 5 | T6.6–T6.7 编排/恢复 | 连续任务、12 次硬预算、分类熔断、检查点 |
| 6 | T6.8 离线验收 | Golden Cases 的离线流程断言、校准模板、故障注入、完整闭环、真实 API 0 |

迭代 0–5 已于 2026-11-18 提交实现；迭代 6 的 Golden Cases 人工确认与 PR 创建已于 2026-11-25 完成。2026-11-30 对 PR #3 独立审查并修复恢复、证据和预算边界，详见 [审查记录](reviews/S6-PR3-REVIEW-2026-11-30.md)；TASK 仍为 In Review，未合并、未标记 Done。

接手时同时阅读 [D029/D030](DECISIONS.md#d029pr-3-恢复与证据链兼容修复2026-11-30) 与 [会话预算接口](modules/api_budget.md)。已有离线调用保持兼容；提供历史索引的手工 `ProposalContext` 调用必须同时提供所选 Experience/TaskRun 正文。真实入口需要单独授权并配置 `global_api_budget`，不得仅打开 `allow_paid_api`。

## 完成一项子任务时必须记录

- 变更文件、模块公共接口/Schema 版本；代码提交及其中文说明。
- 实际运行的测试命令、通过/失败/跳过的数量和诊断结果。
- 数据与引用来源、请求次数和预算状态；未验证的部分明确标注。
- 若涉及共同 Schema、Agent Loop 或 S5 快照兼容性，先获取阶段负责人审查意见。

## 原始压缩包的范围说明（历史）

原始 ZIP 只包含 `docs/` 文档目录；包生成时根目录 `AGENTS.md`、源码、测试和配置未打包，也**没有**进行代码修改、测试运行、Git push 或 PR 操作。`docs/modules/` 的八份 S5 文档采用此前保留的原始文件，未对其声称的已实现 API 作任何 S6 代码变更。本次发布在该包基础上同步已核实的状态并补充审计记录，文件清单见 [发布核对记录](reviews/S6-DOCS-PUBLISH-2026-11-16.md)。
