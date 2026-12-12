# S7 修复 L1 后的 C1/C2 配对试跑

> **执行记录。** 2026-12-12 获批并完成一轮。C1 成功 7/12，C2 成功 5/12。见 [实际结果与逐关配对](S7-L1-PAIRED-PILOT-RESULT-2026-12-12.md)。下文保留原计划和预算说明。

2026-12-12。数据与配置预检已通过，等待负责人批准实验和共享预算。试跑回答的是在修复 L1 后、当前模型和配置下，质量门控是否有成功率收益。代码基于 L1 修复 `40256a5`。

## 1. ALFWorld 数据

| 用途 | 关卡数 | 实际来源 | 关卡清单 |
|---|---:|---|---|
| 学习 | 12 | ALFWorld `train`，六种任务各两关 | [原学习池](../../data/s7/pool-train-12.json) |
| 评估 | 12 | ALFWorld `valid_unseen`，六种任务各两关 | [本次配对评估池](../../data/s7/pool-test-l1-paired-12.json) |

每关需要同一 trial 下的 `game.tw-pddl` 与 `traj_data.json`。运行器用的目录为 `data/alfworld/full/json_2.1.1/{train,valid_unseen}/<任务目录>/<trial>/`。移交时只需保留 [48 个文件的精确路径和 SHA-256](S7-L1-PAIRED-PILOT-DATA-2026-12-12.sha256.txt) 中的相对结构。

