# S7 新版门控配对试跑暂停记录

> 续跑已完成。下文保留暂停时的数据，完整比较见 [20 对首次评估及 API 用量](S7-COMPLETION-PAIRED-RESULT-2026-12-13.md)。

2026-12-13，试跑 `s7-completion-paired-r1` 执行到 C2 学习阶段。**C1 成功 11/20，C2 尚未开始评估。** 目前没有完整配对，灯光是否改善、清洗是否退步都待评估。L2 阈值始终为 3/5，使用同一个已批准的共享预算和同一批关卡。[实验计划](S7-COMPLETION-PAIRED-PLAN-2026-12-13.md) · [冻结实验配置](../../logs/s7-completion-paired-r1/experiment.json)

## 执行与暂停

- C1 完成 16 个学习关和 20 个首次评估关。学习时环境成功 6 关，发布 16 次更新，最终快照有 6 条 Skill。评估没有符合技术补跑条件的关卡。[C1 评估结果及快照](../../logs/s7-completion-paired-r1/C1/result.json)
- C2 第 14 个学习关加热鸡蛋的执行成功，更新阶段经历 1 次传输错误和 2 次 HTTP 错误，耗尽单关技术重试。保留运行和经验、`PAUSED` 终局及原 Active Snapshot。检查点核验命令离线通过后，使用项目原有的 `LearningSession.resume(note)`，在同一账本下继续第 15、16 关。第 14 关及其提案未重放，修订稿未发布。[C2 第 14 关](../../logs/s7-completion-paired-r1/C2/learn/2ee61f8d-c4e3-48f0-9082-1048534e4ed4/run.jsonl) · [C2 学习结局](../../data/s7-completion-paired-r1/sessions/s7-c2/outcomes.jsonl)
- 第 15、16 关首个动作请求均返回 HTTP 402，C2 触发两次连续 `RUN_ERROR` 熔断。本地共享预算检查点仍有额度，恢复需要 DeepSeek 账户重新具备可用余额。C2 共记录 16 个学习结局，环境成功 6 关，发布 11 次更新、拒绝 2 次、暂停 1 次、运行错误 2 次，Active Snapshot 有 5 条 Skill，评估还未冻结。[第 15 关](../../logs/s7-completion-paired-r1/C2/learn/a2770fa1-d3ba-4369-b93d-76a06bb8d2e6/run.jsonl) · [第 16 关](../../logs/s7-completion-paired-r1/C2/learn/a467d46b-3d74-4461-9cc9-61c8a5096f35/run.jsonl) · [DeepSeek HTTP 错误码](https://api-docs.deepseek.com/quick_start/error_codes/)

灯光学习中，两份初稿被标为缺少完成证据且修订稿仍有缺口，最终拒绝。其中第 4 关的初稿已达到 3 维 PASS，仍因完成证据缺失而进入修订。第 3 关接受的修订未报告完成声明，当前灯光 Skill 仍保留放下目标、开灯后停止的描述。清洗当前 Skill 保留同一物体先清洗再放置的顺序，最后一次接受的修订引用了获胜放置动作。以上是学习阶段的观察，仍需结合 C2 实际动作与 `won` 判断成败。[C2 门控原始记录](../../data/s7-completion-paired-r1/sessions/s7-c2/stages.jsonl#L7)

## 逐关评估进度

C1 灯光成功 2/6、清洗成功 5/6，全体成功 11/20。表格按冻结评估清单排序，trial 一栏使用 `trial_T` 后的标识，两组的环境种子为 7。C2 的待运行项没有计为失败。[原始评估清单](../../data/s7/pool-test-completion-paired-20.json)

| 序号 | 目标 | trial | C1 首次评估 | C2 首次评估 |
|---:|---|---|---|---|
| 1 | 灯下检查闹钟 | `20190908_222917_366542` | [成功（15 步）](../../logs/s7-completion-paired-r1/C1/a26aa954-577f-4552-9c5e-dad2f5658594/run.jsonl) | 待运行 |
| 2 | 灯下检查铅笔 | `20190908_220545_153480` | [动作非法（12 步）](../../logs/s7-completion-paired-r1/C1/77d5ac24-8981-4696-bc20-94849d930614/run.jsonl) | 待运行 |
| 3 | 灯下检查书 | `20190908_020029_636862` | [达步数上限（20 步）](../../logs/s7-completion-paired-r1/C1/c0003364-1ccc-4e41-8ef5-2bda87c789ca/run.jsonl) | 待运行 |
| 4 | 灯下检查杯子 | `20190908_201444_037645` | [达步数上限（20 步）](../../logs/s7-completion-paired-r1/C1/f8ab9d4c-0369-4033-94ea-4af23599e325/run.jsonl) | 待运行 |
| 5 | 灯下检查碗 | `20190907_133919_856963` | [动作非法（11 步）](../../logs/s7-completion-paired-r1/C1/9f6b42fa-d463-448f-94be-8fb6c6222bd7/run.jsonl) | 待运行 |
| 6 | 灯下检查铅笔 | `20190908_220656_510400` | [成功（9 步）](../../logs/s7-completion-paired-r1/C1/9e488813-c61a-40cf-b965-6adf95b0b9cc/run.jsonl) | 待运行 |
| 7 | 把杯子放到书桌 | `20190909_210238_431966` | [成功（6 步）](../../logs/s7-completion-paired-r1/C1/7782cce6-2709-4c84-bfe0-1a25372e811b/run.jsonl) | 待运行 |
| 8 | 把洗手液瓶放到马桶 | `20190907_004404_604165` | [达步数上限（20 步）](../../logs/s7-completion-paired-r1/C1/3251edd6-c5da-4a61-8c63-47e2bcde6cc0/run.jsonl) | 待运行 |
| 9 | 清洗锅铲后放入抽屉 | `20190907_080825_222432` | [成功（8 步）](../../logs/s7-completion-paired-r1/C1/9247a71c-1833-491a-8722-e434f0f82984/run.jsonl) | 待运行 |
| 10 | 清洗鸡蛋后放入微波炉 | `20190909_120554_888709` | [成功（8 步）](../../logs/s7-completion-paired-r1/C1/1629f0fb-2d41-4aed-a975-37f4c41e42f3/run.jsonl) | 待运行 |
| 11 | 清洗布后放到台面 | `20190908_100632_546757` | [成功（7 步）](../../logs/s7-completion-paired-r1/C1/ae7905ab-ba1b-4ad6-98a2-4eb99cddb3b6/run.jsonl) | 待运行 |
| 12 | 清洗锅后放到台面 | `20190908_032543_712058` | [成功（6 步）](../../logs/s7-completion-paired-r1/C1/6ced87fa-598e-42c1-8951-bd0ad8ac0777/run.jsonl) | 待运行 |
| 13 | 清洗盘子后放到台面 | `20190908_213533_897289` | [成功（10 步）](../../logs/s7-completion-paired-r1/C1/2e365247-4578-49a2-8a57-771571a28467/run.jsonl) | 待运行 |
| 14 | 清洗杯子后放到咖啡机 | `20190907_221355_558505` | [动作非法（15 步）](../../logs/s7-completion-paired-r1/C1/eba8236d-7c51-44ce-888d-d86be444a15f/run.jsonl) | 待运行 |
| 15 | 冷却杯子后放入柜子 | `20190909_121559_082363` | [达步数上限（20 步）](../../logs/s7-completion-paired-r1/C1/720c1032-ec83-4807-9fbb-f2cfc09fdab6/run.jsonl) | 待运行 |
| 16 | 冷却锅后放到台面 | `20190908_114656_768805` | [达步数上限（20 步）](../../logs/s7-completion-paired-r1/C1/2977376f-7839-42b4-90f9-c2d623512a26/run.jsonl) | 待运行 |
| 17 | 加热番茄后放到垃圾桶 | `20190908_225046_020282` | [动作非法（12 步）](../../logs/s7-completion-paired-r1/C1/6794ae1f-43d1-462f-937d-23348920f2f3/run.jsonl) | 待运行 |
| 18 | 加热土豆后放到垃圾桶 | `20190907_161853_945788` | [成功（12 步）](../../logs/s7-completion-paired-r1/C1/65af2181-4b8d-4cc1-a6eb-42f097a1bf0f/run.jsonl) | 待运行 |
| 19 | 把两张光盘放入保险箱 | `20190907_051056_585414` | [成功（16 步）](../../logs/s7-completion-paired-r1/C1/94723c11-e24c-4fc0-9086-ed8c2bd03327/run.jsonl) | 待运行 |
| 20 | 把两个枕头放到沙发 | `20190907_163327_486300` | [成功（9 步）](../../logs/s7-completion-paired-r1/C1/036b2f78-f2a0-4e46-87c0-29d8d8af9040/run.jsonl) | 待运行 |

## 实际 API 用量

| 角色 | 请求 | 有用量记录 | 已知输入 Token | 已知输出 Token |
|---|---:|---:|---:|---:|
| 动作 | 694 | 692 | 1,509,944 | 6,652 |
| 生成 | 39 | 38 | 1,180,767 | 81,895 |
| 评审 | 23 | 21 | 420,485 | 7,566 |
| **合计** | **756** | **751** | **3,111,196** | **96,113** |

北京时间 00:20:28 至 00:37:30。C1 共 512 次、C2 共 244 次，5 次错误均在 C2，其中传输错误 1 次、HTTP 错误 4 次，错误响应的 Token 未知，最后 2 次的 402 状态由 TaskRun 核实。已知 Token 按周日谷时无缓存价格估算 USD 0.52435，缓存命中和账单金额以供应商后台为准。共享账本已用 72,242,784 预留 Token 和 USD 21.98134 预留费用，上限分别为 1,400 次、1.2 亿预留 Token 和 USD 38。[预留账本](../../logs/s7-completion-paired-r1/_runtime/s7-budget/api_budget.jsonl) · [用量账本](../../logs/s7-completion-paired-r1/_runtime/s7-budget/api_usage.jsonl) · [官方价格](https://api-docs.deepseek.com/quick_start/pricing/)

## 校验及恢复条件

使用禁网容器核对了 C1 冻结实验身份、20 条首评轨迹与快照注入、C2 已存的 16 条学习轨迹、共享预算的预留与用量对应关系。62 项门控、运行、补跑和预算回归通过（15.177 秒）。

待账户额度恢复，续跑入口会保留 16 条学习结局、继承原共享账本，冻结 C2 现有快照并完成同池 20 个评估关。学习阶段的三个受影响关卡继续单列报告。已离线验证该检查点能通过恢复前检查，尚未执行付费续跑。
