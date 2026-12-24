# S8 结项材料 · ALFWorld 上的 Skill 自进化

赵睿哲牵头，进度见 [TASK 006](../../docs/TASKS/006-S8-REPORTS.md)。本目录使用已验收的 S7 主线 `9cb528b`。打开报告和图表无需启动实验环境或配置模型密钥。

[技术创新报告](技术创新报告.md)从中期的方案与小规模验证延伸到实际系统、正式实验和结论。

[实验结果与原因分析](实验结果与原因分析.md)按同一关的决策差异解释成功率变化，附全部 10 张图、原始轨迹和方法限制。

[结项答辩 PPT 大纲与制作思路](结项答辩PPT大纲.md)含 20 页逐页制作稿、核心代码页与门控分析页设计、两个离线演示、取舍建议和常见追问。

[结项答辩 PPT](slides/结项答辩PPT.pptx) 为 **南京大学模板版 25 页**（16:9）：01 封面 → 02 内容大纲（目录版式）→ 章节页 01「问题提出」→ 04 问题提出 → 章节页 02「系统设计」→ 06 系统总览 / 07 版本演化 / 08 质量门控 / 09 门控干预 / 10 核心代码① / 11 核心代码② → 章节页 03「实验验证」→ 13 实验设计 / 14 总体结果 / 15 作用边界与改进空间 / 16 改进案例 / 17 效率 / 18 首评更省 / 19 Top-k → 章节页 04「结论与边界」→ 21 优势与改进 / 22 不足与局限 → 23 备份 B4（实现边界、依赖版本与团队分工）→ 24 备份 B5（主要参考文献与开源引用）→ 25 结束页。正文 18 页用模板「普通内容」版式，页眉左上为序号 + 小节名；内容页刻意换用不同版式（两栏对比、横向双流程、分支图、纵向三层、三数字、代码面板、表格、图 + 侧栏、文字清单、案例步骤链、通栏图、双大数字、缩进通栏图 + 结论条、三栏大字、行卡）。**B1 常见追问速查、B2 离线演示 A、B3 离线演示 B 已由用户从 PPT 中删除**；页面已去掉阶段角标、页脚来源行与小字注记。封面补“组号：【2】 / 赵睿哲、蒋豪、李子珅”；B4 分工为 S4 赵睿哲、S5 蒋豪、S6 李子珅、S7 赵睿哲、蒋豪、李子珅、S8 蒋豪（报告与答辩材料制作，TASK 006 由赵睿哲统筹）。面向讲述的细节、口径与限制集中在 [答辩讲稿](slides/答辩讲稿.md)（与幻灯片内备注同步，建议总时长约 12–14 分钟）。第 14 / 17 / 19 页内嵌 `figures/slide/` 的无页眉插图（success / steps / topk）；流程、案例、表格与保留的备份页均为原生可编辑元素。**[PDF 导出](slides/结项答辩PPT.pdf) 已重新导出为 25 页，与当前 PPTX 文本一致。**

## 图表索引

[论文版图集（5 页 A4 PDF）](figures/paper/figures.pdf)每页两图，附中文图注。单图按 172 mm 宽设计。[论文版目录](figures/paper/)内的矢量 PDF 可直接用于 LaTeX，600 dpi PNG 适合插入 Word 或 Markdown。两份报告使用论文图，按各自正文出现的顺序编号，下表编号与独立图集和文件名一致。

[答辩版](figures/)保留原有 10 张 1920 × 1080 的 PNG，适合整页投影。四组对照统一用 A 表示无技能、B 表示静态、C1 表示动态仅 L0、C2 表示动态加门控。热图颜色表示成功率，成本图按阶段着色。

