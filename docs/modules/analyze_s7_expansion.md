# `scripts.analyze_s7_expansion` 接口契约

## 1. 职责

只读复算两轮已完成的质量门控扩样；验证实验身份、快照、轨迹、账本及人工续跑前缀。无需环境、凭据或模型请求。

仅接受归档时的两个实验身份摘要，覆盖模型、提示词、检索、阈值、任务池及种子。校验实际运行与配置、学习会话及门控证据、各阶段请求角色的一致性。C1 必须仅有 L0，C2 必须实际有 L2 和 Reviewer 请求。条件偏离会触发 `ValueError`。

## 2. 数据结构

- 输入包含 `logs/s7-gate-expansion-r1/`、`logs/s7-gate-expansion-r2/` 与对应 `data/…/sessions/` 的完成归档。
- `rounds` 以实验 ID 为键；每轮含 `identity`（冻结记录）、`comparison`（总计、共同成功与非技术故障）、`by_type`、`by_source`、`tasks`、`learning`、`ledger`。首评配对数 `counts` 顺序为双成功、仅 C1、仅 C2、双失败。`repeated_same_task` 分组报告同一关在 R1/R2 的结果交叉表。
- 决策步与实际执行分开；P90 用 90% 最近秩，耗时单位秒。Token 为服务返回的已知输入与输出，缺失单列。没有成功时 `known_tokens_per_success` 为 `null`。失败阶段从可核验的动作反馈归类，未能识别时标 `unclassified`；不替代 ALFWorld 的成功标志。

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `analyze_expansion` | 统计冻结的两轮扩样归档 | `root: Path`，仓库根目录，必传 | 上述 JSON 兼容字典 | 文件缺失 `OSError`；无效 JSON/档案摘要/对齐不一致 `ValueError`；必需字段缺失 `KeyError` |

## 4. 最小可运行示例

```python
from pathlib import Path
from scripts.analyze_s7_expansion import analyze_expansion

result = analyze_expansion(Path('.'))
print(result['rounds']['s7-gate-expansion-r1']['comparison']['counts'])
```

等价命令：`python scripts/analyze_s7_expansion.py --root .`；仅输出 JSON 到标准输出。
