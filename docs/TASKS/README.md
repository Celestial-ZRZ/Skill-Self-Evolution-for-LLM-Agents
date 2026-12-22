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
| 004 | S6 动态 Skill 自进化 | [004-S6-SKILL-EVOLUTION.md](004-S6-SKILL-EVOLUTION.md) | Done（PR #3，`2d167ea`） | 李子珅 | `feat/s6-skill-evolution`（已清理） | 003 合并验收；公共接口基线已核对 |
| 005 | S7 实验与分析 | [005-S7-EXPERIMENTS.md](005-S7-EXPERIMENTS.md) | Done（审查人赵睿哲） | 蒋豪 | `feat/s7-experiments`（已清理） | TASK 004 已完成，S7 合并版本 `9cb528b` |
| 006 | S8 报告与答辩 | [006-S8-REPORTS.md](006-S8-REPORTS.md) | In Progress | 赵睿哲 | `codex/s8-reports` | [S8 材料](../../reports/s8/README.md)待团队复核 |

- `001` 已用于已完成的 S0–S3 环境初始化，故 S4 自 `002` 开始；保留历史编号，不重排。
- TASK 003 于 2026-11-09 完成 R1–R8 修复审查及 139 项离线回归，随后用户确认 S5 已合并；2026-11-16 刷新远端核实 [PR #1](https://github.com/Celestial-ZRZ/Skill-Self-Evolution-for-LLM-Agents/pull/1) 合并提交为 `0d8d50c73eea55c84af01157dc3dcdea90cb8b32`。历史审查见 [S5 记录](../reviews/S5-2026-11-09.md#7-后续修复记录)。
- 2026-12-20 负责人确认 S7 验收通过。见[课程四组](../reviews/S7-COURSE-RESULT-2026-12-15.md)、[门控扩样](../reviews/S7-GATE-EXPANSION-RESULT-2026-12-20.md)和[Top-k](../reviews/S7-TOPK-V1-RESULT-2026-12-20.md)。
- `001` 原文与开发验收记录按规范应保留。当前工作树中原文已缺失，本次未删除或重建；可用 `git show 26f1ab9:docs/TASKS/001-ENVIRONMENT-BOOTSTRAP.md` 查阅原文，验收记录保存在 `PROGRESS.md`。
- TASK 002、003、004 均已合并验收。TASK 004 于 2026-11-16 开工、2026-11-25 进入 In Review，2026-11-30 经审查修复、Approve 和负责人手动合并后为 **Done**；最终修复 `e023e7d`，合并 `2d167ea`，310 项离线测试通过。主负责人李子珅不变；阶段分支已清理。设计见 [S6 实施规格](../S6_IMPLEMENTATION_SPEC.md)，审查见 [复验记录](../reviews/S6-PR3-REVIEW-2026-11-30.md)，最终交接见 [收尾记录](../reviews/S6-MERGE-CLOSEOUT-2026-11-30.md)。

## 状态定义

TASK 004 / T6.8 的 Done 仅覆盖 S6 交付，后续开发和付费实验须独立授权。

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
