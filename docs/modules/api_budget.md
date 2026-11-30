# api_budget 模块（S6）

## 1. 职责

服务层的 `LLMClient` 装饰器，为 S6 学习会话的动作、Generator、Reviewer 共享全局请求、Token 和费用额度。复用 `SessionStore` 的原子写入和短写锁，不修改 S4 客户端/Agent Loop，不发起额外请求，不自动读取密钥。默认 `allow_paid_api: false`；配置为 true 仍需完整预算，不能沿用 S4 的付费许可。

## 2. 数据结构

每次真实请求前，按获批角色的**最坏情况**完整预留输入/输出 Token 和费用：

```text
每请求 Token 预留 = input_token_reservation + output_token_reservation
费用预留 = (输入预留 × 输入每百万 Token 价格上界
          + 输出预留 × 输出每百万 Token 价格上界) / 1,000,000
```

使用 Decimal 计算费用，所有价格与 `max_cost` 必须同币种。超时、无 usage、进程崩溃及格式修复都不返还预留；真实 usage 另记，不能把预留当成实际账单。此保守策略可能提前耗尽额度，适用于小规模获批验证。

账本 `api_budget.jsonl` 在调用前原子持久化，`checkpoint.api_request_count` 交叉验证计数；唯一允许修复的窗口是账本比检查点多一条。删除/缩减账本、重复 ID、配置摘要变化、预留值不匹配均暂停。`api_usage.jsonl` 记录返回 usage 或确定性错误码，不保存提示词或密钥。`resume()` 不清零全局账本；修改上限或角色价格后须重新授权一个新会话。

输入字节数加封装余量只用于保守拒绝明显超额输入，不是供应商精确 tokenizer。真实启用前，必须依据当前获批模型文档确认输入预留覆盖其完整上下文上界，输出预留覆盖客户端 `max_tokens`，价格采用适用的最高计费单价；不能确认则继续离线。若供应商报告用量超过预留，记录异常并立即暂停，不能声称已经消除该次外部计费偏差。本次审查只用 Fake 客户端验证预算控制流，未验证供应商账单。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `APIRoleBudget` | 获批角色模型、单次 Token 及价格上界 | `provider`、`model_id`、`input_token_reservation`、`output_token_reservation`、`input_price_per_million`、`output_price_per_million` | 不可变配置 | `ValidationError` |
| `SessionAPISettings` | 全局额度与角色配置 | `max_requests`、`max_tokens`、`max_cost`、`currency`、`action/generator/reviewer` | 不可变配置 | `ValidationError` |
| `SessionAPIBudget` | 同一会话共享持久账本 | `store`、`settings` | 实例 | 存储/配置异常 |
| `BudgetedClient` | 装饰既有客户端 | `inner`、`budget`、`role` | `LLMClient` 兼容实例 | `ModelCallError`、存储异常 |

`LearningSession` 自动包装获准的非 Mock 客户端，并在执行任务前核验预算与模型身份。Mock 不计入真实配额；每任务更新请求的 12 次硬上限继续独立生效。拒绝调用复用 S4 的 `paid_api_disabled` 错误码，具体原因以 S6 持久 `PauseState` 为准：额度不足为 BUDGET_EXHAUSTED，模型/配置不一致为 CONFIG_ERROR，账本/供应商用量异常为 STATE_UNVERIFIABLE。

## 4. 最小可运行示例

`S6Settings.global_api_budget` 接受 `SessionAPISettings`。角色字段只为实际使用的真实客户端配置；模型 ID 必须与客户端一致，`max_tokens` 必须明确。仓库没有填写可直接开启付费的默认价格或预算。价格与预留确认后，以实例赋给 `S6Settings`，依然必须取得真实调用授权、配置客户端密钥与 `allow_paid_api`。

```bash
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m unittest tests.test_s6_api_budget -v
```

这些测试使用本地 Fake，包含三角色共享额度、三种硬限制、超时/崩溃保留、手动 resume 不清零、配置/账本损坏及异常 usage。它们不需要也不使用 API Key。
