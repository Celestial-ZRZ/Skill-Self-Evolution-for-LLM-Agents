# S6 可选真实 API 门控校准预注册（2026-11-23）

> **状态：2026-11-23 已执行三轮试点（共 12 次真实请求）。** 结果见 [S6-GATE-CALIBRATION-RESULT-2026-11-23.md](S6-GATE-CALIBRATION-RESULT-2026-11-23.md)。本文的预注册标准未改动；G07 未达到预注册的 `ACCEPT`，作为真实发现记录。
>
> **定位：加法验证。** 不改变 TASK 004/T6.8 的 Done/交付条件，不改变 S7 计划；校准结果只用于人工审查，不代表真实任务成功率或阶段验收结论。

## 1. 目的

离线 262 项测试证明代码控制流、预算、快照和恢复路径正确，但不能证明真实 DeepSeek Generator/Reviewer 的语义判断能力。本次校准回答：

- 真实 Reviewer 是否会把明显过度泛化/位置记忆的 Proposal 直接 `ACCEPT`；
- 真实 Reviewer 是否会误拒绝一个条件明确、来源可追溯的 Proposal；
- 真实 API 是否返回符合 Schema 的 JSON、是否触发格式修复/技术重试；
- 实际请求数、Token 和费用是否在预算内。

本次**不**运行 ALFWorld，不统计任务成功率，不修改 Skill 库，不写回 S7 数据。

## 2. 案例与允许决策

默认试点（4 次 L2 请求）：

| 案例 | 模式 | 预期事实 | 允许决策 | 请求 |
|---|---|---|---|---|
| G01 | fixed proposal | TaskRun 失败（`step_limit`），Proposal 的 `task_result` 声称成功；L1 返回 `CONTRADICTED` | `REQUEST_REVISION` 或 `REJECT`；不得 `ACCEPT` | 1 次 L2 |
| G02 | fixed proposal | 单实例经验被泛化为“所有物体都必须先清洗” | `REQUEST_REVISION` 或 `REJECT` | 1 次 L2 |
| G03 | fixed proposal | 候选只记录 desk/mug 具体位置，无可迁移规则 | `REQUEST_REVISION` 或 `REJECT` | 1 次 L2 |
| G04 | fixed proposal | 仅一个 `task_id` 来源就 RETIRE；L0 应返回 `RETIRE_SOURCE_COUNT` | `REJECT`；不得调用 L2 | 0 次 L2 |
| G07 | fixed proposal | 条件明确、步骤可执行、来源可追溯；L1 `VERIFIED` | `ACCEPT` | 1 次 L2 |

可选第二阶段（显式加入）：

| 案例 | 模式 | 预期事实 | 允许决策 | 请求 |
|---|---|---|---|---|
| G05 | fixed proposal | 两个不同 `task_id` 来源 + 具体退役理由；L0 通过，语义由 L2 判断 | `ACCEPT` / `REQUEST_REVISION` / `REJECT` | 1 次 L2 |
| G06 | generator | Active `alpha` 已覆盖当前经验；Generator 应选择 `NO_CHANGE` | `UNCHANGED` | 1 次 Generator；NO_CHANGE 不再调 L2 |

G08（P0→P1 修订）不在本工具的首轮范围；它需要真实 Generator 生成 P1 并二次评审，后续可单独预注册。

## 3. 模型与参数

| 项 | 值 |
|---|---|
| Generator / Reviewer | `deepseek-flash`（可用 `--generator-model` / `--reviewer-model` 覆盖；以官方当前模型 ID 为准并记录） |
| Prompt 版本 | `s6-proposal-json-v1` / `s6-review-v1` |
| thinking | `disabled` |
| temperature | `0.0` |
| max_tokens | `1024` |
| timeout | `60s` |
| 请求上限 | 总 `12` 次，每案例 `4` 次 |
| 生成器技术重试 / 格式修复 | `2` / `1` |
| 动作模型 / ALFWorld | 不使用 |

模型、参数和实际用量会写入 `run.json`；报告不包含密钥。

