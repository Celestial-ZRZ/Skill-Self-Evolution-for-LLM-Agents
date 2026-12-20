# S7 门控离线排查：请补充的原始证据

> 后续状态（2026-12-11）：组员提交 `2f905d5` 已补齐 full 的 **205/205** 个文件，并提供 r2 及早期会话。本清单保留为历史请求，不再表示这些文件仍缺失。新结论及仍缺的历史运行来源说明见 [会话证据审计](S7-SESSION-EVIDENCE-AUDIT-2026-12-11.md)。

本清单针对 `s7-full`（36 学习 / 48 评估），所有路径相对仓库根目录。现有 `logs/s7-full` 的动作轨迹已取得，无需重新运行实验来“补日志”。当前缺少的是会话演化记录和 Skill 正文。

## 1. 请优先补充这两个完整会话目录

```text
data/s7-full/sessions/s7-c1/
data/s7-full/sessions/s7-c2/
```

两个目录都需要保留以下原始文件；没有生成或已经丢失的文件请明确说明，不创建空文件代替：

| 相对会话目录的路径 | 排查用途 |
|---|---|
| `stages.jsonl` | 最关键：读取原始 P0、质量修订 P1、L0/L1/L2、五维 issues/suggestions、Gate 决策、冲突及更新事件。Proposal/GateResult 嵌在其中，不需要另造 proposals.jsonl |
| `outcomes.jsonl` | 每任务实际状态、决策序列、用量预算、错误与最终快照；避免把逻辑任务数和评审调用数混用 |
| `updates.jsonl` | 关联接受/拒绝/无变更与实际 Skill 发布、ADD/REVISE/RETIRE 操作 |
| `experiences.jsonl` | Generator / Reviewer 实际引用的经验正文 |
| `history.jsonl` | 历史顺序、检索来源和技术失败后的可用证据范围 |
| `provenance.jsonl` | 将 run、experience、基线快照、注入 Skill ID/版本/digest 关联起来 |
| `session.json` | 会话身份、空库/种子库来源 |
| `active.json` | Active 指针及 snapshot_dir；即使现在 Active 已变化，仍需保留历史快照 |
| `checkpoint.json` | 已处理任务、暂停/恢复及预算计数 |
| `api_budget.jsonl`、`api_usage.jsonl` | 当时若有生成，请一并提供；核对 Reviewer/Generator 请求与技术故障成本。缺失不能解释成零调用/零费用 |
| `snapshots/**/manifest.json` | 所有历史快照的清单、内容摘要和 Skill 版本集合 |
| `snapshots/**/skills.jsonl` | 所有历史版本的完整 Skill 正文；只有最终六条 Skill 不足以追踪修订影响 |
| `snapshots/**/s6_meta.json` | 父快照链以及 update/proposal/gate 身份和发布操作 |

**不要只补 `data/s7-full/snapshots/`。** 虽然配置有 `snapshot_root` 字段，当前 `SessionStore` 实际默认写到每个会话自身的 `snapshots/`。若机器上的 `active.json.snapshot_dir` 或历史侧车指向其他位置，请连同那些实际路径下的原始文件提供，并说明对应关系，不要为匹配本清单改写原始指针。

## 2. 已从评估轨迹确认的两份最终快照

C1 的 48 条评估轨迹都引用：

```text
data/s7-full/sessions/s7-c1/snapshots/s6-24cb42a37a640643b1c071ea85227df201c979e0d0c4ad24523b9671ed10780e/
    manifest.json
    skills.jsonl
    s6_meta.json
```

C2 原始及补跑轨迹都引用：

```text
data/s7-full/sessions/s7-c2/snapshots/s6-92241c3dd7a2cbc97ead586c94c4e8d0fec423ec9180f0c2f88f9cc36458dac7/
    manifest.json
    skills.jsonl
    s6_meta.json
```

现有学习与评估轨迹至少引用 C1 **27** 个真实快照、C2 **34** 个真实快照；合成空库视图 `s6-empty:*` 不需要伪造快照文件。请保留完整父链，而不只上传上面两份。

逐项展开的 **205 个本地缺失预期文件路径**见 [完整路径清单](S7-MISSING-EVIDENCE-2026-12-11.txt)：22 个会话文件 + 61 个快照 × 3 个文件。这是从已知运行引用推导的最低清单，不代表组员机器上只能有这些文件；额外的发布/准备快照也应保留。

## 3. 补充运行来源信息

请在交接说明中记录 C1 学习/评估、C2 学习/评估及 C2 retry 各自的：

- 当时 Git commit SHA；如有未提交代码/配置修改，附当时保存的差异或明确说明无法恢复。旧 TaskRun 的 code_revision / environment_version 为 null，不能用现在的 HEAD 回填成历史版本。
- 实际运行配置与命令。仓库当前 `configs/s7-full.yaml` 的 seed 为 0，但原始 TaskRun 实际 seed 为 1；应保留这个差异，而不是修改旧日志。
- 若手动继续过学习、切换代理、修改 Active、复用会话目录或汇总补跑，说明当时操作和时间。不要包含代理密码或 API Key。
- 若当时额外记录了可见的请求/响应文本，可提供脱敏后的原始文件路径；它们有助于查非法动作，但不是本项目默认保证存在的文件。TaskRun 当前只记 `action_not_admissible`，没有保存那次被拒绝的具体命令，不能事后猜测补齐。

## 4. 次优先：解释旧轮次 C2 更低的结果

若需要同时追踪 `s7-deepseek-r2` 中 C1 31/48、C2 25/48 与当前轮的变化，请再提供同样结构的：

```text
data/s7-deepseek-r2/sessions/s7-c1/
data/s7-deepseek-r2/sessions/s7-c2/
```

这两条来自 `configs/s7-experiment.deepseek.example.yaml` 的 session_root，不能拿当前 full 会话替代。若还要复核 v7/v8/v9 小规模迭代报告，再按需补 `data/s7-v7*/sessions/`、`data/s7-v8/sessions/`、`data/s7-v9/sessions/`，本轮优先级低于 full 的两份完整会话。

## 5. 提交范围与补齐后的检查

- 当前 `.gitignore` 忽略了这些会话数据。请只对上述明确会话路径中的 JSON/JSONL 做精确例外或逐文件暂存，不要直接放开/强制加入整个 `data/`。
- 保留目录结构和原始内容；无需提交 ALFWorld 数据集、镜像、缓存、锁文件、`.env`、Key 或个人绝对路径。若原始记录含个人绝对路径，另交相对路径映射并注明路径规范化处理，不把它当作未经修改的原始文件。
- 请确认快照正文和侧车属于日志引用的 ID；若文件不存在，说明缺失而不是重新跑模型生成同名文件。
- 补齐后可以完全离线检查：P0→P1 变化、实际直接通过/修订/拒绝率、事实与五维判定、快照版本链、检索分数/顺序、实际注入文本，以及八个成败相反案例与 Skill 修改的对应关系。
- 新的真实模型调用不能还原丢失的历史过程，因此当前先补原始证据。本次排查没有改门控方案、没有真实 API 调用，也没有 Push。
