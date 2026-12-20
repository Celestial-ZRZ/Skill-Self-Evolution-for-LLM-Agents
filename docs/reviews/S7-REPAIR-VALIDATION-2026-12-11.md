# S7 已确认代码问题修复与原始日志复验

## 范围和版本

使用者明确要求：修复已确认代码问题、拉取已 Push 的原始日志、保持门控方案、不调用真实 API、运行测试、更新文档并仅本地提交。

- 工作分支：`codex/s7-experiment-audit`。上游原始数据：`feat/s7-experiments@bd2ba09`；`543c0cf` 引入的 Top-k 入口一并纳入预算修复。
- 本地原始诊断：`5b4e218`；日志同步：`e2057d5`；排序/Prompt 修复：`cbb1195`；身份/汇总/预算修复：`951e88b`。补跑修复对应本文件所在实现提交，完整 SHA 由 `git log` 和交接报告记录。
- 未 Push、未合并、未批准新实验；TASK 005 正式状态与负责人保留。此记录不代替 S7 验收。

## 已修复的问题

| 审查编号 | 修复行为 | 回归证据 |
|---|---|---|
| C1 同类历史补位 | 按原检索顺序保留最高分与稳定同分项，替换末尾候选 | 高低分、同分、已有同类、零额度等用例 |
| C2 运行身份 | 学习、评估、补跑、Top-k 记录代码/环境版本；清单同时记录源文件和 Prompt 摘要 | CLI 输出 TaskRun、学习/评估一致性、身份漂移拒绝 |
| C3 seed 不生效 | 本次 TaskSpec 应用配置 seed，不修改源 manifest，不改变任务顺序 | 原清单不可变、学习与评估实际 seed |
| C4 汇总覆盖 | 独立组 `result.json`，原子聚合所有已完成组；重复组拒绝 | 分次 A 后 B 两组均保留，原始日志字节不变 |
| C5 Prompt 标签失真 | 版本查表选择正文，保存 SHA-256；v1 恢复 S6 原文，未知版本拒绝 | v1/v9 和 v1/v2 绑定、未知版本请求前拒绝 |
| C6 总预算缺口 | 所有真实动作/生成/评审、A/B/C 评估、补跑与 Top-k 共用父实验预算账本 | Fake 真实角色共享上限、学习后评估、重启、基线后 Top-k、补跑不可重置 |
| C7 补跑不可追踪 | 一次预留、原/新 run ID 与摘要映射、冻结快照、有效汇总及所有尝试用量；支持纯 finalize | 重复补跑、改任务/seed/模型/快照/契约、非技术失败、换目录、原日志修改、中断和幂等拒绝/恢复 |

当前 Generator v9、Reviewer v2 正文，以及 `decide_gate`、`gate_proposal` 与 `bd2ba09` 的 AST 相同；`configs/`、原始 `logs/`、任务池数据均未被本轮修复改动。没有改变 L0/L1/L2、阈值、阻断维度、质量修订或冲突恢复方案。

完整运行身份、旧目录兼容限制和离线命令见 [运行与补跑说明](../S7_RUN_REPRODUCIBILITY.md)。旧实验必须保持只读，不能通过补造代码版本、换当前 Active、合并多次结果或重置预算伪装恢复。

## 原始轨迹重算

使用正式 `TaskRun` Reader 校验 108 条评估/补跑轨迹，以及 72 条学习轨迹。重算不构造客户端，没有请求模型。原始 JSONL 和历史 summary 原样保留。

| 组及统计口径 | 任务/尝试数 | 成功 | 成功率 | 其余终止 |
|---|---:|---:|---:|---|
| C1 原始评估 | 48 | 27 | 56.25% | model_error 1、step_limit 12、invalid_action 8 |
| C2 原始评估 | 48 | 22 | 45.83% | model_error 12、step_limit 11、invalid_action 3 |
| C2 技术失败补跑 | 12 | 5 | 41.67%（补跑子集） | step_limit 4、invalid_action 3 |
| C2 按原任务替换后的有效评估 | 48 | 27 | 56.25% | step_limit 15、invalid_action 6 |

