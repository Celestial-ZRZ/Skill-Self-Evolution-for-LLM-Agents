# S7 完成动作证据门控的 C1/C2 配对结果

2026-12-13，试跑 `s7-completion-paired-r1`。**灯光关未见改善，C2 比 C1 少成功 1 关。清洗关 6 对成败逐一相同。** 整体 C1 成功 11/20（55%），C2 成功 10/20（50%），相差 −5 个百分点。

| 任务类型 | C1 成功 | C2 成功 | 都成功 | 仅 C1 成功 | 仅 C2 成功 | 都失败 |
|---|---:|---:|---:|---:|---:|---:|
| 灯光 | 2/6 | 1/6 | 1 | 1 | 0 | 4 |
| 清洗 | 5/6 | 5/6 | 5 | 0 | 0 | 1 |
| 普通放置 | 1/2 | 1/2 | 1 | 0 | 0 | 1 |
| 冷却 | 0/2 | 0/2 | 0 | 0 | 0 | 2 |
| 加热 | 1/2 | 2/2 | 1 | 0 | 1 | 0 |
| 双物体放置 | 2/2 | 1/2 | 1 | 1 | 0 | 0 |
| **全体** | **11/20** | **10/20** | **9** | **2** | **1** | **8** |

只有 3 对成败不同，按配对精确双侧检验得到 p = 1.00。两类重点任务各 6 对，一关约占 16.7 个百分点。灯光评估全部来自房间 308，清洗评估来自两个房间。样本不足以判断稳定的收益或退步，也无法单独估计 v3 相对旧版 v2 的增量效果。[两组原始汇总](../../logs/s7-completion-paired-r1/summary.json) · [预先确定的判定口径](S7-COMPLETION-PAIRED-PLAN-2026-12-13.md)

## 运行条件与中断影响

两组从空库独立学习同一批 16 个任务。C1 使用 L0，C2 使用 L0、修复后的 L1 和 `s6-review-v3-completion-evidence`，**L2 阈值 3/5，无必过维度**。模型均为 `deepseek-flash`，温度 0，关闭思考模式，最大 20 步，种子 7。两组检索与历史经验上限均为 3。冻结身份的代码版本为 `90b48726d551991c2a922439717edc4120e5b653`。两组各自冻结快照后评估相同的 20 个任务，任务顺序、TaskSpec、种子及初始观察逐一匹配。评估期间没有技术故障或补跑。[冻结配置](../../logs/s7-completion-paired-r1/experiment.json) · [C1 评估清单](../../logs/s7-completion-paired-r1/C1/evaluation.json) · [C2 评估清单](../../logs/s7-completion-paired-r1/C2/evaluation.json)

C2 从暂停时的原检查点恢复，原账本累计 756 次请求，保留 16 条学习结局。第 14 个学习关完成了加热鸡蛋的环境任务，更新阶段技术重试耗尽，修订稿未发布。最后两关双物体学习均遇到 HTTP 402，缺少有效学习经验。C1 最终有 6 条 Skill，C2 有 5 条，缺少双物体专用 Skill。灯光和清洗的学习都在中断前完成。两组学习经历和注入组合有差异，整体差值无法只归因于门控。[暂停记录](S7-COMPLETION-PAIRED-PARTIAL-2026-12-13.md) · [C2 学习结局](../../data/s7-completion-paired-r1/sessions/s7-c2/outcomes.jsonl)

## 20 对首次评估

表内步数从 1 开始，含导致结束的非法决策。trial 一列省略 `trial_T` 前缀，点击结果可查对应的原始运行记录。