| 答辩图 | 论文图 | 研究问题 | 取数范围 |
|---|---|---|---|
| [01 成功率](figures/01-success.png) | [PDF](figures/paper/01-success.pdf) · [PNG](figures/paper/01-success.png) | 使用 Skill 后多完成了几关？ | 课程轮四组首评 |
| [02 六类任务](figures/02-task-types.png) | [PDF](figures/paper/02-task-types.pdf) · [PNG](figures/paper/02-task-types.png) | 哪些变化恰好抵消？ | 每类每组 10 关 |
| [03 步数与累计成功](figures/03-steps.png) | [PDF](figures/paper/03-steps.pdf) · [PNG](figures/paper/03-steps.png) | 更早成功能否带来更多成功？ | 课程轮 1 至 20 步 |
| [04 输入、输出和累计 Token](figures/04-tokens.png) | [PDF](figures/paper/04-tokens.pdf) · [PNG](figures/paper/04-tokens.png) | 每关用量为何与单次输入反向变化？ | 课程轮首评，已知用量 |
| [05 检索条数](figures/05-topk.png) | [PDF](figures/paper/05-topk.pdf) · [PNG](figures/paper/05-topk.png) | 增大 K 带来了多少新增内容？ | Top-k 专项同一快照 |
| [06 逐关配对](figures/06-gate-pairs.png) | [PDF](figures/paper/06-gate-pairs.pdf) · [PNG](figures/paper/06-gate-pairs.png) | C2 单独赢了多少关，又丢了多少关？ | 课程轮、扩样 R1 和 R2 分列 |
| [07 版本轨迹](figures/07-versions.png) | [PDF](figures/paper/07-versions.pdf) · [PNG](figures/paper/07-versions.png) | 哪些 Skill 实际发生了修订？ | 课程轮每组种子及 48 次学习后的活跃快照 |
| [08 评审决策](figures/08-review.png) | [PDF](figures/paper/08-review.pdf) · [PNG](figures/paper/08-review.png) | 初稿、修订稿和最终发布如何对应？ | 课程轮 C2 会话 |
| [09 失败阶段](figures/09-failures.png) | [PDF](figures/paper/09-failures.pdf) · [PNG](figures/paper/09-failures.png) | 失败集中在哪一步？ | 扩样两轮共 74 次失败尝试 |
| [10 分阶段成本](figures/10-cost.png) | [PDF](figures/paper/10-cost.pdf) · [PNG](figures/paper/10-cost.png) | 评估节省多少，学习多花多少？ | 两个动态组，按轮分开，不含补跑 |

图 01 的[配对区间表](data/paired-room-intervals.csv)以百分点表示“当前组减参照组”。沿用 [S7 原始方法](../../scripts/analyze_s7_course.py)，在课程轮 46 个房间中有放回抽取 46 个房间，保留同房间的全部任务和四组结果，以每次重抽得到的任务数为分母。固定种子 20261219，10,000 次重复，取排序后第 250 和 9,750 个差值作为区间端点。C2−C1 与[原分析](../../docs/reviews/S7-COURSE-GATE-ANALYSIS-2026-12-19.md)一致。另五个对照使用相同抽样，属于新增的探索性统计，未校正多重比较，未估计重新学习造成的波动。

## 查一关，查一组，查一个结论

1. 用 Excel 或文本编辑器打开 [逐关表](data/first-evaluations.csv)，按 `experiment`、`group` 和 `index`（从 1 开始）筛选。例如筛 `s7-course-r1` 的第 11 关，对读 C1 与 C2。`path` 是从仓库根目录开始的原始轨迹路径，`game_id` 是环境任务标识。用 `game_id` 核实同关配对。
2. `won` 为环境获胜指示，`steps` 计入非法动作和模型错误所在的决策，`end` 是终止原因。`known_input` 与 `known_output` 为该关所有已知请求之和，`unknown_usage` 单列缺失次数，`injected` 为实际注入条数。共 240 + 192 + 300 = 732 次正式首评，含同一关的多组和多轮运行，不能当作 732 个独立关卡。学习、验证及故障补跑均不在表内。
3. [汇总数据](data/metrics.json)的 `groups` 含逐类成功数、按步累计成功数（下标 0 至 20），`paired` 的四格顺序是共同成功、仅左组成功、仅右组成功、共同失败。`costs` 另计学习阶段，`gates` 按初稿与修订稿分开，`first_l2_pass_counts` 给出进入 L2 的首稿中分别有多少份通过 0 至 5 个维度，`versions` 下标 0 对应种子。`failures` 直接使用扩样分析的互斥阶段分类，图 09 将两种首件未拿取合并。
4. 追查统计口径可读[课程轮分析](../../docs/reviews/S7-COURSE-GATE-ANALYSIS-2026-12-19.md)、[回放](../../docs/reviews/S7-COURSE-GATE-REPLAY-2026-12-19.md)、[扩样结果](../../docs/reviews/S7-GATE-EXPANSION-RESULT-2026-12-20.md)及 [Top-k 结果](../../docs/reviews/S7-TOPK-V1-RESULT-2026-12-20.md)。原始评估在 [logs/](../../logs/)，学习会话在 [data/](../../data/)，分阶段用量与分类取自[已核验汇总](../../docs/reviews/data/)。

