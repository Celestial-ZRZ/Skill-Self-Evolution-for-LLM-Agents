# S7 门控修复：小样本验证记录

> 目的：先在小样本上确认**三个机制是否按设计生效**，再决定是否投入全量复跑。
> 配置：`configs/s7-small.yaml`（6 关学习 + 6 关评估，每任务类型 1 关），空库启动，提示词 v6，`blocking_dimensions=[d2]`，`forbid_instance_commands=true`。
> 日志：`logs/s7-small/`（Git 忽略）。

## 1. 验证结论速览

| 机制 | 期望 | 实测 | 判定 |
|---|---|---|---|
| 禁止实例命令（提示词 v6 + L0 规则） | Skill 文本无 `'go to desk 1'` 类命令 | C1 **0** 处、C2 **0** 处（修复前 C2 为 87 处） | ✅ 生效 |
| 提示词预防 vs L0 拦截 | 期望提示词先预防 | L0 的 `SKILL_INSTANCE_COMMAND` **一次都没触发** | ✅ 预防有效（规则仅作兜底） |
| D2 阻断 | D2 非 PASS 不再被"3/5 通过"掩盖 | D2=PARTIAL：**2 次 REQUEST_REVISION + 2 次 REJECT**；D2=PASS：4 次 ACCEPT（修复前 15 次 PARTIAL 中 14 次直接 ACCEPT） | ✅ 生效 |
| `invalid_action` 下降 | 从 27% 降到不高于 C1 | C2 **0/6**，C1 1/6 | ✅ 方向正确（样本极小） |

成功率（n=6，无统计意义，仅记录）：

| 组 | 配置 | 成功率 | 平均步数 |
|---|---|---|---|
| C1 | principles + naive | 5/6（83.3%） | 12.2 |
| C2 | principles + gated(D2 阻断) | 4/6（66.7%） | 15.0 |

## 2. 小样本暴露的关键问题：D2 阻断在会话早期过度拦截

C2 的 6 个学习任务中，前 2 个被拒：

```text
task0  REQUEST_REVISION → REJECT
task1  REQUEST_REVISION → REJECT
task2..5  ACCEPT
```

两次 REJECT 的 D2 意见完全一致，且都是同一类理由：

> "Skill is derived from **a single run and one task instance**; the procedure is plausible but **not validated across tasks**."

这是机制的**结构性缺陷**，不是模型偶发：

- 会话刚开始时（task0/task1）还没有任何跨任务历史，Reviewer 只能看到单条证据；
- 于是 D2 必然判 PARTIAL（理由「只有单实例证据」）；
- D2 阻断把这种"不可能满足"的 PARTIAL 直接变成阻断 → 早期的 Skill 根本无法入库；
- 直到 task2 之后历史里有了同类实例，D2 才可能 PASS。

**后果**：C2 最终只积累 2 条 Skill，且都是跨类型通用规则（`admissible-action-check-before-acting`、`goal-progress-check-avoid-step-limit`），而不是像 C1 那样按任务类型各 1 条共 6 条。这解释了 C2 步数偏高（15.0 vs 12.2）与覆盖率不足。

即：**阻断方向对了，但缺少"证据可得性"判断**——要求一个还不可能存在的证据。

## 3. 需要补的一条规则（P0-A2，待批准）

建议做法（三选一，推荐 A）：

**A. 证据可得性豁免（推荐）**
当会话内同 `task_type` 的已提交历史实例少于 2 条时，D2 的 PARTIAL 不构成阻断（因为此时无法提供跨任务证据）。
- 实现点：`gate_proposal` 已能拿到 `experiences`/`runs`，可统计同任务的实例数；或由 `LearningSession` 传入 `available_history` 计数。
- 判定：`blocking_dimensions` 里 D2 的阻断条件加 `and available_same_type_instances >= 2`。
- 副作用最小：只在"没什么可比较"时放行，一旦有对比对象仍严格阻断。

**B. 只阻断 D2=FAIL，PARTIAL 走阈值**
最省事，但会把问题退回一半（PARTIAL 仍是主要告警形式，占 54%），不推荐。

**C. 前 N 关不阻断**
实现最简单，但引入"魔术数字"，且与任务顺序耦合，不推荐。

## 4. 证据边界

- 样本量 6 关，单关即 16.7pp，**成功率差异（83.3% vs 66.7%）不可用于任何结论**。
- 只跑一轮、温度 0；环境侧仍有随机性（房间/物体实例编号）。
- 本记录只证明"机制按设计生效或未生效"，不证明"修复后质量门控有价值"；后者需要全量复跑（36/48 关，建议 2 轮）。
- 所有改动仍在配置开关后面（默认关闭），`configs/s7-experiment*.yaml` 的既有口径未变。

## 5. 复现命令

```sh
# 小样本（约 12 分钟，两组各 6 关学习 + 6 关评估）
docker compose run --rm --pull never -T --env-from-file .env app \
  python scripts/run_s7_experiment.py --config configs/s7-small.yaml --groups C1,C2 --allow-paid-api

# 机制统计：终止原因、Skill 实例命令数、Gate 决策与 D2 交叉表
docker compose run --rm --pull never -T app python scripts/analyze_gate_harm.py --group C1 --group C2
```

## 6. 下一步选项

| 选项 | 内容 | 成本 |
|---|---|---|
| 1 | 先实施 P0-A2（证据可得性豁免），再跑小样本复验 | 约 30 分钟 |
| 2 | 直接全量复跑 36/48 关 × 2 轮（C3/C4），把早期过度拦截作为已知现象记录 | 约 2–3 小时 |
| 3 | 维持现状（D2 阻断不加豁免），仅报告"早期会过度拦截" | 0 |