| 序号 | 目标 | trial | C1 | C2 | 配对 |
|---:|---|---|---|---|---|
| 1 | 灯下检查闹钟 | `20190908_222917_366542` | [成功（15 步）](../../logs/s7-completion-paired-r1/C1/a26aa954-577f-4552-9c5e-dad2f5658594/run.jsonl) | [成功（14 步）](../../logs/s7-completion-paired-r1/C2/a31832a3-ffcb-4568-a068-eaa005b259db/run.jsonl) | 都成功 |
| 2 | 灯下检查铅笔 A | `20190908_220545_153480` | [动作非法（12 步）](../../logs/s7-completion-paired-r1/C1/77d5ac24-8981-4696-bc20-94849d930614/run.jsonl) | [步数耗尽（20 步）](../../logs/s7-completion-paired-r1/C2/5f193806-ab9e-4677-8dd8-a45fb825ac06/run.jsonl) | 都失败 |
| 3 | 灯下检查书 | `20190908_020029_636862` | [步数耗尽（20 步）](../../logs/s7-completion-paired-r1/C1/c0003364-1ccc-4e41-8ef5-2bda87c789ca/run.jsonl) | [步数耗尽（20 步）](../../logs/s7-completion-paired-r1/C2/a82315a2-2b93-4a6b-b153-dc703e412b6a/run.jsonl) | 都失败 |
| 4 | 灯下检查马克杯 | `20190908_201444_037645` | [步数耗尽（20 步）](../../logs/s7-completion-paired-r1/C1/f8ab9d4c-0369-4033-94ea-4af23599e325/run.jsonl) | [步数耗尽（20 步）](../../logs/s7-completion-paired-r1/C2/1bb3ca17-657a-4a24-90d5-c953141cd929/run.jsonl) | 都失败 |
| 5 | 灯下检查碗 | `20190907_133919_856963` | [动作非法（11 步）](../../logs/s7-completion-paired-r1/C1/9f6b42fa-d463-448f-94be-8fb6c6222bd7/run.jsonl) | [步数耗尽（20 步）](../../logs/s7-completion-paired-r1/C2/cfb20140-8fb2-419d-b163-31e854000854/run.jsonl) | 都失败 |
| 6 | 灯下检查铅笔 B | `20190908_220656_510400` | [成功（9 步）](../../logs/s7-completion-paired-r1/C1/9e488813-c61a-40cf-b965-6adf95b0b9cc/run.jsonl) | [步数耗尽（20 步）](../../logs/s7-completion-paired-r1/C2/99cdd993-3656-44da-9e88-8a0e7f038492/run.jsonl) | **仅 C1 成功** |
| 7 | 马克杯放到书桌 | `20190909_210238_431966` | [成功（6 步）](../../logs/s7-completion-paired-r1/C1/7782cce6-2709-4c84-bfe0-1a25372e811b/run.jsonl) | [成功（6 步）](../../logs/s7-completion-paired-r1/C2/4be019fc-5341-4999-b4a2-06aec2d49bd4/run.jsonl) | 都成功 |
| 8 | 洗手液瓶放到马桶 | `20190907_004404_604165` | [步数耗尽（20 步）](../../logs/s7-completion-paired-r1/C1/3251edd6-c5da-4a61-8c63-47e2bcde6cc0/run.jsonl) | [步数耗尽（20 步）](../../logs/s7-completion-paired-r1/C2/924a6be1-a331-4e89-bf4e-c5503215f3d9/run.jsonl) | 都失败 |
| 9 | 洗锅铲后放入抽屉 | `20190907_080825_222432` | [成功（8 步）](../../logs/s7-completion-paired-r1/C1/9247a71c-1833-491a-8722-e434f0f82984/run.jsonl) | [成功（8 步）](../../logs/s7-completion-paired-r1/C2/5b07fb0e-98cf-4541-a059-651be0c326d4/run.jsonl) | 都成功 |
| 10 | 洗鸡蛋后放入微波炉 | `20190909_120554_888709` | [成功（8 步）](../../logs/s7-completion-paired-r1/C1/1629f0fb-2d41-4aed-a975-37f4c41e42f3/run.jsonl) | [成功（7 步）](../../logs/s7-completion-paired-r1/C2/91c111ff-04da-40be-9ee9-4104ace39e89/run.jsonl) | 都成功 |
| 11 | 洗布后放到台面 | `20190908_100632_546757` | [成功（7 步）](../../logs/s7-completion-paired-r1/C1/ae7905ab-ba1b-4ad6-98a2-4eb99cddb3b6/run.jsonl) | [成功（7 步）](../../logs/s7-completion-paired-r1/C2/9080c24a-6642-4f1a-9237-34b155e36758/run.jsonl) | 都成功 |
| 12 | 洗平底锅后放到台面 | `20190908_032543_712058` | [成功（6 步）](../../logs/s7-completion-paired-r1/C1/6ced87fa-598e-42c1-8951-bd0ad8ac0777/run.jsonl) | [成功（6 步）](../../logs/s7-completion-paired-r1/C2/56b8822c-3ab0-4f7e-ba25-3052f73fcafd/run.jsonl) | 都成功 |
| 13 | 洗盘子后放到台面 | `20190908_213533_897289` | [成功（10 步）](../../logs/s7-completion-paired-r1/C1/2e365247-4578-49a2-8a57-771571a28467/run.jsonl) | [成功（11 步）](../../logs/s7-completion-paired-r1/C2/c5abcfac-d72a-4319-8b61-e937e0ffb632/run.jsonl) | 都成功 |
| 14 | 洗马克杯后放到咖啡机 | `20190907_221355_558505` | [动作非法（15 步）](../../logs/s7-completion-paired-r1/C1/eba8236d-7c51-44ce-888d-d86be444a15f/run.jsonl) | [动作非法（15 步）](../../logs/s7-completion-paired-r1/C2/f49e209e-2b76-4cf1-be9f-e1ffd5afd438/run.jsonl) | 都失败 |
| 15 | 冷却马克杯后放入柜子 | `20190909_121559_082363` | [步数耗尽（20 步）](../../logs/s7-completion-paired-r1/C1/720c1032-ec83-4807-9fbb-f2cfc09fdab6/run.jsonl) | [步数耗尽（20 步）](../../logs/s7-completion-paired-r1/C2/6949842d-773f-490e-b8ae-eb179004ec90/run.jsonl) | 都失败 |
| 16 | 冷却平底锅后放到台面 | `20190908_114656_768805` | [步数耗尽（20 步）](../../logs/s7-completion-paired-r1/C1/2977376f-7839-42b4-90f9-c2d623512a26/run.jsonl) | [步数耗尽（20 步）](../../logs/s7-completion-paired-r1/C2/32477d70-4eea-4f00-8658-644be27c980d/run.jsonl) | 都失败 |
| 17 | 加热番茄后放到垃圾桶 | `20190908_225046_020282` | [动作非法（12 步）](../../logs/s7-completion-paired-r1/C1/6794ae1f-43d1-462f-937d-23348920f2f3/run.jsonl) | [成功（7 步）](../../logs/s7-completion-paired-r1/C2/3ded1f7d-ec90-486c-abf2-fd4a878f2dfd/run.jsonl) | **仅 C2 成功** |
| 18 | 加热土豆后放到垃圾桶 | `20190907_161853_945788` | [成功（12 步）](../../logs/s7-completion-paired-r1/C1/65af2181-4b8d-4cc1-a6eb-42f097a1bf0f/run.jsonl) | [成功（8 步）](../../logs/s7-completion-paired-r1/C2/2d36933c-604f-4fc7-a658-3cc29a96b68f/run.jsonl) | 都成功 |
| 19 | 两张光盘放入保险箱 | `20190907_051056_585414` | [成功（16 步）](../../logs/s7-completion-paired-r1/C1/94723c11-e24c-4fc0-9086-ed8c2bd03327/run.jsonl) | [成功（10 步）](../../logs/s7-completion-paired-r1/C2/11916567-d14f-4cf8-a570-4544a132b663/run.jsonl) | 都成功 |
| 20 | 两个枕头放到沙发 | `20190907_163327_486300` | [成功（9 步）](../../logs/s7-completion-paired-r1/C1/036b2f78-f2a0-4e46-87c0-29d8d8af9040/run.jsonl) | [动作非法（4 步）](../../logs/s7-completion-paired-r1/C2/0c3f3143-faa8-4baf-bbe4-0d3cb8fdd4b7/run.jsonl) | **仅 C1 成功** |

