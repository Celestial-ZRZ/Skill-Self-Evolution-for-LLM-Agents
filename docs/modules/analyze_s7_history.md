# `scripts.analyze_s7_history` 接口契约

## 1. 职责

只读核验 S7 已归档的 DeepSeek 门控实验、实际 L2 评审情况、组内逐关首评以及学习请求用量。不会连接 ALFWorld 或模型，不跨轮合并成绩。

有 C1 时仅接受纯 `naive`、无 L2 结果且学习期间无 Reviewer 请求的对照组。C2 仅接受 `quality_gated`，混合或空的门控记录会触发 `ValueError`。历史上未到达 L2 的 C2 仍单列为 `gate_not_reached`。

## 2. 数据结构

- 输入为含 `logs/s7-*/C2/` 评估轨迹、对应 `learn/`、`data/<实验>/sessions/` 和共享或分组请求账本的仓库根目录。不含 C2 轨迹的目录不纳入。按任务 ID 与种子选最早一次评估，后续同键尝试与技术故障替换分开；每个配对要求相同任务、模型、初始状态、代码/环境记录及步数上限。
- 返回字典有 `rounds`（按实验标识索引）与 `unique_paired_task_count`（实际进入 L2 且有对照的轮次的不同任务 ID 数）。每轮 `category` 为 `paired`（有实际 L2 且有配对）、`gated_only`（有实际 L2、无 C1）或 `gate_not_reached`（无已记录的 L2 评审结果）；`groups` 为 `first`（首评）、`first_by_type`、`extra_attempts`、`all_evaluation_attempts`、`learned`、`learning_roles`、`gate` 与 `snapshot_ids`；`paired` 为可用时的全部、分类、双方非技术故障子集和独立补跑替换指标；`evaluation_task_ids` 为关卡 ID。
- 指标中的步数为决策尝试；Token 仅统计返回的输入加输出，未知请求另列。空组返回 `n: 0`。`first_input_delta` 仅计算双方有首步用量的成对记录，方向为 C2−C1。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `analyze_gate_history` | 汇总可核验的历史门控实验 | `root: Path`，必传，仓库根目录 | 上述 JSON 兼容字典 | 文件缺失或不可读为 `OSError`，无可分析实验、数据/配对/账本不一致为 `ValueError`，归档必需字段缺失为 `KeyError` |

## 4. 最小可运行示例

```python
from pathlib import Path
from scripts.analyze_s7_history import analyze_gate_history

history = analyze_gate_history(Path('.'))
print(history['rounds']['s7-v7c']['groups']['C2']['gate']['l2_results'])  # 20
```

命令行 `python scripts/analyze_s7_history.py [--root PATH]`，`--root` 默认当前目录，JSON 输出至 stdout。
