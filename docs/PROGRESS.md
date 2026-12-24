# 项目进度（唯一状态来源）

> 阶段清单记录验收结论。环境版本、复现命令与样本来源见 [环境说明](ENVIRONMENT.md)。

## 当前阶段

S8 于 2026-12-21 启动，赵睿哲负责 [TASK 006](TASKS/006-S8-REPORTS.md)。首批材料依据主线 `9cb528b` 的归档编制，已完成本地自检，待团队复核。

## 2026-12-25 S8 合并后的交付整理

- 以 `4373503` 为基线，采用[技术创新报告 PDF](../reports/s8/技术创新报告.pdf)第 4.6 节的七项编号。已核对 [Markdown 版](../reports/s8/技术创新报告.md)表 11 和 22 个带标注的源码及分析文件。四个 Python 文件仅调整注释，106 个 Python 文件与基线的语法树、有效词法单元一致。
- 课程交付顶层保留 `项目源码/`、`演示视频.mp4` 和[依赖环境说明](submission/依赖环境说明.md)。说明内含两关复现、日志回读和首评成绩核对步骤。仓库仍保留独立的操作指南和引用说明供维护使用。
- 在禁网容器中执行 `python -B -m unittest discover -s tests` 通过 489 项，`python -B reports/s8/tools/test_metrics.py -v` 通过 6 项。未改变实验配置或归档结果。

## 2026-12-25 S8 代码交付与创新点核对

- 初版代码交付（`4861020`）补充了演示操作、[依赖与两关清单](submission/依赖环境说明.md)、开源引用和当时的源码标注。保留 ALFWorld、TextWorld 和 ALFRED 上游许可。合并后的编号以[技术创新报告](../reports/s8/技术创新报告.md)第 4.6 节为准。
- 对照 `833db76`，5 个 Python 文件仅增加注释。103 个 Python 文件的语法树和去除注释后的有效词法单元均一致。现有 Linux 镜像 `pip check` 通过，禁网执行 `python -B -m unittest discover -s tests` 通过 489 项，单独按 `test_s6*.py` 筛选通过 188 项。后者包含在全量测试内。
- 复验训练池第 15、21 关。纸巾关 20 步未胜，提案先退修再接受，双物体 Skill 从 v1 更新至 v2。报纸关复用同一快照，前 8 步相同，第 9 步获胜。`python -B reports/s8/tools/test_metrics.py -v` 通过 6 项，课程轮四组首评成功数仍为 26、38、37、37。未调用真实模型。
- 交付目录仅附这两个训练关的游戏和元数据，仓库继续忽略本地关卡。保留既有视频与实验归档，未改变 S8 验收状态。

## 2026-12-24 S8 系统演示视频

- [团队录屏](../reports/s8/video/alfworld-skill-evolution.mp4)展示仓库代码、ALFWorld 交互、门控退修与发布、运行日志和正式实验复算。[演示脚本与复现命令](../reports/s8/README.md)使用录屏时的入口和归档模型输出。
- 用 FFprobe 对照原件及提交版，两者均为 345.5 秒、30 fps、10,365 帧。提交版为 2560 × 1520 的 H.264 视频，移除了全静音音轨。FFmpeg 全片解码通过。
- 核对录制批次 `20261224-191420` 的三条训练日志。纸巾关 20 步未胜，随后先退修再接受。报纸关两次运行使用同一快照，前 8 步逐字段一致，第 9 步获胜。`python -B reports/s8/tools/test_metrics.py -v` 通过 6 项。未重新运行模型，正式成绩不变。

## 2026-12-21 S8 结项答辩 PPT

- 按“重点讲优势与改进、不足和局限最后简要说明”调整 [PPT 大纲](../reports/s8/结项答辩PPT大纲.md)，并同步生成 [结项答辩 PPT](../reports/s8/slides/结项答辩PPT.pptx)（16:9，15 页正式 + 5 页备份）、[PDF 导出](../reports/s8/slides/结项答辩PPT.pdf)与 [答辩讲稿](../reports/s8/slides/答辩讲稿.md)。正式页为封面 → 问题提出（1 页）→ 系统设计（4 页）→ 实验验证（6 页：四组设计、总体结果、第 8 关改进案例、效率、首评更省、Top-k）→ 优势与改进总结 → 不足与局限（简要）→ 结尾页；不夸大未证实效果，门控总体净变化、学习成本和样本边界集中在第 14 页。正式页仅内嵌图 01、03、05，门控干预、第 8 关改进案例（C2 9 步成功对 C1 20 步失败）、首评更省（首评少约 20.5 万 Token、共同成功少 0.88 步）和局限页为原生可编辑内容；备份页保留 B1–B5。
- 初版中组号、成员姓名/学号与课程信息为占位符，备份页按仓库现有阶段负责人、依赖版本与参考文献填写；后续已由用户手动补充组号与成员并更新分工（见下条）。离线 `build_slides.py` 与 `test_slides.py`：`python -B reports/s8/tools/test_slides.py -v` 8 项通过（初版 20 页与 16:9、四阶段标签、3 张整页图字节一致、每页讲稿备注、关键文案与占位符、无本机绝对路径）。未调用模型 API，未提交阶段验收。
- **2026-12-21 用户手动修订答辩 PPT（已记录，不得改回）**：当前 `reports/s8/slides/结项答辩PPT.pptx` 共 17 页：正文 01–14 → 备份 B4 → 备份 B5 → 结尾页。用户删除了 B1 常见追问速查、B2 离线演示 A、B3 离线演示 B；封面与结尾页补充“组号：【2】 / 赵睿哲、蒋豪、李子珅”并移除课程占位；第 14 页标题改为“不足与局限”；B4 分工更新为 S4 赵睿哲、S5 蒋豪、S6 李子珅、S7 赵睿哲、蒋豪、李子珅、S8 蒋豪；B4 底部旧占位括号已由用户手动删除。全仓（文档、脚本、讲稿、PPTX 与备注）统一使用姓名“李子珅”（旧写法已全部替换）；B4 顶部副标题、底部旧占位括号与来源行末尾“学号与最终分工待确认”已全部由用户手动删除。`build_slides.py` 已同步上述文字改动、删除 B1–B3 的生成并固定当前页序；`test_slides.py` 改为核验 17 页与上述修改，8 项通过；`答辩讲稿.md` 已按 17 页更新；PPTX 已重新导出为 17 页 PDF。

## 2026-12-21 S8 论文图表

- 基于首批材料 `af3dcc3`，用 Python 和 Matplotlib 生成 [10 张论文图及 A4 图集](../reports/s8/figures/paper/figures.pdf)。每图提供矢量 PDF 和 600 dpi PNG，附[单图索引与复算命令](../reports/s8/README.md)。技术创新报告与实验分析使用论文版，答辩大纲继续使用原投影图。
- 按 S7 的 46 房间成簇重抽样方法补充[六组成功率配对差的探索性区间](../reports/s8/data/paired-room-intervals.csv)。C2−C1 为 0 个百分点，95% 区间为 −10.34 至 +10.34 个百分点，与原记录一致。未改动任务、日志和既有成绩。
- `collect.py` 复核 732 条首评，`test_metrics.py -v` 通过 5 项，`test_paper_figures.py -v` 通过 3 项。重跑 `paper_figures.py` 后，10 张 PNG、10 份单图 PDF、5 页图集与 1 份 CSV 共 22 份文件的 SHA-256 逐一一致。核对图集排版、嵌入字体和中文文本。未调用模型，未改动宿主机软件。

## 2026-12-21 S8 结项材料

- 从 [S7 归档](../reports/s8/README.md)逐关复核 732 条正式首评（课程 240、扩样 192、Top-k 300），生成逐关 CSV、汇总 JSON 与 10 张全高清图。离线运行 `python -B reports/s8/tools/test_metrics.py -v`，4 项均通过。按组核对首评、终止原因、步数、用量和配对，学习与补跑单列。制图未调用模型。

- 在图表提交 `34f2d16` 基础上完成[实验结果与原因分析](../reports/s8/实验结果与原因分析.md)。离线比对 C1/C2 的 10 个成败翻转、决策数差额、Top-k 的 20 / 40 关分组和 11 处原始动作，均与分析一致。三轮门控净变化为 0、−3、+1 关。

- 在实验分析 `664838f` 后更新[技术创新报告](../reports/s8/技术创新报告.md)，保留中期原稿。复查课程轮 27 份 L2 初稿全部达到 3/5。第 15、23 关分别因 `no_win`、`missing_evidence` 退修，判据在 `l2.completion_checks`。第 39 关为 L1 反馈矛盾。已更正分析和图 08 中第 23 关的归因，新增三次退修依据检查。重新提取 732 条首评、重绘 10 图，5 项离线检查通过。

- [技术创新报告](../reports/s8/技术创新报告.md)见 `cbc14b7`。[答辩制作稿](../reports/s8/结项答辩PPT大纲.md)已核对 14 页大纲、10 张图的引用、两组配对演示与 6 条初审/再审判定。项目记录采用本地北京时间，S7 于 12 月 20 日合并，12 月 21 日登记验收并启动 S8。
- 复核 370 个相对链接（含 8 个锚点），732 条逐关记录均能定位到 Git 已跟踪的原始文件。重新提取与绘图后，两份表和十张图的 SHA-256 全部一致。
- 本批交付供团队复核。S8 尚待确认综述、演示录屏或截图、正式幻灯片、依赖和成员信息及提交包，未登记阶段验收。

## 2026-12-21 S7 验收收尾

- [TASK 005](TASKS/005-S7-EXPERIMENTS.md) 为 Done，主负责人蒋豪，审查人赵睿哲。PR #5、#6、#7 已合并，项目负责人已确认验收。S6 收尾文档 PR #4 同期合入 `7c3438d`。
- 本地 main 已快进至 GitHub 的 `9cb528b`。实际合并版 Linux 镜像禁网运行 `python -m unittest discover -s tests -q`，488 项全部通过（128.568 秒）。无新增付费请求。下方历史记录中的待审查、临时模拟状态不再是当前状态。
- 核查开放 PR 为零，五条分支两端的提交均为 main 的祖先。已清理本地和 GitHub 的 `analysis/s7-quality-gate-expansion`（`a8a1347`）、`codex/docs-s6-merge-closeout`（`0b98c4b`）、`codex/s7-experiment-audit`（`b69b696`）、`feat/s7-experiments`（本地 `b236935`、远端 `2f905d5`）和 `feat/s7-topk-no-gate`（`67fd671`）。实验数据和提交历史均保留。

## 2026-12-20 — S7 Top-k（无质量门控）对比完成，待项目审查

