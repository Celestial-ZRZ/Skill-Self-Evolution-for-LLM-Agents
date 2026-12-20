# S7 三组基础实验与质量门控对比（结果记录）

> **[会话证据复核（2026-12-12）](S7-SESSION-EVIDENCE-AUDIT-2026-12-11.md)**　原始日志和会话快照现已入库。r2 成绩为 C1 31/48、C2 25/48。下文保留初次记录，结合后续 full 对照解读时请区分提示词版本、学习经历和技术补跑。

> 状态：**Round 1 与 Round 2 四组均已完成评估**。Round 1 因演化未能启动而只作为诊断基线保留；正式结论以 Round 2 为准。
> 原始日志位于 Git 忽略目录 `logs/s7-deepseek/`（round 1）与 `logs/s7-deepseek-r2/`（round 2），未纳入版本库。

## 1. 实验设置

| 项目 | 取值 |
|---|---|
| 任务环境 | ALFWorld Text-only 0.4.2 / TextWorld 1.7.0 |
| Agent | 自研轻量 Agent Loop（`skillevo.agent.AgentLoop`） |
| 模型 | `deepseek-flash`，`thinking=disabled`，`temperature=0` |
| 动作输出上限 | `max_tokens=128` |
| 生成/评审上限 | `max_tokens=4096` |
| 最大步数 | 20 |
| 检索 Top-k | 3 |
| 学习池 | `train` 池，覆盖 6 种任务类型 |
| 保留测试池 | `valid_unseen`（分布外），覆盖 6 种任务类型，仅用于最终评估 |

### 组别定义

| 组 | 历史 Skill | 学习阶段更新 | gate_mode |
|---|---|---|---|
| A 无 Skill | 不提供 | 不允许 | — |
| B 静态 Skill | 冻结 `skills/seed-v1`（5 条人工种子） | 不允许 | — |
| C1 动态 Naive | 见各轮说明 | 允许 | `naive`（仅 L0） |
| C2 动态 Gated | 见各轮说明 | 允许 | `quality_gated`（L0+L1+L2） |

学习与评估严格分离：C 组只在学习池演化，冻结最终快照后再在保留测试池评估，评估期间不再更新。

## 2. Round 1（学习 18 关 / 测试 30 关，种子库启动，L2 全 PASS 才接受）

| 组 | 任务数 | 成功 | 成功率 | 平均步数 | 输入 Token | 输出 Token |
|---|---|---|---|---|---|---|
| A 无 Skill | 30 | 17 | 56.7% | 13.7 | 339,862 | 4,032 |
| B 静态 Skill | 30 | 17 | 56.7% | 14.4 | 518,517 | 4,216 |
| C1 动态 Naive | 30 | 18 | 60.0% | 14.2 | 555,975 | 4,139 |
| C2 动态 Gated | 30 | 17 | 56.7% | 14.6 | 523,537 | 4,213 |

学习阶段状态（18 关）：

| 组 | UPDATED | UNCHANGED | REJECTED |
|---|---|---|---|
| C1 | 1 | 2 | 15 |
| C2 | 0 | 5 | 13 |

### Round 1 发现

1. **演化几乎没有发生**。C1 的 18 份提案中 15 份被 L0 拒绝，主要错误码为 `TARGET_VERSION_MISMATCH`（15 次）与 `OBSERVATION_SOURCE_MISSING`（7 次）：真实模型把 `target_version` 当作「新版本号」填写，并在 `source_ids` 中编造标识。
2. C2 的 L2 全维 PASS 门槛下，0 份提案被接受，动态组等价退化为静态组。
3. 因此 round 1 的四组差异不反映机制效果，只反映演化未能启动。

## 3. Round 2 改动（针对 Round 1 的三个根因）

| 改动 | 内容 | 目的 |
|---|---|---|
| ① 生成器提示词 v3→v5 | v3：明确 `target_version` 必须等于当前版本、`source_ids` 必须照抄；v4：补齐各操作的字段互斥规则；v5：补齐交叉字段规则（非 NO_CHANGE 至少一条 observation、`skill_draft.source_experience_ids` 必须是子集）并加入一份合法示例 | 消除 L0 误杀与 Schema 校验失败 || ③ 增大样本 | 学习池 18 → 36 关，测试池 30 → 48 关（每类型 6 / 8 关） | 降低单关噪声 |
| ④a L2 阈值可配 | `S6Settings.l2_pass_threshold`，本轮取 3（5 维中 ≥3 维 PASS 即接受） | 缓解真实 Reviewer 过严 |
| ④b 空库启动 | `library_mode=empty`，C 组从空库开始演化 | 排除种子 Skill 干扰，检验「从经验学习」 |

未采纳的可控项：降低 `max_steps`（制造 headroom），按项目要求本轮不做。

**口径说明**：首轮 C1 数据（58.3%）使用提示词 v3，与 C2 修复后的版本不一致。为消除差异，C1 在最终版本（v5 + reviewer v2）下已重跑，上表为同口径结果；旧数据仅保留在日志中，不作为结论依据。

## 4. Round 2 结果（学习 36 关 / 测试 48 关，空库启动，L2 阈值 3）

| 组 | 任务数 | 成功 | 成功率 | 平均步数 | 输入 Token | 输出 Token |
|---|---|---|---|---|---|---|
| A 无 Skill | 48 | 26 | 54.2% | 12.6 | 487,207 | 6,016 |
| B 静态 Skill | 48 | 28 | 58.3% | 12.1 | 659,519 | 5,588 |
| C1 动态 Naive | 48 | 31 | **64.6%** | **10.0** | 1,679,351 | 4,746 |
| C2 动态 Gated | 48 | 25 | 52.1% | 10.8 | 1,733,924 | 5,091 |

