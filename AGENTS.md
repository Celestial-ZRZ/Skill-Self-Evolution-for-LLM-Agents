# AGENTS.md — AI 编程 Agent 通用开发规范

> 适用于所有在本仓库工作的 AI 编程 Agent（包括 Codex、DeepSeek Harness 及其他工具）和自动化开发流程。**不是某个工具的专属提示词。**
>
> 本文件优先约束执行行为；具体阶段任务见 `docs/TASKS/`，当前项目状态以 `docs/PROGRESS.md` 为准。

## 1. 开始任何任务前

1. 读取 `README.md`、`docs/PROGRESS.md`、`docs/ROADMAP.md`、`docs/DECISIONS.md`。
2. 按任务范围读取 `docs/ARCHITECTURE.md`、`docs/ENVIRONMENT.md`、`docs/EXPERIMENT_PLAN.md` 和 `docs/TASKS/` 中对应任务文件。
3. 检查 `git status --short`、`git branch --show-current`，若有提交历史再查看 `git log -5 --oneline`。首次提交前 `git log` 报错是正常情况。
4. 检查现有文件、依赖和用户未提交修改；不要假设仓库为空或系统软件已经安装。
5. 仅处理当前已授权的阶段任务；遇到超出任务范围的工作，应先说明，不得擅自扩大改动。

## 2. 重要权限边界

### 可以在当前授权任务范围内执行

- 修改仓库中的代码、配置和文档。
- 在不影响其他项目的前提下执行项目级测试和构建。
- 创建项目专用的 Dockerfile、Compose 配置和容器内依赖。
- 根据规定更新文档并完成**本地**阶段性 Git Commit。

### 必须先征得使用者明确批准

- 安装、卸载或升级 Windows、WSL、Docker Desktop 等**宿主机软件**。
- 修改系统环境变量、注册表、服务、Windows 功能、WSL 发行版配置或 Docker Desktop 全局设置。
- 修改或移动宿主机的虚拟磁盘、系统目录或其他项目数据。
- 运行 `docker system prune`、删除 Docker volume/镜像（除非明确指定且经确认）。
- 执行破坏性 Git 操作，如删除 `.git`、`git reset --hard`、`git clean -fd`、改写历史、强制推送。
- Push 到 GitHub、修改远程仓库设置或创建远程仓库（须有明确授权）。
- 进行对外付费 API 调用、下载大型数据或其他可能产生明显费用/流量的动作（应先说明规模与成本）。

**禁止**未经批准就为了“修复环境”执行系统级安装、卸载、清理。若宿主机缺少 Docker Desktop，应报告安装前置条件并暂停相关步骤，让使用者自行处理。

## 3. 项目技术边界

- 项目：Skill-Self-Evolution-for-LLM-Agents。
- 第一阶段环境：ALFWorld **Text-only**；不安装或配置视觉模式，除非任务明确要求。
- Agent：自行实现轻量 Agent Loop，不以 Codex、DeepSeek Harness 本身替代实验 Agent。
- LLM：先以 DeepSeek API 为候选；运行前确认官方当前模型 ID 与能力，配置化切换。
- Python：优先尝试 3.11，但必须以实测 ALFWorld/TextWorld 兼容性为准。
- Skill：先以 JSON/JSONL 构建可追踪的经验和技能库；不要提前引入复杂数据库。
- 先完成无 Skill 基线，再逐步实现经验记录、静态 Skill、动态 Skill 和对比实验。
- Skill 核心不得直接依赖 ALFWorld 的内部类型；通过环境适配器和明确的数据结构交互。

## 4. 路径可移植性

- **不得把任何成员的本地绝对路径写进仓库内的源码、文档或共享配置。**
- 仓库内路径使用相对路径。执行命令前以当前 Git 仓库根目录为工作目录。
- Docker Compose 优先使用 `.:/workspace` 挂载当前仓库，不要写死宿主机盘符或用户名。
- `/workspace` 是容器内部统一路径，允许使用；它不是某位成员的个人路径。
- 本地私有路径若确实必需，通过环境变量或忽略的本机配置传入；`.env.example` 仅提供无密钥的示例。
- 不同开发者本地克隆位置、IDE 和 AI 工具均可不同。

## 5. 代码和实验要求

- 模块职责清晰：Environment Adapter / Agent Loop / LLM Client / Experience Logger / Skill Library / Evolution / Experiment Runner。
- 模型、温度、提示词版本、最大步骤、随机种子、检索参数等重要实验配置要可记录、可复现。
- 禁止伪造环境成功结果、测试报告或日志。
- 实验需区分无 Skill、静态 Skill、动态 Skill；必须隔离最终测试集，避免测试集经验泄漏。
- 新增功能须有相应测试或最小可复现验证；失败与未执行项要明确记录。
- API Key、Token、密码不可写入源码、镜像、日志或 Git。

## 6. 阶段性开发与 Git 提交（必须遵守）

每完成一个**可验收**的阶段：

1. 运行对应测试并记录输出与结果。
2. 更新 `docs/PROGRESS.md`，并按需更新 `README.md`、`ARCHITECTURE.md`、`DECISIONS.md`、`ROADMAP.md`、`ENVIRONMENT.md`。
3. 检查 `git diff`、`git status` 和本次变更范围。
4. **明确列出需暂存的文件**，不要无脑把其他成员修改一起提交。
5. 执行 `git diff --cached --check`，检查是否意外包含密钥、数据集、缓存。
6. 创建本地 Commit，记录 Hash，并在最终交接报告中写明。

Commit Message 使用中文、**全角冒号**，格式：`类型：具体修改内容`。

- `feat：实现 ALFWorld 文本环境适配`
- `fix：修复容器启动错误`
- `docs：完善团队协作规范`
- `test：添加环境冒烟测试`
- `refactor：抽象任务环境接口`
- `chore：初始化仓库配置`

未通过验收的阶段不得标注“已完成”。若失败是客观阻塞，记录原因和已执行命令；是否提交有限的诊断/文档修改取决于任务范围。

## 7. 文档与状态来源

- `README.md`：入口、安装和运行说明。
- `docs/PROGRESS.md`：当前真实状态、最近提交、验证结果、阻塞项。
- `docs/ROADMAP.md`：阶段目标与验收条件。
- `docs/DECISIONS.md`：重要决策、理由、待验证项。
- `docs/ARCHITECTURE.md`：逻辑模块和接口边界。
- `docs/ENVIRONMENT.md`：统一环境与复现步骤。
- `docs/EXPERIMENT_PLAN.md`：实验设计与指标。
- `docs/TEAM_WORKFLOW.md`：跨开发者协作流程。
- `docs/PROJECT_REQUIREMENTS.md`：课程要求对照。
- `docs/TASKS/`：单次或阶段性交接任务。

不要把计划中的代码、未运行的测试或未创建的 Commit 写成已完成。
