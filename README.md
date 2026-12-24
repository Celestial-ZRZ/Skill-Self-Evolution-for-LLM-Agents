# Skill-Self-Evolution-for-LLM-Agents

面向 LLM Agent 的 Skill 自进化课程项目：记录执行经验，提取并维护可复用 Skill，在后续任务中检索与使用，再通过受控实验验证效果。

## 项目当前阶段

[S8 结项材料](reports/s8/README.md)由赵睿哲牵头，[TASK 006](docs/TASKS/006-S8-REPORTS.md) 进行中。可直接查看[系统演示视频](reports/s8/video/alfworld-skill-evolution.mp4)、[技术创新报告](reports/s8/技术创新报告.md)、[实验结果与原因分析](reports/s8/实验结果与原因分析.md)、[结项答辩 PPT 大纲](reports/s8/结项答辩PPT大纲.md)、[论文图集](reports/s8/figures/paper/figures.pdf)、[答辩图](reports/s8/figures/)与[逐关数据](reports/s8/data/first-evaluations.csv)。

课程代码交付请先读[演示操作说明](docs/submission/README.md)、[依赖环境说明](docs/submission/依赖环境说明.md)和[开源引用与创新点说明](docs/submission/开源引用与创新点说明.md)。在 `src/skillevo/` 搜索 `本项目创新点` 可从编号定位实现。两关交互数据随课程交付目录提供，Git 仓库仅跟踪任务池清单和实验归档。

[S7 实验](docs/TASKS/005-S7-EXPERIMENTS.md)于 2026-12-20 合并，12 月 21 日登记验收通过，主线版本 `9cb528b`。合并后禁网回归 488 项通过。

[S7 扩样实测](docs/reviews/S7-GATE-EXPANSION-RESULT-2026-12-20.md)已完成两轮 `deepseek-flash` 对照：C1/C2 首评为 32/48 对 29/48、28/48 对 29/48。两轮 C2 冻结评估用量较低，但计入学习后总用量较高。

[S7 课程报告：质量门控的六类任务配对分析](docs/reviews/S7-COURSE-GATE-ANALYSIS-2026-12-19.md)已归档。仅 L0 与加门控的动态组正式首评均为 37/60。另有[历史门控综合分析](docs/reviews/S7-GATE-HISTORY-ANALYSIS-2026-12-19.md)，将实际完成 L2 评审的试跑逐轮纳入，分开报告成功率、步数、执行 Token 与学习成本。S7 仍待项目审查，详见[项目进度](docs/PROGRESS.md)。

此前 S7 本地修复了 L1 历史 Skill 版本的取证错误。原始会话回审定位了 Reviewer 已指出风险后仍放行的案例，也查到历史注入事实未被识别的案例。全量 413 项禁网测试通过，真实 API 请求为 0。详见 [L1 修复与回审](docs/reviews/S7-L1-RECHECK-2026-12-12.md)、[项目进度](docs/PROGRESS.md)与 [S7 运行说明](docs/S7_RUN_REPRODUCIBILITY.md)。

S4 无 Skill Agent Loop 与执行日志已验收并合并 main，TASK 002 为 Done。33 项离线测试通过，DeepSeek 在一个训练关卡上完成了真实多步执行。阶段记录见 [TASK 002](docs/TASKS/002-S4-AGENT-LOOP.md)。

S5 的 Experience、Skill 快照、确定性检索、静态注入与证据归档已实现，TASK 003 为 **Done**，PR #1 合并提交 `0d8d50c`。功能和调用方式见 [S5 交接单](docs/HANDOFF-S5.md)，历史验证见 [审查记录](docs/reviews/S5-2026-11-09.md#7-后续修复记录)。

S6 动态 Skill 自进化与混合质量门控已完成离线交付、审查和合并，TASK 004 为 **Done**（2026-11-30），主负责人李子珅。PR #3 合并提交 `2d167ea`，包含最终修复 `e023e7d`；历史开发分支已清理。功能、接口与验收见 [TASK 004](docs/TASKS/004-S6-SKILL-EVOLUTION.md)、[实施规格](docs/S6_IMPLEMENTATION_SPEC.md) 和 [合并收尾记录](docs/reviews/S6-MERGE-CLOSEOUT-2026-11-30.md)。

最终审查版本禁网全量 **310 项通过，0 失败/跳过**，校准 dry-run 5/5，真实 API 0；合并提交与该测试版本的完整 Git tree 相同。此前真实 Reviewer 小规模校准另行记录，不能据此宣称真实多任务效果已验证。后续实验按各轮独立授权执行。

ALFWorld Text-only 已在 Linux x86_64 容器中跑通。以下命令从仓库根目录构建镜像、准备一个官方训练关卡，并验证环境反馈。当前进度见 [`docs/PROGRESS.md`](docs/PROGRESS.md)。

