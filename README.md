# Skill-Self-Evolution-for-LLM-Agents

面向 LLM Agent 的 Skill 自进化课程项目：记录执行经验，提取并维护可复用 Skill，在后续任务中检索与使用，再通过受控实验验证效果。

## 项目当前阶段

**初始文档模板 / 尚未完成宿主机和容器环境验收。** 这份仓库文件包不代表 Docker、ALFWorld 或 Agent Loop 已经安装或实现。最新状态见 [`docs/PROGRESS.md`](docs/PROGRESS.md)。

## 已选定的第一阶段方案

| 项目 | 方案 | 备注 |
|---|---|---|
| 任务环境 | ALFWorld Text-only | 官方文本任务环境，待安装验证 |
| 开发语言 | Python | 目标版本 3.11，兼容性需实测 |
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

## 全新仓库的第一次本地提交

只在**确认当前目录确实不是 Git 仓库**时运行 `git init -b main`。如已经存在 `.git`，**不要删除或重新初始化**，先检查 `git status` 与 `git log`。

在仓库根目录（各成员自行选择本地克隆位置）运行：

```powershell
# 仅当此前未初始化过 Git 时执行
# git init -b main

git status
git add .gitattributes .editorconfig .gitignore .env.example AGENTS.md README.md docs/
git diff --cached --check
git diff --cached --stat
git commit -m "chore：初始化项目文档与协作规范"
git status
```

如 `git commit` 提示未配置 Git 用户名/邮箱，应由使用者按自己的账号配置，Agent 不得伪造身份。**不自动 Push**。

## 后续开发

等使用者自己安装好 Docker Desktop 后，交给任何一位 Coding Agent 按 `docs/TASKS/001-ENVIRONMENT-BOOTSTRAP.md` 逐步完成项目级环境配置。只有在实际完成并验证后，才把可运行命令、依赖锁定和安装记录补充到此处。

## 官方资料

- ALFWorld：https://github.com/alfworld/alfworld
- Docker Desktop Windows 安装：https://docs.docker.com/desktop/setup/install/windows-install/
- DeepSeek API 文档：https://api-docs.deepseek.com/
