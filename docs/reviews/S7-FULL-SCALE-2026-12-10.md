# S7 大容量实验（36 学习 / 48 测试）：C1 vs C2 最终对比

> **[会话证据复核（2026-12-12）](S7-SESSION-EVIDENCE-AUDIT-2026-12-11.md)**　已核对 61 份快照及初稿和修订稿。C2 首次成功 22/48，技术补跑后为 27/48。D2 通过数按全部评审计为 27/43，按初稿计为 22/35，按最终接受稿计为 21/34。7 个通过的修订稿中仅 1 个改变操作步骤。下文保留原报告。

> **原始日志复核更新（2026-12-11）**：已独立核对 C1 27/48，C2 原始 22/48、12 条技术失败补跑替换后 27/48，配对表与下文相符；学习模型错误 9 对 1 已从轨迹验证。未取得 stages/原 Skill 快照，D2 与质量收益结论仍待证据；下文保留当时记录及旧命令，新运行与补跑要求见 [修复复验](S7-REPAIR-VALIDATION-2026-12-11.md)。

> **后续独立复核提示（2026-12-10）**：下文保留原实验报告。学习技术失败不均、开发反馈使用同一测试池、D2 分母和“等价/有效/因果链已验证”的措辞均需复核；27 PASS + 16 PARTIAL 的 62.8% 分母为 43，不是 35。p=1 不证明等价。本机尚缺原始产物，详见 [独立诊断](S7-INDEPENDENT-AUDIT-2026-12-10.md)，暂不将本文作为已独立验证的最终保留测试结论。

> 目的：在**大样本 + 全部已实施修复**下重测 C1（Naive）与 C2（Gated），给出可进报告的结论。
> 配置：`configs/s7-full.yaml`（空库启动、提示词 v9、Reviewer v2、`forbid_instance_commands=true`、`l2_pass_threshold=3`、D2 阻断关闭）。
> 池：学习 36 关（每类型 6）、测试 48 关（每类型 8，`valid_unseen` 分布外）。两组跑**同一批**测试任务。

## 1. 主要结果

| 组 | 成功率 | 有效样本成功率 | 技术失败 | 平均步数 | 最终 Skill |
|---|---|---|---|---|---|
| C1 动态 Naive | 56.2%（27/48） | 57.4%（27/47） | 1 | 10.9 | 6 |
| C2 动态 Gated | 56.2%（27/48） | 56.2%（27/48） | 0（补跑后） | 12.3 | 6 |

学习阶段（36 关）：

| 组 | UPDATED | REJECTED | RUN_ERROR | 操作分布 |
|---|---|---|---|---|
| C1 | 27 | 0 | 9 | ADD 6 + REVISE 21 |
| C2 | 34 | 1 | 1 | ADD 6 + REVISE 28 |

### 配对比较（同一批 48 任务）

| 双成功 | 双失败 | C1 独赢 | C2 独赢 | 符号检验 |
|---|---|---|---|---|
| 23 | 17 | **4** | **4** | **p ≈ 1.000** |

**结论：在 48 关样本、全部修复已生效的条件下，C1 与 C2 的成功率没有可检测差异。**

### 按任务类型

| 任务类型 | C1 | C2 |
|---|---|---|
| `look_at_obj_in_light` | 4/8 | 3/8 |
| `pick_and_place_simple` | 5/8 | 6/8 |
| `pick_clean_then_place_in_recep` | 7/8 | 5/8 |
| `pick_cool_then_place_in_recep` | 7/8 | 6/8 |
| `pick_heat_then_place_in_recep` | 4/8 | 4/8 |
| `pick_two_obj_and_place` | **0/8** | **3/8** |

两类方向相反；`pick_two_obj_and_place` 上 C2 反而更好（两组各只有 8 关，单关 = 12.5pp）。

## 2. 机制层：门控与 Skill 文本质量

C2 的 Gate 与评审统计（35 份提案）：

| 环节 | 结果 |
|---|---|
| L0 | 未触发任何规则（提示词已预防实例命令） |
| L1 | VERIFIED 565 / UNVERIFIED 15 / CONTRADICTED 6 |
| D1 证据一致性 | PASS 31 / PARTIAL 12 / FAIL 0 |
| **D2 可泛化性** | **PASS 27 / PARTIAL 16（62.8% 通过）** |
| D3 可执行性 | PASS 29 / PARTIAL 14 |
| D4 适用条件 | PASS 41 / PARTIAL 2 |
| D5 库内一致性 | PASS 34 / PARTIAL 1 |
| 决策 | ACCEPT 34 / REJECT 1 |

对比修复前（r2 同池同规模）：D2 通过率 **46.4%（13/28）→ 62.8%（27/35）**；`invalid_action` 从 C2 27.1% 降到 **6/48 = 12.5%**。

Skill 文本（确定性指标）：

