# `skillevo.gate_calibration`：可选真实 API 门控校准

> **定位：加法工具。** 不属于 `docs/modules/` 的 S5/S6 公共模块契约；不改变 TASK 004 的 Done/交付条件，不改变 S7 计划；默认不调用真实 API。真实调用必须显式使用 `--allow-paid-api` 并经项目负责人授权预算。校准结果只用于人工审查，不代表真实任务成功率，也不替代离线验收。

## 1. 目的

离线 Mock 测试只能证明“代码收到某个 L2 结果后行为正确”，不能证明真实 Generator/Reviewer 的语义判断能力。本模块用预注册的 Golden Cases 调用真实 DeepSeek Generator/Reviewer，记录：

- L0/L1 确定性结果；
- L2 五维状态与最终决策；
- 实际模型 ID、Prompt 版本、请求数、输入/输出 Token；
- 与预注册“允许决策”的匹配情况。

它不运行 ALFWorld，不生成成功率，不修改 Skill 库，也不写回 S7 数据。

## 2. 公开接口

| 接口 | 说明 |
|---|---|
| `CalibrationSettings` / `load_calibration_settings(path)` | 校验 `configs/s6-gate-calibration.example.yaml` 格式；未知字段直接报错 |
| `CASE_SPECS` | G01–G07 的预注册事实、允许决策与模式（fixed / generator） |
| `build_case_input(case_id, session_id=...)` | 用 public contracts 构造合成 train 案例，不依赖测试模块 |
| `run_calibration(settings, *, generator_client=None, reviewer_client=None, cases=None, dry_run=False)` | 运行案例，执行预算、记录结果并写报告 |
| `CalibrationReport` | 运行 ID、输出目录、逐案结果、请求数、Token、停止原因 |

默认案例为 **G01/G02/G03/G04/G07**（第一阶段试点）。G05（双实例 RETIRE）与 G06（Generator NO_CHANGE）可显式加入；G08 需要两阶段修订，暂不纳入本工具。

## 3. 预算与安全

- 总请求上限默认 12，每案例上限 4；每次真实请求前先计数。
- Generator 的格式修复/技术重试仍受 `ProposalBudget` 限制；L2 每次调用计 1 次请求。
- 预算耗尽、401/403、缺少密钥立即停止，不再发起请求。
- 密钥只从 `DEEPSEEK_API_KEY` 读取；不写入仓库、配置、日志或报告。
- 输出目录 `logs/s6-gate-calibration/` 由 Git 忽略。

## 4. 运行

仅验证工具链（无真实 API）：

```sh
docker compose run --rm -T app \
  python scripts/run_s6_gate_calibration.py --dry-run
```

真实调用（需明确授权后）：

```sh
docker compose run --rm -T --env DEEPSEEK_API_KEY app \
  python scripts/run_s6_gate_calibration.py \
  --config configs/s6-gate-calibration.example.yaml --allow-paid-api
```

常用覆盖参数：`--cases G01,G02`、`--max-requests`、`--max-requests-per-case`、`--generator-model`、`--reviewer-model`、`--output-dir`。

每次运行生成：

- `run.json`：运行元数据（模型、Prompt、参数、预算、Token、停止原因；无密钥）；
- `results.jsonl`：逐案结构化结果；
- `raw.jsonl`：真实模型原始输出（dry-run 为空）；
- `summary.md`：人工审查摘要与逐案预期事实。

## 5. 边界

- 只使用合成 train 案例；不读取保留测试集，不写回 Skill 库。
- 2026-11-25 项目负责人裁定 G07 按建议 A 处理：保留预注册，接受三轮 `REQUEST_REVISION` 为真实发现；未调整 L2 Prompt/阈值。
- 结果不能作为 S7 成功率、Skill 因果效果或 S6 阶段验收结论。
- 若发现 Reviewer 系统性误判，先排查证据质量、Prompt 和确定性护栏；不得用正式测试集反馈调参。
- 真实调用费用按供应商实际 usage 结算；运行前由项目负责人确认模型、请求上限与预算。
