# TASK 001 — 跨开发者环境初始化

**适用执行者：任意 Coding Agent（Codex、DeepSeek Harness 等）。**

状态：2026-11-05 已验收。范围为仓库内的项目级配置与验证。复现步骤见 [环境说明](../ENVIRONMENT.md)，实际输出见 [阶段记录](../PROGRESS.md)。

| 验收项 | 本地提交 | 实测结果 |
|---|---|---|
| S1 宿主机 | `2594745` | WSL2 / Docker Desktop 启动离线 Linux 容器 |
| T1 项目结构 | `7d1d10f` | Python 包导入、Git 忽略规则、LF 属性通过 |
| T2 项目容器 | `6a9e14b` | Compose 构建、挂载、Python 3.11.18 启动通过 |
| T3 文本任务 | `3179556` | 一个真实训练关卡，成功与限步终止两个用例均通过 |

## 1. 任务背景

- 项目名：Skill-Self-Evolution-for-LLM-Agents。
- 当前工作目录：**执行者打开的当前 Git 仓库根目录**，不得硬编码某位成员的 Windows 盘符或 Linux HOME 路径。
- 第一阶段目标：Python + ALFWorld Text-only + 自研 Agent Loop 的开发基础设施。
- Docker Desktop / WSL2 由使用者自行安装。若未安装/运行，报告并等待使用者处理，不得代装。

## 2. 开始前（只读检查）

1. 先读 `AGENTS.md`、`README.md`、`docs/PROGRESS.md`、`docs/DECISIONS.md`、`docs/ENVIRONMENT.md`。
2. 检查 `git status --short`、`git branch --show-current` 和现有提交历史，禁止覆盖未提交修改。
3. 检查现有目录、已有 Docker/依赖文件及是否存在未跟踪文件。
4. 检查 `docker --version`、`docker compose version`、`docker info` 和 Python 版本。
5. 如需要用户安装 Docker Desktop，报告现状和官方文档，**在这里停止**；不要擅自操作。

## 3. 分段任务与独立提交

### T1：项目结构与版本控制配置

- 在不覆盖现有文件的前提下建立 `src/skillevo/`、`configs/`、`tests/`、`experiments/`、`data/` 等合理目录。
- 核实 `.gitignore` 和 `.gitattributes`，确保密钥、数据、缓存不入仓库。
- 更新 `docs/PROGRESS.md`、README 中的实际文件结构。
- 验收：目录清晰，Git diff 无意外文件，文档同步。
- 推荐 Commit：`chore：建立项目目录与基础配置`。

### T2：Docker / Python 环境

- 先查官方 ALFWorld/TextWorld 支持的 Python/依赖范围。
- 创建 `Dockerfile`、`docker-compose.yml`、`.dockerignore`、依赖约束或锁定文件。
- 优先 Python 3.11，但不应牺牲兼容性；若变更，记录原因。
- Compose 挂载当前仓库为容器 `/workspace`；ALFWorld 数据持久化且不提交到 Git。
- 不在镜像中保存真实 API Key，不写死宿主机路径。
- 验收：`docker compose build`、容器 Python 版本检查成功；从仓库根目录可运行。
- 更新 `docs/ENVIRONMENT.md`、`docs/DECISIONS.md`、`docs/PROGRESS.md`。
- 推荐 Commit：`feat：配置可复现的 Docker 开发环境`。

### T3：ALFWorld 文本模式验证

- 安装纯文本需要的 ALFWorld 与兼容依赖（无需视觉组件）。
- 下载任务文件前说明数据量、存储位置和来源；如可能占用较多资源，先取得用户同意。
- 增加最小可重复的环境 smoke test：至少能初始化一个任务、读取 observation、执行合法动作、获得环境反馈和终止/成功状态。
- 将固定依赖版本、下载命令、启动命令、测试结果写入文档。
- 验收：真实运行成功并记录测试输出；单纯 `pip install` 成功不算验收。
- 推荐 Commit：`feat：接入 ALFWorld 文本任务环境`；如测试文件单独完成可用 `test：添加 ALFWorld 环境冒烟测试`。

## 4. 权限与范围（再次强调）

**本任务禁止：**

- 安装/卸载 Docker Desktop、Windows 软件或 WSL 发行版。
- 删除或移动 WSL/Docker 虚拟磁盘、系统文件、其他项目数据。
- 清空 Docker 全局镜像/卷、使用 `docker system prune`。
- 删除 `.git`、硬重置、清理仓库、强制推送。
- Push GitHub（除非使用者另行授权）。
- 接入付费 DeepSeek API 或运行大规模实验。
- 提前实现完整 Agent Loop、Skill 演化算法、MCP/API 服务或前端。

## 5. 每一阶段验收后的动作

1. 记录实际命令和成功/失败输出。
2. 更新相关文档；至少更新 `docs/PROGRESS.md`。
3. 检查暂存区、密钥和大文件；运行 `git diff --cached --check`。
4. 创建**本地** Git Commit（格式 `类型：中文说明`）。
5. 回报 Commit Hash、测试结果、阻塞原因、下一任务。

## 6. 完成报告格式

```text
检查到的环境状态：
本次处理的任务 T1/T2/T3：
新增/修改文件：
安装/依赖版本：
验收命令：
实际输出与结果：
已更新文档：
本地 Commit Hash：
未解决问题：
下一步：
```
