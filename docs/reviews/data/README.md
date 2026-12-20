# 质量门控原始证据与分析产物

## 原始证据

- 扩样 R1、R2 分别见 [`logs/s7-gate-expansion-r1/`](../../../logs/s7-gate-expansion-r1/) 和 [`logs/s7-gate-expansion-r2/`](../../../logs/s7-gate-expansion-r2/)。每轮 168 条 `run.jsonl`（72 条学习、96 条首评），两轮共 336 条。各组的 `evaluation.json`、`result.json`、评估快照与轮次 `experiment.json`、`summary.json` 均已入库。
- 两轮 `_runtime/s7-budget/` 共 4,116 对预留/用量记录；两份学习目录 [R1](../../../data/s7-gate-expansion-r1/sessions/) / [R2](../../../data/s7-gate-expansion-r2/sessions/) 含提案、评审、版本、检查点与最终记录。四次继续前的检查点及前缀摘要随各轮 `C2/` 归档。另附 [7 段执行控制台](expansion-console/)，为捕获时脱敏、仅规范换行与行尾空白的诊断副本；成绩以结构化日志为准。
- [课程轮次](../../../logs/s7-course-r1/)首评、学习、技术补跑分别 240、96、1 条，各历史轮次仍在 [`logs/`](../../../logs/)。按本分支的本地归档核对，共 1,717 条 S7 原始 `run.jsonl`，全部受 Git 跟踪。
- 不提交凭据、本地启用付费的配置副本、运行锁、缓存或完整第三方 ALFWorld 数据集。已冻结的任务池、环境依赖和 [240 份扩样输入文件校验值](../S7-GATE-EXPANSION-FILES.tsv)提供运行复现入口。不需要 ALFWorld 数据集或真实 API 即可从 `run.jsonl` 复算报告。

## 分析快照

| 数据文件 | 用途与报告 | 离线复算命令（仓库根目录） |
|---|---|---|
| [s7-course-analysis.json](s7-course-analysis.json) | 课程四组、按类型与同关配对，见[课程报告](../S7-COURSE-GATE-ANALYSIS-2026-12-19.md) | `python scripts/analyze_s7_course.py` |
| [s7-history-through-expansion.json](s7-history-through-expansion.json) | 所有可配对历史归档，包含两轮扩样；[历史正文](../S7-GATE-HISTORY-ANALYSIS-2026-12-19.md)按扩样前的轮次单独汇报 | `python scripts/analyze_s7_history.py` |
| [s7-expansion-analysis.json](s7-expansion-analysis.json) | 扩样两轮的逐关步数、耗时、阶段、Token、配对及学习角色，见[实测报告](../S7-GATE-EXPANSION-RESULT-2026-12-20.md) | `python scripts/analyze_s7_expansion.py` |

三个 JSON 是分析脚本的标准输出快照，不是改写后的原始记录。比较两个版本时请保留原分轮分母，勿把不同门控配置、技术补跑或重复任务拼成独立观测。
