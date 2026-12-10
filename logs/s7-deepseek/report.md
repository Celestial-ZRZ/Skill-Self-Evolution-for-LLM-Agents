# S7 实验报告（s7-deepseek）

- gate_mode：quality_gated
- code_revision：None

## 总体成功率

| 组 | 任务数 | 成功 | 成功率 | 平均步数 | 输入 Token | 输出 Token |
|---|---|---|---|---|---|---|
| A（无 Skill 基线） | 30 | 17 | 56.7% | 13.7 | 339862 | 4032 |
| B（静态 Skill） | 30 | 17 | 56.7% | 14.4 | 518517 | 4216 |
| C1（动态 Naive（无质量门控）） | 30 | 18 | 60.0% | 14.2 | 555975 | 4139 |
| C2（动态 Gated（L1+L2 质量门控）） | 30 | 17 | 56.7% | 14.6 | 523537 | 4213 |
## 按任务类型成功率

| 任务类型 | A | B | C1 | C2 |
|---|---|---|---|---|
| look_at_obj_in_light | 40.0% | 20.0% | 40.0% | 20.0% |
| pick_and_place_simple | 80.0% | 60.0% | 80.0% | 60.0% |
| pick_clean_then_place_in_recep | 60.0% | 60.0% | 60.0% | 60.0% |
| pick_cool_then_place_in_recep | 40.0% | 100.0% | 100.0% | 100.0% |
| pick_heat_then_place_in_recep | 80.0% | 80.0% | 60.0% | 80.0% |
| pick_two_obj_and_place | 40.0% | 20.0% | 20.0% | 20.0% |
## Skill 演化统计（学习阶段）

| 组 | 最终快照 | Skill 数 | ADD | REVISE | RETIRE | UNCHANGED | REJECT |
|---|---|---|---|---|---|---|---|
| C1 | seed-v1 | 5 | 1 | 0 | 0 | 2 | 15 |
| C2 | seed-v1 | 5 | 0 | 0 | 0 | 5 | 13 |