- 按预注册计划 `s7-topk-v1` 在分支 `feat/s7-topk-no-gate@8931400` 执行验证与正式阶段。验证阶段：48 关学习（C1/naive，从 `seed-v1` 新开会话；UPDATED 21 全部 REVISE、UNCHANGED 16、REJECTED 4、UPDATE_ERROR 7），随后 12 关验证集门槛 **PASS**：12/12 关 K=5 实际注入条数多于 K=1（K=1 为 1 条，K=5 为 3–4 条），Skill 文本字符数比值中位数 4.94。
- 正式阶段在 `pool-topk-v1-test-60` 60 关（官方 `train` 来源，非 `valid_unseen`，与学习/验证池房间互斥）上复用同一冻结快照 `s6-cc3bd492…`（5 条 active Skill）。首次评估：A 24/60，B 33/60，C-K1 32/60，C-K3 41/60，C-K5 38/60。K=3 最高；主比较 C-K1 vs C-K5 双侧精确 McNemar p=0.0312（6 个不一致对均由 K=5 获胜），C-K1 vs C-K3 p=0.0117，C-K3 vs C-K5 p=0.375。
- 上下文成本：K=1 平均注入 1.00 条、首步输入 1,138 Token、每关累计 16,914 Token；K=3 为 3.00 条、2,539、30,462；K=5 为 3.67 条、2,606、30,936。同一快照上 K=5 有 20 关与 K=3 的注入相同。现有单轮证据不足以判定最优 K。
- 两阶段共 4,672 次请求（验证 1,040、正式 3,632），0 错误、0 技术故障；已知 11,365,170 输入 / 207,982 输出 Token，按谷时无缓存估算约 12.2 元（峰时约 USD 3.65）。预检测试 4 项与全量离线回归 458 项通过，72 关 reset 通过。TASK 005 保持 Draft，未作阶段验收。[Top-k 结果与费用](reviews/S7-TOPK-V1-RESULT-2026-12-20.md) · [验证门槛](../logs/s7-topk-v1-pilot/topk/validation_gate.md)
- PR #6 复核按选关时的 [13 份历史清单和 S3 配置](../configs/s7-topk-v1-history.json)固定输入。与并行扩样池共 4 个相同 trial，另有 6 个相同模板。详见[逐关交叉记录](reviews/S7-TOPK-V1-OVERLAP.tsv)。禁网运行 `python -m unittest tests.test_s7_topk_plan -q`，5 项通过。未重新选关或调用真实 API。
- [复算工具](modules/analyze_s7_topk.md)从原始轨迹和快照重新计算验证门槛与五组首评。输入与输出合计预留分别为 87,587,072 和 182,064,896 Token。禁网运行 `python -m unittest tests.test_s7_topk_plan tests.test_s7_topk_analysis tests.test_module_api tests.test_boundaries -q`，21 项通过，两份 JSON 逐字段一致。

### 2026-12-20 三个 PR 的本地整合复验

按 #4 `0b98c4b`、#7 `a8a1347`、#6 `5465dc5` 的顺序在独立工作树模拟合入 `main@b69b696`，无文本冲突。项目 Linux 镜像断网、ALFWorld 数据目录只读，执行 `python -m unittest discover -s tests -q`，**488 项通过，0 失败、0 跳过（124.082 秒）**。同时核对 30 份变更文档的 385 处相对链接和 16 处锚点。Top-k 离线导出命令执行成功，未修改原始日志、快照或门控机制。

本机有 S3 冒烟与部分历史 ALFWorld 数据，缺少 Top-k 两池 72 项和门控扩样三池 120 项对应的游戏文件。交叉检查看的是清单及归档，未逐关重跑这些关卡的 reset 或重新计算其游戏文件哈希。未发起真实模型请求。上述结果仅是合并前模拟，TASK 005 未验收。

## S7 开发与审查记录（以下按当时状态保留）

### 2026-12-20 — 门控分组与冻结条件复核（PR #7）

- 新增 C1 混入质量门控、C2 混合模式、C1 出现 Reviewer 请求和配置漂移的反例。复核归档的实际运行参数、会话种子、模型及 Prompt，L2 保持 3/5。识别到与并行 Top-k 实验共 4 个相同 trial，另有 6 个相同模板，禁止合并为独立样本。
- 禁网容器执行 `python -m unittest tests.test_s7_course_analysis_behavior tests.test_s7_expansion_analysis_behavior tests.test_s7_gate_history_behavior tests.test_s7_gate_expansion_behavior tests.test_module_api tests.test_boundaries -q`，33 项通过。离线重算历史及扩样两份 JSON，与入库结果一致。未改学习、评估轨迹及门控算法，真实 API 调用为 0。

### 2026-12-20 — 已复核两轮 DeepSeek Flash 扩样及完整报告

- 两轮真实运行均已完成（实际于 2026-12-19 执行）。48 个新关卡的 R1 首评 C1/C2 为 32/48、29/48；R2 为 28/48、29/48。C2 首评每关已知 Token 分别少 12.3%、5.8%，计入学习共多 4.9%、13.8%。96 对观测不视作 96 个独立关卡。[报告、轨迹与复算](reviews/S7-GATE-EXPANSION-RESULT-2026-12-20.md)
- 192 条首评摘要、144 条学习、4,116 对 API 记录及四处恢复前缀通过档案复核。已知输入/输出 16,661,766/464,298 Token，按谷时无缓存估算 ¥18.52，未新增补跑。归档、模块契约和依赖定向测试 25 项通过；本次未重跑容器全量，Docker Engine 未运行。TASK 005 状态不变。
- 核对 1,717 条现有 S7 原始轨迹均在 Git，补齐三个可复算 JSON 快照、七段脱敏执行控制台及 [完整归档索引](reviews/data/README.md)。未提交凭据、缓存、运行锁或第三方完整数据集。

### 2026-12-19 — 扩样真实 API 已启动

- 按使用者指示批准以预注册上限执行（每轮 4,300 请求、3.3 亿预留 Token、USD 103 预留预算）。固定执行源码 `155c87b`，真实模型 `deepseek-flash`。R2 按预定顺序在 R1 正常结束后才启动。
- R1 C2 第 26 个学习任务达到单关格式修复上限，经核验原配置、C1 首评摘要、活跃快照、26 条原终局和 1,288 笔双边账本后，从第 27 关续跑。R1 首评已完整落盘：C1 成功 32/48、C2 29/48；28 关共同完成、4 关只有 C1 完成、1 关只有 C2 完成。该轮仅为扩样的一次配对，暂不汇总 R2。
- R2 按预定顺序先执行 C2，其学习第 29、31、34 关分别触发原单关格式修复上限。已分别禁网核验 456、475、507 笔双边账本和活跃快照；原三个终局保持 `PAUSED`，最后一次从第 35 关继续。没有重跑暂停关卡、没有增加额度，R2 首评尚未全部完成。

### 2026-12-19 — DeepSeek Flash 补实验方案与关卡冻结

- 冻结两套各 36 关的独立学习池与 48 个新的六类均衡保留关，计划两次 C1/C2 配对；评估池分 39 个官方 `valid_seen` 和 9 个项目留出的官方 `train`，不并入旧首评。120 关均已禁网探测目标，240 个源文件摘要及分组/预算校验通过，全量禁网测试 469 项（41.947 秒）。
- [扩样预注册、费用与分析指标](reviews/S7-GATE-EXPANSION-PLAN-2026-12-19.md)已归档；计划加入失败阶段、循环、提示长度、墙钟时间和学习账本比对。等待确认本轮付费上限，新增真实 API 请求 0，未取得新实验成绩，TASK 005 状态不变。

### 2026-12-19 — 纳入历史质量门控试跑

- 核实 9 轮历史试跑实际有 L2 且有 C1/C2 配对，另列 v7c 无 C1 的 D2 强阻断与早期未触及 L2 的诊断。与正式实验合看，共 242 对首评观测，涉及 148 个不同任务 ID；按轮报告，不合并分母。C2 首评成功数 6 轮较低、2 轮较高、2 轮持平；算上学习之后，10 轮已知 Token 均较高。
- 复算六类成功率、同关共同成功时的效率及学习分角色账本；旧 full 首评与技术补跑分列。禁网全量 464 项通过（43.067 秒）。未修改任何原始实验数据，新增真实 API 请求 0，TASK 005 状态不变。[历史分析与复现入口](reviews/S7-GATE-HISTORY-ANALYSIS-2026-12-19.md)
- 补核模型和版本口径：所纳入的 S7 归档的动作、生成与实际 Reviewer 调用均为 `deepseek-flash`；按会话证据列出 Reviewer v2/v3/v4、L1 修复和 D2 必过设置。模型别名相同不能证明跨日期后端固定，旧轮次不视作正式 v4 的复跑。此次仅补文档，运行轨迹和账本未改。

### 2026-12-19 — S7 质量门控六类任务配对分析

- 按冻结清单重算 240 次首评、96 次学习的轨迹和 4,157 笔请求账本。C1/C2 首评各成功 37/60；C2 首评平均少 1.92 步、少 11.0% 已知 Token，但近一半净步数差来自双失败；在共同成功的 32 对上仍少 0.88 步、4.1% 已知 Token。加上学习则净多 19.8% 已知 Token。
- 分六类归档配对、共同成功和失败方式，并独立在禁网 ALFWorld 回放四个失败前缀。替换动作后环境可获胜，结果只用于定位可恢复的决策分叉，不改首评成绩。无新增真实 API 调用，未执行付费补实验；TASK 005 状态不变。
- 禁网全量 459 项通过（37.149 秒），含新增归档复算、摘要负例和公开面/依赖测试。见[报告正文与复算入口](reviews/S7-COURSE-GATE-ANALYSIS-2026-12-19.md) · [四个回放及复现命令](reviews/S7-COURSE-GATE-REPLAY-2026-12-19.md)。

### 2026-12-15 — S7 课程实验四组首评已完成，待项目审查

- 按负责人指示执行 `s7-course-r1`，冻结代码 `b6f0c35`。在同一批 60 个 ALFWorld `valid_seen` 项目保留关卡上，A 成功 26 关，B 成功 38 关，C1、C2 各成功 37 关。两组动态方案各独赢 5 关。C2 冷却多 2 关，灯光和清洗各少 1 关。此次没有观察到门控提高总体成功率。
- 96 次学习、240 次首评和 1 次技术补跑均已归档。C2 学习第 8 关传输错误，第 45 关更新触及单关格式修复上限。核验后从第 46 关继续，保留原终局及额度。C2 首评第 1 关 HTTP 522，同条件补跑仍未成功。原补跑 CLI 存在参数对象类型比较问题，本轮以同值的日志类型传入原校验接口，源码未改。
- 共 4,157 次推理请求，其中 2 次用量未知。已知 14,436,635 输入和 348,558 输出 Token，按谷时无缓存估算约 15.83 元。全量禁网回归 454 项通过，结束后 S7 禁网复验 108 项通过。TASK 005 保持 Draft，未作阶段验收。[四组结果与费用](reviews/S7-COURSE-RESULT-2026-12-15.md) · [逐关轨迹](reviews/S7-COURSE-PAIRS-2026-12-15.md)

### 2026-12-14 — S7 课程四组对比已完成离线准备，待确认付费预算

- 根据负责人选择，采用官方 `valid_seen` 的 60 个关卡作项目保留集，六类各 10 关。学习池 48 关，六类各 8 关。两池房间互斥，排除历史 190 个 trial 及同场景同任务模板。按真实来源报告，不能作为官方 `valid_unseen` 成绩。
- 216 个文件均通过校验，108 关逐项 reset 通过。四组调度已用合成任务与 Mock 检查，全量禁网回归 **454 项通过（69.441 秒）**。正式任务未执行动作，真实 API 请求为 0。
- A、B、C1、C2 计划共 336 次任务运行，C2 阈值保持 3/5。预计约 4,532 次请求，加上输入余量后费用参考为 ¥17.37–34.74。实际支出可能超出估算，程序按四组共用的预留账本限额暂停。尚未批准正式运行，TASK 005 状态不变。[任务池、配置与预算明细](reviews/S7-COURSE-PLAN-2026-12-14.md)

### 2026-12-14 — 用灯光失败轨迹验证可选 Skill 执行提示

- 接入动作提示 v2，保留旧默认值和原有动作选择权。禁网 ALFWorld 重放原铅笔轨迹仍是 20 步失败，脚本按第 15 或第 19 步提示持物返回都立即获胜。闹钟关按提示第 8 步获胜，原轨迹第 14 步获胜。对 519 个历史动作输入检查，318 个非灯光输入完全不变。真实模型采纳率和任务成功率变化尚未验证。
- Reviewer 修复见 `6107e9a`。L2 保持 3/5，无必过维度。全量 **449 项禁网测试通过（59.433 秒）**，未调用真实 API。[复现、指标与冷启动验证建议](reviews/S7-OFFLINE-CONSISTENCY-2026-12-14.md)

