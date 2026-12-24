# 技术创新报告 · 额外可用图表与数据表

## 新增图（本目录，PDF + PNG）

| 文件 | 内容 | 适用位置 |
|---|---|---|
| extra-course-tradeoff | 课程轮四组成功率—平均决策步—每关 Token 权衡（气泡图） | 5.3 节或讨论 |
| extra-terminations | 课程轮与 Top-k 各组首评终止原因构成（100% 堆叠条形图） | 5.3 / 5.6 节 |
| extra-paired-steps | 共同成功的 32 关中 C1 与 C2 的逐关步数差分布 | 5.7 节执行效率 |
| extra-gate-rounds | 三轮门控首轮判定构成与发布稿评审结果 | 5.4 / 5.5 节 |

## 已有但未放入正文的论文图（`figures/paper/`）

| 文件 | 内容 |
|---|---|
| 03-steps.pdf / .png | 每关决策步数分布与按步累计成功曲线 |
| 04-tokens.pdf / .png | 课程轮四组首评输入、输出与每关总 Token |
| 08-review.pdf / .png | 课程轮 C2 首轮判定与发布稿非 PASS 维度 |
| 09-failures.pdf / .png | 扩样两轮失败尝试的阶段分布 |

## 数据表（本目录，UTF-8 CSV，可直接用 Excel 打开）

| 文件 | 内容 |
|---|---|
| extra-group-summary.csv | 各实验组别样本量、成功数、成功率、平均步数、每关 Token、终止原因、平均注入条数 |
| extra-gate-summary.csv | 三轮门控首轮/修订判定、发布数与非 PASS 维度计数 |
| extra-cost-breakdown.csv | C1/C2 各轮动作、生成、评审、评估与合计已知 Token |
| extra-paired-tests.csv | 各实验组间配对四格表、成功率差与精确 McNemar p 值 |

> 数据均来自 `data/metrics.json` 与 `data/first-evaluations.csv`；未做新的统计推断。
