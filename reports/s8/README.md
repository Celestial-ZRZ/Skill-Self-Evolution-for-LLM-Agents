# S8 结项材料 · ALFWorld 上的 Skill 自进化

赵睿哲牵头，进度见 [TASK 006](../../docs/TASKS/006-S8-REPORTS.md)。本目录使用已验收的 S7 主线 `9cb528b`。打开报告和图表无需启动实验环境或配置模型密钥。

[技术创新报告](技术创新报告.md)从中期的方案与小规模验证延伸到实际系统、正式实验和结论。

[实验结果与原因分析](实验结果与原因分析.md)按同一关的决策差异解释成功率变化，附全部 10 张图、原始轨迹和方法限制。

[结项答辩 PPT 大纲与制作思路](结项答辩PPT大纲.md)含 14 页讲述线索、两个离线演示、取舍建议和常见追问。

## 图表索引

[figures/](figures/) 包含 10 张 1920 × 1080 的 PNG，按 16∶9 投影设计，可整页插入 PPT。灰色为 A 无 Skill，蓝色为 B 静态，橙色为 C1 动态仅 L0，青色为 C2 动态加门控。热图颜色只表示成功率深浅。各图数据范围以图注为准。

| 图 | 在答辩中回答的问题 | 取数范围 |
|---|---|---|
| [01 成功率](figures/01-success.png) | 使用 Skill 后多完成了几关？ | 课程轮四组首评 |
| [02 六类任务](figures/02-task-types.png) | 哪些变化恰好抵消？ | 每类每组 10 关 |
| [03 步数与累计成功](figures/03-steps.png) | 更早成功能否带来更多成功？ | 课程轮 1 至 20 步 |
| [04 输入、输出和累计 Token](figures/04-tokens.png) | 每关用量为何与单次输入反向变化？ | 课程轮首评，已知用量 |
| [05 检索条数](figures/05-topk.png) | 增大 K 带来了多少新增内容？ | Top-k 专项同一快照 |
| [06 逐关配对](figures/06-gate-pairs.png) | C2 单独赢了多少关，又丢了多少关？ | 课程轮、扩样 R1 和 R2 分列 |
| [07 版本轨迹](figures/07-versions.png) | 哪些 Skill 实际发生了修订？ | 课程轮每组种子及 48 次学习后的活跃快照 |
| [08 评审决策](figures/08-review.png) | 初稿、修订稿和最终发布如何对应？ | 课程轮 C2 会话 |
| [09 失败阶段](figures/09-failures.png) | 失败集中在哪一步？ | 扩样两轮共 74 次失败尝试 |
| [10 分阶段成本](figures/10-cost.png) | 评估节省多少，学习多花多少？ | 两个动态组，按轮分开，不含补跑 |

## 查一关，查一组，查一个结论

1. 用 Excel 或文本编辑器打开 [逐关表](data/first-evaluations.csv)，按 `experiment`、`group` 和 `index`（从 1 开始）筛选。例如筛 `s7-course-r1` 的第 11 关，对读 C1 与 C2。`path` 是从仓库根目录开始的原始轨迹路径，`game_id` 是环境任务标识。用 `game_id` 核实同关配对。
2. `won` 为环境获胜指示，`steps` 计入非法动作和模型错误所在的决策，`end` 是终止原因。`known_input` 与 `known_output` 为该关所有已知请求之和，`unknown_usage` 单列缺失次数，`injected` 为实际注入条数。共 240 + 192 + 300 = 732 次正式首评，含同一关的多组和多轮运行，不能当作 732 个独立关卡。学习、验证及故障补跑均不在表内。
3. [汇总数据](data/metrics.json)的 `groups` 含逐类成功数、按步累计成功数（下标 0 至 20），`paired` 的四格顺序是共同成功、仅左组成功、仅右组成功、共同失败。`costs` 另计学习阶段，`gates` 按初稿与修订稿分开，`first_l2_pass_counts` 给出进入 L2 的首稿中分别有多少份通过 0 至 5 个维度，`versions` 下标 0 对应种子。`failures` 直接使用扩样分析的互斥阶段分类，图 09 将两种首件未拿取合并。
4. 追查统计口径可读[课程轮分析](../../docs/reviews/S7-COURSE-GATE-ANALYSIS-2026-12-19.md)、[回放](../../docs/reviews/S7-COURSE-GATE-REPLAY-2026-12-19.md)、[扩样结果](../../docs/reviews/S7-GATE-EXPANSION-RESULT-2026-12-20.md)及 [Top-k 结果](../../docs/reviews/S7-TOPK-V1-RESULT-2026-12-20.md)。原始评估在 [logs/](../../logs/)，学习会话在 [data/](../../data/)，分阶段用量与分类取自[已核验汇总](../../docs/reviews/data/)。

## 离线复核与重新出图

在仓库根目录执行。前两条只依赖 Python 标准库。第三条需要 Pillow 11.3.0 和中文常规、粗体字体。本次制图使用 Python 3.13.5、微软雅黑 `msyh.ttc` 和 `msyhbd.ttc`。换机器可给绘图进程指定 `S8_FONT` 和 `S8_FONT_BOLD` 字体文件，字体变更后请复查排版。实验本身的运行环境另见[环境说明](../../docs/ENVIRONMENT.md)。

```sh
python -B reports/s8/tools/collect.py
python -B reports/s8/tools/test_metrics.py -v
python -B reports/s8/tools/charts.py
```

[提取程序](tools/collect.py)会重写本目录下两份派生表，逐关检查清单、获胜、步数、Token 与归档汇总。[五项回归](tools/test_metrics.py)核验图中关键数字、配对顺序、注入 ID 和三次初稿退修的依据。[绘图程序](tools/charts.py)只重绘本批十张图，标题和注释用于上述固定实验。更换数据批次时须重新分析、审阅注释，不能直接套用结论。
