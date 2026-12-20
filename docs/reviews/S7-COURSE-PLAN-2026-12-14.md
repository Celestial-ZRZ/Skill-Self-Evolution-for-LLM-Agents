# S7 课程对比实验准备记录

> 2026-12-15 已按此方案运行并归档。[首评、技术补跑与用量](S7-COURSE-RESULT-2026-12-15.md) · [四组逐关记录](S7-COURSE-PAIRS-2026-12-15.md)。下文保留运行前的预算估计与准备状态。

2026-12-14，实验标识 `s7-course-r1`。已确认保留集划分。四组正式运行及共享预算待批准，当前真实模型请求为 0。实验代码采用 `ee4c0fb` 的实现，未改动运行器、模型接口、门控或 Agent 算法。

## 四组与样本

| 组别 | 起始 Skill | 学习阶段 | 首次评估 |
|---|---|---|---|
| A 无 Skill | 不注入 | 无 | 60 关 |
| B 静态 | [seed-v1](../../skills/seed-v1/manifest.json) 的 5 条 Skill | 无更新 | 60 关 |
| C1 动态 | seed-v1 的独立副本 | 48 关，仅 L0 | 冻结后 60 关 |
| C2 动态加门控 | seed-v1 的独立副本 | 48 关，L0、L1 和 L2 | 冻结后 60 关 |

共 108 个独立关卡，学习 96 次、首评 240 次，合计 **336 次任务运行**。只进行课程的三组基础比较和 C1/C2 门控对比，不做额外的阈值、Top-k 或学习曲线实验。

[学习池](../../data/s7/pool-train-course-48.json)与[项目保留集](../../data/s7/pool-test-course-60.json)保留真实目标、关卡 ID、来源路径及顺序。每个连续 6 关区块各含 6 类任务一次。每组学习和评估使用同一份对应清单。

| 任务类型 | 旧池排除后官方 valid_unseen 剩余 | 本轮 train | 本轮 valid_seen 保留 |
|---|---:|---:|---:|
| 普通放置 | 9 | 8 | 10 |
| 双物体放置 | 3 | 8 | 10 |
| 清洗 | 9 | 8 | 10 |
| 冷却 | 5 | 8 | 10 |
| 加热 | 5 | 8 | 10 |
| 灯光 | 1 | 8 | 10 |
| 合计 | 32 | 48 | 60 |

按[负责人确认的划分](../DECISIONS.md)，正式报告使用 **ALFWorld valid_seen 项目独立保留集**。本轮学习池覆盖 33 个房间，保留集覆盖 46 个房间，两池房间交集为空，且每一类测试任务覆盖 10 个不同房间。历史记录中有 29 个房间编号与这 46 个相同，不能声称从未见过这些房间。官方 `valid_unseen` 剩余关卡没有混入。旧试跑只用于诊断及预算估计。

### 筛选与复现