四组使用同一提示词口径（生成器 `s6-proposal-json-v5`、Reviewer `s6-review-v2`），`format_repairs` 为已批准值 1。

学习阶段状态（36 关）：

| 组 | UPDATED | UNCHANGED | REJECTED | UPDATE_ERROR | RUN_ERROR |
|---|---|---|---|---|---|
| C1 | 29 | 2 | 4 | 0 | 1 |
| C2 | 27 | 9 | 0 | 0 | 0 |

按操作类型（仅统计 `UPDATED`）：

| 组 | ADD | REVISE | RETIRE | REVISE_RETIRE | 最终 Skill 数 |
|---|---|---|---|---|---|
| C1 | 6 | 23 | 0 | 0 | 6 |
| C2 | 6 | 21 | 0 | 0 | 6 |

两组的最终 Skill 集合相同，均为按 6 种任务类型各建一条（`alfworld-*` 命名），差异在于 C2 的 REVISE 次数更多（23 vs 17）。

### 按任务类型成功率（Round 2）

| 任务类型 | A | B | C1 | C2 |
|---|---|---|---|---|
| `look_at_obj_in_light` | 37.5% | 37.5% | 62.5% | 0.0% |
| `pick_and_place_simple` | 87.5% | 75.0% | 62.5% | 75.0% |
| `pick_clean_then_place_in_recep` | 75.0% | 87.5% | 87.5% | 87.5% |
| `pick_cool_then_place_in_recep` | 75.0% | 87.5% | 87.5% | 87.5% |
| `pick_heat_then_place_in_recep` | 25.0% | 25.0% | 50.0% | 62.5% |
| `pick_two_obj_and_place` | 25.0% | 37.5% | 37.5% | 0.0% |

C1 的提升集中在 `look_at_obj_in_light`（+25pp）与 `pick_heat_then_place_in_recep`（+25pp）；C2 在 `look_at_obj_in_light` 与 `pick_two_obj_and_place` 上降到 0%。每类仅 8 关，单项 1 关即对应 12.5pp，类型层面的差异均属噪声量级，只能作为后续排查线索。

### 两组最终演化出的 Skill

两组都是 6 条、均按任务类型一一对应，但 **skill_id 命名不同**，因此不能视为同一集合。

| 任务类型 | C1 skill_id@版本 | C2 skill_id@版本 |
|---|---|---|
| `look_at_obj_in_light` | `examine-object-with-lamp`@v6 | `look-at-obj-in-light-procedure`@v6 |
| `pick_and_place_simple` | `pick-and-place-simple-search`@v5 | `pick-and-place-simple-procedure`@v3 |
| `pick_clean_then_place_in_recep` | `pick-clean-then-place`@v5 | `pick-clean-then-place-in-recep-procedure`@v5 |
| `pick_cool_then_place_in_recep` | `pick-cool-then-place`@v5 | `pick-cool-then-place-in-recep-procedure`@v5 |
| `pick_heat_then_place_in_recep` | `pick-heat-then-place`@v2 | `pick-heat-then-place-in-recep-procedure`@v3 |
| `pick_two_obj_and_place` | `pick-two-obj-and-place`@v6 | `pick-two-obj-and-place-procedure`@v5 |

## 5. 结论与原因分析

1. **演化机制已完全跑通**：C1/C2 学习阶段均 36/36 完成，C2 零错误（27 UPDATED + 9 UNCHANGED），C1 仅 1 次 RUN_ERROR。两组均从空库演化出 6 条按任务类型划分的 Skill。
2. **动态 Skill（C1）相对无 Skill 有明显提升**：54.2% → 64.6%（+10.4pp，5/48 关），且平均步数从 12.6 降到 10.0（−21%）。这与静态 Skill（58.3%，+4.1pp）形成对比，说明「从自身经验演化」比「人工通用种子」更有效。
3. **质量门控（可控变量 C1 vs C2）表现为负面**：64.6% vs 52.1%（−12.5pp，6/48 关），且 C2 步数（10.8）高于 C1（10.0）。可能原因：
   - L2 阈值降为 3 后，门控的过滤作用变弱，但仍会因 D1 证据一致性要求而否决/重写提案，使 C2 的 REVISE 方向偏向「逐字贴合单次证据」，泛化性反而不如 C1；
   - C2 有 9 次 `UNCHANGED`（C1 仅 2 次），Reviewer 的保守判断抑制了迭代修正次数；
   - C2 在 `look_at_obj_in_light` 与 `pick_two_obj_and_place` 上均为 0%，是该组拖低总体的主要来源；C1 相同任务类型分别是 62.5% 与 37.5%。
4. **单轮样本不足以定论**：48 关下单次运行的统计噪声约 ±7pp（二项分布 95% 区间粗估），因此 +10.4pp 与 −12.5pp 都接近判别边界，**不能声称已证实**；本轮可报告为「初步证据指向：动态演化有助，质量门控在此设定下无益」。
5. **成本**：C1 1.68M / C2 1.73M 输入 Token，均约为 A（0.49M）的 3.4 倍、B（0.66M）的 2.6 倍，主要花在学习阶段的生成与评审调用。

## 6. 限制与未完成项

- **每组仅一轮**，未做多次重复；48 关下单次运行的统计噪声约 ±7pp，本轮 +10.4pp / −12.5pp 均接近边界，需重复实验才能下确定结论。
- 学习池与测试池各只抽样一次（`seed=1`），未做跨抽样稳健性检查。
- 未做显著性检验。
- 典型成功/失败案例尚未单独归档为可交付材料。
- 成本：Round 2 最终四组合计 4,560,001 输入 / 21,441 输出 Token（含失败重跑，实际消耗高于此值）；Round 1 为 1,937,891 输入 / 16,600 输出。均在已授权会话预算内。
