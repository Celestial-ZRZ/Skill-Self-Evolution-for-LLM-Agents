# S7：质量门控为何有害——机制诊断

> **[会话证据复核（2026-12-12）](S7-SESSION-EVIDENCE-AUDIT-2026-12-11.md)**　下文为当时的分析。`examine cd 2` 来自模型重放，原始失败步未记录被拒指令。r2 的灯光、双物体技能均未经 P1 质量修订，两组的首份技能在评审前已不同。现有数据不足以单独归因于门控或排除随机波动。

> 结论：C2（Quality-Gated）比 C1（Naive）低 12.5pp，**不是随机波动，也不是门控把 Skill 筛少了**，而是门控**筛选标准与真实危害维度错位**：它奖励「与单次证据逐字一致」，却对「能否迁移到新房间」几乎不起作用（D2 判 PARTIAL 仍 14 次照常 ACCEPT），导致最终 Skill 里塞满**具体命令字面量**，在新关卡中直接触发 `invalid_action` 而终止。
>
> 复现：`python scripts/analyze_gate_harm.py --group C1 --group C2`（离线统计）；加 `--replay --allow-paid-api` 可重放最后决策步。

## 1. 现象

| 组 | 成功率 | 平均步数 |
|---|---|---|
| C1 动态 Naive | 64.6%（31/48） | 10.0 |
| C2 动态 Gated | 52.1%（25/48） | 10.8 |

两组学习阶段都演化出 6 条 Skill、ADD 次数同为 6，差别在 REVISE 次数（23 vs 21）与 Skill 文本形态。

## 2. 第一层：行为层（终止原因）

| 组 | success | step_limit | invalid_action |
|---|---|---|---|
| C1 | 31 | 6 | 11 |
| C2 | 25 | 10 | 13 |

按任务类型拆分后，问题集中在一个类型：

| 任务类型 | C1 | C2 |
|---|---|---|
| `look_at_obj_in_light` | 5 成功 + 3 限步 | **7 次 `invalid_action`，0 成功** |
| `pick_two_obj_and_place` | 3 成功 + 5 invalid | **5 限步 + 3 invalid，0 成功** |
| 其余四类 | 合计 23 成功 | 合计 25 成功 |

即：C2 的总分损失几乎全部来自这两个任务类型被清零，而这两类恰好是 Skill 内容最"具体"的两条。

## 3. 第二层：文本层（Skill 形态差异）

| 指标 | C1 | C2 |
|---|---|---|
| Skill 条数 | 6 | 6 |
| 总词数 | 4,890 | 4,353 |
| **引号包裹的具体命令字面量** | **0** | **87** |
| 出现 "must" | 6 | 14 |
| 出现 "admissible" | 26 | 17 |

C2 的 Skill 平均每条约含 14 处 `'go to desk 1'`、`'examine book 1'`、`'take <object> from <receptacle>'` 这类字面命令示例；C1 一处都没有，只用「用 take 取走目标」这种抽象描述。

对照两组的 `look_at_obj_in_light` Skill：

- C1 的 `examine-object-with-lamp`：procedure 第 6 步是硬约束「只选择当前 `admissible_actions` 中逐字出现的动作」，全篇没有具体命令示例。
- C2 的 `look-at-obj-in-light-procedure`：既有「只用合法动作」，又在第 4/9 步和 3 条 pitfalls 里反复强调「下一步必须是 `examine <目标实例>`」并给出 `'examine book 1'`、`'examine desk 1'` 等字面示例。

## 4. 第三层：机制层（重放验证）

对每组 `look_at_obj_in_light` 的 8 关，取其**最后一个决策步**（观察 + 合法动作 + 当时所用快照），用同一模型重放：

| 组 | 重放输出仍在合法动作列表内 | 非法 |
|---|---|---|
| C1 | **8 / 8** | 0 |
| C2 | 3 / 8 | **5 / 8** |

C2 的 5 次非法输出**全部**形如 `examine mug 1` / `examine alarmclock 1` / `examine mug 3`——正是 Skill 教它的「examine 目标物体本身」。

一个完整实例（`valid_unseen/look_at_obj_in_light-CD-None-DeskLamp-308`）：

```text
step0  go to desk 1            → 到达 desk 1（可见 cd 2、creditcard 2…）
step1  use desklamp 1          → You turn on the desklamp 1.
step2  模型输出 {"action":"examine cd 2"}  → 非法！当前只列出 'examine desk 1'
       终止：invalid_action（3 步，0 分）
重放 3 次，输出均为 {"action":"examine cd 2"}（稳定复现）
```

