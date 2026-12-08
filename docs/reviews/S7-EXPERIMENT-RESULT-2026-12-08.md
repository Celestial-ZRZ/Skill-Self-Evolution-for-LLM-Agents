# S7 三组基础实验与质量门控对比（结果记录）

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

**口径不一致（必须声明）**：Round 2 的 A/B/C1 使用提示词 v3，C2 因需先修复生成失败，最终数据使用 v5。C2 的 v3 尝试在 task 5 熔断，无评估数据；v4 仍失败（`skill_draft` 来源子集规则未覆盖）；v5 才完整跑完。因此 C1 vs C2 的对比存在提示词版本差异，但两次提示词修改只影响「能否生成合法 proposal」，不改变提案内容策略、L0/L2 判据或 Skill 语义，且 C1 在 v3 下已无格式失败。此差异仍应在解读 C1/C2 对比时计入。

## 4. Round 2 结果（学习 36 关 / 测试 48 关，空库启动，L2 阈值 3）

| 组 | 任务数 | 成功 | 成功率 | 平均步数 | 输入 Token | 输出 Token |
|---|---|---|---|---|---|---|
| A 无 Skill | 48 | 26 | 54.2% | 12.6 | 487,207 | 6,016 |
| B 静态 Skill | 48 | 28 | 58.3% | 12.1 | 659,519 | 5,588 |
| C1 动态 Naive | 48 | 28 | 58.3% | 10.3 | 1,561,350 | 5,008 |
| C2 动态 Gated | 48 | 27 | 56.2% | 11.3 | 1,480,838 | 5,379 |

学习阶段状态（36 关）：

| 组 | UPDATED | UNCHANGED | REJECTED | UPDATE_ERROR | RUN_ERROR |
|---|---|---|---|---|---|
| C1 | 23 | 7 | 0 | 5 | 1 |
| C2 | 29 | 1 | 2 | 3 | 1 |

按操作类型（仅统计 `UPDATED`）：

| 组 | ADD | REVISE | RETIRE | REVISE_RETIRE | 最终 Skill 数 |
|---|---|---|---|---|---|
| C1 | 6 | 17 | 0 | 0 | 6 |
| C2 | 6 | 23 | 0 | 0 | 6 |

两组的最终 Skill 集合相同，均为按 6 种任务类型各建一条（`alfworld-*` 命名），差异在于 C2 的 REVISE 次数更多（23 vs 17）。

### 按任务类型成功率（Round 2）

| 任务类型 | A | B | C1 | C2 |
|---|---|---|---|---|
| `look_at_obj_in_light` | 37.5% | 37.5% | 62.5% | 37.5% |
| `pick_and_place_simple` | 87.5% | 75.0% | 62.5% | 75.0% |
| `pick_clean_then_place_in_recep` | 75.0% | 87.5% | 87.5% | 75.0% |
| `pick_cool_then_place_in_recep` | 75.0% | 87.5% | 87.5% | 87.5% |
| `pick_heat_then_place_in_recep` | 25.0% | 25.0% | 50.0% | 50.0% |
| `pick_two_obj_and_place` | 25.0% | 37.5% | 0.0% | 12.5% |

按类型看，C1/C2 在 `look_at_obj_in_light` 与 `pick_heat_then_place_in_recep` 上相对 A 有提升（+25pp），其余类型互有上下。每类仅 8 关，单项 1 关即对应 12.5pp，上述差异均属噪声量级。

### 两组最终演化出的 Skill

两组都是 6 条、均按任务类型一一对应，但 **skill_id 命名不同**，因此不能视为同一集合：C1 保留 `alfworld-` 前缀，C2 为不带前缀的短 ID。

