# TASK 002 — S4 无 Skill Agent Loop 与执行日志

> **状态：Done**。2026-11-06 项目负责人验收后明确批准 Done、直接合并与推送。阶段成果已快进合并到 `main@939966b`，合并后 33 项离线测试通过。交付记录见第 8 节。

## 1. 基本信息（负责人确认）

- 对应阶段：S4
- 主负责人：赵睿哲
- 实施分支：`feat/s4-agent-loop`，基于本地 `main@16b26e4`，范围批准记录为 `95e8508`。交付时已配置远端 `origin`，对应 [GitHub 仓库](https://github.com/Celestial-ZRZ/Skill-Self-Evolution-for-LLM-Agents)。
- 前置依赖：TASK 001（S0–S3）已验收；以最新 `main` 的真实代码为准。
- 范围批准：2026-11-06 由项目负责人确认从 `Draft` 转为 `Ready`。本次授权本地实现、测试和提交。真实模型调用另行批准。
- 付费 API 授权：2026-11-06 项目负责人明确批准 S4 根据需要调用真实 API，无需每次请示。本阶段沿用该授权，逐次记录模型、调用限制和实际用量。

## 2. 目标

基于已经验证的 ALFWorld Text-only 环境，完成**不使用历史 Skill** 的轻量 Agent Loop。LLM 能根据任务与当前观察自主选择环境动作，执行多步任务并输出完整、可分析的 JSONL 轨迹。

S3 的演示轨迹回放仅说明环境可用，不能用它替代模型自主决策。

## 3. 已批准的工作范围

### T4.1 环境适配与协议

- 检查现有 `AlfredTWEnv` 调用方式及测试，不重复实现或破坏 S3 成果。
- 设计最小、可测试的环境接口：reset、step、可用动作、观察、done/won 与错误；环境 `won`/真实反馈是成功判定唯一权威来源。
- 环境适配器封装 ALFWorld 返回结构，公共 Agent 模块不直接引用上游内部类型。
- 增加环境接口的单元/集成测试。

### T4.2 LLM Client 与配置

- 设计可替换的 LLM Client 协议和 Mock Client。
- 选择当前实际可调用的 DeepSeek 模型 ID 前，先核实官方 API 文档；不得写死过去讨论的旧 ID。
- API Key 只从安全环境变量或本地 `.env` 获取，不写日志与 Git。
- 实现超时、错误处理、必要的用量统计；在无密钥时仍可运行 Mock 测试。

### T4.3 无 Skill Agent Loop

- 使用任务、当前 observation、合法动作及历史步骤构造提示词。
- 解析模型动作、验证合法性并调用环境；处理格式异常、非法动作、超时和步数上限。
- 正确区分任务成功、环境失败、限步终止和执行错误；保留真实 `termination_reason`。
- 给出可复现的运行入口和配置样例。
- 预留可选、结构化的 `InjectedContext` 扩展点，能保存上下文来源、快照 ID 与 Skill ID；S4 只运行 `None`/无 Skill，不进行检索或提取。
- 明确禁止依赖历史 Skill、Skill Library 或从以往测试结果注入策略。

### T4.4 执行日志与小规模基线验证

- 定义并产出 `TaskSpec`、`StepRecord`、`TaskRun`，字段及语义按 `docs/ARCHITECTURE.md` 第 5 节实施：稳定任务 ID 与唯一运行 ID、split、轨迹、成功状态、终止原因、模型/提示词版本和可选用量；不得伪造成功或遗漏失败记录。
- 将完整 `TaskRun` 按行写入结构化 JSONL；对于模型解析失败、API 错误和环境异常也要留下可分析的终止/错误记录。
- 用 Mock Client 验证主循环、异常分支、日志格式和终止行为。
- 经批准后在**小规模训练/调试任务**上调用真实模型；必须由模型自己决定动作，不回放参考轨迹。
- 记录失败案例，不只报告单个成功关卡。

## 4. S5 交接契约（本阶段必须提供）

- `TaskSpec`：`task_id`、`task_text`、`environment`、`dataset_split`，适用时记录 `seed`；task_id 标识底层任务，不等于每次尝试的 run_id。
- `StepRecord`：`step_index`、动作前观察、可选动作、实际动作、动作后环境反馈、`done/won`，错误时允许空动作及结构化错误。
- `TaskRun`：Schema 版本、run_id、task、model、execution、初始观察、steps、result、可选 usage；成功只能来自环境反馈。
- Agent Loop 必须支持可选的结构化额外上下文，但 **S4 不实现 Skill 检索或持久化**。
- 日志输出提供 JSONL Reader/解析示例与 Schema 测试，验证 S5 可在不依赖 ALFWorld 内部类型的情况下读取。
- 字段枚举、实际 Python 类型、错误恢复细节由 S4 实现并在交接时写回 `ARCHITECTURE.md`；更改必需字段语义需先讨论。

## 5. 明确不包含


- 不实现 Experience-to-Skill 抽取、Skill Library、静态/动态 Skill 或自进化算法（属于 S5/S6）。
- 不开展三组正式对照实验或动用保留测试集（属于 S7）。
- 不开发 Web UI、MCP 或跨 Agent API。
- 不安装、卸载或修改宿主机 Docker Desktop、WSL2 等系统软件。
- 未经授权不运行付费 API 或大量下载数据。

## 6. 验收标准

- [x] Docker 中可运行项目现有 ALFWorld 环境与 Adapter，S3 回归测试通过。
- [x] 无 API Key 时 Mock Client 全部相关测试通过。
- [x] 真实模型在得到预算授权后，能在少量 ALFWorld 调试任务中自主选择并执行动作（不要求保证任务必然成功）。
- [x] 能正确记录成功、失败、限步、非法输出与 API 错误等必要情况。
- [x] `TaskSpec`、`StepRecord`、`TaskRun` 可序列化、解析及测试；成功/失败/错误样例均可读取且稳定关联 run_id/task_id。
- [x] Agent Loop 支持无 Skill 下的可选上下文参数，S5 可以在不修改核心循环的情况下实现注入。
- [x] 有结构化 JSONL 轨迹和可复现启动命令。
- [x] 文档更新、测试证据和已知限制完整；未误用正式保留测试集。
- [x] 负责人验收并确认 Done，阶段成果合并到 main。本次依照 2026-11-06 的明确指示执行直接合并与推送，具体流程调整见第 8 节及 D013。

## 7. 阶段开发记录（阶段负责人更新）

| 子任务 | 状态 | 关键实现 / 验证 | Commit |
|---|---|---|---|
| T4.1 环境适配 | 已实现并本地验证 | 复用 S3 配置和原生环境。稳定训练任务 ID、目标校验、合法动作、原生限步及重复 reset 通过测试。 | `905d355` |
| T4.2 LLM Client | 已实现并离线验证 | 可替换协议、确定性 Mock、DeepSeek 请求与响应解析、超时和脱敏错误。 | `65380fe` |
| T4.3 Agent Loop | 已实现并离线验证 | 无 Skill 默认入口、可选上下文、合法动作校验、真实终止反馈和异常轨迹。训练关卡在 4 步上限结束。 | `2820c3e` |
| T4.4 日志与验证 | 已实现并完成离线、真实模型开发验证 | JSONL 读写与恢复、S5 Reader 已验证。DeepSeek 在同一训练关卡产生限步与成功轨迹，详见下方真实调用记录。 | `9c20e06`，真实验证使用 `cb203ec` |

### 测试记录

| 测试命令或方法 | 结果 | 说明 |
|---|---|---|
| `docker compose run --rm --pull never -T app python -m unittest discover -s tests -p test_alfworld_smoke.py -v` | 2 项通过 | 开工前复验，Linux x86_64，成功与限步终止。保留 TextWorld 的已知 ResourceWarning。 |
| `docker compose run --rm -T app python -m unittest discover -s tests -v`（T4.1） | 6 项通过 | 2 项 S3 回归、4 项协议与适配器测试。 |
| `docker compose run --rm -T app python -m unittest discover -s tests -p test_s4_llm.py -v` | 6 项通过 | 本地 MockTransport 核对请求、实际响应模型 ID、用量、超时、429、协议错误和缺密钥路径。 |
| 禁网 Compose 容器内 `python -m unittest discover -s tests -v`（T4.3） | 22 项通过 | 包括已有 S3、环境、客户端测试，以及 8 项循环和 2 项命令行测试。 |
| `python -m skillevo.baseline --config configs/s4-baseline.yaml` | 禁网运行通过 | Mock + 真实 ALFWorld train。run_id `a0e222b5-97b7-43b8-803d-883e271bcaeb`，4 次决策，`success=false, termination_reason=step_limit`。 |
| `docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m unittest discover -s tests -v`（T4.4） | 33 项通过 | 2 项 S3、4 项环境、7 项客户端、8 项循环、3 项 CLI、9 项日志。成功/环境失败/模型错误三类测试轨迹均可逐行读取。 |
| 独立 Python 进程读取及中断恢复 | 通过，包含在上述 33 项内 | 读取过程只需公共契约。活跃进程受锁保护。中断保留已确认前缀，终局已写入时保留终局，多次恢复返回同一 run。 |
| 真实配置经 HTTP MockTransport 执行 CLI | 禁网通过 | 在 S3 真实训练关卡上用模拟响应完成 2 次请求的解析与落盘，确认请求模型与响应模型区分、逐步和总用量一致。 |
| 真实 DeepSeek 单关卡 | 两轮通过开发验证 | `deepseek-flash` 两步限步，另一次七步取胜。详细命令、轨迹及用量见下节。[运行入口与判断依据](../ENVIRONMENT.md#7-s4-离线运行与真实模型验收) |
| 合并后在 `main@939966b` 复跑完整禁网测试 | 33 项通过 | 使用本表 T4.4 的完整 Compose 测试命令。TextWorld 已知 ResourceWarning 仍可见。 |

### S5 可使用的接口

- `skillevo.contracts` 提供 `TaskSpec`、`StepRecord`、`TaskRun` 和 `InjectedContext`。`TaskRun.model_json_schema()` 可导出版本 1.0 的字段定义。
- `skillevo.runlog.read_task_runs(path)` 逐行返回已验证的 `TaskRun`。用 `run.run_id` 标识一次执行，`run.task.task_id` 关联同一底层关卡，`run.task.dataset_split` 区分数据用途。
- `AgentLoop.run_task(task, context=None)` 返回内存轨迹。`run_logged_task(loop, task, output_dir, context=None)` 同时写 JSONL。S5 可传含文本、来源、快照及 Skill ID 的 `InjectedContext`。调用示例和错误语义见[架构第 5 节](../ARCHITECTURE.md#5-s4--s5--s6-责任边界)。

### 提交后复跑与日志样例（2026-11-06）

下列运行均使用实现版本 `9c20e068462987c88360393b71213da1e50a3140`，日志内保留完整 `code_revision`。每个目录下的 `<run_id>/run.jsonl` 已在独立禁网容器中通过 Reader 校验。日志仅保留于本地，复跑会分配新 ID。

| 来源 | run_id | 终止原因 | 确认的决策和反馈 |
|---|---|---|---|
| `logs/s4`，S3 的 ALFWorld 训练 trial | `6ee24682-9d05-41c5-8628-df78155dab1a` | `step_limit` | 4 步合法动作。先走到床边，然后连续 3 次观察床。每步环境反馈均为 `done=false, won=false`。 |
| `logs/s4-schema-fixtures`，单元环境 `unit/door` | `884abb3f-8d7f-4dfc-8051-0a1cb738a0ab` | `success` | 2 步，单元环境返回取胜。 |
| 同一单元任务 | `917122d3-574f-4951-ae7c-362c21e8d422` | `environment_failure` | 2 步，单元环境返回终局且未取胜。 |
| 同一单元任务 | `b7cdf439-00fc-43ae-b053-412e1825c2da` | `model_error` | 脚本化 Mock 无可用回复，第 1 次决策记录 `mock_exhausted`，实际动作和环境反馈为空。 |

在有 S3 镜像和训练样本的仓库中，按 README 的离线命令生成新训练轨迹。容器内运行 `python -m skillevo.runlog read logs/s4` 读取基线。本地样例可用 `python -m skillevo.runlog read logs/s4-schema-fixtures` 读取。全新检出可运行测试 `test_s4_runlog.py` 在临时目录重建并校验三类契约样例。

### 真实模型调用记录（2026-11-06）

负责人先配置本地 `.env`，随后明确授权 S4 必要的真实调用，无需逐次请示。使用用户选择的 `deepseek-flash`，请求和服务返回的模型 ID 一致。代码版本为 `cb203ec61578e712579dabdd5a285e0459a70e3e`。两轮均为同一个 S3 训练关卡，`seed=0`、`mode=no_skill`、`thinking=disabled`、`temperature=0`，每次请求输出上限 128 Token、HTTP 超时 30 秒。

| run_id | 步数上限 / 实际调用数 | 结果 | 输入 / 输出 Token |
|---|---|---|---|
| `c4cef986-9f95-4523-8945-b7b2636001fe` | 2 / 2 | `step_limit`，`success=false` | 813 / 18 |
| `d5493fa7-461d-43a3-887b-03fbcf8b5562` | 20 / 7 | `success`，`done=true, won=true, score=1` | 3549 / 73 |

第二轮将步数上限设为 S3 环境原生的 20 步。模型依次执行 `go to desk 1`、`go to shelf 1`、`go to shelf 2`、`go to sidetable 1`、`take alarmclock 1 from sidetable 1`、`go to desk 1`、`move alarmclock 1 to desk 1`，最后一步环境报告取胜。每个动作均由当次模型响应给出，并通过合法动作检查。

两轮合计 9 次请求、4362 个输入 Token、91 个输出 Token。独立禁网容器使用 `read_task_runs` 逐行校验两条 JSONL，确认稳定任务 ID、不同运行 ID、版本、真实反馈、终止结果及用量一致，并验证日志未包含 API Key。完整记录保存在 `logs/s4-live/<run_id>/run.jsonl`。

首次运行使用共享示例。第二次将该示例复制到本地 `outputs/s4-live-full.yaml`，只修改 `experiment_id=s4-live-full` 与 `max_steps=20`。从仓库根目录运行以下 PowerShell 命令可复现两种配置，实际动作由服务生成。

```powershell
docker compose run --rm --pull never -T --env-from-file .env app python -m skillevo.baseline --config configs/s4-deepseek.example.yaml --allow-paid-api --output-dir logs/s4-live --code-revision (git rev-parse HEAD)
docker compose run --rm --pull never -T --env-from-file .env app python -m skillevo.baseline --config outputs/s4-live-full.yaml --allow-paid-api --output-dir logs/s4-live --code-revision (git rev-parse HEAD)
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m skillevo.runlog read logs/s4-live
```

### 风险、阻塞与未决事项

- 离线与真实模型验证均只覆盖已有一个训练 trial。Mock 的成功分支在受控单元环境中验证。S3 对真实关卡的演示回放只作为环境回归。
- 正式实验的任务池、样本数量和预算仍待确定。当前真实轨迹提供接口与单任务执行证据。
- TextWorld 1.7.0 读取 PDDL 文件时仍报告上游 `ResourceWarning`，已有用例与 S4 用例均通过。第 6 节的阶段验收及 PR 状态由团队填写。

## 8. 最终 PR 与验收（项目负责人更新）

- 交付方式：2026-11-06 负责人指示“通过Done，合并吧，然后git push”，本阶段按该指示直接合并到 main 并发布。
- PR：本次采用本地直接合并，PR 编号不适用。
- 审查记录：负责人验收结论如下，独立同伴审查记录未提供。
- 负责人验收：2026-11-06 确认“可以，验收通过”。验收版本为 `feat/s4-agent-loop@cd2751ccc1432e92e8de306cece0b2bdef69606d`。
- 验收依据：33 项离线测试通过，真实 DeepSeek 两轮共 9 次请求，包含两步限步和七步取胜轨迹，JSONL 已独立校验。具体证据见第 7 节。
- 合并记录：`git merge --ff-only feat/s4-agent-loop` 将 `main` 从 `16b26e4` 快进到 `939966bf1c93f1905ac5af714fc1b4c156ee13a6`，保留八个阶段提交。随后在 main 提交 Done 归档文档。
- 流程依据：本次负责人明确指示优先执行，D013 记录此 S4 个案。原同伴评审及 PR 流程的具体执行情况以上述记录为准。
- 发布目标：`origin/main`。
- S5 交接：第 7 节提供 Agent/环境接口、版本 1.0 轨迹 Schema、上下文注入与复现说明。S4 代码已进入 main，TASK 003 仍需负责人批准后启动。
