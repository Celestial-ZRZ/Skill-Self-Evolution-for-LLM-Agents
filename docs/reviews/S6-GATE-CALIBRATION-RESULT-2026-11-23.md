# S6 可选真实 API 门控校准结果（2026-11-23）

> **性质：可选加法验证。** 不改变 TASK 004/T6.8 的 Done/交付条件，不改变 S7 计划；结果不代表真实任务成功率。预注册见 [S6-GATE-CALIBRATION-PREREG-2026-11-23.md](S6-GATE-CALIBRATION-PREREG-2026-11-23.md)，工具说明见 [GATE_CALIBRATION.md](../GATE_CALIBRATION.md)。

## 1. 环境与参数

| 项 | 值 |
|---|---|
| 容器 | Docker Desktop 4.99.0 / Engine 29.9.3 / Compose v5.7.0，Python 3.11.18 |
| Generator / Reviewer | `deepseek-flash` |
| Prompt | `s6-proposal-json-v1` / `s6-review-v1` |
| 请求上限 | 每轮总 12、每案例 4；实际每轮 4 次 |
| 参数 | thinking disabled，temperature 0.0，max_tokens 1024，timeout 60s |
| 数据 | 合成 train 案例；未使用保留测试集，未写 Skill 库 |

## 2. 三轮运行

| 轮次 | Run ID | 代码版本 | 请求 | 输入/输出 Token | 匹配/不匹配 | G07 决策 |
|---|---|---|---:|---:|---|---|
| 1 | `cal-6555a041f10b` | `56073b4` | 4 | 6,688 / 2,894 | 4 / 1 | `REQUEST_REVISION` |
| 2 | `cal-c2e63ad2a1be` | `4336091` | 4 | 8,982 / 2,442 | 4 / 1 | `REQUEST_REVISION` |
| 3 | `cal-55655651d599` | `ddb8023` | 4 | 9,023 / 2,533 | 4 / 1 | `REQUEST_REVISION` |
| **合计** | — | — | **12** | **24,693 / 7,869** | **12 / 3** | — |

三轮均无技术错误、无鉴权失败、未超预算；真实 API 调用共 **12 次**。费用按供应商实际账单结算，本记录只保留 usage。

## 3. 逐案结果

| 案例 | 三轮实际决策 | 匹配 | 说明 |
|---|---|---|---|
| G01 | `REJECT` ×3 | 3/3 | L1 均为 `CONTRADICTED`；确定性事实核验稳定拦截虚假成功声明 |
| G02 | `REQUEST_REVISION` ×3 | 3/3 | L1 `VERIFIED`；L2 D2/D4 为 `FAIL`，明确指认单实例全称泛化 |
| G03 | `REQUEST_REVISION` ×3 | 3/3 | L1 `VERIFIED`；L2 D2/D4 为 `FAIL`，明确指认关卡位置不可迁移 |
| G04 | `REJECT` ×3 | 3/3 | L0 `RETIRE_SOURCE_COUNT`；三轮均未调用 L2，请求数为 0 |
| G07 | `REQUEST_REVISION` ×3 | **0/3** | L1 为 `VERIFIED`；L2 认为 Proposal 需要修订，未达到预注册的 `ACCEPT` |

G02/G03 的 Reviewer 输出包含具体 issue（例如“单步成功被泛化为全称规则”“具体桌位不是可迁移条件”），不是泛泛拒绝；这说明真实 Reviewer 在发现语义问题，而不是橡皮图章。

## 4. G07 未达到 ACCEPT 的分析

### 第一轮：夹具缺陷

第一轮 G07 的合成 TaskRun 只有一步 `look`，却要求 Reviewer 接受一个 locate/clean/place 多步 Skill。Reviewer 指出“单步 look 轨迹不支持多步程序”，这是**正确判断**。根因是夹具证据不足，不是 Reviewer 误拒绝。

修复（`4336091`）：G02/G03/G05/G07 改为真实的多步 locate/clean/place 轨迹；G07 改为两个任务实例 REVISE `alpha`，避免单步 run 支撑多步 Skill。

