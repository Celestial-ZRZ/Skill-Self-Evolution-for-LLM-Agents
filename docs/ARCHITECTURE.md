# 系统架构与执行接口

> TASK 001/S4 的历史验收见原记录；S5 修复与接口见 [S5 审查记录](reviews/S5-2026-11-09.md)。2026-11-16 已核实 S5 PR #1 合并 main（`0d8d50c`）。**S6 TASK 004 In Review；T6.0 G1 审查于 2026-11-18 通过，T6.1–T6.7 已实现，T6.8 离线材料完成、Golden Cases 人工审查已于 2026-11-25 通过，PR #3 已创建（Reviewer 赵睿哲）**，详见 [S6 实施规格](S6_IMPLEMENTATION_SPEC.md)、[T6.0 审计记录](reviews/S6-T6.0-CONTRACT-AUDIT-2026-11-16.md) 与 [G1 清单](reviews/S6-T6.0-G1-CHECKLIST-2026-11-18.md)。

## 1. 目标

构建在 ALFWorld Text-only 环境中可运行、可观测、可复现的 Agent，并让 Skill 的产生、存储、检索、注入、更新和评估能够独立验证。后续可将 Skill 能力暴露给其他 Agent，但本阶段不开发通用服务接口。

## 2. 模块

| 模块 | 职责 | 第一阶段约束 |
|---|---|---|
| Environment Adapter | `reset` / `step` / 任务反馈及成功判定 | 首先适配 ALFWorld Text-only |
| LLM Client | 调用固定模型、记录配置/错误/用量 | 不硬编码模型 ID 和密钥 |
| Agent Loop | 读取观察、模型决策、执行动作、循环直至结束 | 限步数、处理非法动作与超时 |
| Experience Logger | 保存任务、动作、观察、终止状态与反馈 | 结构化 JSONL，不能记录密钥 |
| Skill Library | Skill 持久化、检索和版本信息 | JSON/JSONL 起步 |
| Skill Evolution | 提取、门控、修改/合并/淘汰 | 后续选一个机制重点研究 |
| Experiment Runner | 执行对照组、统计、保存日志 | 模型/任务/预算尽量一致 |

## 3. 数据流

```text
任务 + 初始观察
       │
       ▼
检索 Skill（按实验模式可关闭） ──── Skill Library
       │                              ▲
       ▼                              │
   Agent Loop ── LLM Client         Skill Evolution
       │                              ▲
       ▼                              │
Environment Adapter                  │
       │                              │
       └── 观察 / 动作轨迹 / 成败结果 ── Experience Logger
```

实际实现时需区分“单任务内 Agent Loop”与“跨任务 Skill 演化”。任何来自测试集的信息不得不经声明写回后续测试的技能库。

## 4. 关键解耦约束

- Skill 核心只依赖**通用任务、经验、反馈结构**，不要 import ALFWorld 内部模块。
- Environment Adapter 封装 ALFWorld 的实际调用方法与返回格式；先查官方 API，再实现接口。
- 配置由统一入口加载；日志保存模型、提示词版本、Skill 快照及任务 ID。
- 实验组之间的数据和技能快照必须可隔离，防止前组污染后组。
- AI 编程工具不是实验 Agent，不应直接影响实验评价。

### S4 模型客户端

`skillevo.llm.LLMClient` 暴露 `description` 和 `complete(messages) -> Completion`。返回值包含可见文本、服务实际返回的模型 ID、结束原因和可选输入/输出 Token 数。Mock 默认从当前提示中的合法动作选第一项，可给单元测试提供脚本化输出。DeepSeek 通过环境变量读取密钥，只向官方 HTTPS 端点发送请求，对超时和 HTTP 错误直接返回结构化诊断。

