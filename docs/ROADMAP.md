# 开发路线图

> 阶段编号是团队内部开发约定，不是课程官方编号。当前实际进度见 `PROGRESS.md`。

| 阶段 | 核心目标 | 验收标准 | 当前状态 | 主负责人 |
|---|---|---|---|---|
| S0 | 初始文档与 Git 基线 | 文件完整、Git 状态清楚、本地提交存在 | 已验收 | 历史记录未指定 |
| S1 | 宿主机环境检查 | 使用者确认 WSL2、Docker Desktop、Linux 容器状态；无擅自安装 | 已验收 | 历史记录未指定 |
| S2 | 项目 Docker / Python 基础设施 | 镜像可构建、容器可启动、环境版本可复现 | 已验收 | 历史记录未指定 |
| S3 | ALFWorld Text-only 接入 | 可 reset、step、获得 observation 和成败反馈，冒烟测试通过 | 已验收 | 历史记录未指定 |
| S4 | 无 Skill Agent Loop | `TaskSpec` / `StepRecord` / `TaskRun`、上下文注入扩展点、Mock 与小规模真实任务日志可用 | TASK 002 Done，已验收并合并 main | 赵睿哲 |
| S5 | Experience 与静态 Skill | Experience 可追溯、Skill Schema/快照与确定性检索可用 | TASK 003 Done，PR #1 已合并 main（`0d8d50c`） | 蒋豪 |
| S6 | 动态 Skill 自进化 | 当前/历史 Experience → Proposal → L0/可选 L1+L2 → 不可变 Skill 更新、发布与复用 | TASK 004 In Progress；T6.0 G1 通过，T6.1–T6.7 完成，T6.8 离线材料完成、补充 5 项针对性回归并在容器内 262 项通过（人工审查/PR 待办） | 李子坤 |
| S7 | 实验与分析 | 三组基础实验 + 至少一项控制变量对比，保存日志与统计结果 | 仅保留规划，TASK 尚未创建 | 待指定 |
| S8 | 报告和演示 | 综述、技术创新报告、演示、引用和依赖清单完整 | 仅保留规划，TASK 尚未创建 | 待指定 |

## 推荐推进原则

- S0/S1 不需要开始业务算法。
- S2 与 S3 可以由 AI 编程 Agent 在获得项目级授权后执行，但不允许替用户安装/卸载 Docker Desktop。
- S4 先建立稳定的无 Skill 基线、可追溯 `TaskRun`，并预留上下文注入接口；不得混入 Skill 提取算法。
- S5 使用独立 `Experience` 与 `Skill` Schema，实现可复现的关键词检索和冻结快照；S6 采用保守增量候选生成 + 确定性事实检查 + LLM 五维质量门控；每任务最多一份提案，沿用不可变快照并支持幂等发布，详见 [`S6_IMPLEMENTATION_SPEC.md`](S6_IMPLEMENTATION_SPEC.md)。
- S7 的最终评估要有保留测试集，不能用测试反馈调参。
- 每阶段指定一名主负责人，从最新 `main` 创建短期功能分支，阶段内按可验证成果分多次 Commit；阶段验收后提交一个 PR，合并后再开始下个阶段。
- 阶段可提前讨论设计，但未获分配、前置依赖未满足或仍为 Draft 时不得擅自进入实施。
- 阶段 TASK 与任务分配维护在 [`TASKS/README.md`](TASKS/README.md)，不强制使用 GitHub Issues。

## 当前交接点

S0 至 S3 已验收。TASK 001 交付了可复现的项目容器和两个真实文本环境用例。[验收记录](PROGRESS.md)；TASK 001 原文当前仅在 Git 历史中，查阅方式见 TASKS 索引。

S4 无 Skill 基线与运行日志已验收合并 main、标记 Done。S5 的 R1–R8 修复与 139 项历史回归已记录，2026-11-16 已核实 PR #1 合并提交 `0d8d50c`，并合并 S6 文档 PR #2（`39d93ae`）。S6 的新机制与 Reviewer 校准补充已确认，TASK 004 保持 **In Progress**；2026-11-18 T6.0 G1 审查通过，T6.1–T6.7 已实现并通过离线回归（会话/Active/溯源、历史检索、Proposal/L0、Quality Gate/一次修订、原子快照更新、固定顺序多任务闭环、持久预算/熔断与冲突重生成），T6.8 已完成 257 项离线验收材料与 Golden Cases 审查表，2026-11-23 补充 5 项针对性回归（S6 模块 122 项通过）并在 Docker 4.99.0 / Python 3.11.18 容器内完成 262 项全量复跑，但人工逐条确认和阶段 PR 尚未完成；真实 API 未授权，S6 尚未验收。S7、S8 保留阶段目标，待 S6 即将验收时再细化。正式实验的样本划分和预算仍待确定。