### 2026-12-14 — 离线核验 Reviewer 的停止声明和证据编号

- 新增可选 Reviewer v4。固定原评分回放 21 次门控，补查灯光关漏报的停止指令，纠正 6 次可核对的下标偏移。原 11 次接受中 3 次改为要求修订、3 次改为拒绝，清洗决定全部保留。保留 3/5 阈值和历史结果。68 项禁网测试通过，真实 API 请求为 0。[证据与限制](reviews/S7-OFFLINE-CONSISTENCY-2026-12-14.md)

### 2026-12-13 — 完成新版门控 C1/C2 试跑的 20 对首次评估

- 从原 C2 检查点恢复，沿用 3/5 阈值、冻结配置和原共享账本。C1 成功 **11/20**，C2 成功 **10/20**。灯光为 **2/6 对 1/6**，清洗均为 **5/6**。两组 9 关都成功、8 关都失败，只有 C1 成功 2 关，只有 C2 成功 1 关。评估无技术补跑。C2 仍有一项学习更新中断和两次学习运行错误。
- 禁网回放第 6 关确认，C2 拿到铅笔后直接返回桌 1 即可获胜。实际轨迹两次先放回原桌，最终超出步数。两组清洗失败均发生在同一关，都选择了与任务不符的杯型。
- 续跑新增 263 次请求，全部有用量记录。全轮 1,019 次，已知输入 3,627,656 Token、输出 98,587 Token，暂停前 5 次错误的用量未知。已知用量按谷时无缓存估算 USD 0.60330。**62 项禁网回归通过（13.098 秒）**。[逐关对比与核验](reviews/S7-COMPLETION-PAIRED-RESULT-2026-12-13.md)

### 2026-12-13 — 新版门控试跑因 DeepSeek 余额不足暂停

- C1 完成 16 关学习和 20 关首次评估，成功 **11/20**，灯光 **2/6**、清洗 **5/6**。C2 使用原 L2 3/5 配置。第 14 个学习关更新重试耗尽，保留终局并从项目检查点继续，第 15、16 关首个请求均返回 HTTP 402，触发熔断。C2 的评估尚未开始。
- 共享账本记 **756 次请求**，已知 3,111,196 输入 Token 和 96,113 输出 Token，5 次错误请求用量未知。谷时无缓存费用估算 USD 0.52435，项目预算未用完。等账户额度恢复后继续原实验。
- 冻结身份、轨迹和用量已离线核对，**62 项禁网回归通过（15.177 秒）**。[逐关进度与用量](reviews/S7-COMPLETION-PAIRED-PARTIAL-2026-12-13.md)

### 2026-12-13 — 新版完成动作门控的 C1/C2 配对试跑准备

- 锁定官方新 trial。两组各学习同样的 16 关，各用独立冻结快照评估同样的 20 关，其中灯光和清洗各 6 对。C2 启用新版 Reviewer，L2 沿用 3/5，无必过维度。
- 72 个文件的 SHA-256 校验、36 个关卡的禁网 reset、付费开关拒绝检查均通过。门控、实验运行、补跑和预算的 **62 项禁网回归通过（14.628 秒）**。
- 预计 950–1,100 次请求，费用 USD 0.50–1.20。两组共享的运行器上限建议为 1,400 次、1.2 亿预留 Token 和 USD 38.00。等待本轮授权，真实 API 请求为 0。见 [任务池、结果口径和预算](reviews/S7-COMPLETION-PAIRED-PLAN-2026-12-13.md)。

### 2026-12-13 — S7 可选完成动作证据检查

- 实现可选 Reviewer 版本 `s6-review-v3-completion-evidence`。程序对 Reviewer 标出的完成声明核对来源任务、合法动作、实际执行与胜利结果。首稿未获支持则定向修订，修订稿仍无支持则拒绝。默认 v2 与 S7 的 3/5 总分策略沿用。
- 用老试跑原始日志和模拟评审验证，灯光的合法但未获胜动作无法作证，清洗的获胜放置动作可以作证。真实 API 请求为 0，新版 Reviewer 的识别准确率和整关成功率待验证。[启用方式与离线用例](reviews/S7-COMPLETION-EVIDENCE-2026-12-13.md)
- 新增 11 项回归，424 项全量禁网测试通过（48.524 秒）。

### 2026-12-12 — S7 修复 L1 后的 C1/C2 配对试跑完成

- 用户批准后执行一轮。两组各完成 12 关学习和 12 关评估，原场景与种子逐对一致。C1 成功 **7/12**，C2 成功 **5/12**，2 关仅 C1 成功。没有技术故障需要补跑。
- C2 的 6 个初稿因来源快照中的 Skill 引用矛盾进入修订。第 6 次学习已有 4 个 L2 维度通过，仍由修复后的 L1 触发修订。12 次接受里有 11 次至少一维 PARTIAL。本轮观察到的成功率差为 −16.7 个百分点，数据见 [实跑及逐关核验](reviews/S7-L1-PAIRED-PILOT-RESULT-2026-12-12.md)。
- 共 636 次真实请求，已知输入 2,042,513 Token，输出 73,848 Token。谷时无缓存估算 USD 0.351，账本预留 USD 17.956。预算、分组和补跑的 **51 项禁网回归通过（11.430 秒）**。本条记录的是配对试跑，TASK 005 仍为 Draft。

### 2026-12-12 — 修复 L1 后的 C1/C2 配对试跑准备

- 已备齐 12 个 ALFWorld 学习关、12 个此前未纳入本地评估的 `valid_unseen` 关卡及 48 个文本文件。六类任务在两个池中各两关，24 关的环境加载和目标文本通过禁网检查。
- 已冻结试跑清单与配置草案。C1/C2 各自从空库学习，评估使用各自冻结快照和同一批关卡、顺序与种子。C2 使用修复后的 L1 与原 L2 阈值 3。
- 两组预计约 570–580 次请求，按历史已知 Token 与官方峰谷价格估算约 USD 0.45–0.93。待确认的共享上限为 900 次请求、8,000 万预留 Token、USD 25。
- 预算、分组与技术补跑禁网回归 **51 项通过（13.476 秒）**。试跑待批准，真实模型请求为 0。具体路径、预检和执行命令见 [配对试跑方案](reviews/S7-L1-PAIRED-PILOT-2026-12-12.md)。

### 2026-12-12 — L1 历史 Skill 版本修复及 S7 Reviewer 回审

- L1 按来源 TaskRun 的冻结快照核对 Skill 版本，支持显式核对实际注入与提案基线。快照或来源无法核验时返回 `UNVERIFIED`。正常评审与冲突重生成共用运行快照读取方式。
- full 和 r2 的 142 条门控记录离线复算与原 L0、原评分决策相符。新版 L1 改判 13 条历史声明，保留已存 L2 评分复算时有 12 次决定变化。两轮原始轨迹和 Skill 快照通过输入摘要校验。
- 两轮分别有 24/34、26/27 份接受的候选至少一维为 PARTIAL。逐案确认既有 Reviewer 报出具体风险后仍放行的情况，也有历史注入事实被漏报的情况。案例及原始证据见 [L1 修复与回审报告](reviews/S7-L1-RECHECK-2026-12-12.md)。
- 新增 9 项回归，**413 项全量禁网测试通过（57.491 秒）**。复算沿用 S7 的 3 维通过门槛，真实 API 请求为 0。TASK 005 当前为 Draft。

### 2026-12-12 — S7 会话补齐后的门控证据审计

- 本地提交 `f176611` 已同步组员提供的材料。full 要求的 205 个文件全部到齐，另取得 r2 会话。两轮共 117 份快照、142 次门控决定、348 条运行的检索顺序与来源均核验一致。没有待补的会话日志或快照。
- full 首次评估 C1 成功 27/48，C2 成功 22/48。C2 补跑 12 个技术故障后追平，双方各独赢 4 关。C2 的 3 个双物体独赢全部来自补跑。学习阶段 C1 因技术故障少形成 8 条经验，且两组第一份草稿在评审前已不同。
- full C2 的 35 个初稿有 8 个被要求修订，7 个修订稿通过。其中 4 个未改技能，2 个改了动作提示展示的字段，仅 1 个改了操作步骤。34 次接受中有 19 次泛化性或可执行性仍为 PARTIAL。每组 40/48 关附带了两条其他任务类型的技能。
- 发现 L1 按当前基线核对历史版本的错误。第 22 次学习将正确的历史 v2 改成 v3 后获通过，技能草稿未变。**本次只复现并记录，未修改业务代码或门控。**
- r2 的 C2 比 C1 少成功 6 关。差距主要在灯光和双物体，两类均没有质量修订。历史版本信息不全、技术失败不均、学习路径分化和评估池复用限制了因果解释。
- 新增 14 项审计测试，**404 项全量禁网测试通过（48.820 秒）**。未改原始数据，未调用真实 API，未 Push。详见[会话证据审计](reviews/S7-SESSION-EVIDENCE-AUDIT-2026-12-11.md)。TASK 005 的状态、负责人和验收标准不变。

### 2026-12-11 — S7 原始会话证据同步

- 已获取组员提交 `2f905d5`：新增 810 个会话 JSON/JSONL，包含 full、r2 及早期试点。此前 full 请求的 205 个路径全部存在；没有业务代码变更，保留本地 `73ad685` 及此前修复，不 Push。
- 810 个文件逐行 JSON 解析通过；同步后原有诊断/补跑/门控定向 **66 项禁网测试通过（6.310s）**。这仅验证获取和已有回归，不等于会话语义、版本链或实验因果结论已经通过。
- 将新加入的会话忽略例外收窄为已知 JSON/JSONL 证据文件，避免放开整个 `data/` 或会话任意内容；不改写原始数据。
- 正在离线核对 P0/P1、确定性决策、快照父链和评估注入；不改门控、不运行真实 API，TASK 005 状态和负责人保持原样。

### 2026-12-11 — S7 门控收益离线排查与证据补充清单

- 在修复提交 `dbde645` 上继续只读分析 180 条原始轨迹；业务代码、门控配置、Prompt 与原始数据未改动，无真实 API、无 Push。
- 两组全部 48 关均有非空 Skill 注入记录；任务初始观察及模型元数据一致，八个成败相反任务的改善/退化抵消。搜索顺序、目标物体识别及重复动作是已观察行为差异，尚不能归因于门控文本修订。
- 当前阈值 3 / 无必过维度的合成探针表明：D2/D3 为 PARTIAL，或均为可修复 FAIL，其他三维 PASS 且无其他阻断时仍 ACCEPT；保持方案不变。实际发生率需原始 stages，不用合成案例冒充 Reviewer 真实能力。
- 47 对首步已知 Token 样本中，C2 输入均少于 C1，暂不支持“C2 提示词更长导致下降”的解释。学习技术错误 9 对 1 的混杂仍存在。
- 已列出 `data/s7-full/sessions/s7-c1/`、`s7-c2/` 的会话文件、两份最终快照及 61 个已观察历史快照，共 205 个本地缺失预期文件路径。详见 [证据请求](reviews/S7-GATE-EVIDENCE-REQUEST-2026-12-11.md) 与 [离线诊断](reviews/S7-GATE-OFFLINE-DIAGNOSIS-2026-12-11.md)。等待组员补原始文件，不重新运行来补造历史日志。
- 新增只读诊断脚本与 8 项分析/决策探针，最终定向 66 项禁网通过（7.172s）；42 个本地 Markdown 链接目标及 205 条缺失路径核对通过，180 份源轨迹摘要不变。本轮不是 S7 阶段验收，正式任务状态及负责人不变。

### 2026-12-11 — S7 确认问题修复与原始轨迹复核