| 指标 | 修复前 C2（r2） | 本次 C1 | 本次 C2 |
|---|---|---|---|
| 引号内实例命令 | 87 | 0 | 0 |
| 实例编号（`mug 3`） | 大量 | 0 | 0 |
| procedure 含角色占位符 | ≈0 | 36–49% | 37% |
| 平均 `task_types` | 1.0 | **1.0** | **1.0** |

## 3. 本次实验修正了上一轮的错误结论

上一轮（r2，修复前）结论是"质量门控有害（C2 52.1% < C1 64.6%）"。本轮同池同规模、全部修复生效后，**该差异消失（56.2% vs 56.2%，p=1.0）**。

原因链条已经验证：

1. 门控放行了"逐字复述单次经验"的 Skill（87 处实例命令）；
2. 这类 Skill 让模型照抄不存在的动作 → `invalid_action` 占 C2 失败的大头（27.1%）；
3. 修掉文本绑定（禁止实例命令 + 角色占位符 + 词表化）+ 用同类多实例驱动泛化后，`invalid_action` 降到 12.5%、D2 通过率升到 62.8%；
4. **伤害随病因而消失**——所以"门控有害"是**中介于坏 Skill 文本**的现象，不是门控机制本身的必然结果。

## 4. 仍未达成：没有产出"综合型 Skill"

`avg_task_types` 三次实验恒为 **1.0**，最终仍是"一任务类型一条 Skill"。规则 (11) 只是措辞，模型不会自发合并。要达成"较综合的 Skill"，须改流程（先出流程骨架再定覆盖类型），或加正向校验（动作序列相似度达标即强制合并）。

## 5. 数据质量事件（必须记录）

- C1 学习阶段出现 **9 次 `RUN_ERROR`（model_error）**，占 25%，发生在 Clash 代理中途失效期间；这些任务按设计被排除在学习证据之外，C1 实际只从 27 关学习。
- C2 评估阶段出现 **12 次 `model_error`**（25%）。已用 `scripts/rerun_failed.py` 只补跑这 12 关（冻结快照、不学习），补跑结果：success 5 / step_limit 4 / invalid_action 3。
- 补跑前后对照：C2 原始 45.8%（22/48）→ 补跑后 **56.2%（27/48）**。**若不补跑会得出错误结论**。

## 6. 图表

`logs/s7-full/figures/`（Git 忽略）：

| 文件 | 内容 |
|---|---|
| `fig1_overall_success.png` | 两组总体成功率 |
| `fig3_by_task_type.png` | 六类任务的分组对比 |
| `fig4_avg_steps.png` | 平均步数（C1 10.9 / C2 12.3） |
| `fig5_evolution.png` | 学习阶段状态与演化操作分布 |
| `fig6_token_cost.png` | 输入 Token 成本 |

`fig2_delta_vs_baseline.png` 需要 A 组基线，本轮未跑 A，脚本已自动跳过。

## 7. 结论

1. **Skill 自进化本身有效**：C1 从空库积累出 6 条 Skill、27 次有效更新；成功率 56.2%，与早期静态 Skill（58.3%）相当。
2. **质量门控在当前配置下与 Naive 等价**：成功率无差异（p=1.0），但门控的代价是更多评审调用与更多 REVISE。
3. **门控的价值体现在中间指标**：D2 通过率 62.8%（vs 46.4%）、D1 无 FAIL、Skill 文本无实例绑定——即"库更干净"，但**尚未转化为更高的任务成功率**。
4. **仍未解决**：`task_types` 恒为 1.0，Skill 粒度没有变综合；`pick_two_obj_and_place` 在两组都偏低（C1 0/8）。

## 8. 复现

```sh
docker compose run --rm --pull never -T --env-from-file .env app \
  python scripts/run_s7_experiment.py --config configs/s7-full.yaml --groups C1,C2 --allow-paid-api

# 若有技术失败，补跑（只重跑 model_error / environment_error / interrupted）
docker compose run --rm --pull never -T --env-from-file .env app \
  python scripts/rerun_failed.py --config configs/s7-full.yaml --group C2 \
  --out logs/s7-full/C2-retry --allow-paid-api

docker compose run --rm --pull never -T app python scripts/analyze_pipeline.py \
  --session data/s7-full/sessions/s7-c2 --logs logs/s7-full/C2
python scripts/plot_s7.py --summary logs/s7-full/summary.json --out logs/s7-full/figures
```

## 9. 限制

- 每组一轮；48 关的配对符号检验只能检测较大的差异（本例 p=1.0，说明差异接近 0）。
- 未跑 A（无 Skill）与 B（静态）两组，因此本轮不与"无 Skill 基线"直接比较；跨实验对比需注意提示词版本不同。
- C1 的学习样本被 9 次技术失败削弱（27/36），与 C2（34/36）不完全对等。
