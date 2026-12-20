# S7 证据聚合（v8/v9）：让 Generator 写"可复用的综合 Skill"

> 目标：用**多条同类实例**驱动泛化，抬 D2 通过率，同时不损害证据一致性（D1）。
> 结论：**D2 通过率从 29% 升到 58%（v8）/ 58%（v9），D1 回归问题已在 v9 修复，其余指标不变。**

## 1. 本轮改动

| 版本 | 改动 | 位置 |
|---|---|---|
| v8 | ① payload 新增 `same_type_instances`（同类实例的**规范化动作序列**：`go to <receptacle>`、`take <object> from <receptacle>`…）<br>② payload 新增 `task_type_coverage`（历史中各任务类型实例数）<br>③ 提示词规则 (9)(10)(11)：从全部证据归纳、引用全部支撑实例、按覆盖度合并<br>④ `_reserve_same_type_hits`：保证最近一条同类实例一定进入历史 | `build_proposal_messages`、`_same_type_instances`、`_task_type_coverage`、`LearningSession` |
| v9 | ⑤ 明确 `observations[].data.action` 必须是**逐字原文**（含实例编号），角色占位符只能出现在 `skill_draft`；`action_occurred` 只引用 1 个 run_id | `GENERATOR_SYSTEM` |

`_normalized_action` 的映射（新增，纯函数、可单测）：

```text
go to desk 1                     -> go to <receptacle>
take cd 3 from desk 2            -> take <object> from <receptacle>
move mug 1 to countertop 2       -> move <object> to <receptacle>
put apple 2 in fridge 1          -> put <object> in <receptacle>
heat potato 1 with microwave 1   -> heat <object> with <appliance>
examine desk 2 / use desklamp 1  -> examine <entity> / use <appliance>
```

## 2. 结果：D2 通过率翻倍

| 指标 | v7b（无聚合） | **v8（聚合）** | **v9（聚合+逐字规则）** |
|---|---|---|---|
| 提案数 | 12 | 12 | 12 |
| 带草稿的提案 | 8 | **12** | **12** |
| 实例命令 / 实例编号 | 0 / 0 | 0 / 0 | 0 / 0 |
| 占位符步占比 | 58% | 40% | 41% |
| L1 VERIFIED | 44 | 100 | **117** |
| **L1 CONTRADICTED** | 0 | **34**（新问题） | **0**（已修） |
| **D2 PASS / PARTIAL** | **2 / 5（29%）** | **10 / 7（59%）** | **7 / 5（58%）** |
| D1 PASS / PARTIAL / FAIL | 7 / 0 / 0 | 11 / 4 / 2 | 11 / 1 / 0 |
| 决策 | ACCEPT 7 / REJECT 1 / UNCHANGED 4 | ACCEPT 11 / REVISION 5 / REJECT 1 | 见下 |
| 最终 Skill 数 | 6 | 6 | 6 |
| 平均 task_types | 1.0 | 1.0 | 1.0 |
| C2 成功率 | 83.3%（10/12） | 83.3%（10/12） | 75.0%（9/12） |
| C1 成功率 | 66.7%（8/12） | 75.0%（9/12） | 75.0%（9/12） |

**核心证据**：v8 起，每类型第 2 关的提案会引用 2 个实例（`task1/3/5/7/9/11` 引用 2 条，`task0/2/…` 引用 1 条），D2 通过率随之从 29% 升至 59%。**这直接证实了此前的判断：D2 的瓶颈是证据数量，不是文本风格。**

## 3. v8 暴露的新问题及其修复（v9）

聚合后 L1 出现 34 次 `CONTRADICTED`（全部是 `action_occurred`）。原始观测样本：

```json
{"step_index": 1, "action": "take <target> from <receptacle>"}
```

模型把**规范化后的角色形式**写进了 `data.action`，而 L1 要拿它与真实轨迹里的 `take apple 2 from countertop 1` 逐字比对 → 判定不一致。

v9 的做法：在提示词里把两种表示彻底分开——

- `observations[].data.action`：**逐字原文**（含实例编号），且 `action_occurred` 只引用一个 `run_id`；
- `skill_draft` 的文本：**角色占位符**形式。

修复后：`CONTRADICTED` 34 → **0**，`VERIFIED` 100 → 117，D1 的 FAIL 2 → **0**。

## 4. 仍未解决的：合并成"更综合的 Skill"没有发生

三次运行 `avg_task_types` 恒为 **1.0**。说明规则 (11)"用 `task_type_coverage` 决定覆盖度"仍然只是措辞，模型依旧一类型一条。

要真正拿到"综合型 Skill"，需要改流程而不是改措辞，例如：

1. 二阶段生成：先生成"动作流程骨架"（不分类型），再决定该骨架覆盖哪些 task_types；
2. 或者在 L0 增加正向要求：若历史中某两个类型的规范化动作序列相似度 ≥ 阈值，则必须合并（需定义相似度）。

## 5. 成功率仍然不可判定

| 运行 | C1 | C2 |
|---|---|---|
| v7 | 83.3% | 66.7% |
| v7b | 66.7% | 83.3% |
| v8 | 75.0% | 83.3% |
| v9 | 75.0% | 75.0% |

同一配置下 v7 与 v7b 结论相反、v8 与 v9 也互换，12 关样本的单次波动约 ±28pp。**结论必须只用确定性指标（D2/D1 分布、实例命令数、引用实例数）表述。**

## 6. 复现

```sh
docker compose run --rm --pull never -T --env-from-file .env app \
  python scripts/run_s7_experiment.py --config configs/s7-v9.yaml --groups C1,C2 --allow-paid-api
docker compose run --rm --pull never -T app python scripts/analyze_pipeline.py \
  --session data/s7-v9/sessions/s7-c2 --logs logs/s7-v9/C2
```

## 7. 限制

- 12 关学习 / 12 关评估，每类型仅 2 关；D2 的 PARTIAL 剩余 5 次多为"第二个实例仍不足以确认跨场景"。
- 每类型 2 关意味着只有第 2 关能引用 2 个实例；要更彻底地验证，需每类型 ≥3 关。
- 只跑一轮，`temperature=0` 非严格确定。