在 ALFWorld 的 `look_at_obj_in_light` 中，开灯后当前状态的可执行集合只有 `examine <receepacle>`；要 examine 物体必须先 `take` 起来。Skill 写的是「examine 目标物体、examine 容器不算数」，模型忠实照做 → 立刻终止。由于 Agent Loop 在 `invalid_action` 时终止本次尝试（S4 既有语义），一次错动作就报废整关。

`pick_two_obj_and_place` 是另一种失效模式：C2 的 8 关里 5 关耗尽 20 步（`go to cabinet 1/4`、`go to shelf 1` 反复游走），因为该 Skill 第 5 步写「**回到同一个来源容器**取第二个实例」——这是从单次「两件都在同一容器」的 episode 过拟合出的规则，在新关卡里导致来回折返。

## 5. 第四层：门控层（为什么这些 Skill 被放行）

C2 的 Gate 决策与 L2 维度分布：

| 决策 | 次数 |
|---|---|
| ACCEPT | 27 |
| UNCHANGED | 9 |
| REQUEST_REVISION | 1 |

| 维度 | PASS | PARTIAL |
|---|---|---|
| D1 证据一致性 | 22 | 6 |
| **D2 可泛化性** | **13** | **15** |
| D3 可执行性 | 22 | 6 |
| D4 适用条件 | 26 | 2 |
| D5 库内一致性 | 21 | 7 |

关键交叉表：

```text
D2 = PARTIAL  → ACCEPT           14 次
D2 = PARTIAL  → REQUEST_REVISION  1 次
D2 = PASS     → ACCEPT           13 次
```

**即：Reviewer 一共 15 次判定「泛化性不足」（D2 = PARTIAL），其中 14 次仍然直接 ACCEPT，只有 1 次触发修订。** 原因是 `l2_pass_threshold=3`：五个维度里任意 3 个 PASS 就通过。D1/D3/D4/D5 对「与证据一致、可执行、条件清楚」的提案几乎总是 PASS，于是一条「D1 高分、D2 差」的过拟合 Skill 能稳稳拿到 4 个 PASS 通过门控。

这解释了一个反直觉的结果：**门控确实在工作（27 次 ACCEPT 都带完整 L1/L2 记录），但它批准的恰是"证据忠实但不可迁移"的那一类，而这类正是会造成 invalid_action 的类型。**

## 6. 为什么 Naive（C1）反而更好

C1 只有 L0（结构/来源校验），不评判语义。它生成的 Skill 同样是长文本，但**没有把具体命令固化成示例**（0 处引号命令），且把「只用合法动作」放在 procedure 的硬约束位置。重放 8/8 合法即是证明。

也就是说：在本实验设置下，**L2 的 D1 证据一致性导向反而把 Skill 往"复述这一次怎么做"的方向推**，而"复述具体动作"在 ALFWorld 这种高随机性（房间/容器/物体实例编号全变）的环境里是负资产。

## 7. 证据边界（必须声明）

- 重放使用 `temperature=0`，同一状态多次重放输出一致，但不等于与原运行完全等价；原运行的快照取自 `run.execution.skill_snapshot_id`，与当时一致。
- 每组仅一轮评估，48 关、单次噪声约 ±7pp；本结论针对**本轮的具体 Skill 内容**，不应推广为「质量门控一定有害」。
- 本文档只做诊断，不修改任何已批准的 S6 机制（阈值、维度、判据）。任何机制调整须另行批准（见 D028 关于「不为了通过指标而调 Prompt/阈值」的约束）。

## 8. 可验证的改进假设（未实施，供决策）

以下假设均可由 `scripts/analyze_gate_harm.py` 与四组实验复验，本文档不主张现在动手：

1. **把 D2 设为阻断维度**：D2 = PARTIAL 时强制 `REQUEST_REVISION`，而不是靠 3/5 计数通过。预期直接减少"具体命令字面量"类 Skill。
2. **Skill 文本禁止具体实例命令**：在 Skill 结构里区分「原则」与「示例」，检索注入时只注入原则。当前 87 处字面示例是最直接的危害源。
3. **`invalid_action` 改为可恢复**：Agent Loop 现在遇到一次非法动作就终止整关；若允许 1 次纠正重试，单次错误不会报废整关（这会改动 S4 语义，需单独批准）。
4. **让 Reviewer 看到"未见场景"**：给 L2 提供同一任务类型的多个不同房间证据，使 D2 的判断有可比对象，而不是只看单条证据。

## 9. 复现命令

```sh
# 离线统计：终止原因、Skill 文本指标、Gate 决策与 D2 交叉表
docker compose run --rm --pull never -T app python scripts/analyze_gate_harm.py --group C1 --group C2

# 机制层重放（需授权，产生真实调用）
docker compose run --rm --pull never -T --env-from-file .env app \
  python scripts/analyze_gate_harm.py --group C1 --group C2 --replay --allow-paid-api
```
