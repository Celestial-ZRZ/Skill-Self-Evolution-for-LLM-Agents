# S7 实验报告（s7-deepseek-r2）

- gate_mode：quality_gated
- code_revision：None

## 总体成功率

| 组 | 任务数 | 成功 | 成功率 | 平均步数 | 输入 Token | 输出 Token |
|---|---|---|---|---|---|---|
| A（无 Skill 基线） | 48 | 26 | 54.2% | 12.6 | 487207 | 6016 |
| B（静态 Skill） | 48 | 28 | 58.3% | 12.1 | 659519 | 5588 |
| C1（动态 Naive（无质量门控）） | 48 | 31 | 64.6% | 10.0 | 1679351 | 4746 |
| C2（动态 Gated（L1+L2 质量门控）） | 48 | 25 | 52.1% | 10.8 | 1733924 | 5091 |
## 按任务类型成功率

| 任务类型 | A | B | C1 | C2 |
|---|---|---|---|---|
| look_at_obj_in_light | 37.5% | 37.5% | 62.5% | 0.0% |
| pick_and_place_simple | 87.5% | 75.0% | 62.5% | 75.0% |
| pick_clean_then_place_in_recep | 75.0% | 87.5% | 87.5% | 87.5% |
| pick_cool_then_place_in_recep | 75.0% | 87.5% | 87.5% | 87.5% |
| pick_heat_then_place_in_recep | 25.0% | 25.0% | 50.0% | 62.5% |
| pick_two_obj_and_place | 25.0% | 37.5% | 37.5% | 0.0% |
## Skill 演化统计（学习阶段）

| 组 | 最终快照 | Skill 数 | UPDATED | UNCHANGED | REJECTED | UPDATE_ERROR | RUN_ERROR |
|---|---|---|---|---|---|---|---|
| C1 | s6-156c0f35c732d485f3c7391738c4e764f834911ed1502ec63895d1a8c42d8b19 | 6 | 29 | 2 | 4 | 0 | 1 |
| C2 | s6-82b771da18389f01d5a2f78f463b13b0ec28f633620c6e5862f2d7bfddcaf32b | 6 | 27 | 9 | 0 | 0 | 0 |

> UPDATED 包含 ADD/REVISE/RETIRE/REVISE_RETIRE 等具体操作；操作分布见下表（仅当汇总包含 operations 时）。

| 组 | ADD | REVISE | RETIRE | REVISE_RETIRE |
|---|---|---|---|---|
| C1 | 6 | 23 | 0 | 0 |
| C2 | 6 | 21 | 0 | 0 |
