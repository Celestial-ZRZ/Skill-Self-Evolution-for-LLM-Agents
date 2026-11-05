# 系统架构（规划版）

> TASK 001 已通过官方 `AlfredTWEnv` 验证文本交互。S4 在阶段分支实现，当前测试记录见 [TASK 002](TASKS/002-S4-AGENT-LOOP.md)。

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

2026-11-06 核对官方文档时列出的 ID 为 `deepseek-flash`、`deepseek-v4-pro`。项目运行时由配置选择模型、推理模式和输出预算，真实模型的账户可用性仍待预算批准后验证。[官方模型列表说明](https://api-docs.deepseek.com/api/list-models/) · [Chat Completions 请求和响应](https://api-docs.deepseek.com/api/create-chat-completion/)

## 5. S4 → S5 → S6 责任边界（已确认设计，尚未实现）

- **S4 / Agent Loop**：执行任务，记录环境与模型的客观事实；产出 `TaskRun`。不依赖 Skill 库，不负责经验总结或技能演化。
- **S5 / Experience + Static Skill**：从 `TaskRun` 构建可追溯的 `Experience`，定义 `Skill` 与 `SkillSnapshot`，实现持久化、确定性检索与静态上下文注入；初始库为固定快照。
- **S6 / Evolution**：根据学习任务轨迹自动产生候选 Skill；经 LLM 初筛与预算受限的 ALFWorld 实证验证，再进行候选状态转换、修订和淘汰；保留完整证据与版本历史。
- **S7**：实验验证，暂不建立阶段 TASK；仍在 `ROADMAP.md` 与 `EXPERIMENT_PLAN.md` 中保留阶段目标。

以下是跨阶段的**最小字段与语义约定**，不是已经落地的 Python 类型。S4 负责人可在不破坏语义的前提下完善可选字段和类型注释；若要更改下游依赖的必需字段，先更新本文件及测试，再完成阶段交接。JSON 示例仅说明结构，不代表已经真实执行。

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

一个便于 S5 消费的示意结构：

```json
{
  "schema_version": "1.0",
  "run_id": "run-example-001",
  "task": {
    "task_id": "alfworld-example-001",
    "task_text": "Put an alarm clock on the table.",
    "environment": "alfworld-text",
    "dataset_split": "train",
    "seed": 0
  },
  "model": {
    "provider": "deepseek",
    "model_id": "<configured-model-id>",
    "parameters": {},
    "prompt_version": "baseline-v1"
  },
  "execution": {
    "mode": "no_skill",
    "max_steps": 30,
    "skill_snapshot_id": null,
    "injected_skill_ids": []
  },
  "initial_observation": "<environment observation>",
  "steps": [
    {
      "step_index": 0,
      "observation_before": "<observation>",
      "admissible_actions": ["look", "go to sidetable 1"],
      "action": "go to sidetable 1",
      "observation_after": "<environment feedback>",
      "done": false,
      "won": false
    }
  ],
  "result": {
    "success": false,
    "termination_reason": "step_limit",
    "step_count": 30,
    "error": null
  },
  "usage": {"input_tokens": null, "output_tokens": null}
}
```

以上示例省略了后续步骤，**不是一条自洽的真实执行记录**，不能作为测试通过的证据。

### 5.4 上下文注入接口（S4 预留，S5 实现调用方）

Agent Loop 允许上层提供**可选的结构化附加上下文**，但不得 import Skill Library。例如：

```python
def run_task(task: TaskSpec, context: InjectedContext | None = None) -> TaskRun:
    ...
```

`InjectedContext` 建议包含：`content`（提供给模型的文字）、`source`（如 `skill_library`）、`skill_snapshot_id`、`skill_ids`。S4 无 Skill 模式传 `None`，并在 `TaskRun` 中记录未注入；S5 使用冻结库检索后构建上下文；S6 复用同一接口。Python 函数形式可根据项目工程实现调整，**上下文可选、来源可追溯、核心循环不依赖技能库**这三项语义不可省略。

已实现的 `skillevo.contracts.InjectedContext` 接受上述四个字段，可选 `mode` 默认为 `static_skill`，也支持 `dynamic_skill`。调用方负责构造上下文。循环仅将 content 加入本次用户消息，并记录 source、快照和 Skill ID。默认 CLI 始终传入 None。接口测试使用合成文本验证注入以及不同运行间的隔离。

### 5.5 `Experience` / `Skill` / `SkillSnapshot`（S5 实现）

- `Experience`：至少 `experience_id`、`run_id`、`task_id`、`dataset_split`、`success`、`summary`、`lessons`、`analysis_source`、`verification_status`。不重复复制完整原始轨迹；分析性结论应区别于环境事实，标注是否经过验证。
- `Skill`：至少 `skill_id`、`skill_name`、`description`、`applicable_conditions`、`procedure`、`source_experience_ids`、`version`、`status`。`procedure` 应提炼通用操作原则，避免硬编码物体/容器编号。
- `SkillSnapshot`：冻结且可识别的技能集合，保存快照 ID、构建来源/版本及 Skill ID 与版本对应关系。静态组在测试期间只读；不同实验组持有隔离的库副本或快照。
- 初版存储采用 JSON/JSONL，检索采用**可复现的任务文本/任务类型关键词排序**；Top-k 由配置指定，`3` 可以作为调试默认值，但正式取值待验证集确认。
- S5 可以采用来源清楚、仅来自学习任务的预构建种子 Skill 来验证静态模式；不得把人工编写的静态库冒充自动演化成果。自动候选提取和更新机制交由 S6。

### 5.6 S6 质量门控与演化状态（机制方向已确认）

`TaskRun → Experience → Candidate Skill → LLM 初筛 → ALFWorld 小规模对照验证 → 状态转换 / 修订 / 淘汰`。

- 候选状态：`Candidate`（待初筛）、`Probation`（证据积累中）、`Active`（可正式检索）、`Retired`（停用）。状态变化与 Skill 版本均须保留证据、时间和来源。
- LLM 初筛可检查轨迹一致性、泛化表达、重复和冲突；LLM 打分只作为估计，**不是 Skill 的真实贡献或成功率**。
- 对初筛通过的候选，在隔离的学习/验证任务中、预算上限内，使用可比设置评估“带候选 Skill”和“不带候选 Skill”的执行结果；尽量只改变候选的注入状态，避免同时改变任务/模型/其他 Skill。
- 环境的成功结果作为实证依据；使用后成功率不等于因果贡献。证据不足时保留 `Probation`，不强制晋升。
- 自动决定晋升、修订、合并或淘汰；运行过程中**不要求逐条人工批准 Skill**，研究者预先批准机制、任务池边界与费用预算。
- 候选验证任务、LLM/环境调用开销、Token、终止原因、原始轨迹、Skill 版本均可追溯；绝不利用保留测试任务反馈更新库或门槛。
- 每条候选的验证次数、通过门槛、总预算、阈值、评分公式、重复冲突算法仍**待 S6 方案细化及开发前批准**，不得将示例数值写成已确定标准。

## 6. 待实现前确认的事项

- S4：实际 ALFWorld 任务 ID 与 split 标注来源、模型动作解析协议、枚举/错误类型、日志落盘与异常恢复细节，需由负责人实现并提供自动测试。
- S5：Experience 分析器与种子 Skill 的具体生成方式、关键词分词/排序细节、快照格式及一致性检查。
- S6：验证任务池与正式测试集的严格隔离、候选验证预算、通过阈值及日志/费用治理。

如需修改已确定的阶段边界或公共字段语义，先记录 `DECISIONS.md`，同步更新 S4–S6 TASK 和测试。未经实测不得将本设计文档描述为已实现。
