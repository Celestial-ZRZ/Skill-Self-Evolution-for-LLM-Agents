# Skill-Self-Evolution-for-LLM-Agents

面向 LLM Agent 的 Skill 自进化课程项目：记录执行经验，提取并维护可复用 Skill，在后续任务中检索与使用，再通过受控实验验证效果。

## 项目当前阶段

S4 无 Skill Agent Loop 与执行日志已验收并合并 main，TASK 002 为 Done。33 项离线测试通过，DeepSeek 在一个训练关卡上完成了真实多步执行。阶段记录见 [TASK 002](docs/TASKS/002-S4-AGENT-LOOP.md)。

S5 的 Experience、Skill 快照、确定性检索、静态注入与证据归档已在 `feat/s5-static-skill` 实现，TASK 003 为 **In Review（负责人审核通过，待 PR 合并）**。2026-11-09 已修复审查发现的 R1–R8，139 项测试全部通过，并完成真实 train 关卡的离线 Mock/oracle 复验；使用者确认审核通过并授权推送，修复已推送至功能分支。功能和调用方式见 [S5 交接单](docs/HANDOFF-S5.md)，验证与提交见 [审查记录](docs/reviews/S5-2026-11-09.md#7-后续修复记录)。合并后才标记 Done；S6 仍为 Draft，已确认先 Mock 开发、真实预算另行批准。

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