除了第 6 关的铅笔任务，另两处成败差异出现在第 17、20 关。第 17 关 C2 用微波炉加热番茄后放入垃圾桶，C1 在炉灶附近因动作非法结束。第 20 关 C2 拿起第一个枕头后第 4 步发生非法动作，C1 完成了两次放置。C2 在此关注入的是普通放置、清洗和冷却 Skill。

## 灯光关为什么少成功一关

两组都只注入了各自的灯光 Skill，6 关都在第 2 步开灯，当步均未获胜。C1 共用 87 步，C2 共用 114 步。C1 有 2 关以非法动作结束，在 C2 中这两关都耗尽了 20 步。C2 的 5 个失败全是步数耗尽。按执行记录计数，两个组在 `look` 和 `examine desk 1` 上分别花了 55 步、77 步。

- **第 6 关，第二个铅笔任务。** C1 第 8 步从桌 2 拿起铅笔，第 9 步带回已开灯的桌 1 获胜。C2 第 14、18 步拿到同一支铅笔，两次都先放回桌 2，再空手返回桌 1。第 15 步和第 19 步的合法列表均含 `go to desk 1`。禁网复现时，逐步核对 C2 前 14 步的观察和反馈，随后在第 15 步选用 C1 的 `go to desk 1`，环境立即返回 `won=true`。这次回放只用于定位失误，正式成绩仍为 C2 失败。[C1 轨迹](../../logs/s7-completion-paired-r1/C1/9e488813-c61a-40cf-b965-6adf95b0b9cc/run.jsonl) · [C2 轨迹](../../logs/s7-completion-paired-r1/C2/99cdd993-3656-44da-9e88-8a0e7f038492/run.jsonl)
- **其余四个共同失败。** 两组在这四关的已访问状态中均未出现可拿取指定目标的合法动作。第 2 关两组都拿了 `pen`，目标是 `pencil`。第 4、5 关 C2 开灯后各自剩余的 18 步全部用于查看周围或检查桌 1。反复检查和寻找目标就已耗尽步数，完成动作核验能直接影响的环节有限。