1. 对照本地历史池、运行日志及会话。已有 11 份清单与 S3 冒烟关合计 190 个不同 trial，其中 `train` 88 个，`valid_unseen` 102 个。排除相同 trial、游戏文件 CRC32 与大小均相同的候选、相同上级目录名的候选。上级目录名包含任务类型、物品、目标和房间。初选中有一个加热任务与旧学习关上级目录同名，按规则重排后换成另一个 trial。未按难度或动作结果筛选。
2. 取官方 [Text-only 游戏文件](https://github.com/alfworld/alfworld/releases/tag/0.4.2) 与[轨迹元数据](https://github.com/alfworld/alfworld/releases/tag/0.2.2) 共有的受支持关卡。先选 `valid_seen`，后选 `train`。每个来源内按可选房间数从小到大处理各类型，同数时按类型名排序。类内按 `SHA-256("s7-course-r1" + 换行 + game_id)` 升序，每类每房间最多取一关。选测试关时须给每类训练任务留出至少 8 个可用房间。学习任务跳过已选的全部测试房间。
3. 按各类选取顺序组成六类区块，区块内使用同一哈希规则，将输入中的 `game_id` 替换为 `来源/从零开始的区块序号/任务类型` 后排序。没有将测试观察、解法或成功标签送入学习。
4. `dataset_split=test` 是运行器的项目角色。`game_id`、`trial_dir` 仍明确指向 `valid_seen`。ALFWorld 适配器按项目角色使用测试加载入口，控制台可能出现 `eval_out_of_distribution`，实际目录由每条清单路径指定。两种评估入口采用相同的文本环境设置。结果标签以真实目录来源为准。

最终 216 个文件共 29,133,170 字节，原始数据由 Git 忽略。[下载范围和 SHA-256](S7-COURSE-DATA-2026-12-14.tsv) 中偏移量为官方 ZIP 内原始 DEFLATE 数据的起止位置，两端均包含。压缩数据合计 1,932,678 字节。本次包括头部和替换项的实际读取量约 2.06 MB。已有相应文件时无需再下载。

需要在另一台机器复现时，在项目根目录按 TSV 取回缺少的文件。下列示例复用项目已有下载函数，拒绝覆盖冲突文件。仅访问 ALFWorld 官方公开数据，不调用模型。

```python
import csv
import hashlib
from pathlib import Path
from scripts.fetch_alfworld_smoke import fetch_member

base = "https://github.com/alfworld/alfworld/releases/download/"
sources = {
    "game.tw-pddl": base + "0.4.2/json_2.1.3_tw-pddl.zip",
    "traj_data.json": base + "0.2.2/json_2.1.1_json.zip",
}
with Path("docs/reviews/S7-COURSE-DATA-2026-12-14.tsv").open(encoding="utf-8") as f:
    for row in csv.DictReader(f, delimiter="\t"):
        file = Path(row["path"])
        if not file.resolve().is_relative_to(Path("data/alfworld/full").resolve()):
            raise ValueError(file)
        if file.exists() and hashlib.sha256(file.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(file)
        file.parent.mkdir(parents=True, exist_ok=True)
        bounds = [int(row["first_byte"]), int(row["last_byte"])]
        fetch_member(file, sources[file.name], bounds, row["sha256"])
```

## 固定设置和统计口径

[正式配置草案](../../configs/s7-course-r1.example.yaml) 默认关闭付费调用。采用 `deepseek-flash`，关闭思考，温度 0，环境种子 7，每关最多 20 步。动作提示 v2、Generator v9、Reviewer v4，L2 为 3/5，无必过维度。动作输出上限 128 Token，生成和评审输出各 4,096 Token。四组沿用同一版本的执行器。灯光提示需命中对应活跃 Skill 才触发，A 无注入，故 A 与其他组对比包含该辅助规则的影响。

按 [TASK 005](../TASKS/005-S7-EXPERIMENTS.md) 采用同一初始种子库、Skill Top-3、历史经验 Top-5。前一次小试从空库开始，历史上限为 3。新旧试跑不能直接合并计算成绩。C1/C2 仅切换门控策略，独立维护会话和冻结快照，不共享学习产物。模型服务端的采样并不受环境种子完全控制。

- 主指标为四组同一批 60 关的首次完成率，只有环境返回 `won=true` 才记为成功。分六类报告，并列出 C1/C2 两边均成功、各自独赢和均失败的配对数。每类只有 10 关，单关对应 10 个百分点。
- 另报平均步数、单请求平均及峰值输入 Token、平均每关累计 Token、学习和评估费用、Skill 更新与门控决定。保留原始轨迹和典型成功、失败案例。评估后不因结果改阈值、换关或追加样本。
- [技术失败规则](../S7_RUN_REPRODUCIBILITY.md) 适用于四组。仅模型错误、环境错误和中断可按原冻结条件补跑一次，另报补跑结果。初评不覆盖，步数耗尽或非法动作不补跑。学习过程的技术错误单列。触及熔断、余额或共享上限时暂停，保留现场和同一账本。

## 真实请求预算提案

按[官方人民币价](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)和[美元价](https://api-docs.deepseek.com/quick_start/pricing/)核算。2026-12-14 查询时，Flash 每百万输入、输出 Token 按未命中缓存计，谷时为 1、4 元，峰时为 2、8 元。对应美元价为谷时 0.15、0.60，峰时 0.30、1.20。计价可能变化，开跑前再核对。

| 角色和阶段 | 预计请求 | 参考输入 Token | 参考输出 Token |
|---|---:|---:|---:|
| A 首评动作 | 759 | 609,009 | 7,520 |
| B 首评动作 | 724 | 824,399 | 6,985 |
| C1 学习动作 | 666 | 1,330,594 | 6,408 |
| C1 首评动作 | 769 | 1,816,363 | 7,763 |
| C2 学习动作 | 654 | 1,019,190 | 6,379 |
| C2 首评动作 | 759 | 1,584,950 | 7,298 |
| 生成与修订 | 123 | 3,544,303 | 258,955 |
| 质量评审 | 78 | 1,410,868 | 28,088 |
| 合计 | 4,532 | 12,139,676 | 329,396 |

动作请求依据 [r2 的 A/B 轨迹](../../logs/s7-deepseek-r2/summary.json)、[L1 配对试跑](S7-L1-PAIRED-PILOT-RESULT-2026-12-12.md)和[完成动作门控试跑](S7-COMPLETION-PAIRED-RESULT-2026-12-13.md)。按组别、阶段和任务类型取无技术故障样本的均值，乘以本轮各类数量后按行向上取整。两次试跑共 54 个有更新机会的学习任务，其中 C2 有 26 个。按 69 次生成、42 次评审外推到 96 次学习和 48 次门控学习，Token 取有用量的请求均值。用量缺失的请求没有按零费用处理。

| 估算情形 | 谷时 | 峰时 |
|---|---:|---:|
| 按历史用量直接外推 | ¥13.46 | ¥26.91 |
| 为种子库、动作提示和历史长度增加余量，动作输入加 20%、生成和评审输入加 50%，输出不变 | ¥17.37 | ¥34.74 |

以上为用量估算，实际费用与步数、上下文、缓存、评审次数和重试有关。建议四组共用一个预算账本，上限 **7,000 次请求、500,000,000 个预留 Token、USD 152.00 预留费用**，任一额度不足即暂停。每次调用前按配置中的角色最大预留和峰时价扣减本地额度，成功、失败均不返还。供应商另按实际用量计费。

按 4,331 次动作和 201 次更新相关请求，运行器需预留 338,527,664 Token、USD 102.80。若 336 次运行全部走满 20 步，另有 144 次生成和 96 次评审，则共 6,960 次、481,843,200 预留 Token、USD 146.21。该情形未涵盖所有可能的重试。**运行器按预留上限暂停，实际支出可能超出人民币估算范围。** 批准前不启用付费开关。批准后每组结束核对已知实耗、未知用量与剩余额度，禁止通过另建账本绕过上限。

## 离线预检记录

- Python 3.11.18、ALFWorld 0.4.2、TextWorld 1.7.0。216 个文件校验通过。通过适配器提取目标后，按最终清单对 108 关逐一重新 reset，目标、关卡和种子一致，初始状态均未结束且合法命令非空。两池均未执行动作。
- 使用临时目录、合成任务与 Mock 客户端核对四组 CLI 调度及种子快照，未写入正式目录。全量禁网回归通过 454 项（69.441 秒），含 5 项课程方案预检。TextWorld 在旧关卡回归时报告未显式关闭文件的 `ResourceWarning`，未改动依赖。
- 预期正式输出目录为 `logs/s7-course-r1/`，独立学习会话根目录为 `data/s7-course-r1/sessions/`。运行时用经批准的本地配置副本，记录实际 Git 提交与源码摘要。不得在共享示例中启用付费或写入密钥。

在项目根目录可用以下命令复核。若完全未安装本轮数据，文件内容校验项会跳过，不能据此宣称数据就绪。

```powershell
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m unittest tests.test_s7_course_plan -v
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m unittest discover -s tests -q
```

| 冻结文件 | SHA-256（LF） |
|---|---|
| 学习清单 | `84495538406994c015146349c19aa279496e8372ad60b248b688cb2c22cc24b3` |
| 保留清单 | `c47b12fbecaca5f9ee4bc523701bec87b1f91260778908ddb34fb92ac61ed6de` |
| 关卡校验表 | `6273e997587872c34c1c3d6998ded0d0373153d48b6ef4c5528455a6b557a20f` |
| 禁付费配置草案 | `ceac06009c770e06e3fa9baf660cfc48595fcc34045162a65374d54f776e217a` |
