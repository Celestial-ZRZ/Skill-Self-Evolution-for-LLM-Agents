# S7 完成动作证据检查

12 对试跑中，C1 成功 7 关，C2 成功 5 关。灯光 Skill 保留了训练证据未支持的完成指令。清洗 Skill 的已验证流程则在评估时被智能体跳过。这次修改限于前一类问题。检索和执行路径可以独立对照。[配对试跑及逐关证据](S7-L1-PAIRED-PILOT-RESULT-2026-12-12.md)

## 启用方式

在独立的 S7 对照实验配置中设置 `reviewer_prompt_version: s6-review-v3-completion-evidence`。C1 继续走 L0，C2 使用新版 Reviewer。两组沿用 `l2_pass_threshold: 3` 与空必过维度配置，并使用新实验标识、会话和输出目录。版本号及正文摘要随实验身份落盘。默认版本仍为 `s6-review-v2`，旧 L2 记录仍按原来的五维字段序列化。

## 检查范围

Reviewer 从候选 `procedure` 标记明确声称某动作会完成任务的步骤，输出 `completion_claims`。每条使用从零开始的 `procedure_index`，并提供 `run_id`、`step_index` 和精确动作。若同任务类型和相应前提下缺少支持的完成证据，填写 `evidence: null`。单纯搜索、防循环或检查环境状态的指导可以用空列表提交。

程序只使用候选已引用的 TaskRun。它核对类别、步骤、可选动作、实际执行动作和该步的 `won`，并把结果写进 `L2Review.completion_checks`。如果完成声明缺乏这项支持，初稿进入一次定向修订，修订稿仍缺乏支持则拒绝。正常的 PARTIAL 仍交由原决策表处理。新的检查只使用现有评审请求、修订预算与原始证据。

完成声明识别、自然语言步骤与引用动作的语义对应、执行前提是否相符，仍由 Reviewer 判断。程序核对的是结构化引用能否在原轨迹复现。没有证据的完成声明可以改写成局部搜索或恢复指引，保留确有依据的部分。

## 离线用例

- 灯光修订稿引用了一次合法的 `examine` 动作，该步没有触发环境胜利。以保存的失败轨迹和模拟 Reviewer 响应核验，修订稿被拒绝。[灯光证据](../../data/s7-l1-paired-pilot-r1/sessions/s7-c2/stages.jsonl#L8)
- 清洗修订稿可引用训练中先清洗、后放置且触发胜利的原步骤，核验通过。[清洗证据](../../data/s7-l1-paired-pilot-r1/sessions/s7-c2/stages.jsonl#L28)
- 离线用例检验程序与旧格式兼容性。新版 Reviewer 的标记准确性和真实成功率差异仍需独立数据验证。旧试跑用作开发证据，新配对应另存独立任务池和预算。

新增 11 项回归。最终在现有镜像中运行全量禁网测试，424 项通过（48.524 秒），真实 API 调用为 0。

```sh
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m unittest discover -s tests -q
```