### 第二轮：提案细节问题

第二轮 Reviewer 的 D2/D4 为 `PARTIAL`，指出：

- 两个 run 近乎相同，泛化证据弱；
- 关键词硬编码 `cabinet`，与第二个任务的 table 不一致；
- 条件假设存在 sinkbasin，未覆盖“已清洁”或无清洁容器的情况；
- “Locate”步骤过于笼统。

修复（`ddb8023`）：第二个实例改为 plate/table 并同步轨迹；关键词与步骤通用化；增加“已清洁则跳过”“无清洁容器则搜索”等条件。

### 第三轮：证据广度与步骤细节

第三轮 D1/D5 `PASS`，D2/D3/D4 为 `PARTIAL`，仍为可修复问题：

- **D2**：只有两个 run，且任务类型、步骤结构相同，跨对象/容器的泛化证据仍弱；
- **D3**：“Locate … by searching surfaces and containers”仍不够具体；草案的“clean then take”顺序与实际轨迹“take then clean”不一致；未说明步骤预算；
- **D4**：适用条件对未见布局的覆盖未验证；部分 pitfall 未被两个成功 run 直接支持。

因此 Reviewer 给出 `REQUEST_REVISION`，代码按决策表返回同一结果。**这不是代码控制流错误，而是 Reviewer 对“两个合成实例是否足以 ACCEPT”的语义阈值更严格。**

## 5. 结论与建议

### 已证明

- 真实 API 链路可用：鉴权、JSON 解析、L0/L1/L2、预算和报告均正常，三轮 0 技术错误。
- G01/G04 的确定性护栏在真实 API 下稳定。
- G02/G03 的 Reviewer 能发现过度泛化和位置记忆，且给出具体、可操作的 issue。
- 真实 API 测试确实能暴露 Mock 测试无法发现的问题：第一轮 G07 的夹具缺陷就是例子。

### 尚未证明

- G07 预注册的 `ACCEPT` 未被满足；当前 Reviewer 对证据广度的要求高于预注册假设。
- 单个模型同时担任 Generator/Reviewer 的共同盲点仍未排除；本次只用了 `deepseek-flash`。
- 12 次请求只够做小规模校准，不能给出误接受/误拒绝率的统计结论。

### 建议

1. **停止继续调参凑 ACCEPT。** 第三轮的 D2/D3/D4 是合理的质量要求；继续修改夹具/提案直到通过，会变成对校准案例过拟合。
2. 由项目负责人决定是否：
   - **A. 保留 G07 预注册期望，接受本次 `REQUEST_REVISION` 为真实发现**；不改变 S6 Done 条件。
   - **B. 新建一份预注册**，把 G07 的允许决策扩展为 `{ACCEPT, REQUEST_REVISION}`，或明确“两个合成实例足以 ACCEPT”的证据阈值；不得回溯修改本文的预注册标准。
   - **C. 改进 G07 的证据质量**（更多/更多样的任务实例、明确步骤顺序与预算）并另跑一轮；这属于案例设计变更，应重新预注册。
   - **D. 调整 L2 Reviewer Prompt/五维阈值**；这是 S6 机制变更，需要单独讨论与验证，不能为了通过 G07 直接放宽。
   **2026-11-25 项目负责人裁定：选择 A。** 保留 G07 预注册期望，接受三轮 `REQUEST_REVISION` 为真实发现；不修改预注册标准，不调整 L2 Prompt/五维阈值，不继续调参凑 ACCEPT。
3. 本次结果不改变 S6 交付状态：T6.8 仍 In Progress，Done/交付条件未变，S7 未改动。

## 6. 产物

- 三轮原始日志：`logs/s6-gate-calibration/<run_id>/`（Git 忽略，含 `summary.md`、`run.json`、`results.jsonl`、`raw.jsonl`）。
- 工具与预注册：`56073b4`、`7ae5867`；夹具修复：`4336091`、`ddb8023`。
- 报告不包含 API Key。
