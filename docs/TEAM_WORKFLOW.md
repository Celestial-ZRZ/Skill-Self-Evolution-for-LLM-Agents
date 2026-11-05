# 三人协作流程

## 1. 适用对象

本规范面向**所有三位开发者和各自使用的 AI 编程 Agent**。任何工具（Codex、DeepSeek Harness 等）均不得绕过 `AGENTS.md`。不要求三人使用相同编辑器、OS 或本地 Git 克隆路径。

## 2. 建议责任模块

| 角色 | 建议负责 | 主要交付 |
|---|---|---|
| 环境与 Agent 负责人 | ALFWorld、Agent Loop、LLM Client | 环境适配、执行日志、基线测试 |
| Skill 机制负责人 | Experience、Skill Library、Evolution | Skill Schema、提取/更新、质量门控 |
| 实验与集成负责人 | Runner、评价指标、数据分析、报告 | 三组实验、附加实验、整合与复现 |

仅为建议；**没有确认姓名、学号或归属之前，不得写成已分工完成。**

## 3. Git 协作

- `main` 建议保持可运行和可复现；多人并行时使用主题分支（如 `feat/alfworld-adapter`、`feat/skill-library`）。
- 合并前先同步远程状态，检查是否与他人工作冲突。
- 可以使用 Pull Request 做代码审查；是否要求强制 PR 由团队决定。
- 每项阶段性交付：测试 → 文档 → 只暂存相关文件 → 本地 Commit → 报告 Hash。
- 提交格式：`feat：...`、`fix：...`、`docs：...`、`test：...`、`refactor：...`、`chore：...`。
- 未经授权不得自动 Push、Force Push、删除分支或修改仓库设置。
- 严禁删除 `.git` 作为“修复方法”，也不得重写其他人提交历史。

## 4. 环境和配置

- 宿主机软件、WSL、Docker Desktop 由各成员自行负责。
- 公共仓库只维护 Dockerfile、Compose、代码、依赖约束及可复现命令。
- 不硬编码宿主机绝对路径；Compose 使用仓库相对路径。
- 密钥保存在未提交的 `.env` 或系统安全机制中，不通过 GitHub 分享。
- 依赖版本或接口改变，需要更新相应文档、测试和使用方法。

## 5. 模块联调要求

- 改公共接口前，列出依赖方与迁移方案。
- 更新 `ARCHITECTURE.md`、相关测试和调用示例。
- 不允许用假数据伪装真实环境成功。
- 所有人以 `PROGRESS.md` 识别真实进度，疑问以最新可验证 Commit 为准。

## 6. 阶段交接模板

```text
阶段 / 负责人：
目标与验收标准：
修改的文件与模块：
运行的命令：
测试结果：
本地 Commit Hash：
已同步的文档：
未解决事项：
下一步：
```