- 已修复独立审查 C1–C7 中的排序、Prompt 绑定、运行版本/种子、分组汇总、预算与补跑追踪问题。第二阶段 Commit `951e88b`；本轮不改门控方案、当前 Generator v9 / Reviewer v2 正文、既定实验配置或原始日志。
- 补跑固定原评估快照，每个技术失败最多一次，持久记录原/新 run ID 与内容摘要；保留原始汇总，重算有效汇总与所有尝试的已知用量。中断后只允许核验完整日志并幂等 finalize，不隐式重试或重置预算。
- 禁网全量 **382 项通过、0 失败/跳过（37.614s）**，较同步基线新增 44 项回归。Generator/Reviewer 当前正文、`decide_gate` 与 `gate_proposal` 的 AST 对比远端基线 `bd2ba09` 一致。真实 API 0，无 Push。
- 原始评估 108 条（C1 48、C2 48、C2 retry 12）和学习 72 条均经正式 Reader 校验。C1 **27/48**；C2 原始 **22/48**、补跑替换后 **27/48**；配对为双成功 23、双失败 17、各独赢 4。学习模型错误为 C1 **9/36**、C2 **1/36**。
- 会话 stages、提案和原 Skill 快照仍缺失，不能独立核验 D2/评审改变率或补跑的快照正文。历史 null 代码/环境版本无法还原；同池开发反馈及学习技术失败不均仍限制实验归因，p=1 不表示等价。
- 交接见 [修复复验](reviews/S7-REPAIR-VALIDATION-2026-12-11.md) 与 [运行/补跑说明](S7_RUN_REPRODUCIBILITY.md)。本次只是获准工程修复，不新增付费实验、不改变 TASK 005 Draft/负责人待指定状态，不宣布 S7 验收完成。

### 2026-12-11 — S7 修复第二阶段

- 第一阶段 Commit `cbb1195`；原始日志同步 Commit `e2057d5`，来源远端 `bd2ba09`。保持门控配置及当前 Prompt 正文不变。
- 新增实验身份清单，记录配置、代码 SHA/源文件摘要、环境版本、实际种子任务池、环境配置与 Prompt 摘要。元数据贯穿学习/评估；独立组结果按组落盘并原子重建总表，拒绝重复组与混用版本。
- 冻结评估快照副本；A/B/C 学习与评估及 Top-k 扫描共用一个持久预算账本。旧目录没有身份清单时拒绝追加或重建预算。
- Docker Engine 在本轮开始时未运行；启动已安装的 Docker Desktop 后恢复。没有安装软件或修改系统配置。
- 禁网定向 **47 项通过（5.501s）**，包含 16 项新的运行身份/种子/汇总/预算回归。预算测试使用本地 Fake，真实 API 0；补跑追踪与历史日志重算仍在进行，未 Push、未验收 S7。

### 2026-12-10 — S7 修复第一阶段

- 修复同类历史补位错误，保留原检索顺序中的最高分项及稳定同分顺序；不改变打分、历史额度或门控规则。
- Prompt 标签绑定实际正文：当前 v9/v2 正文不变，历史 v1 绑定 S6 合并 `2d167ea` 的原文，未知版本拒绝；新增内容摘要接口。完整历史实验仍需对应代码/配置，不能只改版本标签。
- 新增 8 项回归；Gate、Proposal、校准与模块契约定向 **97 项通过（0.812s）**，真实 API 0。远端日志放行导致旧 S4/S5 本地产物显露的问题已用忽略规则收窄，不删除或提交这些文件。
- 运行身份、汇总、补跑与预算修复继续进行。本次已批准代码修复不改变 TASK 005 的正式验收状态。

### 2026-12-10 — S7 原始轨迹同步与修复授权

- 使用者明确授权修复已确认代码问题、拉取原始日志、离线测试并本地提交；不改门控方案、不调用真实 API、不 Push。
- 已同步远端 `bd2ba09`（含 `543c0cf` Top-k 入口）：新增任务池清单与原始轨迹，保留本地诊断提交。初步核对 full 评估 C1 27/48、C2 原始 22/48、C2 retry 12 关中 5 次成功；会话 stages/Skill 快照仍未包含在提交中。
- 同步后禁网全量 **338 项通过、0 失败/跳过（20.717s）**。本节仅记录获取及基线验证，修复进度按后续记录；TASK 005 不因本次修复授权自动标为 Done。

### 2026-12-10 — 最新 S7 拉取与独立诊断

- 已拉取 `feat/s7-experiments@b236935`，S7 尚未合并 main；`main` 实际为 S6 已合并提交 `2d167ea`。此前 S6 收尾文档 `d5dba53` 尚未纳入本分支，下面的旧阶段状态作为当时记录保留，不代表当前远端状态。
- 本次仅审查代码/配置/报告并添加诊断材料；TASK 005 仍为 Draft、负责人待指定，未追加真实 API 授权或自行验收。完整发现与建议见 [S7 独立诊断](reviews/S7-INDEPENDENT-AUDIT-2026-12-10.md)。
- 禁网全量 **338 项通过，0 失败/跳过（21.057s）**；Mock 探针复现门控阈值、历史排序、版本/种子记录和汇总覆盖问题。未修改业务代码和既定实验参数，真实 API 请求 **0**。
- 原始 S7 日志/会话/任务池未在本机取得，报告的 27/48 对 27/48 尚未独立重算；学习技术失败不均、同池多轮开发反馈、D2 分母与过强结论仍需处理。当前不能将“未检出差异”写成“门控等价/已证明有效”。

### S6 合并后的文档核对（2026-12-20）

- PR #4 同步主线 `b69b696`，保留 S7 课程首评、D031 和 D032，S6 收尾决定改用 D033。TASK 005 仍为 Draft。
- 在禁网容器运行 `python -m unittest tests.test_module_api tests.test_boundaries -q`，10 项通过。未调用真实 API。

### 2026-11-30 — S6 合并与交接（当日记录）

- **S0 至 S6 已验收；TASK 004 / T6.8 为 Done（2026-11-30）**。项目负责人在独立审查 Approve 后手动合并 PR #3，并要求清理旧分支、同步阶段文档；S6 主负责人仍为李子珅。S7/S8 仍只保留规划，未创建正式 TASK、未开始实施。
- S6 合并提交：`2d167eaa2c2f764f476c2462574788fb4dfa8802`；最终实施/审查修复提交：`e023e7def326d17b8e0cb6089dba09bdc3ef7d9e`。本地 `main` 已快进到该合并提交，与远端一致。收尾文档使用独立 PR，不改变代码版本。
- 最终离线验证：**310 项通过，0 失败/跳过（24.976s）**；`pip check` 通过；校准工具 dry-run 5/5。合并提交与被批准的 `e023e7d` 完整 Git tree 相同，复用已记录结果，不把文档检查计作新的全量业务测试。审查与本次收尾真实 API 均为 **0**。
- 已删除本地和远端已合并分支 `feat/s6-skill-evolution`、`codex/docs-s6-reviewer-calibration`；删除前核实均无独有提交、无未结束 PR、无其他工作树占用。提交与审查历史保留在 main / PR 中。
- 环境基线：项目 Linux 容器 Python 3.11.18，ALFWorld Text-only 0.4.2 / TextWorld 1.7.0；Docker/WSL 复现与版本历史见 [ENVIRONMENT](ENVIRONMENT.md)。仓库位置由各成员自行选择，不使用个人绝对路径。
- S4 历史：TASK 002 已验收，33 项离线测试通过，真实 DeepSeek 单训练关卡共 9 次请求；S5 TASK 003 已经 PR #1 合并验收（`0d8d50c`），S6 文档 PR #2 合并提交为 `39d93ae`。S4/S5 历史事实不变。
- 真实校准边界：2026-11-23 的 S6 可选试点共 12 次请求，G07 按 A 处理；后续真实模型、用量/价格上界和实验预算仍需单独确认，不沿用 S4 授权。S6 Done 不代表真实 Reviewer 可靠性或动态 Skill 成功率提升已经验证。
- 交接入口：[TASK 004](TASKS/004-S6-SKILL-EVOLUTION.md)、[合并收尾记录](reviews/S6-MERGE-CLOSEOUT-2026-11-30.md)、[S6 交接清单](S6_CODEX_HANDOFF.md)。

## 已确定的技术与协作基线

- [x] 选定 ALFWorld Text-only 作为第一阶段环境。
- [x] 选定轻量自研 Agent Loop。
- [x] 选择 DeepSeek API 作为初步候选，`deepseek-flash` 已通过 S4 单关卡真实验证。
- [x] 统一 AI Agent 协作规范、阶段性 Commit 规范。
- [x] 规定未经批准不得做系统级安装/卸载/清理。
- [x] 统一项目路径可移植性要求。
- [x] 确定团队采用阶段负责人制、TASK 集中管理、阶段末 PR 审查；见 `DECISIONS.md` D011–D013。
- [x] 确定 S4–S5 数据契约方向。S4 已合并；S5 的 Experience、Skill、静态快照、检索和证据归档已实现，历史审查问题见下。
- [x] 确定并完成 S6 新版机制：历史 Experience Top-5、保守增量 Proposal、L0/L1/L2 门控、一次修订、不可变快照与分级容错。TASK 004 Done，PR #3 已合并 `2d167ea`；研究机制与 Reviewer 校准边界保持不变。

## 阶段清单

- [x] S0：初始文档和本地 Git 提交已核实。
- [x] S1：Docker Desktop、WSL2、Compose 和 Linux 容器已实测。
- [x] S2：仓库级 Docker / Python 环境已构建并实测。
- [x] S3：安装并实测 ALFWorld Text-only 环境。
- [x] S4：负责人验收通过，已合并 main，TASK 002 Done（赵睿哲）。
- [x] S5：Experience / Skill Library / 静态 Skill（TASK 003 Done，PR #1 已合并 main，合并提交 `0d8d50c`；蒋豪）。
- [x] S6：动态 Skill 演化与混合质量门控（TASK 004 Done，PR #3 已合并 main，`2d167ea`；最终 310 项离线测试通过；李子珅）。
- [x] S7：[TASK 005](TASKS/005-S7-EXPERIMENTS.md) 已验收。蒋豪负责，赵睿哲审查，合并版本 `9cb528b`。
- [ ] S8：[TASK 006](TASKS/006-S8-REPORTS.md) 进行中，赵睿哲负责。

## 任务状态与阶段交接约定

- `docs/TASKS/README.md` 是 TASK 编号、负责人、状态和前置条件的权威索引；此处仅记录阶段摘要。
- 阶段进入 `In Review` 表示代码与文档已提交审查，不代表完成；只有验收且 PR 合并后才能记为 `Done`。
- 每个阶段原则上使用一个主要短期分支和一个最终 PR；阶段内可有多个本地 Commit。
- S4 本次按负责人明确指示直接合并到 main 并标记 Done，个案记录见 D013 与 TASK 002 第 8 节。
- S0–S3 的原始验证记录与 Commit Hash 保留如下；其完成不因为本次协作规范调整而重新开始。

## 2026-11-30 — S6 合并验收与旧分支清理（仅文档）

- PR #3 于 2026-11-30 14:41（Asia/Shanghai）由项目负责人合并，SHA `2d167ea`；Approve 绑定 `e023e7d`。根据负责人后续收尾指示同步 TASK 004 / T6.8 为 Done。
- 旧实施分支和旧文档发布分支均已在本地/远端删除；只删除引用，不删除提交、历史记录或运行数据。
- 本轮只更新文档；合并前的测试证据、待验证限制及本轮静态检查见 [收尾记录](reviews/S6-MERGE-CLOSEOUT-2026-11-30.md)。

## 2026-11-30 — 审查实施过程（合并前历史）

