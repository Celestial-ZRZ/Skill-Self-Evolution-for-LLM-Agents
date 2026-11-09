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

## D003：DeepSeek API 作为初始模型候选（S4 调试模型已验证）

- 决策：第一阶段优先尝试 DeepSeek API。
- 注意：具体模型 ID、模式、能力与资费可能变化，接入前查看官方文档或模型列表；避免写死曾讨论过的名称。
- 正式三组实验固定同一模型与关键参数。
- 2026-11-06 使用用户配置的 `deepseek-flash` 完成 S4 单关卡真实验证，包含限步和成功轨迹。该阶段的必要调用已获得持续授权，具体记录见 TASK 002。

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
- S4 分支已实现版本 1.0 的执行轨迹与逐行校验，S5/S6 的数据结构保留在各自阶段。各方字段语义见 `ARCHITECTURE.md` 第 5 节。
- 原子写入、崩溃恢复、具体 Python 类型与实际字段验证由对应阶段落实。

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

## D011：阶段负责人制（已确定）

- 决策：开发以 S4–S8 等 ROADMAP 阶段为单位，一阶段指定一名主负责人，原则上按前置依赖顺序交接。
- 工作方式：一阶段一个主要短期功能分支，阶段内允许多个独立 Git Commit，满足验收条件后提交一个最终 PR。
- 理由：系统存在 Agent Loop → Experience/Skill → Evolution → Experiment 的依赖，不强行为三人制造并行开发任务。
- 约束：其他成员可以协助测试、评审、文献和实验准备，但阶段集成与交接由主负责人负责。
- 当前已确认阶段负责人：S4 赵睿哲、S5 蒋豪、S6 李子坤；任务状态和后续调整以 `TASKS/README.md` 为准。

## D012：由项目负责人集中管理 TASK，GitHub Issues 非必需（已确定）

- 决策：`docs/TASKS/README.md` 为统一任务总表；`docs/TASKS/NNN-*.md` 记录阶段目标、范围、依赖、实施、测试和验收。
- 权责：项目负责人确定目标、范围、负责人和验收标准；阶段负责人及其 Coding Agent 更新实现、测试与提交记录。
- 约束：Draft / Blocked / 未分配的任务不得擅自开发；重大变更须先得到项目负责人确认。
- GitHub 用途：仓库、分支和 Pull Request；不要求使用 GitHub Issues。

## D013：PR 审查与阶段完成判定（已确定）

- 决策：阶段全部验收项通过后进入 `In Review`，提交 PR；经非主要实现者审查、项目负责人验收并合并到 `main` 后才变为 `Done`。
- 新阶段：从最新 `main` 创建新功能分支。旧分支可在确认合并和保存未提交工作后删除。
- 权限：Coding Agent 未获明确授权不得自动 Push、合并 PR 或删除远程分支；由开发者执行这些操作亦可。
- 记录：TASK 文件记录真实测试证据、相关 Commit 和 PR；`PROGRESS.md` 只保留阶段摘要与历史记录。
- S4 个案（2026-11-06）：负责人验收后明确指示“通过Done，合并吧，然后git push”，本次采用本地快进合并到 main 并直接推送的交付方式。TASK 002 按该指示记为 Done，实际合并及审查记录见该任务第 8 节。


## D014：S4–S5 公共执行数据契约与上下文注入（S4 已验收）

- 决策：S4 定义 `TaskSpec`、`StepRecord`、`TaskRun`，记录可追溯的原始任务执行事实；`TaskRun` 包含唯一 `run_id`、稳定 `task_id`、任务池标记、模型/提示词参数、环境动作/观察、结果与终止原因。
- 决策：S4 预留可选的结构化上下文注入参数，默认无 Skill；S5/S6 通过这个接口提供 Skill 文本与来源元数据，不在 Agent Loop 内耦合技能检索与演化。
- 理由：让 S5/S6 可以复用 S4 稳定执行内核，便于记录和复现实验。
- 约束：`won`/成功以环境反馈为准，失败也要记录；不记录密钥、不可见推理；正式任务池来源不能由 LLM 猜测。
- 状态：TASK 002 已验收并合并到 main，提供经过验证的 Pydantic 类型、JSONL 读写、检查点恢复与可选上下文。接口和 S5 示例见 `ARCHITECTURE.md` 第 5 节，验收记录见 TASK 002。

## D015：S5 Experience 与静态 Skill 边界（已实现，修复已验证、待人工复审）

