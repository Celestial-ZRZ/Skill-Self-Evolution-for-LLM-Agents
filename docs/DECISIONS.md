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
- 当前已确认阶段负责人：S4 赵睿哲、S5 蒋豪、S6 李子珅；任务状态和后续调整以 `TASKS/README.md` 为准。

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

## D015：S5 Experience 与静态 Skill 边界（已实现；以下为历史决策）

- 决策：`Experience` 是对 `TaskRun` 的可追踪分析，关联 `run_id` 而不复制完整轨迹；分析推断与已验证事实分开标记。
- 决策：`Skill` 采用可解析 JSON 结构，包含适用条件、通用执行策略、源 Experience、版本和状态；`SkillSnapshot` 不可变且可回放。
- 决策：初版使用确定性的任务文本/类型关键词检索，可配置 Top-k；静态模式在评价期间不更新快照。
- 范围：S5 允许用学习任务来源清晰的预构建种子 Skill 验证静态模式；**自动候选提取与演化规则由 S6 负责**。
- 实现方案见 D017；Top-k 正式值仍待验证集确认。2026-11-09 技术审查 R1–R8 的修复与验证见 [审查记录](reviews/S5-2026-11-09.md#7-后续修复记录)。

## D016：S6 2026-11-09 旧机制（**已被 D018 取代，仅保留历史**）

- 旧设想：“LLM 初筛 + 逐候选 ALFWorld 配对实证验证 + Candidate→Probation→Active 自动晋升”。
- **2026-11-12 已撤销作为 S6 当前实施要求的效力**：不再规定每候选实证次数或成功率阈值，也不强制使用 Probation。
- 替代依据：新版 D018、[`S6_IMPLEMENTATION_SPEC.md`](S6_IMPLEMENTATION_SPEC.md) 与 TASK 004。
- 旧 [`reviews/S6-PLANNING-2026-11-09.md`](reviews/S6-PLANNING-2026-11-09.md) 继续留存，不删除历史讨论，也不能把其中示例预算视为当前批准值。

## D017：S5 静态 Skill 的模块切分与检索/快照语义（已实现；以下为 2026-11-09 历史决策）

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
- 后续确认（2026-11-09）：使用者明确表示“push吧，审核通过”，已记录负责人审核通过并推送修复；该确认未授权 Agent 合并 PR，仍按 D013 等待实际合并后标记 Done。

## D018：S6 新版证据约束质量门控与自动演化（2026-11-12，**设计已确定，未实施**）

- **研究重点**：判断何种 TaskRun/Experience 值得成为 Skill，使用确定性证据核验 + LLM 五维语义评审作为 S6 改进方法；不以逐候选真实 ALFWorld 配对验证为门控条件，亦不将 S6 验收等同于成功率提升。
- **候选生成**：每个有效学习任务最多一份逻辑 `SkillUpdateProposal`（ADD/REVISE/RETIRE/NO_CHANGE，允许单提案内原子 REVISE+RETIRE）。LLM 用当前 Experience 与历史 Top-5 经验及相关 Skill，按相关 Skill/任务类型/问题特征确定性检索、按 task_instance_id 去重、排除未来记录。保守增量：已有覆盖优先 NO_CHANGE，最小改进优先 REVISE，新增独立知识才 ADD。完全重复不用 MERGE。
- **RETIRE**：独立退役至少两个不同任务实例的有效来源且指出具体可定位问题，单次失败或“Skill 已被注入”均不能直接证明 Skill 有害；优先 REVISE。
- **L0/L1/L2**：Naive/Gated 共用 L0 Schema/溯源/版本/最低安全约束；Gated 增加 L1 有限结构化事实核验（VERIFIED/CONTRADICTED/UNVERIFIED）和 L2 D1 证据一致性、D2 可泛化性、D3 可执行性、D4 适用条件、D5 库内一致性。
- **确定性质量决策**：LLM 输出各维 PASS/PARTIAL/FAIL、问题及可修复性，确定性代码计算 ACCEPT/REQUEST_REVISION/REJECT；全部 PASS 且无阻断事实问题才能 ACCEPT，可修复问题只允许一次定向修订及完整复审，技术故障与质量 REJECT 分离。P0/P1/评审和来源不变留存。
- **Skill 生命周期**：默认 S5 五条人工种子（明确 human_seed），可空库；会话独立 Active 指针。Proposal 不是正式候选 Skill，成功发布直接 Active；candidate/probation 枚举保留兼容但首版不使用；retired 不进入执行检索，历史快照不修改。
- **发布/恢复**：Episode 冻结 Active 快照，任务边界单写者原子发布；PREPARE/COMMIT/RECOVER，稳定 update_id、完整 Manifest/digest、父快照链，原子 Active 引用切换是逻辑提交点。冲突最多再生成一次，版本不符不覆盖，恢复幂等。
- **容错**：临时 LLM 调用最多额外重试两次、格式修复一次、质量修订一次、冲突恢复一次；每任务更新 LLM 请求尝试硬上限 12。阶段级检查点、连续 3 次 UPDATE_ERROR 或连续 2 次 RUN_ERROR 熔断；一致性故障立即暂停，人工核验恢复。
- **验收和授权**：必须完成 S4/S5 回归、Mock 连续闭环、人工 Golden Cases、四操作/原子合并、Active 检索、故障注入与幂等恢复；离线真实 API 请求必须 0。真实 DeepSeek/ALFWorld 冒烟需单独授权。方案确认未授权 S6 直接开工、付费 API、Git push 或 PR 合并。
- **唯一详细规格**：[`S6_IMPLEMENTATION_SPEC.md`](S6_IMPLEMENTATION_SPEC.md)；唯一正式 TASK：[`TASKS/004-S6-SKILL-EVOLUTION.md`](TASKS/004-S6-SKILL-EVOLUTION.md)；确认记录：[`reviews/S6-DESIGN-2026-11-12.md`](reviews/S6-DESIGN-2026-11-12.md)。

## D019：S6 生成/评审角色隔离与 Golden Cases 校准边界（2026-11-16，设计补充，未验证）

- **问题**：同一 LLM 既生成 Proposal 又承担 L2 评审，可能存在共同盲点及自我偏好，不能把 LLM 自评当作独立真值。
- **现阶段**：保留 D018 的 L0/L1/L2 和确定性决策架构，不强制更强指导模型；Generator 与 Reviewer 采用独立请求上下文和分别版本化的 Prompt，配置上允许不同模型但默认可以相同。评审器独立读取真实证据，不能以生成器解释替代事实核验。
- **校准边界**：S6 必做人工标注 Golden Cases + 离线 Mock 规则/控制流测试（真实 API 0），其结果不能证明真实模型语义能力；实际 DeepSeek Reviewer 的误接受、误拒绝和修订效果校准仅在**另行明确授权预算后**进行，也不能代替实际 ALFWorld 性能验证。
- **升级条件**：如真实校准发现系统性误判，先分析证据与 Prompt，再考虑可替换 Reviewer 或可选外部验证；不恢复已取消的逐候选强制 ALFWorld 实证门控。
- **详细配套说明**：[`S6_REVIEWER_CALIBRATION.md`](S6_REVIEWER_CALIBRATION.md)。D018 的既有质量维度、更新语义、12 次请求上限、提交与熔断规则均保持不变。本条仅记录方案与测试规划，**不宣称已实施或已验证**。

## D020：S6 文档发布与 Ready 批准（2026-11-16）

- **授权**：项目负责人明确要求发布 2026-11-16 Reviewer 校准更新包，并在 S5 合并及既定前置条件满足时将 TASK 004 从 Draft 更新为 Ready。本次仅提交 `docs/`、推送文档分支及创建 PR，不实施 S6、不调用真实 LLM API、不自动合并 PR。
- **依据**：指定 ZIP 的 30 个文件与同步前 `docs/` 逐字节一致；刷新远端确认 S5 PR #1 合并提交 `0d8d50c73eea55c84af01157dc3dcdea90cb8b32`，包含修复与历史复验记录；S4/S5 公开接口基线静态核对通过。
- **状态与分工**：TASK 004 Ready，主负责人仍为李子珅；T6.0–T6.8 均未开始。文档 PR 经非主要实现者审查、人工合并后，开发者从最新 main 建立阶段分支；实际开始实施时再更新 In Progress。Ready 不表示实现、测试或阶段验收完成。
- **不变约束**：D018/D019 的技术机制、参数和离线/真实校准边界不变；真实 API 与预算仍须另行授权，S7/S8 目标及 S5 模块契约保持原样。历史决策中当时未授权的表述作为历史保留，当前授权以本条与 TASK 004 为准。
- **实现前注意**：本次未执行 S4/S5 运行回归，不替代 T6.0。空快照、Active 过滤、注入版本和任务实例字段映射仍须按原子任务实施与验证；仅澄清现有 Skill 存储接口为 `load_snapshot()` / `save_snapshot()`，不虚构 `SkillStore` 类。
- **后续状态（2026-11-16）**：项目负责人指示开始执行后，TASK 004 已更新为 In Progress，分支 `feat/s6-skill-evolution` 从 `main@39d93ae` 建立，T6.0 审计记录已提交、待 G1 审查；本条 Ready 批准记录保留为历史。
- **核对证据与文件清单**：见 [S6 文档发布记录](reviews/S6-DOCS-PUBLISH-2026-11-16.md)。

## D021：T6.0 G1 审查结论与 S6 迭代 1 实现（2026-11-18）

- **背景**：T6.0 接口审计完成并提交，G1 需确认字段映射、侧车、历史检索文本来源、Active 视图、SkillDraft、复合操作、模块切分、目录布局与测试基线。
- **决策**：按 [G1 清单](reviews/S6-T6.0-G1-CHECKLIST-2026-11-18.md) 通过 9 项结论：`task_instance_id = TaskSpec.task_id`；`RunProvenance` 侧车补 digest/注入版本；历史检索采用会话索引 + 单调 `task_sequence`（不依赖墙钟）；Active 视图全量检索后过滤 + fallback，不构造空 `SkillSnapshot`；`SkillDraft` 与正式 `Skill` 分离；`REVISE_RETIRE` 用单一 operation discriminator；新增 `evolution`/`evolution_store`/`dynamic_skill`（`evolution_loop` 待 T6.3+）；会话/快照/日志目录定为 `data/s6/sessions`、`data/s6/snapshots`、`logs/s6`；139 项基线可作为起点。
- **备选**：修改 S4/S5 Schema 直接补字段（否决，破坏兼容）；用 `created_at` 排序历史（否决，墙钟不保证因果顺序）；构造空 `SkillSnapshot`（否决，违反 S5 最小长度）；用多 operation 列表表示复合更新（否决，增加部分成功风险）。
- **理由**：保持 S4/S5 公共契约稳定，把 S6 新增信息放在侧车与会话索引；确定性排序、可审计来源和按任务实例去重满足 S6 的质量门控前提。
- **影响**：T6.1/T6.2 已实现并通过离线回归；T6.3–T6.8 继续按 TASK 004 推进。真实 API 仍未授权，`configs/s6-mock.yaml` 随 T6.3 服务层配置模型落地。
- **验证证据**：见 [PROGRESS](PROGRESS.md) 2026-11-18 记录、[TASK 004](TASKS/004-S6-SKILL-EVOLUTION.md) 第 7 节和 [G1 清单](reviews/S6-T6.0-G1-CHECKLIST-2026-11-18.md)；全量回归在 WSL Python 3.11 运行，真实 API 请求 0。
- **后续状态（2026-11-18）**：T6.3（D022）与 T6.4（D023）已按本决策完成；T6.5–T6.8 继续实施。

## D022：S6 T6.3 Proposal/L0 实现细节（2026-11-18）

- **背景**：T6.3 需要把已批准的五操作 Proposal 与共同 L0 落成可重试、可审计的代码，同时保持 Naive 与 Quality-Gated 的生成/L0 完全共用。
- **决策**：
  - Proposal 操作契约为 `ADD` / `REVISE` / `RETIRE` / `NO_CHANGE` / `REVISE_RETIRE`；`RETIRE` 的退役目标由 `target_skill_id/target_version` 表示，`retire_skill_ids` 为空；`REVISE_RETIRE` 用一个修订目标加一组不同的退役目标。
  - 模型只返回操作、目标、草稿、来源、observations、inferences 与 rationale；`proposal_id`、`update_id`、基线快照、Generator 模型/Prompt 版本与创建时间由运行器补齐。
  - Generator 首次请求失败后最多一次格式修复、最多两次技术重试，所有尝试共享 12 次硬上限；401/403、缺少密钥、付费 API 未启用和 Mock 耗尽立即停止。
  - L0 检查基线快照、来源数量/存在性/train 拆分/事实一致性、当前 Experience、目标版本/状态、ADD 重复 ID、退役双实例与具体原因、observation 来源、inference claim 引用；返回结构化 `L0Result`。
  - `configs/s6-mock.yaml` 默认离线、相对路径、`extra="forbid"`，`allow_paid_api=false`。
- **备选**：让模型生成 `proposal_id`/基线快照（否决，不可信且重试不稳定）；把 RETIRE 目标也放进 `retire_skill_ids`（否决，与 `target_version` 重复且易歧义）；在 L0 做语义因果判断（否决，属于 L1/L2）。
- **理由**：把可信身份与基线交给确定性运行器，把结构/引用检查与语义评审分层，才能在不调用真实 API 的情况下验证重试、预算和拒绝路径。
- **影响**：T6.3 完成；T6.4 在 `L0Result` 与 `SkillUpdateProposal` 之上实现 `GateResult`、L1/L2 与一次定向修订。
- **验证证据**：见 [PROGRESS](PROGRESS.md) 2026-11-18 T6.3 记录；T6.3 新增 23 项测试；全量回归通过，真实 API 请求 0。

## D023：S6 T6.4 Quality Gate、一次修订与 Golden Cases 边界（2026-11-18）

- **背景**：T6.4 需要在 L0 之外加入有限事实核验 L1、LLM 五维评审 L2、确定性决策和一次定向修订，同时保持 Mock 可验证与真实语义能力分离。
- **决策**：
  - `Observation` 增加可选 `data`，存放五类 L1 可核验字段；缺失、未知或来源 TaskRun 不唯一时 L1 返回 `UNVERIFIED`，不解析自由文本猜测。
  - L2 Reviewer 使用独立请求上下文，读取真实 TaskRun/Experience、冻结快照与 L1；Proposal 的 observations/inferences/rationale 只是声明，不是事实。
  - `GateResult` 记录 L0、L1、L2、`decision` 或 `technical_error`；技术故障不映射为 REJECT/ACCEPT。Naive 不运行 L1/L2。
  - 决策表：L0 失败 REJECT；NO_CHANGE UNCHANGED；Naive L0 通过 ACCEPT；Gated 不可修复 L1 矛盾/FAIL REJECT；可修复问题在未修订时 REQUEST_REVISION、已修订则 REJECT；全 PASS ACCEPT。
  - P1 只能修订一次，`revision_attempt=1`、`revision_of=P0`；可改变操作类型或转 NO_CHANGE，但不得扩大 `source_experience_ids/source_run_ids`，并重新执行完整 L0/L1/L2。
  - Golden Cases G01–G08 做离线 Mock/决策表映射；真实 Reviewer 的语义识别评估需单独授权。
- **备选**：让 L1 用正则/关键词解析自由文本（否决，不可靠）；让 LLM 直接输出 ACCEPT/REJECT（否决，不可审计）；允许修订引入新证据（否决，破坏受控学习事件与证据边界）。
- **理由**：把可机械核验的事实、语义评审和最终决策分层，使 Mock 能验证控制流与拒绝路径，同时不把 Mock PASS 冒充真实模型能力或任务成功率。
- **影响**：T6.4 完成；T6.5 在其上实现确定性 Updater、不可变快照与 PREPARE/COMMIT/RECOVER。
- **验证证据**：见 [PROGRESS](PROGRESS.md) 2026-11-18 T6.4 记录；T6.4 新增 32 项测试；[Golden Cases 离线映射](reviews/S6-T6.4-GOLDEN-CASES-2026-11-18.md)；真实 API 请求 0。

## D024：S6 T6.5 Skill Updater 与原子快照提交（2026-11-18）

- **背景**：T6.5 需要把 Gate ACCEPT 转成确定性的 Skill 更新，并在任务边界以不可变快照和原子 Active 切换发布；必须覆盖幂等、并发冲突和崩溃窗口。
- **决策**：
  - 五操作由确定性更新器执行；新快照 ID 稳定映射自 `update_id`，ADD 为 v1 active，REVISE 同 ID 版本+1，RETIRE 版本+1/retired，REVISE_RETIRE 在同一快照原子完成；来源取旧来源与提案来源的并集。
  - 每个新快照写 `manifest.json` + `skills.jsonl` + `s6_meta.json`；侧车记录父快照 ID/digest、update/proposal/gate 与操作。S5 `load_snapshot` 忽略侧车，仍可读取。
  - PREPARE 在隐藏暂存目录写完整快照后原子发布，并写 `checkpoint.pending_prepare`；Active 不变。COMMIT 在 fcntl 单写者锁内复核 Active 基线、pending 与侧车摘要，先原子写 `active.json`（逻辑提交点），再写 checkpoint 与 `updates.jsonl`。
  - 已提交 `update_id` 的重复 commit/prepare 幂等；基线被其他更新改变时抛 `UpdateConflictError`，不静默覆盖；孤立 Prepared 不自动激活；摘要/侧车不可核验时 `RecoverStatus=PAUSED`。
  - 过期提案的重生成编排与持久计数统一留 T6.7；T6.5 先提供冲突检测与一次重生成所需的稳定身份。
- **备选**：就地修改旧快照（否决，破坏历史）；覆盖已有快照目录（否决，破坏不可变性与幂等）；RECOVER 自动激活 Prepared（否决，可能发布未完成更新）；无锁写入（否决，并发会覆盖）。
- **理由**：把快照内容、提交意图与 Active 指针分层，使崩溃窗口可以通过 active/meta/updates 的交叉核验判定，而不是猜测。
- **影响**：T6.5 核心完成；后续 T6.6 多任务编排与 T6.7 预算/检查点/熔断已由 D025/D026 完成。
- **验证证据**：见 [PROGRESS](PROGRESS.md) 2026-11-18 T6.5 记录；T6.5 新增 15 项测试；全量回归通过，真实 API 请求 0。

## D025：S6 T6.6 固定顺序多任务学习闭环（2026-11-18）

- **背景**：T6.6 需要把 S4 运行、S5 经验、S6 Proposal/Gate/Updater 串成可复现的多任务闭环，并明确技术故障与真实任务失败的边界。
- **决策**：
  - `LearningSession` 按传入任务顺序执行，不重排；每个任务开始时冻结并只读当前 Active，动态上下文只注入该快照的 active Skill。
  - 每任务流程：`run_logged_task` → `Experience` → `RunProvenance` → `HistoryEntry` → Top-5 检索 → Proposal → L0/Gate（Gated 加 L1/L2）→ 最多一次质量修订 → Updater 提交 → 下一任务读取新 Active。
  - 技术失败（`model_error`/`environment_error`/`interrupted`）不形成学习经验，也不推进学习序号；`step_limit`/`invalid_action`/`invalid_output` 等真实任务失败仍形成经验。
  - Gate 来源仅限当前 Experience + 本次检索到的历史 Top-5；下一任务只读取已提交 Active，不读取 Prepared 候选。
  - Naive 与 Gated 共用运行、检索、生成、L0、更新和发布生命周期；Gated 仅额外调用 L1/L2。
  - `SessionOutcome`/`TaskOutcome` 记录每任务 run/experience/proposal/gate/注入 Skill/历史实例/Active 快照；Gate 技术故障记 `UPDATE_ERROR`，更新冲突记 `CONFLICTED`，状态无法核验时暂停。
- **备选**：先运行全部任务再统一学习（否决，违反任务边界和 Active 冻结）；把技术故障当失败经验（否决，污染证据）；中途注入 Prepared 候选（否决，违反发布边界）；为 Naive/Gated 使用不同检索或生成协议（否决，破坏对照）。
- **理由**：固定顺序和任务边界使 Active 版本、历史可见性和注入内容可复现；技术故障与任务失败分离，避免 API/环境问题被误学成 Skill。
- **影响**：T6.6 完成；T6.7 已由 D026 实现冲突重生成编排、持久预算/检查点与熔断，T6.8 做离线验收与 PR。
- **验证证据**：见 [PROGRESS](PROGRESS.md) 2026-11-18 T6.6 记录；T6.6 新增 4 项多任务闭环测试；全量回归通过，真实 API 请求 0。

## D026：S6 T6.7 持久预算、熔断、暂停恢复与冲突重生成（2026-11-18）

- **背景**：T6.6 已串起多任务闭环，但更新请求计数只存在于单次调用内，进程重启会重置额度；基线冲突也只能停止，无法在最新 Active 上安全收口。
- **决策**：
  - 新增 `TaskBudgetState` 写入 `checkpoint.json`，记录每任务总请求、技术重试、格式修复、质量修订与冲突重生成次数；`UpdateBudget` 在每个模型请求/重试前先在 `session_lock` 内持久化，再发起调用，跨调用、跨阶段、跨重启共享同一额度。
  - 单项上限：总请求 12、技术重试 2、格式修复 1、质量修订 1、冲突重生成 1；任一超限抛 `UpdateBudgetExceeded` 并转 `BUDGET_EXHAUSTED` 暂停。
  - 连续 3 次 `UPDATE_ERROR`/`CONFLICTED` 或连续 2 次 `RUN_ERROR` 触发熔断；`UPDATED`/`UNCHANGED`/`REJECTED` 清零连续计数；`PAUSED` 保留原计数。确定性动态上下文配置失败记 `CONFIG_ERROR`。暂停统一写 `SessionCheckpoint.pause`，闭环立即停止。
  - 人工 `resume(note)` 是唯一恢复入口；存在未完成任务 `task_budget` 时必须 `discard_incomplete_task=True` 明确放弃，禁止盲重放不确定的环境动作。
  - 更新冲突时基于最新 Active 重生成一次，保留本次运行证据并完整重跑 L0/L1/L2；二次冲突、重生成后仍要求修订或重生成预算耗尽均暂停，不静默覆盖。
  - `TaskOutcome` 写入 `outcomes.jsonl`，`StageRecord` 写入 `stages.jsonl`：EVIDENCE 阶段先于历史持久化 TaskRun/Experience，随后保存 Proposal/GateResult/发布结果；重启跳过已完成任务并从阶段记录恢复后续 Gate 所需证据，最终 `UPDATE_ERROR` 不自动补做，未完成阶段按可信检查点恢复。
- **备选**：只在内存计数（否决，重启后重复消耗额度）；超预算自动重置后继续（否决，破坏硬上限）；冲突后在旧基线重试（否决，可能覆盖新 Active）；暂停后自动重放未完成任务（否决，环境动作不确定）；把预算耗尽当普通 UPDATE_ERROR（否决，无法区分需人工核验的状态）。
- **理由**：先持久化再请求使崩溃窗口最多损失一次未记录请求，而不会低估已消耗额度；显式暂停和人工恢复把不可判定状态交给操作者，符合 fail-closed 原则。
- **影响**：T6.5 的“过期提案最多重生成一次并重审”至此闭合；T6.7 完成，T6.8 做离线验收、Golden Cases 与阶段 PR。
- **验证证据**：见 [PROGRESS](PROGRESS.md) 2026-11-18 T6.7 记录；新增 14 项预算/熔断/恢复测试；全量 257 项回归通过，真实 API 请求 0。

## D027：S6 T6.8 离线验收边界与未完成项（2026-11-18）

- **背景**：T6.8 需要归档 S6 离线交付证据，但 Golden Cases 的人工语义审查、真实 Reviewer 校准与阶段 PR 不属于可自动完成的离线测试。
- **决策**：
  - 以 257 项 WSL 全量回归、0 失败/跳过、真实 API 0 作为离线技术验收证据；S6 模块测试 117 项。
  - Golden Cases 审查表由 Coding Agent 起草，逐案列出原始事实、允许决策与理由；**人工确认前不标记通过**，也不把 Mock 的 PASS/REJECT 当作真实 Reviewer 语义能力证明。
  - 真实 Reviewer 的误接受、误拒绝、可修复识别与修订效果只定义记录模板；执行须单独获批模型、预算与案例集，不得使用正式保留测试集。
  - 人工审查与推送/PR 授权未完成前，T6.8 保持 In Progress，S6 不标记 Done；PR 不由 Coding Agent 自行创建或推送。
- **备选**：以测试全绿直接标记 S6 完成（否决，混淆代码正确性与人工语义审查）；在未授权时调用真实 API 补校准（否决，超出授权）；把测试集反馈用于调 Prompt（否决，违反数据隔离）。
- **理由**：离线验收能证明控制流、确定性约束和恢复路径，但不能证明真实 Reviewer 的语义可靠性或 Skill 的实际任务效果；把三者分开记录，避免虚假完成。
- **影响**：S6 当前交付边界为“T6.1–T6.7 完成 + T6.8 离线材料完成”；下一步是人工 Golden Cases 审查、必要修订、授权后推送与阶段 PR。
- **验证证据**：见 [T6.8 验收记录](reviews/S6-T6.8-OFFLINE-ACCEPTANCE-2026-11-18.md)；全量 257 项通过，真实 API 请求 0。

## D028：S6 G07 校准结果按 A 处理（2026-11-25）

- **背景**：2026-11-23 完成三轮真实 API 门控校准，共 12 次请求；G01–G04 三轮均符合预注册，G07 三轮均为 `REQUEST_REVISION`，0/3 达到预注册 `ACCEPT`。第三轮 D1/D5 `PASS`，D2/D3/D4 `PARTIAL`；根因是 Reviewer 对两个合成实例的证据广度、步骤细节和适用条件要求高于预注册假设，不是代码控制流错误。
- **决策**：选择建议 A——保留 G07 预注册期望，接受三轮 `REQUEST_REVISION` 为真实发现；不修改预注册标准，不调整 L2 Prompt/五维阈值，不继续调参凑 ACCEPT；该结果不改变 S6 Done/交付条件，不改变 S7 计划。
- **备选**：B 新建预注册放宽 G07 允许决策；C 改进 G07 证据后另跑一轮；D 调整 L2 Prompt/阈值（均未采用；D 属于 S6 机制变更）。
- **理由**：第三轮 D2/D3/D4 是合理的质量要求；继续修改夹具/提案直到通过会变成对校准案例过拟合。校准是可选加法验证，不应反向改变 S6 验收边界。
- **影响**：T6.8 继续按离线证据与人工审查收尾；G07 结果作为真实发现保留在结果记录与 PROGRESS；S6 阶段 PR 不包含 G07 调参或机制修改。
- **验证证据**：见 [真实校准结果](reviews/S6-GATE-CALIBRATION-RESULT-2026-11-23.md)、[预注册](reviews/S6-GATE-CALIBRATION-PREREG-2026-11-23.md) 与 [PROGRESS](PROGRESS.md) 2026-11-25 记录；三轮 12 次请求、0 技术错误。

## D029：PR #3 恢复与证据链兼容修复（2026-11-30）

- **背景**：独立负例发现部分阶段检查点未用于续跑、历史提示只有索引，以及冲突后逻辑身份和物理快照路径的处理不完整。
- **实施细化**：恢复从已保存 EVIDENCE/Proposal/Gate/Revision/Conflict/Update 继续，复用原运行与预算；只有无法确认环境终局的任务才走人工暂停/放弃。此条澄清 D026 的“未完成任务”边界，不允许重放未知动作。
- **兼容性**：`ProposalContext` 增加 `history_experiences/history_runs`，使用历史索引时必须传入完全对应的正文与运行证据；无历史调用不变。服务复用原 S5 `ExperienceStore`，原 S5 源码及接口保持不变；旧会话可从已有阶段证据补齐 ExperienceStore。
- **身份与发布**：P0/P1/冲突候选共享 `update_id`，冲突不重置质量修订次数或扩大证据集；新物理快照 ID 按 `update_id + base_digest` 哈希生成，旧 Prepared 保留，禁止覆盖。已发布旧格式快照仍按原指针读取，无需迁移。Gate 的 update/proposal/revision 身份必须一致，幂等提交仍核对侧车和摘要；S6 发布前同步落盘完整快照文件。
- **不变项**：最多一次冲突重生；重生后仍需质量修订则保守暂停，沿用 D026。L0/L1/L2 阈值、Golden Cases 人工结论及 G07 的 A 决策不变。
- **验证**：第一轮 281 项全量通过；第二轮新增 14 项阶段崩溃及证据回归，定向 138 项通过。最终全量结果见 [审查记录](reviews/S6-PR3-REVIEW-2026-11-30.md)。本次真实 API 请求 0。

## D030：S6 会话级真实调用预算保护（2026-11-30）

- **授权与范围**：独立审查发现正式规格第 8 节的全局预算缺失；项目负责人明确批准本次补齐保护并用 Mock 验证。此批准不包含任何真实 LLM 调用或新实验。
- **实施**：新增服务层 `api_budget`，由 `LearningSession` 自动包装获准的真实客户端。动作、Generator、Reviewer 共用会话级请求数、Token 和费用限额；每任务更新 12 次上限继续独立生效。
- **计费边界**：角色配置显式给出模型、单请求输入/输出 Token 上界、最高计费价格及币种，无付费默认值。先持久预留最坏情况再请求，不按缓存优惠或实际较低用量退还；失败和未知用量不当成零。真实启用前必须重新确认供应商当前上界和价格，这不是账单预测。
- **恢复**：账本记录配置摘要、角色及每次预留，检查点记录已预留次数；账本写入后检查点未推进的单条窗口可以补齐。配置变更、记录减少/重复/不一致均暂停；`resume` 不重置全局预算。返回用量超出预留则暂停并保留异常。
- **接口**：`S6Settings.global_api_budget` 为可选的新配置；缺失时离线不受影响，真实客户端在动作执行前被拒绝。`SessionCheckpoint.api_request_count` 默认为 0，旧离线检查点兼容。S4/S5 源码和公开契约不变。
- **证据**：15 项本地 Fake 回归，覆盖跨角色共享额度、三类硬限制、超时/崩溃、重启/人工恢复、账本删除及异常用量；真实 API 0。接口与限制见 [预算说明](modules/api_budget.md)。

## D031：S7 期间 Proposal/Reviewer 提示词的 Schema 合规性迭代（2026-12-08）

- **背景**：S6 的 Prompt 直到 S7 首次接入真实 DeepSeek 多任务运行时才暴露结构性问题。Round 1 中 18 份提案有 15 份因 `TARGET_VERSION_MISMATCH` 被 L0 拒绝；Round 2 首轮 C2 在 task 5 因「NO_CHANGE 携带 skill_draft」连续格式失败而熔断；修复后又暴露 `skill_draft.source_experience_ids` 非子集；再修复后暴露 Reviewer 输出「PASS 携带 issues」。这些均为真实模型行为与严格校验器之间的契约不一致。
- **决策**：仅修改提示词文本与修复消息，不改 Schema、不改 L0/L1/L2 判据、不改五维语义、不改 12 次请求上限与格式修复次数上限。生成器 `s6-proposal-json-v1 → v5`（v3 明确 `target_version` 与 `source_ids` 语义；v4 列出五操作的字段互斥；v5 补交叉字段规则并附合法示例）；Reviewer `s6-review-v1 → v2`（明确 PASS 必须 `issues=[]` 且 `repairable=false`，并附示例）。
- **备选**：（a）放宽校验器接受 PASS+issues——否决，会使非 PASS 信号被静默吞掉，破坏闸门的可审计性；（b）提高 `format_repairs` 上限到 2——已否决，S6 已批准值 1，且存在 `test_config_cannot_raise_approved_caps` 回归专门锁定；（c）在代码里自动规范化模型输出——否决，等于让确定性代码猜测模型意图。
- **理由**：规则本是已批准设计，问题在于提示词未把规则写清。把契约明确地告诉模型，比放宽校验或静默修复更保留可审计性。
- **影响**：历史校准记录（2026-11-23，prompt v1）**保持原样不回溯**，`configs/s6-gate-calibration.example.yaml` 仍保留 v1 以维持预注册可复现性；D028 的「不调 L2 Prompt/阈值来凑 G07 ACCEPT」约束依然成立——本次修改目的是消除格式失败，未重新运行校准案例，也未以任何校准结果为依据。S6 的 Mock 默认配置与 S7 配置使用新版本。
- **验证证据**：容器内 330 项测试通过（含新增的提示词契约与修复消息回归）；修复后 C2 学习阶段 36/36 完成且 0 次 `UPDATE_ERROR`（修复前同一环节连续 3 次失败即熔断）；Round 2 四组结果见 [S7 实验记录](reviews/S7-EXPERIMENT-RESULT-2026-12-08.md)。

## D032　S7 课程四组对比采用独立留出的 valid_seen 任务（2026-12-14）

- **背景**　官方 `valid_unseen` 的 134 个 Text-only 关卡中，102 个已列入历史池或运行记录。剩余 32 个，灯光仅 1 个。复用已参与调试的关卡会污染最终评估。
- **负责人选择**　从项目未使用的官方 `valid_seen` 留出 60 关，六类各 10 关。本轮学习从 `train` 独立选择 48 关，六类各 8 关。学习与保留集的房间编号互斥。其余 32 个 `valid_unseen` 不混入。保留集不参与调参或生成 Skill。
- **结果口径**　`TaskSpec.dataset_split=test` 代表项目用途，`game_id` 和 `trial_dir` 保留官方来源。报告统一称为“项目独立保留集（ALFWorld valid_seen）”。此隔离只对本轮学习池成立，不能宣称官方分布外成绩或所有历史实验均未见过这些房间。
- **边界**　负责人本次确认了数据来源和划分。四组实际运行与共享预算另行批准。任务状态和验收权不变。详见[数据、配置与预算](reviews/S7-COURSE-PLAN-2026-12-14.md)。

## D033：S6 合并验收归档与分支清理（2026-11-30）

- **依据**：项目负责人在 PR #3 的独立审查 Approve 后手动合并，并要求清理旧分支、同步阶段文档。GitHub 核实合并提交 `2d167eaa2c2f764f476c2462574788fb4dfa8802`，包含最终修复 `e023e7d`。
- **状态**：依据上述合并与收尾授权，TASK 004 / T6.8 记录为 Done，主负责人仍为李子珅。合并提交与 310 项测试通过的版本完整 tree 相同；不把既有测试伪称为本次新跑的业务回归。
- **清理**：`feat/s6-skill-evolution`、`codex/docs-s6-reviewer-calibration` 均已完整进入 main，没有独有提交或未结束 PR；删除本地/远端引用，保留提交、审查与实验记录。收尾文档按团队 PR 流程单独发布。
- **不变范围**：S6 技术机制、S4/S5 历史、G07 的 A 决策、真实 API 授权边界和 S7/S8 目标不变。截至 S6 合并当日，S7 尚无正式 TASK、负责人和实验预算，不自动开工。
- **证据**：[收尾记录](reviews/S6-MERGE-CLOSEOUT-2026-11-30.md)、PR #3 合并与审查记录；本次只修改文档，真实 API 0。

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