2026-11-06 核对官方文档时列出的 ID 为 `deepseek-flash`、`deepseek-v4-pro`。项目运行时由配置选择模型、推理模式和输出预算。用户配置的 `deepseek-flash` 已通过 S4 两轮真实调用验证，记录见 TASK 002。[官方模型列表说明](https://api-docs.deepseek.com/api/list-models/) · [Chat Completions 请求和响应](https://api-docs.deepseek.com/api/create-chat-completion/)

## 5. S4 → S5 → S6 责任边界

- **S4 / Agent Loop**：执行任务，记录环境与模型的客观事实；产出 `TaskRun`。不依赖 Skill 库，不负责经验总结或技能演化。
- **S5 / Experience + Static Skill**：从 `TaskRun` 构建可追溯的 `Experience`，定义 `Skill` 与 `SkillSnapshot`，实现持久化、确定性检索与静态上下文注入；初始库为固定快照。
- **S6 / Evolution**：根据当前与历史 Experience 生成保守增量 SkillUpdateProposal；通过共同 L0 与可选 L1/L2 五维质量门控，使用不可变快照和任务边界原子提交实现 ADD、REVISE、RETIRE、NO_CHANGE；不进行逐候选 ALFWorld 实证门控。
- **S7**：实验验证，暂不建立阶段 TASK；仍在 `ROADMAP.md` 与 `EXPERIMENT_PLAN.md` 中保留阶段目标。

第 5.1–5.4 节给出 S4 分支上已离线验证的 Python 接口与数据契约。第 5.5–5.6 节记录 S5/S6 的设计。变更下游依赖的必需字段时，先讨论语义并同步修改测试和文档。

### 5.1 `TaskSpec`：任务身份与数据划分

| 字段 | 要求 | 含义 |
|---|---|---|
| `task_id` | 必需，字符串 | 同一底层任务的稳定标识；不等于一次运行 ID |
| `task_text` | 必需，字符串 | 环境给出的任务目标文本 |
| `environment` | 必需，字符串 | 如 `alfworld-text` |
| `dataset_split` | 必需，枚举 | `train` / `validation` / `test`；必须来自实际任务池配置，不由 LLM 猜测 |
| `seed` | 适用时记录 | 环境/抽样种子；环境不支持时使用 `null` 并写明限制 |
| `game_id` / `task_type` | 可选 | 可稳定识别关卡及进行任务类型分析的元数据 |

一次任务可执行多次：`task_id` 稳定，**每次尝试分配新的 `run_id`**。测试任务不得用于构建 Skill 或优化门控。

S4 的 `skillevo.contracts.TaskSpec` 是可独立解析的 Pydantic 类型。`AlfworldEnvironment.task_spec(task_text, seed)` 从单个训练 trial 的目录生成 `alfworld:<数据版本>/train/<任务类型及场景>/<trial>`，校验实际训练池路径。`reset(task)` 核对真实 gamefile 与初始观察中的目标。预先声明目标文本使 reset 失败时仍可识别所尝试的任务。

`skillevo.environment.TaskEnvironment` 提供 `reset(task)`、`step(action)` 与 `close()`。前两者返回 `Observation(text, admissible_actions, done, won, truncated, score)`。当前 S3 的 TextWorld Limit 包装器把达到步数上限合并到 done 中。适配器按真实执行步数与原生上限识别未取胜的限步终止，保留原始 done/won。

### 5.2 `StepRecord`：执行轨迹中的一次决策/动作

最少包含 `step_index`（从 0 开始）、`observation_before`、`admissible_actions`、`action`、`observation_after`、`done`、`won`。优先从环境读取可执行动作列表，并明确验证模型动作是否合法；模型输出不可直接当成环境成功判定。

- 正常调用环境的步骤，记录实际动作与实际返回反馈。
- 如果模型异常、解析失败或调用环境前出错，允许 `action` / `observation_after` 为 `null`，并记录结构化 `error`；不得伪造已执行动作。
- `score`、单步用量、错误详情等可选，但应在可获取时保存；不要求记录模型不可见的内部推理。

### 5.3 `TaskRun`：跨阶段稳定的原始事实记录

`TaskRun` 是一次 Agent 执行的汇总，不是 Skill，也不是 LLM 对任务的反思。至少包含：

- `schema_version`、`run_id`、`task: TaskSpec`；
- `model`：provider、实际模型 ID、关键参数、提示词版本；
- `execution`：无 Skill / 静态 / 动态模式、步数上限、`skill_snapshot_id`、`injected_skill_ids`；
- `initial_observation`、`steps: StepRecord[]`；
- `result`：`success`、`termination_reason`、`step_count`、可选错误信息；
- 可用时记录 `usage`、环境/代码版本及时间戳，**不记录密钥**。

S4 至少支持 `mode=no_skill`；S5/S6 在**不改变核心 Agent Loop**的前提下启用其余模式。环境反馈中的 `won` / 真实终止信息用于判断成功；`termination_reason` 必须区分 `success`、`environment_failure`、`step_limit`、`invalid_action`、`model_error`、`environment_error` 等实际原因（具体枚举在 S4 测试中冻结）。

阶段分支上的 `skillevo.agent.AgentLoop(environment, client, *, max_steps)` 接受可替换的环境与客户端。`run_task(task, context=None)` 返回 `skillevo.contracts.TaskRun`。提示协议 `s4-actions-json-v1` 使用当前任务、初始与当前观察、合法动作、同一 run 的动作及反馈。模型须返回一个形如 `{"action":"look"}` 的 JSON 对象。每个决策最多调用一次模型，格式或合法性检查失败立即结束该次尝试。

`schema_version="1.0"`。决策下标从 0 开始，`result.step_count == len(steps)` 包括失败的决策。收到环境反馈才填写 `action/observation_after/done/won/score`。发出合法动作后环境抛错时，`attempted_action` 保留发出的命令。初始化失败仍保留 TaskSpec、run_id 和结构化错误，初始观察为空。客户端返回的模型 ID 按步记录，顶层保留请求 ID 及最近一次已知响应 ID。Token 缺失用 null，部分用量可在单步中读取。

正常终止有 `success`、`environment_failure`、`step_limit`。异常终止有 `invalid_output`（JSON 格式）、`invalid_action`（动作不在合法列表）、`model_error`（如 timeout、HTTP 错误）、`environment_error`（如 reset/step 失败）。关闭环境若抛错，单列 `cleanup_error`，保留已观察到的任务结果。

#### 读取和恢复 JSONL

`skillevo.runlog.run_logged_task(loop, task, output_dir, context=None)` 返回 `TaskRun`。每次运行分配一个 UUID，在 `<output_dir>/<run_id>/run.jsonl` 写入一条 UTF-8 记录。默认输出目录是 `logs/s4`。不同进程可各自运行到同一输出目录。传给 CLI 的 `--code-revision` 随记录保存。

```python
from pathlib import Path
from skillevo.contracts import TaskRun
from skillevo.runlog import read_task_runs

schema = TaskRun.model_json_schema()
for run in read_task_runs(Path("logs/s4")):
    print(run.run_id, run.task.task_id, run.task.dataset_split,
          run.result.termination_reason, len(run.steps))
```

Reader 接受单个 JSONL 文件、一次运行的目录或日志根目录。逐行校验版本、必需字段、步骤顺序、环境反馈、用量和结果一致性，遇到损坏行会报告文件名与行号。读取仅需 Python 与 Pydantic。S5 可用 `run_id` 关联单次经验，用 `task.task_id` 对齐重复尝试，用 `task.dataset_split` 隔离数据。

写入与恢复在项目 Linux 容器中运行。执行器在 reset、每次决策前和取得最终结果后原子替换 `pending.json`。正常结束后发布 `run.jsonl` 并移除检查点。进程中断后，在容器中运行 `python -m skillevo.runlog recover logs/s4/<run_id>`。恢复命令先获取该运行的写锁，保留已落盘的终局，或将最后一次确认的前缀标记为 `interrupted`。检查点以后的动作、结果及费用可能未知，恢复过程只处理本地文件。重复恢复返回同一记录。普通 Reader 只扫描已发布的轨迹。

### 5.4 上下文注入接口（S4 已提供，S5 实现调用方）

`AgentLoop.run_task(task, context=None)` 用于内存执行。需要同时保存日志时，S5 可调用以下接口。调用方负责提供上下文文本、来源、冻结快照与对应 ID。

```python
from pathlib import Path
from skillevo.contracts import InjectedContext
from skillevo.runlog import run_logged_task

def run_with_static_context(loop, task, content, source, snapshot_id, skill_ids):
    context = InjectedContext(content=content, source=source,
                              skill_snapshot_id=snapshot_id, skill_ids=tuple(skill_ids))
    return run_logged_task(loop, task, Path("logs/static"), context=context)
```

`mode` 默认是 `static_skill`，也接受 `dynamic_skill`。循环仅在本次提示中加入 `content`，对应来源、快照、ID 分别落在 `execution.context_source`、`skill_snapshot_id`、`injected_skill_ids`。S4 基线入口总是传 `None`，记录 `mode=no_skill`。注入与运行间隔离仅使用合成上下文测试。

### 5.5 `Experience` / `Skill` / `SkillSnapshot`（S5 实现）

- `Experience`：至少 `experience_id`、`run_id`、`task_id`、`dataset_split`、`success`、`summary`、`lessons`、`analysis_source`、`verification_status`。不重复复制完整原始轨迹；分析性结论应区别于环境事实，标注是否经过验证。
- `Skill`：至少 `skill_id`、`skill_name`、`description`、`applicable_conditions`、`procedure`、`source_experience_ids`、`version`、`status`。`procedure` 应提炼通用操作原则，避免硬编码物体/容器编号。
- `SkillSnapshot`：冻结且可识别的技能集合，保存快照 ID、构建来源/版本及 Skill ID 与版本对应关系。静态组在测试期间只读；不同实验组持有隔离的库副本或快照。
- 初版存储采用 JSON/JSONL，检索采用**可复现的任务文本/任务类型关键词排序**；Top-k 由配置指定，`3` 可以作为调试默认值，但正式取值待验证集确认。
- S5 可以采用来源清楚、仅来自学习任务的预构建种子 Skill 来验证静态模式；不得把人工编写的静态库冒充自动演化成果。自动候选提取和更新机制交由 S6。

**S5 历史实现记录（截至 2026-11-09）**：上述设计及证据归档已落地为七个模块，接口与示例见 [`docs/modules/`](modules/README.md)。当时 R1–R8 修复通过回归并推送；2026-11-16 已核实合并提交 `0d8d50c` 包含这些修复。以下是 S5 已实现接口，**不是 S6 已实施的声明**。

| 模块 | 职责 |
|---|---|
| `skillevo.experience` | `Experience` + `build_experience(run)` 确定性派生 |
| `skillevo.experience_store` | Experience JSONL 原子逻辑追加/去重/损坏行诊断（单写进程） |
| `skillevo.skill` | `Skill`、`SkillSnapshot`（不可变）、`build_snapshot` |
| `skillevo.skill_store` | 快照目录保存/加载，Schema、完整版本集合与 `digest` 校验 |
| `skillevo.retrieval` | 关键词检索、确定性 tie-break、核对快照完整内容后渲染 `InjectedContext` |
| `skillevo.static_skill` | 配置加载、`run_static_task`、`--check/--preview` 自检 |
| `skillevo.evidence` | 校验来源事实、重复 ID 与快照关联，向新目录完整发布证据包 |

种子快照为 `skills/seed-v1`（5 条人工整理原则，`manifest.json` 记录 digest），由 `scripts/build_seed_snapshot.py` 可复跑生成。容器内 139 项回归及单个 train 关卡的 Mock/oracle 静态运行已独立复验；oracle 成功不代表模型能力或 Skill 贡献，见 [`HANDOFF-S5.md`](HANDOFF-S5.md)。

S5 CLI 的 `max_steps` / `experiment_id` 按 CLI > S5 配置生效，S4 任务配置不覆盖二者。返回码 0 表示正常完成（可能未取胜），1 表示有日志的执行/清理故障，2 表示配置或输入输出错误；成功应读取 `TaskRun.result.success`。`--code-revision` 可记录执行代码版本。

S6 接入时还需在调用层筛出 Active Skill、显式创建 `dynamic_skill` 上下文，并保留新旧快照/版本历史。当前检索器不按状态过滤，`render_context` / `run_static_task` 固定为静态模式，不能直接将其输出当作动态运行记录。

### 5.6 新版 S6：证据约束的 Skill 自进化（T6.1–T6.7 已实现，T6.8 离线材料完成、人工审查通过，PR #3 已创建）

原 2026-11-09 逐候选 ALFWorld 配对验证、强制 Probation 晋升方案**已被 2026-11-12 的新机制替代**，旧稿仅保留作历史记录。唯一详细规格见 [`S6_IMPLEMENTATION_SPEC.md`](S6_IMPLEMENTATION_SPEC.md)，正式开发任务见 [`TASKS/004`](TASKS/004-S6-SKILL-EVOLUTION.md)。

```text
TaskRun → Experience → 当前及历史相关 Experience（Top-5）
  → 单份 SkillUpdateProposal（ADD/REVISE/RETIRE/NO_CHANGE）
  → L0 来源/结构/版本校验（Naive 与 Gated 共用）
  → [仅 Gated：L1 有限事实核验 + L2 五维质量评审 + 最多一次定向修订]
  → 确定性更新器 → PREPARE → COMMIT（原子切换会话 Active 引用）
  → 下一 Episode 注入新发布的 Active Skill
```

**已实现模块（2026-11-18）**：

| 模块 | 职责 |
|---|---|
| `skillevo.evolution` | `RunProvenance`、`HistoryEntry`、`SessionMetadata`、`ActivePointer`、`SessionCheckpoint`、`TaskBudgetState`、`PauseState` 纯数据契约 |
| `skillevo.evolution_store` | 每会话目录、Active/检查点/历史/溯源、预算与暂停状态、outcomes/stages 记录、不可变会话快照、updates 日志与 fcntl 单写者锁 |
| `skillevo.dynamic_skill` | 只注入 active 的动态上下文、空库合成视图、`RunProvenance` 构造与 Top-5 历史检索 |
| `skillevo.evolution_loop` | `S6Settings`、Proposal/修订/冲突重生成、L0/L1/L2/Gate、PREPARE/COMMIT/RECOVER 更新器、`UpdateBudget` 持久计数/熔断与固定顺序的 `LearningSession` 闭环 |
| `skillevo.api_budget` | 三角色共享会话级真实请求/Token/费用预留账本；缺失配置拒绝真实调用，未知用量不退还，重启/人工恢复不重置 |

T6.7 已补齐冲突重生成编排、持久请求计数、暂停/恢复、连续错误熔断与阶段审计；2026-11-23 已完成 262 项容器级离线复跑；Golden Cases 人工审查已于 2026-11-25 通过，PR #3 已创建（Reviewer 赵睿哲）。

- 生成器复用 S5 ExperienceStore，使用当前 Experience + 最多五条历史经验；按 task_instance_id 去重，不读取未来任务。
- LLM 负责提出 Proposal 和质量维度判断，确定性代码负责操作合法性、版本分配、三分类决策和最终发布。每任务最多一份逻辑 Proposal。
- **Generator 与 Reviewer 采用逻辑独立的调用上下文和 Prompt**，默认可配置同一基础模型，接口上允许以后替换 Reviewer；L2 独立读取任务原始证据，不能仅信任 Generator 的解释。Golden Cases 离线验证程序行为；真实 Reviewer 的可靠性评估需要另行授权。具体见 [`S6_REVIEWER_CALIBRATION.md`](S6_REVIEWER_CALIBRATION.md)。
- L2 五维：D1 证据一致性、D2 可泛化性（核心），D3 可执行性、D4 适用条件、D5 库内一致性；只有全部 PASS 才直接 ACCEPT，可修复问题最多修订一次。
- RETIRE 独立停用需两个不同任务实例的真实来源与可定位问题；合并是单提案原子 REVISE+RETIRE，完全重复 NO_CHANGE。
- 默认以五条 S5 人工种子初始化，允许空库测试；发布后新 Skill 直接 Active；保留 candidate/probation 字段兼容但 S6 不主动进入这些状态。
- 每个 Episode 使用固定快照；新版本只在任务边界提交，旧版本、原始来源和审核记录不可变。通过 PREPARE/COMMIT/RECOVER、update_id 和单写者锁保证发布/恢复幂等。
- 更新相关请求共享每任务持久预算：总请求 12 次、技术重试 2 次、格式修复 1 次、质量修订 1 次、冲突重生成 1 次；连续 3 次 UPDATE_ERROR 或 2 次 RUN_ERROR 暂停，人工 `resume` 后才继续。可信阶段记录可续跑；缺乏已确认环境终局的任务必须人工核验/放弃，不重放动作。
- 2026-11-30 审查补齐：`evolution_loop` 通过公开 `ExperienceStore` 保存并验证正文，历史提示同时提供所选 Experience/TaskRun；`ProposalContext` 增加对应字段。S5 模块不变；新物理快照 ID 包含基线摘要以隔离冲突候选，逻辑 update_id 保持稳定，详见 [D029](DECISIONS.md#d029pr-3-恢复与证据链兼容修复2026-11-30)。
- 离线测试真实 API 请求必须为 0；真实 DeepSeek/ALFWorld 冒烟需另行授权。S6 不验证实际成功率提升。
- 真实入口的预算保护已于 2026-11-30 审查补齐：显式配置 `global_api_budget` 的角色用量/价格上界，先持久预留再请求；模型/上界/价格需在真实授权时核对。旧离线配置与检查点兼容，见 [D030](DECISIONS.md#d030s6-会话级真实调用预算保护2026-11-30) 和 [模块说明](modules/api_budget.md)。

## 6. 实施前核对事项

- S4/S5 公共契约以实际 main 源码和 `docs/modules/` 为准；2026-11-16 已静态核对公开入口及七个模块的接口表与 `__all__`，并完成 T6.0 字段映射审计（见 [T6.0 记录](reviews/S6-T6.0-CONTRACT-AUDIT-2026-11-16.md)）。T6.0 同时在 WSL Linux 环境运行 S4/S5 回归；不把静态检查当作运行验证。
- S6：T6.0 G1 已于 2026-11-18 通过，字段映射、历史排序稳定规则与侧车 Schema 已冻结；T6.1–T6.7 已实现会话、Active 视图、运行溯源、历史检索、Proposal/L0、Quality Gate/一次修订、确定性五操作与原子提交、固定任务顺序的 Naive/Gated 多任务闭环，以及持久预算、熔断、暂停/恢复和冲突重生成。T6.8 已完成离线验收材料、Golden Cases 审查表与真实 Reviewer 校准模板（2026-11-18 为 257 项；2026-11-25 加入校准工具后全量 272 项通过），人工审查已于 2026-11-25 通过，PR #3 已创建（Reviewer 赵睿哲），**不允许复活已取消的逐候选实证门控**。
- TASK 004 已进入 In Review（PR #3，Reviewer 赵睿哲）；S6 离线交付以 0 次真实 API 为基线，2026-11-23 可选门控校准试点已另行执行 12 次请求；后续真实 API 权限与全局费用预算仍需单独确认，不沿用 S4 的付费授权。

如需修改已批准公共契约或演化规则，先更新 `DECISIONS.md` 并审查兼容性；无实测不能描述为已实现。
