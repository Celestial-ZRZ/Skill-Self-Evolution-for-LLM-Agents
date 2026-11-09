# 开发路线图

> 阶段编号是团队内部开发约定，不是课程官方编号。当前实际进度见 `PROGRESS.md`。

| 阶段 | 核心目标 | 验收标准 | 当前状态 | 主负责人 |
|---|---|---|---|---|
| S0 | 初始文档与 Git 基线 | 文件完整、Git 状态清楚、本地提交存在 | 已验收 | 历史记录未指定 |
| S1 | 宿主机环境检查 | 使用者确认 WSL2、Docker Desktop、Linux 容器状态；无擅自安装 | 已验收 | 历史记录未指定 |
| S2 | 项目 Docker / Python 基础设施 | 镜像可构建、容器可启动、环境版本可复现 | 已验收 | 历史记录未指定 |
| S3 | ALFWorld Text-only 接入 | 可 reset、step、获得 observation 和成败反馈，冒烟测试通过 | 已验收 | 历史记录未指定 |
| S4 | 无 Skill Agent Loop | `TaskSpec` / `StepRecord` / `TaskRun`、上下文注入扩展点、Mock 与小规模真实任务日志可用 | TASK 002 Done，已验收并合并 main | 赵睿哲 |
| S5 | Experience 与静态 Skill | Experience 可追溯、Skill Schema/快照与确定性检索可用 | TASK 003 In Review，负责人审核通过、待 PR 合并 | 蒋豪 |
| S6 | 动态 Skill 自进化 | 自动候选提取、LLM 初筛、预算内 ALFWorld 验证与生命周期追踪 | TASK 004 Draft | 李子坤 |
| S7 | 实验与分析 | 三组基础实验 + 至少一项控制变量对比，保存日志与统计结果 | 仅保留规划，TASK 尚未创建 | 待指定 |
| S8 | 报告和演示 | 综述、技术创新报告、演示、引用和依赖清单完整 | 仅保留规划，TASK 尚未创建 | 待指定 |

## 推荐推进原则

- S0/S1 不需要开始业务算法。
- S2 与 S3 可以由 AI 编程 Agent 在获得项目级授权后执行，但不允许替用户安装/卸载 Docker Desktop。
- S4 先建立稳定的无 Skill 基线、可追溯 `TaskRun`，并预留上下文注入接口；不得混入 Skill 提取算法。
- S5 使用独立 `Experience` 与 `Skill` Schema，实现可复现的关键词检索和冻结快照；S6 采用 LLM 初筛 + 预算约束 ALFWorld 实证门控，保持演化历史可追溯。
- S7 的最终评估要有保留测试集，不能用测试反馈调参。
- 每阶段指定一名主负责人，从最新 `main` 创建短期功能分支，阶段内按可验证成果分多次 Commit；阶段验收后提交一个 PR，合并后再开始下个阶段。
- 阶段可提前讨论设计，但未获分配、前置依赖未满足或仍为 Draft 时不得擅自进入实施。
- 阶段 TASK 与任务分配维护在 [`TASKS/README.md`](TASKS/README.md)，不强制使用 GitHub Issues。

## 当前交接点

S0 至 S3 已验收。TASK 001 交付了可复现的项目容器和两个真实文本环境用例。[验收记录](PROGRESS.md)；TASK 001 原文当前仅在 Git 历史中，查阅方式见 TASKS 索引。

S4 无 Skill 基线与运行日志已验收合并 main、标记 Done。S5 已有 PR #1，审查 R1–R8 已修复，139 项回归与真实训练关卡离线复验通过；使用者已确认审核通过，修复已推送到功能分支，待 PR 合并后标记 Done。S6 保持 Draft；使用者确认先修复合并 S5，再开展 S6 Mock 闭环，真实预算另行批准。S7、S8 保留阶段目标，待 S6 即将验收时再细化。正式实验的样本划分和预算仍待确定。
