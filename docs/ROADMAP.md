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
| S6 | 动态 Skill 自进化 | 当前/历史 Experience → Proposal → L0/可选 L1+L2 → 不可变 Skill 更新、发布与复用 | TASK 004 Done，PR #3 已合并 main（`2d167ea`）；310 项离线测试通过，2026-11-30 收尾 | 李子坤 |
| S7 | 实验与分析 | 三组基础实验、质量门控与 Top-k 对照、原始轨迹与统计 | [TASK 005](TASKS/005-S7-EXPERIMENTS.md) Done（`9cb528b`，审查人赵睿哲） | 蒋豪 |
| S8 | 结项报告与答辩 | 综述、技术创新报告、演示、引用和依赖清单完整 | [TASK 006](TASKS/006-S8-REPORTS.md) In Progress，[本批材料](../reports/s8/README.md)待团队复核 | 赵睿哲 |

## 历史规划缺口（2026-11-23 检查）

- S7/S8 仅保留阶段目标，尚未创建 TASK，主负责人待指定。
- S7 的保留测试集来源、样本量、重复次数、模型与参数、预算和额外控制变量尚未确定；当前只有 1 个 ALFWorld train 冒烟关卡，不能直接支撑三组基础实验。
- 课程要求的中期技术创新报告（方案）及可选演示在仓库内没有单独交付记录，需项目负责人确认是否已完成或补充归档；S8 仅覆盖期末综述、技术报告和演示。
- S7 正式运行及后续真实 API 校准仍需单独授权预算；S6 门控校准试点已于 2026-11-23 完成 12 次请求。

## Top-k 对比（2026-12-20）

无质量门控的[验证与正式实验](reviews/S7-TOPK-V1-RESULT-2026-12-20.md)已验收。与其他实验重合的关卡见[交叉记录](reviews/S7-TOPK-V1-OVERLAP.tsv)。

## 推荐推进原则

- S0/S1 不需要开始业务算法。
- S2 与 S3 可以由 AI 编程 Agent 在获得项目级授权后执行，但不允许替用户安装/卸载 Docker Desktop。
- S4 先建立稳定的无 Skill 基线、可追溯 `TaskRun`，并预留上下文注入接口；不得混入 Skill 提取算法。
- S5 使用独立 `Experience` 与 `Skill` Schema，实现可复现的关键词检索和冻结快照；S6 采用保守增量候选生成 + 确定性事实检查 + LLM 五维质量门控；每任务最多一份提案，沿用不可变快照并支持幂等发布，详见 [`S6_IMPLEMENTATION_SPEC.md`](S6_IMPLEMENTATION_SPEC.md)。
- S7 的最终评估要有保留测试集，不能用测试反馈调参。
- 每阶段指定一名主负责人，从最新 `main` 创建短期功能分支，阶段内按可验证成果分多次 Commit；阶段验收后提交一个 PR，合并后再开始下个阶段。
- 阶段可提前讨论设计，但未获分配、前置依赖未满足或仍为 Draft 时不得擅自进入实施。
- 阶段 TASK 与任务分配维护在 [`TASKS/README.md`](TASKS/README.md)，不强制使用 GitHub Issues。

## 质量门控扩样（2026-12-20）

两次独立学习后复用同一批 48 个评估任务。[实测报告](reviews/S7-GATE-EXPANSION-RESULT-2026-12-20.md)和[原始数据索引](reviews/data/README.md)供复算，TASK 005 已于 2026-12-21 登记验收通过。

## 课程实验进度（2026-12-15）

S7 已按[计划](reviews/S7-COURSE-PLAN-2026-12-14.md)完成 48 个学习关卡和 60 个项目保留关卡上的四组实验，结果和轨迹见[实验记录](reviews/S7-COURSE-RESULT-2026-12-15.md)。课程轮为主结果，扩样与 Top-k 分开报告。

## S6 合并交接（2026-11-30）

S0 至 S3 已验收。TASK 001 交付了可复现的项目容器和两个真实文本环境用例。[验收记录](PROGRESS.md)；TASK 001 原文当前仅在 Git 历史中，查阅方式见 TASKS 索引。

S4、S5、S6 均已完成阶段交接。S6 PR #3 于 2026-11-30 经独立审查、310 项离线回归和负责人手动合并进入 main（`2d167ea`），TASK 004 / T6.8 为 Done，旧分支已清理；详见 [收尾记录](reviews/S6-MERGE-CLOSEOUT-2026-11-30.md)。S6 离线真实 API 0，历史校准试点 12 次与 G07 的 A 决策保持不变。后续 S7 实验的独立授权与进度见 [TASK 005](TASKS/005-S7-EXPERIMENTS.md)。