- 决策：`Experience` 是对 `TaskRun` 的可追踪分析，关联 `run_id` 而不复制完整轨迹；分析推断与已验证事实分开标记。
- 决策：`Skill` 采用可解析 JSON 结构，包含适用条件、通用执行策略、源 Experience、版本和状态；`SkillSnapshot` 不可变且可回放。
- 决策：初版使用确定性的任务文本/类型关键词检索，可配置 Top-k；静态模式在评价期间不更新快照。
- 范围：S5 允许用学习任务来源清晰的预构建种子 Skill 验证静态模式；**自动候选提取与演化规则由 S6 负责**。
- 实现方案见 D017；Top-k 正式值仍待验证集确认。2026-11-09 技术审查 R1–R8 的修复与验证见 [审查记录](reviews/S5-2026-11-09.md#7-后续修复记录)。

## D016：S6 混合质量门控与 Skill 生命周期（机制方向已确定，待细化）

- 决策：使用“LLM 自动初筛 + 预算受限的 ALFWorld 真实任务验证”的混合质量门控，进行自动候选产生、证据积累、晋升、修订或淘汰。
- 流程：任务轨迹 → 候选 Skill → LLM 轨迹一致性/泛化/冲突初筛 → 可比的有/无候选 Skill 环境验证 → 自动决策与版本记录。
- 建议状态：`Candidate`、`Probation`、`Active`、`Retired`；证据不足可继续试用，不以 LLM 的自评置信度代替真实成功反馈。
- 自进化边界：机制与预算由研究者预先批准，但**每条候选的自动判断无需人工逐次审批**。
- 评价约束：验证只用允许学习/调参的任务池；保留测试集不参与门控、学习、阈值选择或其他调参。比较同一任务/模型/预算下带候选与不带候选的执行，记录额外 Token、调用次数及验证开销；历史使用后的成功率不等于 Skill 因果贡献。
- **待讨论，不得当作已定**：初筛提示词与准则、验证任务选择、单候选与总 API 预算、重复次数、统计门槛、冲突合并算法、退役与修订具体规则，以及 S7 对照组的完整协议。
- 实现负责人：S6 李子坤；正式开发前将关键参数写入 TASK 004 并经项目负责人批准。
- 2026-11-09 使用者确认后续顺序：先修复并合并 S5，再用 Mock 完成 S6 闭环，真实验证预算另行确认。讨论中的 3 个门控任务 × 2 次重复、最多 5 条候选用于初版方案细化，不构成付费运行授权；精确任务清单、晋升/退役规则和总预算仍待确认，TASK 004 保持 Draft。详见 [S6 讨论稿](reviews/S6-PLANNING-2026-11-09.md)。

## D017：S5 静态 Skill 的模块切分与检索/快照语义（修复已验证、待人工复审）

- 背景：S5 需要在不修改 S4 代码的前提下，让静态 Skill 可存储、可检索、可注入、可追溯。
- 决策：按 `core(experience, skill) ← infra(experience_store, skill_store) ← domains(retrieval) ← service(static_skill, evidence)` 切分为七个扁平模块；每模块单一 `__all__`，并在 `docs/modules/` 提供四段式契约。
- 决策：Experience 的 `summary` 只写环境事实，`lessons` 由确定性规则派生，默认 `analysis_source=rule_derived`、`verification_status=unverified`；S5 不调用 LLM 反思。
- 决策：检索只用关键词（任务文本 + 关键词 + 适用条件 + 描述 + task_type 加分），排序 `score` 降序 → `skill_id` 升序 → `version` 升序，保证逐字节可复现。
- 决策：快照为目录 `manifest.json + skills.jsonl`，`digest` 为规范化 JSON 的 SHA-256；加载时校验，不匹配即拒绝。快照 Pydantic 模型 `frozen=True`。
- 决策：零命中时注入 `RetrievalConfig.fallback_text`（默认 “No skill matched this task...”），使静态组仍记录 `mode=static_skill`，避免与无 Skill 组混淆；可通过配置替换。
- 代价与限制：`run_static_task` 默认写日志，`log=False` 仅供不落盘测试；S4 `runlog` 使用 `fcntl`，Windows 宿主机无法跑日志相关测试，须在 Linux 容器内回归。
- 审查修复细节（2026-11-09）：Experience 在单写进程约束下，逻辑追加采用校验后原子替换；快照加载核对 Schema、完整 ID/版本集合及 digest，渲染只接受与快照内容完全一致且不重复的 Skill 命中。
- 证据归档拒绝重复 Run/Experience ID，要求 Experience 对应来源 Run 且事实字段一致；输出目录必须不存在或为空，整批材料写完后发布，避免历史批次残留。需要重新导出时选择新目录，不能覆写旧证据包。
- 执行入口的预算/实验标识优先级为 CLI > S5 配置；任务配置提供关卡、模型、seed 等。正常限步/未取胜返回 0；模型、环境或清理故障保留日志并返回 1，配置/输入输出错误返回 2。新增 `--experiment-id`、`--code-revision`，不改变 S4 公共契约。
- 验证证据：原 108 项测试未覆盖的 R1–R8 已修复，补入 31 项回归。项目 Linux 禁网容器 **139 项全部通过、无跳过**；真实单个 train 关卡验证默认 20 步/配置 1 步 Mock 限步和 oracle 4 步成功，三条轨迹与经验归档后独立核对通过。未调用真实模型，不视为负责人验收；早期宿主机记录仍保留于 TASK 003。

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