以下是各轮结束时的原记录；其中“未批准/未合并”仅描述当时状态，当前状态见上方。

- **2026-11-30 PR #3 最终本地复验通过**：修复审查中复现的预算、鉴权、阶段恢复、冲突与历史正文问题，并按负责人批准补齐全局真实请求/Token/费用保护。新增 38 项回归，禁网全量 **310 项通过、0 失败/跳过（24.976s）**；`pip check` 通过，校准工具 dry-run 5/5。第一、二轮 Commit `dd5d472` / `95ff793`；本次真实 API **0**。本地审查无剩余阻断项，准备推送并提交 Approve；GitHub 审查状态以 PR #3 为准，尚未合并，TASK 仍为 In Review。接口与限制见 [审查记录](reviews/S6-PR3-REVIEW-2026-11-30.md) 和 [全局预算说明](modules/api_budget.md)。

- 2026-11-30 第二轮审查修复：历史提示补齐 Experience/TaskRun 正文并复用 ExperienceStore；冲突恢复保持逻辑身份及修订次数；修复发布幂等校验、重复终局事件、崩溃后丢失熔断计数及物理快照路径冲突。新增 14 项边界回归，禁网全量 **295 项通过**，真实 API 0。第一轮修复 Commit `dd5d472`；会话级真实调用预算保护已获负责人同意补齐，完成前仍不批准 PR。

- 2026-11-30 PR #3 独立审查修复中：原始分支 `66bd2c6` 的 272 项离线测试通过，但新增负例发现预算配置可越过硬上限、鉴权失败未立即暂停、Reviewer 缺少受预算约束的重试、持久阶段未续跑及提交事件恢复缺口。第一轮修复和 9 项回归已完成，禁网容器全量 281 项通过；冲突恢复与历史证据链继续检查，尚未批准 PR。详见 [审查记录](reviews/S6-PR3-REVIEW-2026-11-30.md)。本次真实 API 请求为 0。

## 2026-11-25 — S6 T6.8 人工审查通过与 G07 校准裁定（仅文档）

- 项目负责人确认已检查 T6.8 Golden Cases，并授权将人工审查项标记为通过；审查人：项目负责人，日期：2026-11-25，结论：通过。
- G07 裁定：项目负责人选择 **A**——保留预注册期望，接受三轮 `REQUEST_REVISION` 为真实发现；不修改预注册标准，不调整 L2 Prompt/五维阈值，不继续调参凑 ACCEPT。
- 本次文档更新已提交为 `493db80` 并推送至 `origin/feat/s6-skill-evolution`；PR #3 已创建（Reviewer 赵睿哲）。
- 提交 PR 前检查：容器内离线全量复跑 `Ran 272 tests in 27.588s`，0 失败/跳过；`pip check` 无损坏依赖；校准工具 dry-run 5/5 匹配预注册；真实 API 0。
- TASK 004 进入 In Review，S6 不标记 Done（待审查/合并/验收）。
- 真实 API 门控校准现状：三轮 12 次请求，G01–G04 符合预注册，G07 0/3 达到预注册 ACCEPT；详见 [校准结果](reviews/S6-GATE-CALIBRATION-RESULT-2026-11-23.md)。

## 2026-11-23 — S6 真实 API 门控校准试点（加法）

- 使用可选校准工具执行三轮真实试点，共 **12 次请求、24,693 输入 / 7,869 输出 Token**，0 技术错误；模型 `deepseek-flash`，thinking disabled，temperature 0，max_tokens 1024。
- G01/G02/G03/G04 三轮均符合预注册：G01 L1 `CONTRADICTED` → `REJECT`；G02/G03 `REQUEST_REVISION`，L2 明确指出过度泛化/位置记忆；G04 L0 `RETIRE_SOURCE_COUNT` → `REJECT`，且不调用 L2。
- G07 三轮均 `REQUEST_REVISION`，未达到预注册 `ACCEPT`：第一轮根因是夹具只有单步 `look` 却要求多步 Skill；修复后第二/三轮 Reviewer 继续指出证据广度、步骤顺序和适用条件问题。停止继续调参，避免对案例过拟合。
- 结果与建议见 [真实校准结果](reviews/S6-GATE-CALIBRATION-RESULT-2026-11-23.md)；预注册标准未回溯修改。
- 定位仍为加法验证：**不改变 T6.8/TASK 004 Done/交付条件，不改变 S7 计划**；容器全量 272 项通过。Commit Hash：`701959f`。

## 2026-11-23 — S6 可选真实 API 门控校准工具（加法）

- 新增 `src/skillevo/gate_calibration.py`、`scripts/run_s6_gate_calibration.py`、`configs/s6-gate-calibration.example.yaml`、[工具说明](GATE_CALIBRATION.md)、[预注册材料](reviews/S6-GATE-CALIBRATION-PREREG-2026-11-23.md) 与 `tests/test_s6_gate_calibration.py`（10 项离线测试）。
- dry-run 覆盖 G01/G02/G03/G04/G07：4 次模拟 L2 请求，5/5 匹配预注册允许决策；G04 不调用 L2；G02/G03 分别映射 `REQUEST_REVISION`/`REJECT`；G07 `ACCEPT`。
- 容器全量回归：`docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m unittest discover -s tests -v` → **272 项通过、0 失败/跳过，23.398s**（原 262 + 新增 10）。
- 定位：加法工具，**不改变 T6.8/TASK 004 Done/交付条件**，**不改变 S7 计划**；默认 dry-run，真实调用需项目负责人授权、`--allow-paid-api` 与 `DEEPSEEK_API_KEY`。当前真实 API 调用 0，等待密钥。Commit Hash：`56073b4`。

## 2026-11-23 — S6 T6.8 合规与边界自查（仅文档）

- 新增 [合规自查记录](reviews/S6-T6.8-COMPLIANCE-AUDIT-2026-11-23.md)：依据 `AGENTS.md`、课程要求、团队流程、D018/D019/D027、TASK 004 与 PROGRESS/ENVIRONMENT，核对本轮测试、Docker 迁移、容器复跑和真实 API 评估。
- 未发现产品方向、阶段边界或验收标准层面的越界；真实 API 调用 0，未推送/创建 PR，T6.8 保持 In Progress。
- 自查整改：删除此前在 WSL Ubuntu-22.04 中临时安装的测试依赖目录；修正 PROGRESS “旧 Ubuntu 保留未动”的不准确表述；在 ENVIRONMENT 中补回 2026-11-05 的历史版本记录。Commit Hash：`1969fa3`。

## 2026-11-23 — Golden Cases 第二轮核查（仅文档）

- 核对 T6.8 审查表全部 35 个 `test_*` 引用：均能在 `tests/` 找到对应方法（其中 6 个非方法 token 为模块名）。容器内按引用定向复跑 **24 项**（22 项 Golden Cases + 补充 2 项）→ **全部通过、0 失败/跳过**。
- 收紧 G02/G03 的“预期可核验事实”表述：明确是 Mock 注入的 L2 状态，代码只做决策映射，不自行判定过度泛化或“记忆 vs 可迁移规则”；G07 补充 `test_gated_runs_l1_and_l2`，G08 补充 `test_revision_cannot_expand_evidence`；补充 G01 阻断分支为决策表负例、G04 快照不创建为组合验证的说明。
- 人工 Golden Cases 逐条确认仍未完成，T6.8 保持 In Progress。真实 API 调用 0。Commit Hash：`fbe2d2e`。

## 2026-11-23 — Docker 环境恢复与 T6.8 容器级全量复跑

- 使用者安装并迁移 Docker Desktop 至本机 D 盘个人目录（具体路径属个人设置，未写入仓库）。实际版本：Docker Desktop 4.99.0、Engine/CLI 29.9.3、Compose v5.7.0，WSL2 后端、Linux x86_64；WSL 2.5.10.0，内核 6.6.87.2-1。旧 `docker-desktop` 发行版与数据盘随重装重建于 D 盘；旧 Ubuntu/Ubuntu-22.04 发行版保留未卸载，其用户数据未删除。此前为本地测试在 Ubuntu-22.04 中临时安装的依赖目录已清理。
- `docker compose config --quiet` 与 `docker compose build` 成功；`app` 镜像约 724.9MB。容器内 `python --version` → **Python 3.11.18**；`python -m pip check` → **No broken requirements found.**。
- 离线 compose（`docker-compose.offline.yml`，`network_mode: none`）执行 `python -m unittest discover -s tests -v` → **262 项通过、0 失败/跳过，28.980s**（原 257 + 新增 5 项 Golden Cases 回归）。S4/S5/S6 与模块契约全部通过；TextWorld 上游 `ResourceWarning` 未出现失败。
- 本次 Docker 镜像构建与全量测试真实 API 调用 0；未使用 `DEEPSEEK_API_KEY`。此前的“未做网络隔离容器复跑”限制已关闭。
- T6.8 仍保持 In Progress：Golden Cases 人工逐条确认与阶段 PR 未完成。Commit Hash：`893f28a`。

## 2026-11-23 — S6 T6.8 Golden Cases 证据补强（仅测试与文档）

- 针对人工预审发现的证据缺口，新增 5 项离线回归：G01 失败运行被 Proposal 声称成功（`test_contradicts_success_claim_after_failed_run`）；G04 同一任务多次 Run 不计为两个退役实例（`test_l0_does_not_count_same_task_runs_twice_for_retire`）与 RETIRE 被拒绝时不创建快照（`test_rejected_retire_creates_no_snapshot`）；G05 双实例 RETIRE 在 L2 全 PASS 时被接受（`test_retire_with_two_instances_all_pass_accepts`）；G06 锁定生成器 Prompt 的 NO_CHANGE 优先策略（`test_prompt_locks_conservative_no_change_policy`）。
- 环境说明：当前 shell 无 Docker CLI，宿主机与 WSL 默认环境均无项目完整依赖；本次使用 WSL Ubuntu 22.04 + Python 3.10.12 + 用户目录临时依赖与 `typing.Self`/`enum.StrEnum` 兼容 shim。S6 全模块命令：`PYTHONPATH=$HOME/skillevo-test-deps:src python3 -m unittest discover -s tests -p 'test_s6_*.py' -v` → **122 项通过、0 失败/跳过，9.887s**（原 117 + 新增 5）；Gate/Proposal/Updater 三模块 75 项通过，含 POSIX `fcntl` 更新器测试。生产代码未改动。
- 全量 262 项（原 257 + 新增 5）当时未在容器复跑；同日 Docker 环境恢复后已在容器内完成，见上一节。S4/S5 代码与测试未改动。真实 API 调用 0。
- Golden Cases 人工逐条确认仍未完成，T6.8 保持 In Progress。Commit Hash：`37b5953`。

## 2026-11-18 — S6 T6.8 离线验收材料与 Golden Cases 审查表

