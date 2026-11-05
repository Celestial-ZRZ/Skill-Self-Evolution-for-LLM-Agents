# 技术决策记录

状态含义：**已确定** = 已明确选择；**待验证** = 已有方向但需要实测；**待讨论** = 尚未定案。后续更改必须说明理由，不能默默替换。

## D001：ALFWorld Text-only（单个训练任务已验收）

- 决策：第一阶段采用 ALFWorld 纯文本任务，不开发视觉模式。
- 理由：多步规划、明确任务反馈，适合 Skill 经验复用实验。
- S3 使用 `AlfredTWEnv`、固定训练样本和种子 0 实测 `reset`、合法 `step`、`done` 与 `won`。样本由两个官方发布包分段读取并校验，避免下载完整语料和视觉权重。
- 后续实验仍需单独确定训练、验证与保留测试任务的划分。

## D002：轻量自研 Agent Loop（已确定）

- 决策：实验使用自己的 Python Agent Loop，不直接依赖 Codex / DeepSeek Harness 的内部 Agent 策略。
- 理由：便于控制动作、日志、模型和实验变量。

## D003：DeepSeek API 作为初始模型候选（已确定候选，模型 ID 待验证）

- 决策：第一阶段优先尝试 DeepSeek API。
- 注意：具体模型 ID、模式、能力与资费可能变化，接入前查看官方文档或模型列表；避免写死曾讨论过的名称。
- 正式三组实验固定同一模型与关键参数。

## D004：Python 3.11（Linux x86_64 文本任务已验收）

- 原因：便于统一现代 Python 环境。
- 约束：以 ALFWorld/TextWorld 实际兼容性为准；若需换版本，记录证据和决定。
- S2 在固定摘要的官方 Debian Bookworm 镜像中验证了 Python 3.11.18。宿主机 Python 独立于容器。
- S3 在同一 Python 上验证 ALFWorld 0.4.2、TextWorld 1.7.0 和 PDDL 后端。主要依赖及传递依赖的固定版本分别见 [依赖清单](../requirements.txt) 和 [版本约束](../constraints.txt)。

## D005：Docker + WSL2 Linux 容器（本机已验收）

- 宿主机 Docker Desktop 等由每位使用者**自行安装管理**。
- Coding Agent 仅负责仓库内 Dockerfile、Compose 和容器内依赖；系统级安装/卸载须明确授权。
- Docker 数据目录是各成员私有设置，不写入共享配置。
- 2026-11-05 已验证 Docker Desktop 通过 WSL2 运行 Linux 容器。版本与验收命令见 [环境记录](ENVIRONMENT.md)。

## D006：JSON / JSONL（已确定初版方向）

- 优先用于 Skill 库、执行轨迹和日志。
- Schema、原子写入、版本管理方式待设计。

## D007：统一仓库规范，允许不同开发工具（已确定）

- 所有 AI 编程 Agent 遵守根目录 `AGENTS.md`。
- 开发者可使用不同 OS、IDE、Codex、DeepSeek Harness 等。
- 不提交个人绝对路径与密钥。

## D008：阶段性测试 + 文档 + 本地 Git Commit（已确定）

- 每阶段验收后更新 `PROGRESS.md` 与相关文档并 Commit。
- 使用 `feat：`、`fix：`、`docs：`、`test：`、`refactor：`、`chore：` 等中文提交格式。
- 未经授权不得 Push、强制推送或改写历史。

## D009：对外 API/MCP 服务为后续方向（已确定范围）

- 模块设计保持可移植，但初期不开发通用 API/MCP。
- 必须先完成 ALFWorld 环境、Agent Loop 和课程实验闭环。

## D010：最终实验数据隔离（已确定原则）

- 保留独立测试集，不能把其结果用于反向调参或生成正式评测所需的 Skill。
- 若研究在线自进化，应单列按时间顺序的在线评估，明确允许的历史范围。

## 新决策模板

```text
## DXXX：标题（状态）
- 背景：
- 决策：
- 备选：
- 理由：
- 影响：
- 验证证据：
```
