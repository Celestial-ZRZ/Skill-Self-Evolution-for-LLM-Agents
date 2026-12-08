# S7 三组基础实验与质量门控对比（结果记录）

> 状态：**部分完成**。A/B 两组与 C1 已完成评估；C2（质量门控）在两轮中都因生成器格式故障熔断暂停，未取得完整评估数据。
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
| ① 生成器提示词 v3 | 明确 `target_version` 必须等于 `active_snapshot` 中该 Skill 的**当前版本**（版本自增由运行器负责）；`source_ids` 必须照抄上下文中的真实标识 | 消除 L0 误杀 |
| ③ 增大样本 | 学习池 18 → 36 关，测试池 30 → 48 关（每类型 6 / 8 关） | 降低单关噪声 |
| ④a L2 阈值可配 | `S6Settings.l2_pass_threshold`，本轮取 3（5 维中 ≥3 维 PASS 即接受） | 缓解真实 Reviewer 过严 |
| ④b 空库启动 | `library_mode=empty`，C 组从空库开始演化 | 排除种子 Skill 干扰，检验「从经验学习」 |

未采纳的可控项：降低 `max_steps`（制造 headroom），按项目要求本轮不做。

## 4. Round 2 结果（学习 36 关 / 测试 48 关，空库启动，L2 阈值 3）

| 组 | 任务数 | 成功 | 成功率 | 平均步数 |
|---|---|---|---|---|
| A 无 Skill | 48 | 26 | 54.2% | 12.6 |
| B 静态 Skill | 48 | 28 | 58.3% | 12.1 |
| C1 动态 Naive | 48 | 28 | 58.3% | 10.3 |
| C2 动态 Gated | — | — | 未完成（熔断暂停） | — |

学习阶段状态（36 关）：

| 组 | UPDATED | UNCHANGED | RUN_ERROR | UPDATE_ERROR | PAUSED | 演化操作 |
|---|---|---|---|---|---|---|
| C1 | 23 | 7 | 1 | 5 | 0 | 6 ADD + 17 REVISE，最终 6 条 Skill |
| C2 | 5 | 0 | 0 | 0 | 1 | 第 6 关生成器格式连续失败，熔断暂停 |

C2 暂停原因：`format_repairs 已达上限 2`，即生成器连续产出不合 Schema 的 JSON，两次格式修复均未成功。C1 亦有约 14%（5/36）的 `UPDATE_ERROR`，但未触发熔断。

### 按任务类型成功率（Round 2）

| 任务类型 | A | B | C1 |
|---|---|---|---|
| `look_at_obj_in_light` | 37.5% | 37.5% | 62.5% |
| `pick_and_place_simple` | 87.5% | 75.0% | 62.5% |
| `pick_clean_then_place_in_recep` | 75.0% | 87.5% | 87.5% |
| `pick_cool_then_place_in_recep` | 75.0% | 87.5% | 87.5% |
| `pick_heat_then_place_in_recep` | 25.0% | 25.0% | 50.0% |
| `pick_two_obj_and_place` | 25.0% | 37.5% | 0.0% |

按类型看，C1 仅在 `look_at_obj_in_light`（+25pp）与 `pick_heat_then_place_in_recep`（+25pp）上领先，在 `pick_and_place_simple`（−25pp）与 `pick_two_obj_and_place`（−25pp）上落后于 A。每类仅 8 关，单项 1 关即对应 12.5pp，上述差异均属噪声量级。

### C1 最终演化出的 6 条 Skill

| skill_id | 版本 |
|---|---|
| `alfworld-look-at-obj-in-light` | v4 |
| `alfworld-pick-and-place-simple` | v2 |
| `alfworld-pick-clean-then-place` | v4 |
| `alfworld-pick-cool-then-place` | v5 |
| `alfworld-pick-heat-then-place` | v4 |
| `alfworld-pick-two-obj-and-place` | v4 |

## 5. 结论与原因分析

1. **演化机制本身在 Round 2 已被打通**：C1 从空库演化出 6 条 Skill（6 次 ADD、17 次 REVISE），说明提示词修正、空库启动与阈值调整共同解决了 Round 1 的「演化无法启动」问题。
2. **成功率仍无显著差异**：A 54.2% vs B/C1 58.3%，差异为 2/48 关（+4.1pp），在 48 关样本下不足以判断显著。原因分析：
   - 基础模型本身在 ALFWorld 上已有约 54% 的解决率，通用 Skill 可贡献的空间有限；
   - 测试池为分布外 `valid_unseen`，学习池得到的场景性经验迁移难度高；
   - 空库条件下演化出的 6 条 Skill 按任务类型逐一划分（见上表），粒度与 ALFWorld 的 6 种任务类型一一对应，本质是「按任务类型复述通用流程」，缺少跨类型迁移的抽象；
   - 按类型看 C1 在两类上 +25pp、另两类上 −25pp，方向相反且每类仅 8 关，属噪声量级。
3. **C1 平均步数明显降低**（12.6 → 10.3，降 18%）：这是本轮最稳定的正向信号，说明注入演化 Skill 后 Agent 的决策更直接，但未转化为更高的最终成功率。
4. **质量门控（C1 vs C2）无法给出结论**：C2 未取得评估数据，且其学习阶段的熔断暴露出真实模型在长上下文下生成结构化提案的可靠性不足（C1 约 14% 失败率）。

## 6. 限制与未完成项

- C2 缺少完整评估结果；「质量门控是否带来增益」这一问题尚无数据支撑。
- 每组仅运行一轮、未做多次重复，方差未知；`temperature=0` 仅消除模型侧随机性，环境侧仍不可控。
- 学习池与测试池各只抽样一次（`seed=1`），未做跨抽样稳健性检查。
- 未做显著性检验；48 关样本量下，单组差异需达到约 10pp 以上才具备判别力（粗估，未做检验）。
- 成本：Round 1 合计 1,937,891 输入 / 16,600 输出 Token；Round 2 合计 2,708,076 输入 / 16,612 输出 Token（C1/C2 学习阶段计入），均在已授权会话预算内。