12 条补跑的 TaskSpec、seed、模型、执行配置、代码/环境字段均与对应原始轨迹一致，没有重复任务、无来源任务或替换非技术失败的情况。代码和环境字段一致包含旧日志的 null，**不代表已经恢复出真实历史版本**；原 Skill 快照未提供，也不能由 ID 一致推断已经核对正文。

配对表为双成功 **23**、双失败 **17**、C1 独赢 **4**、C2 独赢 **4**；双侧精确检验 p=1。此结果表示本批次未检出成功率差异，不是等价性证明，也不能据此宣称门控有益或有害。

学习轨迹重算：

| 组 | 学习任务 | success | step_limit | invalid_action | model_error |
|---|---:|---:|---:|---:|---:|
| C1 | 36 | 14 | 7 | 6 | 9 |
| C2 | 36 | 18 | 9 | 8 | 1 |

学习证据因技术故障缺失的程度不同，评估补跑不能修复先前的学习链；C1 的一条评估技术失败仍在原结果中。旧池已经参与方法修改/诊断，也不是从未触及的最终保留集。

C2 评估原始及补跑共 **60 次任务尝试**，已知输入 Token 1,821,703、输出 Token 5,727；**12 次尝试的用量未知**。这是已报告 Token，不是完整计费值；不能把未知费用记成零。本批次缺少学习会话账本，不能补算整场实验的真实总费用。

重算输出位于本地忽略目录 `artifacts/s7-fixes-2026-12-10/raw-reconciliation.json`，包含 12 条映射、108 个原始文件 SHA-256、原始/补跑/有效汇总。该输出 SHA-256 为 `2cef26ada1bf350c513110f61ca7a7c9f5a76f042ff0c373f7d4af4abd12e4e5`；复现使用下面命令，输出路径须尚不存在：

```sh
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python scripts/reconcile_s7.py --source logs/s7-full/C2 --retry logs/s7-full/C2-retry --compare logs/s7-full/C1 --out artifacts/s7-reconciliation.json
```

## 测试及限制

- 同步上游基线：338 项通过（20.717s）。第一阶段定向：97 项通过（0.812s）；第二阶段定向：47 项通过（5.501s）。
- 最终全量：**382 项通过，0 失败、0 跳过，37.614s**，较同步基线新增 **44** 项回归（8 排序/Prompt、16 运行身份/预算、20 补跑）。包含 S3 原生 Text-only 冒烟与既有 S4–S6 契约测试；TextWorld 的已知 ResourceWarning 仍存在。
- 所有测试复用已有镜像，使用 `docker-compose.offline.yml` 禁网；没有安装依赖或调用真实 API。Fake 标注 deepseek 仅测试预算包装，不代表真实模型验证。
- 运行命令：`docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m unittest discover -s tests -q`。测试输出保存在 `artifacts/s7-fixes-2026-12-10/`，原始轨迹未改写。
- 最终文档核对：本阶段变更的 8 份 Markdown 共 82 个本地相对链接有效（文件目标检查，不请求外网）；路径可移植检查和 `git diff --check` 通过。`configs/`、`logs/`、`data/s7/` 对远端原始日志提交无差异。
- 学习 stages、Proposal、GateResult 与原 Skill 快照仍未提供，尚不能独立重算 P0/P1、五维评审次数、D2 分母或质量变化。历史报告的结论限制继续适用。
- 完整补跑日志存在时可以纯 finalize；不完整批次保留已耗预算并停止，需要人工检查。此修复不提供自动重做学习链或任意次数重试。
- 新门控比较方案、未触及保留集、重复次数、正式负责人及真实 API 预算仍需项目负责人确认。本轮没有调整这些事项，也没有为了提高成功率重跑真实实验。