## 离线复核与重新出图

在仓库根目录运行。使用现成的 PNG 和 PDF 无需准备 Python。所有绘图工具只读本地 S7 数据，不连接模型服务。实验运行环境见[环境说明](../../docs/ENVIRONMENT.md)。

### 1. 核验原始数据

以下两条只用 Python 标准库。[提取程序](tools/collect.py)读取原始日志，重写逐关 CSV 和汇总 JSON。[五项数据回归](tools/test_metrics.py)核验首评、终止原因、步数、Token、任务配对、检索和三次退修依据。

```sh
python -B reports/s8/tools/collect.py
python -B reports/s8/tools/test_metrics.py -v
```

Top-k 主比较的任务级检验见 `metrics.json` 中的 `paired`；按房间成组的探索性复算见 `topk_room_sensitivity`，两者的推断单位不同。模块公开接口见[模块目录](../../docs/modules/README.md)。

### 2. 生成论文图

[Matplotlib 绘图程序](tools/paper_figures.py)生成 10 份矢量 PDF、10 张 600 dpi PNG、A4 图集和配对区间 CSV。[三项图表检查](tools/test_paper_figures.py)检查各组重抽样结果、图面边界、尺寸和输出格式。

```sh
python -B reports/s8/tools/paper_figures.py
python -B reports/s8/tools/test_paper_figures.py -v
```

本次使用 Python 3.13.5、Matplotlib 3.10.8、NumPy 2.4.2、Pillow 11.3.0 和 fontTools 4.61.1。英数使用 Matplotlib 自带的 STIXGeneral，中文使用宋体 SimSun。换机器时可用 `S8_PAPER_FONT` 为制图进程指定 Matplotlib 可识别的中文字体族名。字体改变后应重新检查图面边界和中文显示。图注针对已冻结的 S7 数据，替换任务池时须重新核对。

### 3. 生成答辩图

[答辩绘图程序](tools/charts.py)只重绘投影版，并额外生成 `figures/slide/` 下三张无页眉插页图（success / steps / topk，1680 × 730），供模板版 PPT 直接嵌入。使用 Pillow 11.3.0 和微软雅黑常规、粗体字体 `msyh.ttc`、`msyhbd.ttc`。可通过 `S8_FONT` 与 `S8_FONT_BOLD` 指定字体文件。

```sh
python -B reports/s8/tools/charts.py
```

### 4. 生成答辩 PPT

[答辩 PPT 生成脚本](tools/build_slides.py)以 `assets/nju-template.pptx`（南京大学模板精简版：保留封面 / 目录 / 1_节标题 / 普通内容 / 结束页五个版式，剔除内嵌字体并统一替换为微软雅黑）为基础生成 16:9 可编辑幻灯片，并同步写出幻灯片内备注与 `slides/答辩讲稿.md`。三张插图内嵌 `figures/slide/` 的 1680 × 730 PNG；流程图、表格和结论页为原生形状与文本。PowerPoint 仅用于可选导出 PDF。

```sh
python -B reports/s8/tools/build_slides.py
python -B reports/s8/tools/test_slides.py -v
```

`test_slides.py` 离线核验当前 25 页结构与 16:9 尺寸、模板版式归属（封面 / 目录 / 1_节标题 / 普通内容 / 结束页）及目录与章节页文案、页眉序号 + 小节名、版式多样性（图片/表格/代码字体分布）、3 张插页图与 `figures/slide/` 源文件字节一致、每页讲稿备注、两页核心代码与门控分析页的关键文案、用户手动修订的组号/成员/分工与删页顺序、无来源代号与阶段角标，以及无本机绝对路径。**生成脚本已同步记录用户手动修订，运行前请先确认不会覆盖当前手动版本 PPTX。**
