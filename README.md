# Skill-Self-Evolution-for-LLM-Agents

面向 LLM Agent 的 Skill 自进化课程项目：记录执行经验，提取并维护可复用 Skill，在后续任务中检索与使用，再通过受控实验验证效果。

## 项目当前阶段

项目 Docker / Python 环境已验收，可从仓库根目录运行以下命令。当前进度见 [`docs/PROGRESS.md`](docs/PROGRESS.md)。

```sh
docker compose build
docker compose run --rm app python --version
```

## 已选定的第一阶段方案

| 项目 | 方案 | 备注 |
|---|---|---|
| 任务环境 | ALFWorld Text-only | 官方文本任务环境，待安装验证 |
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
- **当前第一项任务**：[`docs/TASKS/001-ENVIRONMENT-BOOTSTRAP.md`](docs/TASKS/001-ENVIRONMENT-BOOTSTRAP.md)。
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
tests/          环境验收与测试
experiments/    实验定义
data/           本地数据，内容由 Git 忽略
docs/           任务说明、设计和验证记录
```

## 后续开发

按 `docs/TASKS/001-ENVIRONMENT-BOOTSTRAP.md` 分段验收项目目录、Docker/Python 和 ALFWorld 文本环境。

## 官方资料

- ALFWorld：https://github.com/alfworld/alfworld
- Docker Desktop Windows 安装：https://docs.docker.com/desktop/setup/install/windows-install/
- DeepSeek API 文档：https://api-docs.deepseek.com/