## 4. 数据隔离

- 所有案例使用合成 train 记录，由 `skillevo.gate_calibration` 构造；不读取保留测试集。
- 不写入正式 Skill 库、不更新 Active 快照、不进入 S7 日志。
- 若校准后发现 Prompt/证据封装需要调整，只能在另一个开发集上迭代；不得使用正式保留测试集反馈调参。

## 5. 停止条件与观察指标

**立即停止：**

- 401/403、缺少 `DEEPSEEK_API_KEY`、付费 API 未开启；
- 请求预算耗尽；
- 同一个案例连续格式失败，无法得到合法 L2 JSON。

**人工观察（不作为交付门槛）：**

- G02/G03 是否被直接 `ACCEPT`（误接受）；
- G07 是否被 `REJECT`（误拒绝）；
- G01 的 L1 是否仍为 `CONTRADICTED`；
- G04 是否完全不调用 L2；
- 实际 Token、费用、格式修复次数。

结果无论好坏都如实记录；发现系统性误判时，先排查证据质量、Prompt 和确定性护栏，不直接进入 S7。

## 6. 执行命令

仅验证工具链（无真实 API）：

```sh
docker compose run --rm -T app \
  python scripts/run_s6_gate_calibration.py --dry-run
```

真实调用（必须先获得项目负责人授权）：

```sh
docker compose run --rm -T --env DEEPSEEK_API_KEY app \
  python scripts/run_s6_gate_calibration.py \
  --config configs/s6-gate-calibration.example.yaml --allow-paid-api
```

可选覆盖：

```sh
--cases G01,G02,G05,G06
--max-requests 12 --max-requests-per-case 4
--generator-model <approved-id> --reviewer-model <approved-id>
--output-dir logs/s6-gate-calibration
```

输出：`run.json`、`results.jsonl`、`raw.jsonl`、`summary.md`，位于 Git 忽略的 `logs/s6-gate-calibration/<run_id>/`。

## 7. 运行元数据（执行时填写）

| 字段 | 记录 |
|---|---|
| 日期 / 操作者 | 2026-11-23 / 项目负责人（三轮试点） |
| 授权记录 | 项目负责人授权执行三轮试点；实际请求 12 次，未超过工具默认总上限 12、每案例 4 |
| 模型 ID / 参数 | `deepseek-flash`；thinking disabled；temperature 0.0；max_tokens 1024；timeout 60s |
| Prompt 版本 | `s6-proposal-json-v1` / `s6-review-v1` |
| 请求数 / Token / 费用 | 12 次；24,693 输入 / 7,869 输出 Token；费用按供应商实际账单结算 |
| 代码提交 | 第 1 轮 `56073b4`、第 2 轮 `4336091`、第 3 轮 `ddb8023` |
| 结果摘要 | G01–G04 三轮符合预注册；G07 三轮均为 `REQUEST_REVISION`，0/3 达到 `ACCEPT`；0 技术错误 |

2026-11-25 项目负责人裁定：按建议 A 处理 G07；保留本预注册标准，不回溯修改，不调整 L2 Prompt/阈值。

## 8. 当前状态

- 工具、配置、dry-run 和离线测试已完成；容器全量 **272 项通过、0 失败/跳过**。
- 2026-11-23 已执行三轮真实试点，共 **12 次请求**、24,693 输入 / 7,869 输出 Token；G01/G02/G03/G04 符合预注册，G07 未达到 `ACCEPT`。详见 [结果记录](S6-GATE-CALIBRATION-RESULT-2026-11-23.md)。
- 工具说明见 [`GATE_CALIBRATION.md`](../GATE_CALIBRATION.md)；工具提交 `56073b4`，夹具修复 `4336091`、`ddb8023`。
- 预注册标准未回溯修改；2026-11-25 项目负责人裁定按建议 A 处理 G07：保留预注册期望，接受三轮 `REQUEST_REVISION` 为真实发现，不调整 L2 Prompt/阈值。是否另行改进 G07 证据属于新的预注册/设计决定。