本机原有的训练冒烟文件位于另一个数据目录。此次按字节范围补齐上述 48 个文件，关卡文件读取约 494 KB，落盘约 6.57 MB。来源为与现有 ALFWorld Text-only 环境匹配的 `json_2.1.3_tw-pddl.zip` 和 `json_2.1.1_json.zip`。[文本关卡官方发布](https://github.com/alfworld/alfworld/releases/tag/0.4.2) · [元数据官方发布](https://github.com/alfworld/alfworld/releases/tag/0.2.2)

选取评估池时，排除了当前版本库任务池及本机历史轨迹中的 70 个 `valid_unseen` trial ID，也排除了 `game.tw-pddl` 校验值与已知使用记录相同的候选。每类优先从历史未使用的任务目录选取，随后按固定的 `SHA-256("s7-l1-pilot-v1" + 换行 + game_id)` 排序，取两个不同任务目录里的最靠前候选。这批 trial 与历史已知轨迹没有重合，仍有部分任务与以前用过的关卡共享房间或任务模板。该池供诊断试跑使用，正式最终结果需要另外冻结保留集。

预检复用 Python 3.11.18、ALFWorld 0.4.2、TextWorld 1.7.0，24 个关卡在禁网容器内均能 reset，学习池的 12 个初始任务与原 manifest 一致。评估任务清单由实际 reset 获得的目标文本生成。预算、分组和技术补跑的 51 项禁网回归通过（13.476 秒）。真实模型请求为 0。

## 2. 两组怎么跑

| 组别 | 学习阶段 | 评估阶段 |
|---|---|---|
| C1 动态 Skill | 空库开始，12 关学习。提案通过 L0 后按现有更新规则写入本组 Skill 库 | 冻结本组最终快照，在共同的 12 个评估关卡上运行 |
| C2 动态 Skill | 空库开始，同样的 12 关。共同 L0 后运行修复版 L1 和 L2，按原规则最多一次质量修订 | 冻结本组最终快照，在相同评估关卡、顺序和种子上运行 |

[试跑配置草案](../../configs/s7-l1-paired-pilot.example.yaml) 固定两组的环境种子 7、动作步数上限 20、模型 `deepseek-flash`、非思考模式、温度 0、Generator v9、Reviewer v2、检索 Top-3、历史 Top-3 与实例命令检查。C2 用原实验的 L2 通过阈值 3，必过维度为空。环境种子固定 TaskSpec，模型服务仍可能产生不同回复。计划包含 24 次学习与 24 次首次评估。

原始比较以同一 `task_id + seed` 的 12 对评估为单位，报告两组成功数、各自独赢的关数、两组都成功和都失败的关数，并分任务类型看无效动作和步数。每多赢 1 关相差 8.33 个百分点。另记录 L1 有多少次核验了历史版本、门控拒绝或修订了多少提案，以及两组请求和已知 Token。小样本观察用于判断是否值得扩大验证。单个样本无法分离修复 L1 与整个 L1/L2 流程的效果。

两组的评估技术失败按同一规则处理，仅对原始 `model_error`、`environment_error` 或 `interrupted` 用原快照、原 TaskSpec 各补跑最多一次。首次成绩、技术失败数和补跑后的配对成绩一并保留。学习技术失败则记录经验损失，比较结论需注明信息差。预算暂停或任一组未完成时，保留产物并报告为不完整。

## 3. 请求量与预算

估算用 full 和 r2 的历史用量。每组学习量从 36 关按 12/36 缩放，评估量从 48 关按 12/48 缩放。full 的评估用量包含已有技术补跑。已知 Token 与未知用量分开统计。

| 历史口径 | 两组请求数 | 输入 Token | 输出 Token | 谷时估算 | 峰时估算 |
|---|---:|---:|---:|---:|---:|
| r2 | 约 571 | 约 276 万 | 约 6.6 万 | USD 0.45 | USD 0.91 |
| full | 约 578 | 约 277 万 | 约 8.3 万 | USD 0.46 | USD 0.93 |

`deepseek-flash` 的官方无缓存价格按每百万 Token 计算，谷时输入 USD 0.15、输出 USD 0.60，峰时输入 USD 0.30、输出 USD 1.20。费用估算没有计入缓存折扣。模型耗用和重试次数会随实际轨迹变化，结算以供应商账单为准。[DeepSeek 官方模型及价格](https://api-docs.deepseek.com/quick_start/pricing/)

**建议授权的共享上限为 900 次请求、8,000 万预留 Token、USD 25.00。** 两组的动作、生成、评审和允许的技术补跑都计入同一本账。按峰时价和既有单请求预留配置，上述历史量对应约 USD 16.00–16.17 的账本预留。这是客户端按最坏输入和输出预先占用的额度，实际费用按消费的 Token 计。触及任一上限会停止继续请求。建议以 USD 25 作为风险上限，预期实付约 USD 0.5–1.0。

## 4. 批准后的运行命令

以下为 PowerShell 命令。执行前核对共享上限、试跑清单和当时官方价格，使用本地已有的 `.env` 与 Docker 镜像。示例配置目前以 `allow_paid_api: false` 守住授权入口。

```powershell
$pilotConfig = 'artifacts/s7-l1-pilot/approved.yaml'
$pilotDraft = Get-Content -LiteralPath 'configs/s7-l1-paired-pilot.example.yaml' -Raw -Encoding UTF8
$pilotApproved = $pilotDraft -replace '(?m)^allow_paid_api:[ \t]*false[ \t]*$', 'allow_paid_api: true'
New-Item -ItemType Directory -Force -Path 'artifacts/s7-l1-pilot' | Out-Null
Set-Content -LiteralPath $pilotConfig -Value $pilotApproved -Encoding UTF8
$pilotRevision = (git rev-parse HEAD).Trim()
docker compose run --rm --pull never -T --env-from-file .env app python scripts/run_s7_experiment.py --config $pilotConfig --groups C1,C2 --code-revision $pilotRevision --allow-paid-api
```

命令按 C1、C2 顺序运行，两组各自的学习会话和冻结快照独立保存。输出为 `logs/s7-l1-paired-pilot-r1/`，共享账本位于该目录下的 `_runtime/s7-budget/`，学习会话为 `data/s7-l1-paired-pilot-r1/sessions/`。如有符合条件的评估技术失败，对对应组运行一次下方入口。示例中的 C1 可替换成 C2，补跑目录名与所用组一致。

```powershell
docker compose run --rm --pull never -T --env-from-file .env app python scripts/rerun_failed.py --config $pilotConfig --group C1 --out logs/s7-l1-paired-pilot-r1/C1-retry --code-revision $pilotRevision --allow-paid-api
```

独立环境可用文件校验清单确认数据齐备。

```sh
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app sha256sum -c docs/reviews/S7-L1-PAIRED-PILOT-DATA-2026-12-12.sha256.txt
```

运行身份、原始与补跑汇总的说明见 [S7 运行与补跑](../S7_RUN_REPRODUCIBILITY.md)。
