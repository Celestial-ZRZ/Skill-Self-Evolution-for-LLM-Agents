# collect

## 1. 职责

从仓库固定的 S7 归档核验并汇总 S8 首评数据。只离线读取，不调用模型；首评逐关表不含学习或技术补跑。

## 2. 数据结构

- 首评记录：`experiment`、`group`、`index`（从 1 起）、`task_type`、`game_id`、`won`（0/1）、`steps`、`end`（终止原因）、`known_input`、`known_output`、`unknown_usage`（缺失用量的请求数）、`injected`（注入数）、`path`（相对仓库根目录）。
- 汇总字典：`groups`（按轮次、组记录 `n`、`wins`、`by_type`、`steps`、`inputs`、`outputs`、`unknown`、`injected`、`ends`、`by_step`）；`paired`（按轮次、`a/b` 的配对结果）；`costs`（按轮次、组划分的已知用量）；`gates`（判定次数与评审维度计数）；`versions`（课程轮每组每条活跃技能的版本序列）；`failures`（扩样失败阶段计数）；`common_wins`（课程轮共同成功摘要）；`topk_room_sensitivity`（房间总数、K=5 减 K=1 的净增成功数、非零房间净差表及探索性双侧 p 值）。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `REPORT` | S8 报告目录 | — | 绝对 `Path` | — |
| `COURSE` | 课程轮标识 | — | `str` | — |
| `EXPANSIONS` | 固定顺序的扩样轮标识 | — | 两个 `str` 的元组 | — |
| `GROUPS` | 课程轮 A/B/C1/C2 组标识 | — | 四个 `str` 的元组 | — |
| `TOPK` | Top-k 专项标识 | — | `str` | — |
| `TYPES` | 六类任务显示名 | — | 任务类型 ID → 中文名的字典，不应修改 | — |
| `collect` | 从固定归档核验并复算整套数据 | 无 | `(汇总字典, 732 条首评记录列表)` | `ValueError`（核对失败或 JSON 损坏）、`KeyError`（缺键）、`OSError`（文件不可读） |
| `load_metrics` | 读取已生成的 S8 汇总 | 无 | 汇总字典 | `OSError`、`ValueError`（无效 JSON） |
| `load_course_metrics` | 读取课程轮归档快照 | 无 | 与 [analyze_s7_course](analyze_s7_course.md) 的 `analyze_course` 返回契约一致 | `OSError`、`ValueError`（无效 JSON） |
| `pair` | 对同序关卡计算任务级配对差 | `a, b`：非空记录序列；对应 `game_id` 相同，`won` 为 0 或 1 | `counts`（共同成功、仅 a 成功、仅 b 成功、共同失败），`p`（双侧精确 McNemar），`success_delta_pp`（b − a 的百分点） | `ValueError`（空输入、任务错配或非法获胜值）、`KeyError`（缺键） |
| `main` | 覆盖写入 `REPORT/data/metrics.json`、`first-evaluations.csv` | 无 | `None` | 同 `collect`；写入失败抛 `OSError` |

## 4. 最小可运行示例

从仓库根目录运行：

```python
from reports.s8.tools.collect import TOPK, collect

metrics, rows = collect()
print(len(rows), metrics["paired"][TOPK]["C-K1/C-K5"])
```
