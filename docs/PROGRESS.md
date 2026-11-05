# 项目进度（唯一状态来源）

> 本文件只记录实际发生过的工作。**首次文档包生成不等于仓库已经初始化、提交、安装 Docker 或运行 ALFWorld。**

## 当前阶段

- 阶段：S0 — 建立文档与 Git 基线（待在成员本地完成）。
- 仓库根目录：以当前开发者本地 Git clone 为准；无固定绝对路径。
- Git 分支 / 最近 Commit：尚未检查；首次提交完成后填写。
- Docker Desktop 与 WSL：**未知 / 待使用者检查**。
- Docker 容器环境：未建立。
- ALFWorld Text-only：未安装验收。
- Agent Loop：未开发。
- DeepSeek API：尚未接入。

## 已确定的方案（不是开发完成项）

- [x] 选定 ALFWorld Text-only 作为第一阶段环境。
- [x] 选定轻量自研 Agent Loop。
- [x] 选择 DeepSeek API 作为初步候选，模型 ID 待验证。
- [x] 统一 AI Agent 协作规范、阶段性 Commit 规范。
- [x] 规定未经批准不得做系统级安装/卸载/清理。
- [x] 统一项目路径可移植性要求。

## 待完成的实际工作

- [ ] S0：将本文档包解压至干净项目目录，检查 Git 状态，创建首次本地 Commit。
- [ ] S1：使用者确认 Docker Desktop / WSL2 安装和运行状态。
- [ ] S2：Coding Agent 创建并验证仓库级 Docker / Python 环境。
- [ ] S3：安装和验证 ALFWorld Text-only 环境。
- [ ] S4：实现无 Skill Agent Loop 与运行日志。
- [ ] S5：Experience / Skill Library / 静态 Skill。
- [ ] S6：动态 Skill 演化与自研改进机制。
- [ ] S7：三组基础实验 + 至少一项可控变量对比实验。
- [ ] S8：报告、演示、引用与提交材料。

## 最近阶段记录

### S0：初始文档准备

- 状态：已准备文档模板，**尚未确认本地 Git 提交**。
- 内容：通用 AGENTS 规范、团队流程、架构规划、任务交接与实验规划。
- 测试：未运行宿主机或项目测试。
- Commit：待填写。
- 阻塞：需使用者完成本地仓库初始化；需检查 Docker 安装状态。

## 每次阶段性交付记录模板

```text
### 日期 — 阶段与成果
- 负责人：
- 修改内容：
- 文件/模块：
- 验收命令：
- 实测结果（通过 / 失败 / 未运行）：
- Commit Hash：
- 未解决问题：
- 下一步：
```

请保留历史记录，不要只覆盖最后一次状态。