```sh
docker compose build
docker compose run --rm app python scripts/fetch_alfworld_smoke.py
docker compose run --rm app python -m unittest discover -s tests -v
```

已有 S3 镜像和训练样本时，可直接在禁网容器内运行 S4。默认 Mock 每步从当前合法动作中选第一项，最多 4 步。命令打印运行 ID、结果和本地 JSONL 路径。

```sh
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m unittest discover -s tests -v
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m skillevo.baseline
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m skillevo.runlog read logs/s4
```

S5 的轨迹读取、上下文类型和日志恢复见[架构第 5 节](docs/ARCHITECTURE.md#5-s4--s5--s6-责任边界)。真实模型的环境变量、调用上限和单关卡验收步骤见[环境说明第 7 节](docs/ENVIRONMENT.md#7-s4-离线运行与真实模型验收)。

S6 另提供**可选**的真实 API 门控校准工具（加法，不改变 T6.8 Done/交付条件，不改变 S7 计划）。默认 dry-run，不调用真实 API；真实调用需项目负责人授权、`--allow-paid-api` 和 `DEEPSEEK_API_KEY`。说明见 [GATE_CALIBRATION.md](docs/GATE_CALIBRATION.md)，预注册见 [校准预注册](docs/reviews/S6-GATE-CALIBRATION-PREREG-2026-11-23.md)。2026-11-23 已完成三轮试点（12 次请求）；G07 按 A 处理，见 [校准结果](docs/reviews/S6-GATE-CALIBRATION-RESULT-2026-11-23.md)。

```sh
docker compose run --rm -T app python scripts/run_s6_gate_calibration.py --dry-run
```

## 已选定的第一阶段方案

| 项目 | 方案 | 备注 |
|---|---|---|
| 任务环境 | ALFWorld 0.4.2 / TextWorld 1.7.0 | 一个官方训练关卡通过 reset、step 和成功终止验证 |
| 开发语言 | Python 3.11.18 | Linux 容器实测 |
| Agent | 自行实现轻量 Agent Loop | 便于控制执行轨迹和对照实验 |
| LLM | DeepSeek API（候选） | 具体模型 ID 在接入前确认并配置化 |
| 运行环境 | Docker Desktop + WSL2/Linux 容器（Windows 团队成员） | Docker Desktop 由使用者自行安装 |
| 数据格式 | JSON / JSONL（初版） | 经验、Skill 和日志 |
| 协作方式 | GitHub + Git | 开发工具和本地克隆路径无需统一 |

## 课程核心交付

- 完整流程：任务执行 → 经验记录 → Skill 提取 → Skill 检索 → Skill 更新。
- 至少一项**明确的 Skill 自进化改进机制**。
- 无 Skill、静态 Skill、动态 Skill 三组基础实验。
- 至少一个可控因素的额外对比实验，含统计、日志与现象分析。
- 中期与期末所需方案/报告和系统演示；开源引用与创新点需标注。

详见 [`docs/PROJECT_REQUIREMENTS.md`](docs/PROJECT_REQUIREMENTS.md)。

## 协作入口

- **所有编程 Agent**：先读 [`AGENTS.md`](AGENTS.md)。
- **环境初始化历史**：[`docs/PROGRESS.md`](docs/PROGRESS.md)。TASK 001 原文当前未在工作树中，可通过 `git show 26f1ab9:docs/TASKS/001-ENVIRONMENT-BOOTSTRAP.md` 查阅；环境复现见下方 `ENVIRONMENT.md`。
- 技术设计：[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)。
- 阶段路线：[`docs/ROADMAP.md`](docs/ROADMAP.md)。
- 已知决策：[`docs/DECISIONS.md`](docs/DECISIONS.md)。
- 环境检查：[`docs/ENVIRONMENT.md`](docs/ENVIRONMENT.md)。
- 进度与测试证据：[`docs/PROGRESS.md`](docs/PROGRESS.md)。
- 实验设计：[`docs/EXPERIMENT_PLAN.md`](docs/EXPERIMENT_PLAN.md)。
- 团队协作：[`docs/TEAM_WORKFLOW.md`](docs/TEAM_WORKFLOW.md)。

## 仓库结构

```text
src/skillevo/   Python 包
configs/        共享配置
scripts/        按需准备冒烟测试数据
tests/          环境验收与测试
experiments/    实验定义
data/           本地数据，内容由 Git 忽略
docs/           任务说明、设计和验证记录
```

## 官方资料

- ALFWorld：https://github.com/alfworld/alfworld
- Docker Desktop Windows 安装：https://docs.docker.com/desktop/setup/install/windows-install/
- DeepSeek API 文档：https://api-docs.deepseek.com/
