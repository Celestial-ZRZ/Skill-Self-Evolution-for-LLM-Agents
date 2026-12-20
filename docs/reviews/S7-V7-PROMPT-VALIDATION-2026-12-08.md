# S7 v7 提示词验证记录（写作契约 + 定向修订）

> 目标：验证"引导 Generator 写任务族级 Skill"这一步是否让 Skill 更可复用、并改善 D2。
> 结论速览：**文本层显著改善；D2 通过率没有改善，因为 D2 的瓶颈是证据数量而不是文本风格。**

## 1. 本次改动

| 改动 | 内容 | 位置 |
|---|---|---|
| 写作契约（提示词 v6 → v7） | 9 条规则：角色而非实例、条件式步骤、动作动词+角色占位符、条件描述任务结构、鼓励合并同类、单实例时写"最保守的通用版"；并加输出前自查 3 问 | `GENERATOR_SYSTEM` |
| 定向修订 | 把 Reviewer 的具体 issue 与 D1–D5 状态回灌，并按维度给出改写动作（D2 差→角色化/占位符；D3 差→保留动作动词补前置条件） | `_review_fix_hints` + `_D2_REWRITE_RULES` + `revision_instruction` |
| 测试 | 新增提示词契约断言与修订指令断言；容器内 **336 项通过** | `tests/test_s6_proposal.py`、`tests/test_s6_gate.py` |

## 2. 验证设置

- 池：`pool-train-12.json`（每类型 2 关）、`pool-test-12.json`（每类型 2 关），**C1/C2 使用同一批测试任务**，可做配对比较。
- 空库启动，`forbid_instance_commands=true`，提示词 v7，Reviewer v2。
- **`blocking_dimensions=[]`**：本轮故意关闭 D2 阻断，以隔离"提示词本身"的效果（避免上一轮"会话早期过度拦截"的干扰）。

## 3. 文本层结果（确定性指标，无统计噪声）

| 指标 | 修复前（r2 的 C2） | 本次 C1 | 本次 C2 |
|---|---|---|---|
| 引号内实例命令 | 87 | **0** | **0** |
| 实例编号（`mug 3` 类） | 未测（大量） | **0** | **0** |
| procedure 含角色占位符的步占比 | ≈0 | **49%**（18/37） | **53%**（20/38） |
| Skill 条数 | 6 | 6 | 6 |
| 平均 `task_types` 覆盖 | 1.0 | **1.0** | **1.0** |
| 合计词数 | 4353 | 1195 | 1314 |

**判定**：
- ✅ 规则 (1)(2)(3) 生效——文本已角色化、条件化，占位符约一半。
- ❌ 规则 (8)"鼓励合并同类"**没有生效**：`task_types` 仍恒为 1，一类型一条。说明纯措辞不足以改变粒度，需要结构引导（例如先让模型输出"动作流程骨架"，再决定覆盖哪些 task_types）。

## 4. D2 结果：没有改善

| D2 状态 | 次数 |
|---|---|
| PASS | 2 |
| PARTIAL | 4 |

`D2 = PARTIAL` 的 4 次**全部仍被 `l2_pass_threshold=3` 放行**（ACCEPT）。通过率 2/6 ≈ 33%，与修复前 13/28 ≈ 46% 相比没有改善（n 太小，方向也谈不上改善）。

**原因**（与上一份诊断一致）：D2 的判词是"derived from a single run and one task instance … not validated across tasks"。这是**证据数量**问题，不是文本写法问题。文本写得再抽象，只要只引用一条经验，D2 依旧 PARTIAL。

→ 结论：**抬 D2 的有效杠杆是"同类多实例证据聚合"（方案第 1 层），而不是写作风格（第 2 层）。第 2 层解决的是另一个问题：文本里的实例绑定。**

## 5. 下游成功率：配对比较，不可判定

| 组 | 成功率 | 平均步数 |
|---|---|---|
| C1（principles + naive） | 10/12 = 83.3% | 10.4 |
| C2（principles + gated，无 D2 阻断） | 8/12 = 66.7% | 10.8 |

由于两组跑同一批任务，做**配对**比较：

| 配对结果 | 数量 |
|---|---|
| 两边都成功 | 8 |
| 两边都失败 | 2 |
| **C1 独赢** | **2** |
| **C2 独赢** | **0** |

只有 2 个不一致对，符号检验 p ≈ 0.5 → **统计上不可判定**。差异全部来自两关：

1. `pick_two_obj_and_place`：C1 12 步成功，C2 20 步耗尽；
2. `look_at_obj_in_light`：C1 6 步成功，C2 第 10 步 `invalid_action`。

## 6. 残缺点 1：Skill 仍会教出环境不存在的动作

C2 的 `look-at-object-in-light` procedure 写着：

```text
5. If the target is under the lamp, perform look at <target> (or examine <target>) to satisfy the goal.
```

`look at X` 不是 ALFWorld 的合法动作；`examine X` 在物体未拿在手上时通常也不在 `admissible_actions` 里。该关轨迹显示模型先 `move cd 3 to desk 2`（目标原本就在 desk 2，属无效动作），随后绕行 6 步才在 step9 因非法动作终止：

```text
step4 take cd 3 from desk 2     step5 move cd 3 to desk 2   ← 原地搬运，无效
step6 examine desk 2            step7 go to desk 1
step8 go to desk 2              step9 <非法动作> → invalid_action
```

D3（可执行性）本应拦住"教了不存在的动作"，但**D3 判 PASS 了**——说明 D3 的判据没有对照环境动作词表。

> 说明：原始非法输出未被记录（按设计不落 prompt/response），重放同一状态得到的是**合法**动作（`take cd 3 from desk 2`），因此具体触发串不可知；此处只报告观察到的轨迹异常。

## 7. 下一步（按杠杆排序）

| 优先级 | 动作 | 预期 |
|---|---|---|
| 1 | **同类多实例证据聚合**：把同 task_type 的最近 2 条已提交历史一起作为 `supporting_instances` 给 Generator（只给动作种类序列，不给字面命令） | 直接消除 D2 PARTIAL 的主因（"single instance"） |
| 2 | **动作词表约束**：L0 校验 procedure 中的动作动词必须取自 ALFWorld 动作词表（`go to/take/move/examine/use/open/close/heat/cool/clean`），并把 `look at X` 这类非法形式判为可修复问题 | 消除第 6 节的失效点 |
| 3 | **结构引导合并**：先让模型输出流程骨架，再决定覆盖哪些 task_types | 让 `task_types` 均值 > 1，得到真正的"综合型 Skill" |

## 8. 复现命令

```sh
docker compose run --rm --pull never -T --env-from-file .env app \
  python scripts/run_s7_experiment.py --config configs/s7-v7.yaml --groups C1,C2 --allow-paid-api

docker compose run --rm --pull never -T app python scripts/analyze_gate_harm.py --group C2
```

## 9. 限制

- 12 关学习、12 关评估，单组噪声约 ±28pp；配对后仅 2 个不一致对，成功率差异不可判定。
- 关闭 D2 阻断后，本记录不能用于评价阻断开关本身。
- 只跑一轮，`temperature=0` 仍非严格确定（见第 6 节的重放差异）。
