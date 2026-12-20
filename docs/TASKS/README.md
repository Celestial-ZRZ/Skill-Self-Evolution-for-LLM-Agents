# TASKS — 阶段任务总表

> **本目录是项目唯一正式任务安排来源，无须使用 GitHub Issues。** 项目负责人创建、分配、批准和验收任务。请先阅读仓库根目录 `AGENTS.md` 和 `docs/TEAM_WORKFLOW.md`。
>
> S0–S3 的验收历史以 `PROGRESS.md` 和原 TASK 001 为准。

TASK 005 的[门控扩样记录](../reviews/S7-GATE-EXPANSION-RESULT-2026-12-20.md)与[证据索引](../reviews/data/README.md)供审查，阶段状态见下表。

## 任务列表

| TASK | 对应阶段 | 文件 | 状态 | 主负责人 | 推荐分支 | 前置条件 |
|---|---|---|---|---|---|---|
| 001 | S0–S3 环境初始化 | [历史验收记录](../PROGRESS.md)（原文见下） | Done（依据历史验收记录） | 历史未指定 | 历史分支不强制追溯 | 无 |
| 002 | S4 无 Skill Agent Loop | [002-S4-AGENT-LOOP.md](002-S4-AGENT-LOOP.md) | Done | 赵睿哲 | `feat/s4-agent-loop` | 001 已验收 |
| 003 | S5 Experience 与静态 Skill | [003-S5-STATIC-SKILL.md](003-S5-STATIC-SKILL.md) | Done（PR #1，`0d8d50c`） | 蒋豪 | `feat/s5-static-skill` | 002 合并验收 |
| 004 | S6 动态 Skill 自进化（新版设计已确认） | [004-S6-SKILL-EVOLUTION.md](004-S6-SKILL-EVOLUTION.md) | In Review（PR #3，Reviewer 赵睿哲） | 李子坤 | `feat/s6-skill-evolution` | 003 合并验收；公共接口基线已核对 |
| 005 | S7 实验与分析（三组基础 + 质量门控对比） | [005-S7-EXPERIMENTS.md](005-S7-EXPERIMENTS.md) | Draft | 待指定 | `feat/s7-experiments` | 004 合并验收；任务池与真实 API 预算获批 |

- `001` 已用于已完成的 S0–S3 环境初始化，故 S4 自 `002` 开始；保留历史编号，不重排。
- TASK 003 于 2026-11-09 完成 R1–R8 修复审查及 139 项离线回归，随后用户确认 S5 已合并；2026-11-16 刷新远端核实 [PR #1](https://github.com/Celestial-ZRZ/Skill-Self-Evolution-for-LLM-Agents/pull/1) 合并提交为 `0d8d50c73eea55c84af01157dc3dcdea90cb8b32`。历史审查见 [S5 记录](../reviews/S5-2026-11-09.md#7-后续修复记录)。
- S7 已有 TASK 005 和[课程实验结果](../reviews/S7-COURSE-RESULT-2026-12-15.md)。本轮四组运行已结束，负责人和阶段状态仍待项目负责人确认。S8 继续参见[路线图](../ROADMAP.md)。
- `001` 原文与开发验收记录按规范应保留。当前工作树中原文已缺失，本次未删除或重建；可用 `git show 26f1ab9:docs/TASKS/001-ENVIRONMENT-BOOTSTRAP.md` 查阅原文，验收记录保存在 `PROGRESS.md`。
- TASK 002 已按负责人明确指示验收、直接合并 main 并标记 Done，交付方式见其第 8 节。TASK 003 已合并；TASK 004 于 2026-11-16 由 Ready 更新为 **In Progress**，2026-11-25 进入 **In Review**（PR #3，Reviewer 赵睿哲），分支 `feat/s6-skill-evolution` 从 `main@39d93ae` 建立。T6.0 G1 于 2026-11-18 通过，T6.1–T6.7 已完成，T6.8 离线材料完成并于 2026-11-23 补充 5 项针对性回归、在容器内完成 262 项全量复跑（加入校准工具后全量 272 项）；Golden Cases 人工审查已于 2026-11-25 通过，PR #3 已创建（Reviewer 赵睿哲）；门控校准 G07 按 A 处理；S6 先完成 Mock 离线闭环，真实 API 和最终费用预算另行批准。审计与测试基线见 [T6.0 记录](../reviews/S6-T6.0-CONTRACT-AUDIT-2026-11-16.md)，G1 结论见 [G1 清单](../reviews/S6-T6.0-G1-CHECKLIST-2026-11-18.md)，设计见 [S6 实施规格](../S6_IMPLEMENTATION_SPEC.md)，T6.8 验收材料见 [离线验收记录](../reviews/S6-T6.8-OFFLINE-ACCEPTANCE-2026-11-18.md)。

## 状态定义

2026-11-30 PR #3 独立审查修复已通过本地复验：全量 310 项通过，校准 dry-run 5/5，本次真实 API 0；细节见 [审查记录](../reviews/S6-PR3-REVIEW-2026-11-30.md)。TASK 004 继续 In Review，主负责人李子坤不变；合并并经负责人验收后才可更新 Done。

- **Draft**：草拟，不能直接实施。
- **Ready**：项目负责人确认目标、验收标准与负责人，前置条件满足，可以实施。
- **In Progress**：已开始在对应阶段分支开发。
- **Blocked**：存在阻塞，记录原因、责任人和恢复条件。
- **In Review**：已提供全部验收证据并提交 PR，等待评审。
- **Done**：PR 已合并且项目负责人确认验收。

## 谁能修改什么

| 内容 | 主要维护者 |
|---|---|
| 阶段目标、范围、负责人、验收标准与准入状态 | 项目负责人 |
| 具体实现方案、子任务执行记录、测试与 Commit Hash | 阶段负责人及 Coding Agent |
| `In Review` 的实现交付证据 | 阶段负责人 |
| PR 评审结论及最终 `Done` | 项目负责人（经团队审查） |

未获批准，不得修改验收要求来匹配已写出的代码。重大技术或实验设计变化同时记录到 `docs/DECISIONS.md`。

## 阶段操作流程

1. 项目负责人提前确认 TASK 范围、负责人、依赖与验收条件，将 `Draft` 更新为 `Ready`。
2. 阶段负责人从最新 `main` 新建一个阶段功能分支，任务变为 `In Progress`。
3. 按子任务验证、更新 TASK 和受影响公共文档，创建多个小而清晰的本地 Commit。
4. 阶段满足验收后改为 `In Review`，由开发者在明确授权下 Push、提交 PR。
5. 非主要实现者审查，负责人验收 PR 并合并。同步记录 PR 与最终版本，再改为 `Done`。
6. 下一阶段在最新 `main` 新建分支接力；无需长期保留上一阶段功能分支。

## TASK 文件模板

新建阶段任务时可复制 [_TEMPLATE.md](_TEMPLATE.md)。小型修复不必新增 TASK 文件；可以直接在所属阶段中记录并提交。