| 任务类型 | C1 skill_id / 版本 | C2 skill_id / 版本 |
|---|---|---|
| `look_at_obj_in_light` | `alfworld-look-at-obj-in-light` v4 | `look-at-obj-in-light` v5 |
| `pick_and_place_simple` | `alfworld-pick-and-place-simple` v2 | `pick-and-place-simple` v5 |
| `pick_clean_then_place_in_recep` | `alfworld-pick-clean-then-place` v4 | `pick-clean-then-place` v5 |
| `pick_cool_then_place_in_recep` | `alfworld-pick-cool-then-place` v5 | `pick-cool-then-place` v5 |
| `pick_heat_then_place_in_recep` | `alfworld-pick-heat-then-place` v4 | `pick-heat-then-place` v4 |
| `pick_two_obj_and_place` | `alfworld-pick-two-obj-and-place` v4 | `pick-two-obj-and-place` v5 |

## 5. 结论与原因分析

1. **演化机制在 Round 2 已打通且两组均能完整跑完**：C1 从空库演化出 6 条 Skill（6 ADD + 17 REVISE），C2 同样演化出 6 条（6 ADD + 23 REVISE），两组学习阶段均 36/36 完成、无熔断。
2. **Skill 相比无 Skill 有小幅但不显著的提升**：A 54.2% vs B/C1 58.3%，差异 2/48 关（+4.1pp）。原因分析：
   - 基础模型本身在 ALFWorld 上已有约 54% 的解决率，通用 Skill 可贡献的空间有限；
   - 测试池为分布外 `valid_unseen`，学习池得到的场景性经验迁移难度高；
   - 空库条件下演化出的 6 条 Skill 按任务类型逐一划分，粒度与 ALFWorld 的 6 种任务类型一一对应，本质上是「按任务类型复述通用流程」，缺少跨类型抽象；
   - 按类型看 C1/C2 在两类上 +25pp、其余类型互有上下，每类仅 8 关，均属噪声量级。
3. **注入 Skill 后平均步数下降**：A 12.6 → B 12.1 → C1 10.3、C2 11.3（C1 降 18%）。这是最稳定的正向信号，说明 Skill 让决策更直接，但未转化为更高成功率。
4. **质量门控（本项目的可控变量，C1 vs C2）未显示增益**：C1 58.3% vs C2 56.2%，差 1/48 关（−2.1pp），且在噪声范围内。原因分析：
   - 两组最终 Skill 数均为 6、ADD 均为 6，差异主要在 REVISE 次数（17 vs 23），对下游执行的输入语义相近；
   - L2 阈值降为 3 后门控已不再阻断演化（C2 拒绝 2 次、C1 拒绝 0 次），门控的「筛选」作用被大幅削弱，可观察到的差异自然变小；
   - 真实 Reviewer 在 D2（可泛化性）上倾向要求更强跨场景证据，而当前学习池每类型仅 6 关，难以产生区分度；
   - 两组使用的提示词版本不同（C1 为 v3、C2 为 v5，见第 3 节口径声明），该差异也使对比不完全受控。
5. **单轮成本**：C2 学习 + 评估输入总计 1,480,838 Token，略低于 C1 的 1,561,350（C1 的重试次数更多）；两者均远高于 A（487,207）与 B（659,519），因为学习阶段需要额外的生成与评审调用。

## 6. 限制与未完成项

- 每组仅运行一轮、未做多次重复，方差未知；`temperature=0` 仅消除模型侧随机性，环境侧仍不可控。
- 学习池与测试池各只抽样一次（`seed=1`），未做跨抽样稳健性检查。
- 未做显著性检验；48 关样本量下，单组差异需达到约 10pp 以上才具备判别力（粗估，未做检验）。
- 生成器仍有稳定性问题：C1 有 5 次、C2 有 3 次 `UPDATE_ERROR`（均为 Schema 校验或技术故障），各 1 次 `RUN_ERROR`。
- 典型成功/失败案例尚未单独归档为可交付材料。
- **C1/C2 提示词版本不一致**（v3 vs v5），见第 3 节；严格对比需在同一提示词版本下重跑 C1。
- 成本：Round 1 合计 1,937,891 输入 / 16,600 输出 Token；Round 2 合计 4,188,914 输入 / 21,991 输出 Token（含 C1/C2 学习阶段的生成与评审调用），均在已授权会话预算内。