- 新增 [T6.8 离线验收记录](reviews/S6-T6.8-OFFLINE-ACCEPTANCE-2026-11-18.md)：记录验收环境、命令、257 项全量结果、T6.8 验收矩阵、Golden Cases 逐案预期事实/允许决策/理由、真实 API 0 证据与限制。
- 新增 [真实 Reviewer 校准记录模板](S6_REVIEWER_CALIBRATION.md#6-真实-reviewer-校准记录模板2026-11-23-已执行小规模试点)：定义运行元数据、单案例结果、误接受/误拒绝/修订效果指标与结论边界；未执行真实调用。
- 覆盖验证：完整多任务闭环、五种逻辑更新、主动 NO_CHANGE、退役后不注入、不可变快照、超时/非法 JSON/冲突/中断/熔断、幂等恢复与崩溃窗口；S6 模块测试 117 项。
- 真实 API 调用 0：`DEEPSEEK_API_KEY` 未设置，`configs/s6-mock.yaml` 为 `allow_paid_api: false`，S6 测试全部使用 Mock/Recording 客户端；未做网络隔离容器复跑（当前 shell 无 `docker`）。
- **未完成**：Golden Cases 人工逐条确认、阶段 PR 的推送/创建。T6.8 保持 In Progress，S6 不标记验收完成。Commit Hash：`62b7494`。

## 2026-11-18 — S6 T6.7 持久预算、熔断、暂停恢复与冲突重生成

- 新增 `TaskBudgetState`、`PauseState`、`PauseCode`；`SessionCheckpoint` 增加 `task_budget`、`consecutive_update_errors`、`consecutive_run_errors` 与 `pause`，计数跨重启保留。
- 新增 `UpdateBudget`/`UpdateBudgetExceeded`：总请求 12 次、技术重试 2 次、格式修复 1 次、质量修订 1 次、冲突重生成 1 次；每次消费先在 `session_lock` 内写检查点，再允许模型请求。
- 冲突重生成基于最新 Active、保留原运行证据并完整重跑 Gate，最多一次；二次冲突、重生成后仍要求修订或预算耗尽均暂停。
- 连续 3 次 `UPDATE_ERROR`/`CONFLICTED` 或 2 次 `RUN_ERROR` 熔断；正常完成/NO_CHANGE/REJECT 清零连续计数；所有暂停需人工 `resume`，未完成任务必须显式放弃。
- 新增 `StageRecord` 与 `stages.jsonl`，EVIDENCE 阶段先于历史持久化 TaskRun/Experience，随后记录 Proposal/GateResult/发布结果；重启时恢复已处理任务证据，`outcomes.jsonl` 支持跳过已完成任务，最终 `UPDATE_ERROR` 不自动补做。
- 测试：WSL Ubuntu 22.04 + Python 3.11.18，`PYTHONPATH=src ALFWORLD_DATA="$PWD/data/alfworld" python -m unittest discover -s tests` → **257 项通过、无失败/跳过，105.551s**。新增 T6.7 14 项；S4/S5 与 T6.1–T6.6 保持通过。真实 DeepSeek API 请求 0。
- 本次未修改 S4/S5 源码、未调用真实模型、未创建 PR。Commit Hash：`21908e9`。

## 2026-11-18 — S6 T6.6 固定顺序多任务闭环

- 新增 `LearningSession`、`TaskOutcome`、`SessionOutcome`；按传入任务顺序执行，每个任务开始时冻结当前 Active，动态上下文只注入该快照的 active Skill。
- 每任务闭环：`run_logged_task` → Experience/Provenance/HistoryEntry → Top-5 检索 → Proposal → L0/Gate（Gated 加 L1/L2）→ 最多一次质量修订 → Updater 提交 → 下一任务读取新 Active。
- 技术失败（`model_error`/`environment_error`/`interrupted`）不形成学习经验、不推进学习序号；`step_limit` 等真实任务失败仍形成经验。
- Naive 与 Gated 共用运行、检索、生成、L0、更新和发布生命周期；Gated 仅额外调用 L1/L2。
- 多任务 Mock 闭环覆盖 ADD → REVISE → RETIRE → NO_CHANGE，验证新 Skill 在后续任务注入、退役后不再注入、历史 Top-5 使用已提交序号。
- 测试：WSL Ubuntu 22.04 + Python 3.11.18，`PYTHONPATH=src ALFWORLD_DATA="$PWD/data/alfworld" python -m unittest discover -s tests` → **243 项通过、无失败/跳过，133.927s**。新增 T6.6 4 项；S4/S5 与 T6.1–T6.5 保持通过。真实 DeepSeek API 请求 0。
- 冲突重生成编排、持久预算/检查点与熔断留 T6.7；本次未修改 S4/S5 源码、未调用真实模型、未创建 PR。Commit Hash：`89e418e`。

## 2026-11-18 — S6 T6.5 核心更新器与原子快照提交

- 新增 `SkillUpdater`、`PreparedUpdate`、`RecoverResult`、`EvolutionRecord`、`SnapshotMeta`、`PendingPrepare`；`SessionCheckpoint` 增加 `pending_prepare`。
- 确定性执行 ADD、REVISE、RETIRE、NO_CHANGE、原子 REVISE+RETIRE；新快照 ID 稳定映射自 `update_id`，每个快照写 `manifest.json`、`skills.jsonl` 与 `s6_meta.json` 父链。
- PREPARE 在隐藏暂存目录写完整快照并原子发布，只写 `pending_prepare`；COMMIT 在 fcntl 单写者锁内复核基线、pending 和侧车摘要，先写 `active.json` 再写 checkpoint 与 `updates.jsonl`；RECOVER 区分 COMMITTED/PREPARED/ORPHANED/PAUSED，不自动激活孤立 Prepared。
- 已提交 `update_id` 的重复 prepare/commit 幂等；基线冲突抛 `UpdateConflictError`，不静默覆盖；快照摘要被篡改时暂停。
- 过期提案重生成编排与持久计数统一留到 T6.7；本次先提供冲突检测和稳定身份。
- 测试：WSL Ubuntu 22.04 + Python 3.11.18，`PYTHONPATH=src ALFWORLD_DATA="$PWD/data/alfworld" python -m unittest discover -s tests` → **239 项通过、无失败/跳过，104.206s**。新增 T6.5 15 项；S4/S5 与 T6.1–T6.4 保持通过。真实 DeepSeek API 请求 0。
- 本次未修改 S4/S5 源码、未调用真实模型、未创建 PR。Commit Hash：`0183642`。

## 2026-11-18 — S6 T6.4 Quality Gate 与一次修订

- 扩展 `Observation.data`；L1 支持 `task_result`、`action_occurred`、`environment_feedback`、`task_requirement`、`skill_reference` 五类结构化事实，无法唯一核验时返回 `UNVERIFIED`。
- L2 独立 Reviewer 读取真实 TaskRun/Experience、冻结快照与 L1；`GateResult` 记录 D1–D5、L1、确定性决策或独立 `technical_error`。
- 决策表：L0 失败 REJECT；NO_CHANGE UNCHANGED；Naive 跳过 L1/L2；Gated 可修复问题在未修订时 REQUEST_REVISION、已修订则 REJECT；不可修复 FAIL 或阻断矛盾 REJECT；全部 PASS ACCEPT。
- P1 定向修订：`revision_attempt=1`、`revision_of=P0`、复用 `update_id`，可改变操作类型或转 NO_CHANGE，但不得扩大来源证据集；P0/P1 的 GateResult 分开保留。
- 新增 [Golden Cases 离线映射](reviews/S6-T6.4-GOLDEN-CASES-2026-11-18.md)，区分 Mock 可验证的决策流程与需单独授权的真实 Reviewer 语义能力。
- 测试：WSL Ubuntu 22.04 + Python 3.11.18，`PYTHONPATH=src ALFWORLD_DATA="$PWD/data/alfworld" python -m unittest discover -s tests` → **224 项通过、无失败/跳过，91.474s**。新增 T6.4 32 项；S4/S5 与 T6.1–T6.3 保持通过。真实 DeepSeek API 请求 0。
- 本次未修改 S4/S5 源码、未调用真实模型、未创建 PR。Commit Hash：`0672454`。

## 2026-11-18 — S6 T6.3 Proposal 生成与共同 L0

- 新增 `skillevo.evolution_loop` 服务与 `configs/s6-mock.yaml`；配置模型 `S6Settings`/`RoleSettings`/`BudgetSettings`，默认 `gate_mode=naive`、`provider=mock`、`allow_paid_api=false`。
- 扩展 `skillevo.evolution`：`SkillDraft`、`Observation`、`Inference`、`SkillUpdateProposal`、`L0Issue`、`L0Result`；支持 ADD/REVISE/RETIRE/NO_CHANGE/REVISE_RETIRE 与字段级操作约束。
- Generator 只接收可信内容载荷；`proposal_id`/`update_id`/基线快照/模型与 Prompt 版本/时间由运行器补齐。首次请求后最多一次格式修复、两次技术重试，所有尝试共享 12 次硬上限；401/403、缺少密钥、付费 API 未启用与 Mock 耗尽立即停止。
- L0 覆盖基线快照、来源数量/存在性/train 拆分/事实一致性、当前 Experience、目标版本/状态、ADD 重复 ID、退役双实例与具体原因、observation 来源与 inference claim 引用；Naive 与 Quality-Gated 共用。
- 测试：WSL Ubuntu 22.04 + Python 3.11.18，`PYTHONPATH=src ALFWORLD_DATA="$PWD/data/alfworld" python -m unittest discover -s tests` → **192 项通过、无失败/跳过，109.592s**。新增 T6.3 23 项；S4/S5 与 T6.1/T6.2 保持通过。真实 DeepSeek API 请求 0。
- 本次未修改 S4/S5 源码、未调用真实模型、未创建 PR。Commit Hash：`a20954b`。

## 2026-11-18 — S6 T6.0 G1 通过与 T6.1/T6.2 实施

- 使用者确认按 [G1 清单](reviews/S6-T6.0-G1-CHECKLIST-2026-11-18.md) 的建议结论继续实施；T6.0 接口冻结，T6.1/T6.2 进入实施。
- 新增 `skillevo.evolution`（`RunProvenance`、`HistoryEntry`、`SessionMetadata`、`ActivePointer`、`SessionCheckpoint`）、`skillevo.evolution_store`（每会话目录、Active 指针、检查点、历史与溯源）、`skillevo.dynamic_skill`（只注入 active 的动态上下文、空库合成视图、`RunProvenance`、历史 Top-5 检索）。
- T6.1：seed-v1 五条人工种子与空库初始化、每会话独立 Active 指针、动态执行只注入 active、空库合成视图、运行溯源校验；负例覆盖 retired/candidate/probation、伪造注入与重复版本。
- T6.2：会话 `HistoryEntry` 索引、按相关 Skill/task_type/问题特征确定性排序、同一 `task_instance_id` 去重、未来任务/测试集/当前实例边界；排序不依赖 `created_at`。
- 测试：WSL Ubuntu 22.04 + Python 3.11.18，`PYTHONPATH=src ALFWORLD_DATA="$PWD/data/alfworld" python -m unittest discover -s tests` → **169 项通过、无失败/跳过，79.366s**。新增 T6.1 20 项、T6.2 9 项，另有模块分类边界 1 项；S4/S5 原有 139 项保持通过。真实 DeepSeek API 请求 0。
- 本次未修改 S4/S5 源码或既有快照语义，未创建 PR；`configs/s6-mock.yaml` 随 T6.3 服务层配置模型落地。Commit Hash：`54eec43`（T6.0 G1 记录与 T6.1/T6.2 同一次提交）。

## 2026-11-16 — S6 开工与 T6.0 接口审计

- 项目负责人指示按既定计划开始执行；从 `main@39d93ae` 建立本地分支 `feat/s6-skill-evolution`，尚未推送。
- TASK 004 由 `Ready` 更新为 `In Progress`；T6.0 接口/字段审计记录已写入 [T6.0 审计记录](reviews/S6-T6.0-CONTRACT-AUDIT-2026-11-16.md)，待 G1 审查后进入 T6.1/T6.2。
- 基线测试：WSL Ubuntu 22.04 + Python 3.11.18，`python -m unittest discover -s tests -v` → **139 项通过、无失败/跳过、124.378s**。首次运行因新克隆缺少 ALFWorld 冒烟数据出现 7 个数据缺失失败；补取官方数据后重跑通过，不是代码回归。
- 本次未实现 S6 业务代码、未调用真实 LLM API、未修改 S4/S5 源码或测试；真实 API 与费用预算仍需另行授权。

## 2026-11-16 — S6 文档发布核对与 Ready 批准（仅文档）

- 已定位指定 Reviewer 校准更新 ZIP，CRC 校验通过；同步前 `docs/` 的 30 个文件与压缩包路径、数量及逐文件 SHA-256 全部一致，无额外或缺失文件。
- 已获取最新远端状态并确认 S5 PR #1 的合并提交 `0d8d50c` 位于 `origin/main`，S5 修复提交也在其祖先链中。已静态核对 S4/S5 入口与七个模块的公开接口；空库、Active 过滤及新增溯源映射仍是 T6.0–T6.1 待实施项。
- 依据项目负责人“前置条件满足则更新 Ready”的明确授权，同步 TASK 004、任务索引及当前状态文档；负责人仍为李子珅，S6 子任务全部未开始。
- 本次核对不修改已确认的 S6 技术机制，不修改源码、测试、配置或 S5 模块契约，不删除历史审查。离线 Mock 与真实 Reviewer 校准的边界保持不变，真实 LLM API 调用为 0。
- 文档检查、文件清单及兼容性注意事项见 [发布核对记录](reviews/S6-DOCS-PUBLISH-2026-11-16.md)。139 项 S5 回归为历史证据，本次未重跑业务测试；本次文档 PR 仍需团队审查及人工合并。

## 2026-11-16 — S6 Reviewer 独立性及 Golden Cases 校准边界补充（仅文档，以下保留包生成时的历史状态）

- 发现同一基础 LLM 同时生成/评审 Skill 的潜在共同盲点；新增 [角色隔离与校准说明](S6_REVIEWER_CALIBRATION.md)，明确独立请求上下文、Prompt/模型配置及原始证据重读。
- S6 原 L0/L1/L2、五维确定性决策、请求预算、检查点和原子发布协议**未改变**；不强制引入更强模型。
- 离线 Golden Cases 仅能验证 Mock 流程和确定性约束；真实 Reviewer 的误接受、误拒绝和修订效果评估需要单独真实 API 授权，不作为已完成的运行成果。
- 本次仅更新 `docs/`，未执行源码、项目测试、真实 API 调用或 Git 操作；TASK 004 继续保持 Draft。

## 2026-11-12 — 新版 S6 设计冻结（仅文档，未实施）

- 用户逐项确认 S6 研究焦点由逐候选 ALFWorld 配对门控，调整为**确定性证据检查 + LLM 五维质量评审**。旧 11 月 9 日方案仅保留为历史。
- 确认每学习任务最多一份逻辑 Proposal、历史 Top-5 Experience、独立 RETIRE 双任务实例证据、一次质量修订、任务边界原子发布、12 次更新请求尝试硬上限、阶段级检查点和 PREPARE/COMMIT/RECOVER 幂等协议。
- S6 已新增详细 [实施规格](S6_IMPLEMENTATION_SPEC.md)、[Codex 交接](S6_CODEX_HANDOFF.md) 并重写 [TASK 004](TASKS/004-S6-SKILL-EVOLUTION.md) 的草拟工作范围和验收项目；`docs/modules` 仍为 S5 原始接口文档。
- **未做代码修改、真实 API 调用、自动化测试运行、Git 操作或阶段验收**。正式开工须另行将 TASK 004 从 Draft 批准为 Ready。
- 之前的 S5 `In Review` 记录属于 2026-11-09 当时的历史状态；后续用户确认已经合并，实际主分支 SHA 请用项目本地 Git 核验。

## 2026-11-09 — S5 审核通过与功能分支推送

- 使用者明确表示“push吧，审核通过”，确认修复交付版本 `b8a98ee`，并授权推送 `feat/s5-static-skill`。
- `git push origin feat/s5-static-skill:feat/s5-static-skill` 成功，远端从 `7d771af` 更新至 `b8a98ee`，包含初审文档、四个修复提交和复验交接文档。
- 本次补充审核记录与状态说明，产品代码和已验证配置未变；验证依据沿用上一轮 139 项全量测试、R1–R8 的 8/8 断言及三次离线关卡复验。51 个本地链接、差异格式及仅 9 份 Markdown 文档的变更范围检查通过；功能条目据实勾选，PR 合并项仍待办。
- 聊天中的审核确认已记录；未代用户在 GitHub 点击 Approve 或 Merge。TASK 003 保持 In Review，实际 PR 合并后再更新 Done 和合并提交。S6 保持 Draft。

## 2026-11-09 — S5 审查问题修复与复验（历史记录：提交人工复审）

以下记录修复交付时的状态；后续审核与推送结果见上一节。

- 使用者已授权修复 R1–R8，在现有 `feat/s5-static-skill` 上逐项补测试；阶段仍为 In Review，未验收或合并。
- R3：经验逻辑追加改为读取校验后原子替换，兼容缺失末尾换行，写盘/发布失败保留原文件并清理临时文件；保持单写进程约束。
- 禁网容器：`python -m unittest tests.test_s5_experience tests.test_module_api tests.test_boundaries -v` → **29 项通过**。新增无末尾换行、空文件、损坏尾行和写盘失败回归用例。
- 修复明细、完整复验命令及 Run ID 见 [审查记录第 7 节](reviews/S5-2026-11-09.md#7-后续修复记录)。
- R3 已提交 `a81f808`。R5/R6 已修复：清单必须匹配完整 Skill ID/版本集合，单条 Schema 版本必须受支持；注入核对完整 Skill 内容并拒绝重复命中。
- 禁网容器：`python -m unittest tests.test_s5_skill_store tests.test_s5_retrieval tests.test_s5_static_loop tests.test_module_api tests.test_boundaries -v` → **57 项通过**，覆盖同 ID 不同版本/内容、清单篡改/缺项/重复及静态运行回归。
- R5/R6 已提交 `6f7f191`。R1/R2/R7 已修复：来源事实严格关联、重复 ID 拒绝、显式缺失输入报错；新证据批次完整写入后发布，拒绝覆盖已有非空目录。
- 禁网容器：`python -m unittest tests.test_s5_evidence tests.test_module_api tests.test_boundaries -v` → **30 项通过**，覆盖孤立 test 经验、事实冲突、重复日志、失败写盘/发布及并发目标保护。
- R1/R2/R7 已提交 `12be531`。R4/R8 已修复：命令行覆盖 S5 预算/分组，S4 任务配置不覆盖；实际参数和可选代码版本进入日志；故障返回非零，保留清理错误和日志路径。
- 禁网容器：`python -m unittest tests.test_s5_cli tests.test_s5_static_loop tests.test_s4_runlog -v` → **26 项通过**。首次执行曾因自动审批服务额度错误未启动，使用者要求继续后正常重试通过；不是代码测试失败。R4/R8 已提交 `bfe27af`。
- 最终禁网全量回归：`python -m unittest discover -s tests -v` → **139 项通过、无跳过，7.749s**（比初审新增 31 项）；S3/S4、模块契约及依赖边界均通过。TextWorld 仍有已知 `ResourceWarning`。
- `python docs/reviews/reproduce_s5_review.py` 已改为调用正式回归断言，R1–R8 **8/8 通过**；任一失败或跳过均非零退出，报告 `artifacts/s5-review/fixed-probes.json`。原诊断脚本保存在 `d1e0e1d`。
- 使用 `code_revision=bfe27af` 独立复跑单个 train 关卡：默认 S5 配置 Mock 20 步限步、自定义 S5 配置 Mock 1 步限步、CLI 覆盖的 oracle 4 步成功。日志在 `logs/s5-fixes/`，3 条对应 Experience 与独立证据包在 `artifacts/s5-fixes/`；已核对完整轨迹、事实关联、预算/分组、模型标记及种子摘要不变。oracle 仅证明流程；新增付费调用 0 次。
- R1–R8 均无剩余已知未修复项。修复已本地提交，未 Push、未在 GitHub 批准、未合并，也未宣布阶段验收完成；S6 正式目标和验收标准未改动。

## 2026-11-09 — S5 初次技术审查（历史结论：需修改）

以下保留初审时的发现和运行记录；当前修复状态以上一节为准。

- 审查对象：`7d771af`；远端 `refs/pull/1/head` 指向该提交，[PR #1](https://github.com/Celestial-ZRZ/Skill-Self-Evolution-for-LLM-Agents/pull/1)。本次未提交 GitHub review、未 Push、未合并。
- 容器全量回归：`python -m unittest discover -s tests -v` → **108 项通过、无跳过**；另用 8 个边界诊断复现经验追加、快照/注入一致性、证据归档和 CLI 配置/退出码问题。详见 [审查记录及复现命令](reviews/S5-2026-11-09.md)。不能仅凭已有测试通过批准合并。
- 重新运行真实 train 关卡：Mock `ff7b8c92-64b5-44fc-b015-cc58b27d505d`，4 步 `step_limit`；oracle `ad8b1717-139f-4e86-b11a-22a5212329cf`，4 步成功。日志在 `logs/s5-review/`，独立 Reader/元数据断言通过，种子摘要不变，新增两条 Experience 和独立证据包在 `artifacts/s5-review/current-evidence/`。
- 本次付费调用 0 次；旧开发证据包不在本工作区，未冒充复核旧运行。oracle 只证明流程可执行，不证明 Skill 效果。
- 本次变更：审查复现资料和状态/交接文档；产品实现未修复。R1–R8 待 S5 负责人补测试、修复、提交后再复审，TASK 003 仍未 Done。
- 使用者已确认后续顺序：先修复合并 S5，再完成 S6 Mock 闭环；真实预算另行批准。[S6 讨论稿](reviews/S6-PLANNING-2026-11-09.md) 记录建议与未决细则，TASK 004 保持 Draft。

## 2026-11-06 — 设计与任务分工更新（仅文档，非代码验收）

- 已明确 S4/S5/S6 的主负责人和任务依赖；TASK 编号沿用 001→002→003→004，不重编历史编号。
- S4 → S5 约定 `TaskSpec`、`StepRecord`、`TaskRun` 以及 Agent Loop 可选上下文注入；S5 约定独立 Experience、JSON Skill、确定性检索与只读快照。
- S6 研究方向确定为自动候选生成、LLM 初筛、预算限制的 ALFWorld 实证验证与生命周期更新；尚无确定阈值、任务数及 API 预算。
- S7/S8 在 ROADMAP 继续保留，但暂不保留详细 TASK 005/006；相关技术内容未视为完成。
- 本条为文档设计约定，**不代表任何 S4–S6 代码、测试或 Git PR 已完成**。实际仓库状态应以最新代码和 Git 为准。

## 2026-11-09 — S5 提交审查（In Review）

- 负责人：蒋豪。分支 `feat/s5-static-skill`（最新提交见 Git），`origin/main` 保持 `bdf8bf6`。
- 新增证据归档模块 `skillevo.evidence`（`docs/modules/evidence.md`），用于把运行日志、Experience 与快照汇总成只读证据包。
- 证据包实测：`artifacts/s5-evidence/`，汇总 4 次运行（`no_skill` 1、`static_skill` 3）、成功 1、失败 3、3 条 Experience，`splits=["train"]`、`uses_test_split=false`，快照 `seed-v1` digest 一致。
- 容器内全量测试：`Ran 108 tests, OK`（无跳过）。
- 审查：TASK 003 转 `In Review`，草稿 PR 描述见 TASK 003 第 8 节；按授权**不合并 main**。
- 当时限制：仅 1 个 train 关卡、无真实模型静态运行、无成功率统计（S7）；当时记录 PR 需人工创建。后续已核对 PR #1 引用，最新审查结论见上。

## 2026-11-09 — S5 静态 Skill 实现（分支内，未合并）

- 负责人：蒋豪（S5 主负责人）
- 修改内容：新增 Experience、Skill/Snapshot、JSONL 存储、确定性关键词检索、静态模式服务与真实关卡执行入口；补模块契约文档与测试；生成人工种子快照。
- 文件/模块：`src/skillevo/{experience,experience_store,skill,skill_store,retrieval,static_skill}.py`；`docs/modules/*.md`；`skills/seed-v1/`；`configs/s5-static.yaml`、`configs/s5-static-success-demo.json`；`scripts/{build_seed_snapshot,run_static_skill}.py`。
- 验收命令：见 TASK 003 第 7 节（容器内 `unittest discover`、`static_skill --check`、`run_static_skill.py`）。
- 实测结果：容器内 `Ran 100 tests, OK`（无跳过）；真实 train 关卡 3 次静态运行（2 次 Mock `step_limit` + 1 次 oracle `success`），另有 1 次 S4 `no_skill` 基线；由 3 条真实 TaskRun 生成 3 条 Experience（均 `train`、`rule_derived`、`unverified`）；快照 `seed-v1` digest 运行前后不变。
- Commit Hash：`57b5e28`、`c46f42c`、`d16052d`、`41ddc49`、`ab80e17`、`a5fd9fc`、`88cd34a`、`7b8d9f1`、`67bce51`（另有对应 docs 提交）。
- 当时限制：仅 1 个 train 关卡；无真实模型静态运行；无跨任务成功率统计（属 S7）；日志位于 gitignore 的 `logs/`，提交课程材料时需单独归档。当时尚未创建 PR，后续状态见本文件当前阶段与最新审查记录。
- 下一步：S6 按 `SkillSnapshot` / `Retriever` / `InjectedContext` 接口接动态演化；S7 扩到多任务并统计三组成功率。
- 交接单：[`HANDOFF-S5.md`](HANDOFF-S5.md)。

## 2026-11-09 — S5 开始实施（分支建立，仅文档）

- 项目负责人授权将 TASK 003 由 `Draft` 改为 `In Progress`；S5 主负责人蒋豪。
- 从 `main@bdf8bf6` 创建分支 `feat/s5-static-skill`。按本次明确授权：只推送该分支，不向 `main` 合并、不修改 `main` 内容。
- 本次仅修改 `TASKS/003-S5-STATIC-SKILL.md`、`TASKS/README.md` 与本文件的阶段状态；未修改 S4 代码，未新增依赖。
- 下一步：按 TASK 003 第 3 节实现 T5.1–T5.4，先冻结数据契约与接口文档（`docs/modules/`），每个子任务独立提交并记录验证命令。

## 最近阶段记录

### 2026-11-06 — S4 Done 与主分支合并

- 负责人明确指示“通过Done，合并吧，然后git push”。本次按该指示直接合并，原 PR 流程的个案调整记录在 D013。
- `git merge --ff-only feat/s4-agent-loop` 成功，main 从 `16b26e4` 快进至 `939966b`，八个阶段提交全部保留。
- 合并后运行 `docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m unittest discover -s tests -v`，33 项测试通过。上游 TextWorld ResourceWarning 与此前一致。
- 远端 origin 指向 [项目 GitHub 仓库](https://github.com/Celestial-ZRZ/Skill-Self-Evolution-for-LLM-Agents)，本次发布目标为 origin/main。S4 接口、实现和文档可从 main 交接，S5 的任务状态仍为 Draft。

### 2026-11-06 — S4 负责人验收通过

- 项目负责人确认“可以，验收通过”，对应版本为 `feat/s4-agent-loop@cd2751c`。TASK 002 的八项功能与验证要求已据实勾选。
- 验收依据为已通过的 33 项离线测试、两轮真实 DeepSeek 运行及独立 JSONL 校验。真实执行共 9 次请求，4362 输入 / 91 输出 Token，覆盖一个训练关卡。
- 同伴评审与 PR 合并仍待完成。依据 D013，TASK 002 保留 `In Progress` 并注明负责人验收通过，合并后更新 `Done` 与 S5 可使用的 `main` 版本。
- 本次文档更新核对了验收版本、测试代码版本和已有日志引用，源码与共享运行配置和已验证版本一致。

### 2026-11-06 — S4 真实模型开发验证

- 负责人配置 `.env` 并授权 S4 必要的付费 API 调用，无需每次请示。验证沿用 `feat/s4-agent-loop@cb203ec`，真实请求与响应模型 ID 均为 `deepseek-flash`。
- 两步配置的 run 为 `c4cef986-9f95-4523-8945-b7b2636001fe`，结果 `step_limit`，用量 813 输入 / 18 输出 Token。
- 补充验证采用原生 20 步上限，run 为 `d5493fa7-461d-43a3-887b-03fbcf8b5562`。模型自主探索并将闹钟放到桌上，七步后环境返回 `done=true, won=true, score=1`，用量 3549 输入 / 73 输出 Token。
- 两轮共 9 次真实请求、4362 输入 / 91 输出 Token。JSONL 已在独立禁网容器中通过公共 Reader 及轨迹断言校验。日志、密钥及本地补充配置由 Git 忽略，命令和完整来源记录在 [TASK 002](TASKS/002-S4-AGENT-LOOP.md)。
- 当前证据覆盖一个训练任务，阶段评审和 PR 流程待团队进行。

### 2026-11-06 — S4 离线开发交接记录

- 项目负责人已批准 TASK 002 原范围，Ready 记录为 `95e8508`。T4.1 复用了 S3 的镜像、训练样本与环境配置。Docker 内 6 项测试通过。
- T4.2 客户端使用统一的 `complete(messages)` 协议。Mock 默认根据当前合法动作列表返回第一项。DeepSeek 的请求、响应、用量和异常经过 6 项离线测试。当时真实服务调用待单独批准。
- T4.3 运行入口为 `python -m skillevo.baseline`，默认使用 Mock。真实训练关卡在第 4 步限步退出。禁网容器内 22 项测试通过。
- T4.4 全套 33 项离线测试通过，包含 JSONL 往返、诊断、进程中断恢复和独立读者测试。DeepSeek 配置通过本地 HTTP 模拟走通端到端。离线交接时真实 API 请求数为 0。后续真实验证记录见上一节。复现步骤见[环境说明](ENVIRONMENT.md#7-s4-离线运行与真实模型验收)，接口见[架构第 5 节](ARCHITECTURE.md#5-s4--s5--s6-责任边界)。
- 实现提交依次为 `905d355`（环境）、`65380fe`（客户端）、`2820c3e`（循环）、`9c20e06`（JSONL 与验证）。在最后一个实现提交上独立复跑，真实训练关卡的 Mock run 为 `6ee24682-9d05-41c5-8628-df78155dab1a`，4 步后 `step_limit`，`success=false`。另以独立目录保留 3 条单元契约样例，四条日志均已重新读取。样例 ID 和来源列在 [TASK 002](TASKS/002-S4-AGENT-LOOP.md)。容器中 `pip check` 通过。
- 当前 `main` 的 TASK 001 原文已移除，历史可用 `git show 26f1ab9:docs/TASKS/001-ENVIRONMENT-BOOTSTRAP.md` 查阅。S4 环境复验使用现有代码、镜像及训练数据。

### S0 初始文档准备

- 初始记录：文档模板已准备，当时尚未核实本地 Git 提交。
- 内容：通用 AGENTS 规范、团队流程、架构规划、任务交接与实验规划。
- 测试：未运行宿主机或项目测试。
- 后续核实：初始提交为 `5b9b4b3`。

### 2026-11-05 — S1 宿主机检查

- 使用者已手动安装 Docker Desktop。开始时 `git status --short` 无输出，`git branch --show-current` 为 `main`，`git log -5 --oneline` 仅有初始提交。
- `wsl --version` 为 2.6.1.0，`wsl -l -v` 显示 `docker-desktop Running 2`。
- `docker version` 返回 Desktop 4.98.0、客户端和服务端 29.9.2。`docker compose version` 为 v5.6.1，`docker info` 返回 Linux x86_64、WSL2 内核 6.6.87.2。
- `docker run --rm --pull=never --network none hello-world` 使用本地镜像，输出 `Hello from Docker!`，退出码 0。
- 宿主机 `python --version` 为 3.13.5。项目 Python 版本以 S2 的容器实测为准。
- 首次在受限沙箱内查询 Docker 命名管道和 WSL 列表遇到访问拒绝。获得只读访问后，同一引擎与发行版查询成功。
- 本地提交：`2594745`。

### 2026-11-05 — T1 项目结构与版本控制

- 建立 `src/skillevo/`、`configs/`、`tests/`、`experiments/`、`data/`，README 记录各目录用途。
- 从仓库根目录运行 `python -B -c "import sys; sys.path.insert(0, 'src'); import skillevo"`，包导入通过。
- `git check-ignore` 验证本地密钥、下载数据和缓存均被忽略，共享的 `.env.example` 和数据目录占位文件可跟踪。`git check-attr eol` 确认 Python、Markdown、Compose 和 Dockerfile 均使用 LF。
- 本地提交：`7d1d10f`。

### 2026-11-05 — T2 / S2 Docker 与 Python

- 新增 `Dockerfile`、`docker-compose.yml`、`.dockerignore` 和 `requirements.txt`。基础镜像按摘要固定，数据位于仓库内被忽略的目录。
- `docker compose config --quiet`、`docker compose build` 成功，构建时的 `python -m pip check` 输出 `No broken requirements found.`。
- `docker compose run --rm app python --version` 输出 `Python 3.11.18`。容器内断言验证 Linux、`/workspace`、README、项目包导入及数据目录设置，输出 `Linux x86_64 workspace /workspace PyYAML 6.0.3`。
- 本地提交：`6a9e14b`。

### 2026-11-05 — T3 / S3 ALFWorld 文本任务

- `docker compose build` 在镜像内编译原生依赖，安装 ALFWorld 0.4.2、TextWorld 1.7.0、Fast Downward for TextWorld 20.6.4、Jericho 3.3.1 和 PyYAML 6.0.3。加入传递依赖约束后重新构建，逐项比对全部 56 个运行依赖版本，`python -m pip check` 返回 `No broken requirements found.`。
- `docker compose run --rm app python scripts/fetch_alfworld_smoke.py` 从上游两个发布包获取同一训练关卡。实际传输 13,521 个压缩数据字节，验证后本地共 158,566 字节。再次启动容器分别输出 `Cached game.tw-pddl`、`Cached traj_data.json`。
- `docker compose run --rm app python -m unittest discover -s tests -v` 返回 `Ran 2 tests` 和 `OK`。原生 `AlfredTWEnv` 加载 1 个 train 关卡。初始观察给出房间和目标，去边桌、拿起闹钟、走到桌前、放下闹钟四步均为环境当时列出的合法动作。
- 成功回合前三步均为 `score=0, done=False, won=False`，第四步为 `score=1, done=True, won=True`。同一任务限一步时返回 `score=0, done=True, won=False`。
- 用临时 Compose 覆盖设置 `network_mode: none` 并将工作区只读挂载，再次运行同一测试命令，结果为 `Ran 2 tests`、`OK`。
- 已知现象：TextWorld 1.7.0 读取游戏文件时产生一条 `ResourceWarning`，测试保留原始警告。验收仅覆盖 Linux x86_64 上的一个官方训练任务，后续实验划分和无 Skill 基线留给 S4 及后续阶段。
- 本地提交：`3179556`。TASK 001 已归档，当前无环境初始化阻塞项。

## 每次阶段性交付记录模板

```text
### 日期 — 阶段与成果
- 负责人：
- 修改内容：
- 文件/模块：
- 验收命令：
- 实测结果（通过 / 失败 / 未运行）：
- Commit Hash：
- 未解决问题：
- 下一步：
```

请保留历史记录，不要只覆盖最后一次状态。
