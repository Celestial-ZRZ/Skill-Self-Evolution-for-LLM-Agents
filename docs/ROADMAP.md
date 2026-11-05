# 开发路线图

> 阶段编号是团队内部开发约定，不是课程官方编号。当前实际进度见 `PROGRESS.md`。

| 阶段 | 核心目标 | 验收标准 |
|---|---|---|
| S0 | 初始文档与 Git 基线 | 文件完整、Git 状态清楚、本地提交存在 |
| S1 | 宿主机环境检查 | 使用者确认 WSL2、Docker Desktop、Linux 容器状态；无擅自安装 |
| S2 | 项目 Docker / Python 基础设施 | 镜像可构建、容器可启动、环境版本可复现 |
| S3 | ALFWorld Text-only 接入 | 可 reset、step、获得 observation 和成败反馈，冒烟测试通过 |
| S4 | 无 Skill Agent Loop | 通过统一 LLM 接口运行若干任务，日志可分析 |
| S5 | Experience 与静态 Skill | 经验可记录、Skill 可检索与注入，静态模式可运行 |
| S6 | 动态 Skill 自进化 | 至少一项改进机制落地，Skill 更新可追踪 |
| S7 | 实验与分析 | 三组基础实验 + 一项控制变量对比，保存日志和统计图表 |
| S8 | 报告和演示 | 综述、技术创新报告、演示、引用和依赖清单完整 |

## 推荐推进原则

- S0/S1 不需要开始业务算法。
- S2 与 S3 可以由 AI 编程 Agent 在获得项目级授权后执行，但不允许替用户安装/卸载 Docker Desktop。
- S4 先建立稳定的无 Skill 基线；不要急于开发各种 Skill 算法。
- S5/S6 优先保持模块可观测，并冻结可重放的 Skill 快照。
- S7 的最终评估要有保留测试集，不能用测试反馈调参。
- 每阶段分成若干小的独立提交；提交前必须测试和同步文档。

## 当前立即执行

1. 使用者把文档包放到项目根目录，检查 Git 状态并建立首个本地 Commit。
2. 使用者手动安装/检查 Docker Desktop，并验证 Linux 容器可用。
3. 将 `docs/TASKS/001-ENVIRONMENT-BOOTSTRAP.md` 交给任意 Coding Agent 执行下一阶段。