### Reviewer 标出了什么

1. 4 个灯光学习任务只在雕像关获胜。开灯的两个步骤均未获胜，第 10 步拿起雕像才获胜。这一关修订稿包含再次拿取的建议，Reviewer 没有引用这一步，仍标为缺少完成证据。该稿另有历史 Skill 引用矛盾，L2 仅两维通过，拒绝原因有多项。[雕像关轨迹](../../logs/s7-completion-paired-r1/C2/learn/636d0c9a-8965-453a-87d5-97fbccae2c34/run.jsonl) · [修订评审](../../data/s7-completion-paired-r1/sessions/s7-c2/stages.jsonl#L9)
2. 两份获准发布的灯光提案都没有被 Reviewer 标出完成声明。学习第 3 关的修订稿五维全通过，保留了“物体已在灯下就停止”。第 4 关初稿里完全相同的句子却被标为缺少完成证据。该初稿也存在历史引用矛盾。第 4 关修订最终遭拒，冻结库仍保留第 3 关发布的 v2。由此可见，程序能拦截已经标出的证据缺口，Reviewer 对同一句完成条件的识别仍不一致。[第 3 关修订评审](../../data/s7-completion-paired-r1/sessions/s7-c2/stages.jsonl#L15) · [第 4 关初稿评审](../../data/s7-completion-paired-r1/sessions/s7-c2/stages.jsonl#L19) · [冻结灯光 Skill](../../logs/s7-completion-paired-r1/C2/snapshot/skills.jsonl#L1)

3. 第 4 个学习关的修订稿还出现了版本误判。L1 已按雕像关运行时的快照核实历史引用 `c13` 指向灯光 Skill v1。Reviewer 的 D5 又以当前拟更新的技能是 v2 为由报告冲突。这两个版本分别对应历史运行和本次更新。该稿还有其他维度未通过，单独纠正版本判断能否改变最终决定仍需另行复核。[修订稿评审](../../data/s7-completion-paired-r1/sessions/s7-c2/stages.jsonl#L21)

上述现象可以解释技能库中仍有缺少获胜依据的指令。第 6 关的实际偏差是拿起铅笔后又放回原桌，日志无法证明是哪句指令导致了这次选择。

## 清洗关有无退步

两组都在 6 关中注入了各自的清洗 Skill，均成功 5 关，合计各用 54 步。成功的 5 对都能在轨迹中找到同一件物品的拿取、清洗和放置，最终放置时 `won=true`。C2 在鸡蛋关少用 1 步，盘子关多用 1 步。这组配对没有观察到清洗成功率下降。

第 14 关要求清洗马克杯（`mug`）并放到咖啡机。两组都拿取并清洗了 `cup 1`，到咖啡机时合法列表中唯一的放置指令是 `move cup 1 to countertop 1`。两组第 15 步均因动作非法结束。原日志没有保存被拒的指令。能定位到的偏差是选错物品，两组都有执行清洗。[C1 轨迹](../../logs/s7-completion-paired-r1/C1/eba8236d-7c51-44ce-888d-d86be444a15f/run.jsonl) · [C2 轨迹](../../logs/s7-completion-paired-r1/C2/f49e209e-2b76-4cf1-be9f-e1ffd5afd438/run.jsonl)

C2 冻结的清洗 Skill 明确要求先清洗再放置。最后一次清洗修订引用了肥皂学习关的第 8 步，核验到同一块肥皂在第 6 步清洗，之后放到台面并获胜。[完成动作核验](../../data/s7-completion-paired-r1/sessions/s7-c2/stages.jsonl#L51) · [冻结清洗 Skill](../../logs/s7-completion-paired-r1/C2/snapshot/skills.jsonl#L3)

## API 实际用量与预算

续跑时间为北京时间 00:42:53 至 00:46:17。新增 **263 次动作请求**全部成功返回用量，逐次匹配 C2 首评的 263 个决策。新增已知输入 516,460 Token、输出 2,474 Token，谷时无缓存估算 USD 0.07895。

| 全轮角色 | 请求次数 | 用量未知 | 已知输入 Token | 已知输出 Token |
|---|---:|---:|---:|---:|
| 动作 | 957 | 2 | 2,026,404 | 9,126 |
| 生成 | 39 | 1 | 1,180,767 | 81,895 |
| 评审 | 23 | 2 | 420,485 | 7,566 |
| **合计** | **1,019** | **5** | **3,627,656** | **98,587** |

按组汇总，C1 共 512 次，已知输入 1,752,088、输出 41,413 Token。C2 共 507 次，已知输入 1,875,568、输出 57,174 Token。全轮的 5 次错误均在续跑前，含 1 次传输错误和 4 次 HTTP 错误。账本没有这 5 次的 Token 数，也未单列缓存命中。按周日谷时无缓存单价每百万输入 USD 0.15、输出 USD 0.60 估算，已知用量合计 **USD 0.60330**。实际扣款以账户账单为准。[官方价格](https://api-docs.deepseek.com/quick_start/pricing/) · [用量明细](../../logs/s7-completion-paired-r1/_runtime/s7-budget/api_usage.jsonl)

共享账本累计 1,019 / 1,400 次请求，预留 85,426,448 / 120,000,000 Token、USD 25.96674 / 38.00。原 756 笔预留和用量与暂停提交 `0e49902` 逐行一致。请求序号、配置摘要、请求 ID、预留金额与检查点均已核验。[预留账本](../../logs/s7-completion-paired-r1/_runtime/s7-budget/api_budget.jsonl)

## 离线复核

72 个关卡文件的 SHA-256、两组首评轨迹摘要、快照及注入核验通过。独立调用仓库脚本复算 40 份首评日志，成败配对与上表一致。门控、运行、补跑及预算的 62 项禁网回归通过（13.098 秒）。可在仓库根目录重算，输出路径需选用新文件。

```sh
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python scripts/reconcile_s7.py --source logs/s7-completion-paired-r1/C2 --compare logs/s7-completion-paired-r1/C1 --out artifacts/s7-completion-paired/recheck.json
```
