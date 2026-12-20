# S7 运行身份、汇总与补跑说明

本文件记录 2026-12-10 起已授权的工程修复，不构成新实验或付费调用授权，也不改变门控方案。历史结果保留原样。

## 运行身份与种子

- `scripts/run_s7_experiment.py` 首次运行保存 `output_dir/experiment.json`，包含完整无密钥配置、代码 SHA、当前 Python 源文件摘要、Python/ALFWorld/TextWorld 版本、环境配置摘要、实际任务池、种子快照和 Prompt 内容摘要。
- `--code-revision` 传入宿主机 `git rev-parse HEAD` 的结果。未传时尝试读取 Git；容器缺少 Git 时明确报错，不能再留下 null。源码摘要额外标识未提交修改，不能用 SHA 隐藏脏工作树。
- `S7Settings.seed` 作为本次环境 seed 覆盖任务池条目的 seed，保留任务顺序且不改原始 manifest。它不改变抽样集合，也不是供应商 LLM 的随机种子，不保证模型重复执行完全一致。
- Prompt 版本绑定已注册正文。现有试跑使用 Generator v9 和 Reviewer v2，v1 使用 S6 合并 `2d167ea` 的原文。Generator 中间 v3–v8 需检出对应历史代码。对应版本配置、Prompt 正文与构造消息的代码共同构成复现身份。
- 后续独立对照可选用 `s6-review-v3-completion-evidence` 核查完成动作，沿用原门控总阈值。[可选证据规则](reviews/S7-COMPLETION-EVIDENCE-2026-12-13.md)

## 分组与冻结

- 分次执行 A、B、C1、C2 时要求实验身份完全相同。每组独立 `started.json`、`evaluation.json`、`result.json`，总表 `summary.json` 根据所有已完成组原子重建。
- 组目录已存在时拒绝隐式重跑，避免混入第二次轨迹。失败/中断的目录保留作诊断，不伪装完成；后续恢复需先检查已有记录，不能删除目录来刷新额度。
- `evaluation.json` 冻结任务顺序、模式、检索配置、会话 ID 和快照 ID/digest；非空 Skill 库复制到组目录的 `snapshot/`。评估和后续补跑不得改用当前 Active。
- 没有 `experiment.json` 的历史非空目录只能离线读取，不允许用新运行器在里面继续实验或建立零余额账本。新实验必须使用新 output/session 路径并保留旧数据。

## 共用预算

- 整个配置对应的实验共用 `output_dir/_runtime/s7-budget/`。A/B/C 评估、C1/C2 学习中的动作/Generator/Reviewer，以及 Top-k 均消费同一个请求/Token/费用上限。
- 复用 S6 `SessionAPIBudget` 的持久预留机制；超时等故障不返还预留，重新启动不清零。缺少预算、配置不符、账本损坏或已暂停时拒绝继续真实调用。
- Top-k 输出可放在单独目录，但共用配置的 `output_dir` 预算；不能复制配置更换父目录来规避本次实验上限。每个 k 独立结果，扫描增量追加其他 k 时不覆盖已有 k。
- `allow_paid_api=true`、CLI `--allow-paid-api`、获批预算和 Key 缺一不可。当前修复与测试全部禁网、使用 Mock/Fake，未运行真实实验。

## 技术失败补跑

- `scripts/rerun_failed.py` 只允许原始 `model_error` / `environment_error` / `interrupted`；任务失败、非法动作或成功不属于补跑对象。每组最多一个显式补跑批次，每个原任务最多一次，不自动继续尝试。
- 使用原组 `evaluation.json` 及 `snapshot/`，不读取学习会话的最新 Active。原始 TaskSpec（含 seed）、执行模式、最大步数、检索/注入标识、模型参数、代码与环境版本必须一致。
- 补跑目录必须是实验 output_dir 下的新直属目录，不能占用 A/B/C1/C2。请求前持久化 `retry-intent.json`，写入源 run ID、内容摘要及目标目录；换目录也不能再次补跑。
- 保留原始日志及 `result.json`，另写补跑轨迹与 `retry-result.json`。总表保留 `original_summary`，有效 `summary` 对每个原始任务最多保留一个结果，补跑仍失败也替换，不能挑较好结果或把两次尝试算成两关。
- `all_attempts_usage` 另计所有尝试的已知 Token 和未知用量条数；有效样本的 Token 不是全部消耗，供应商未报告用量也不代表零费用。真实费用上界查共用预算账本。
- 中断后如果所有预留补跑轨迹均已落盘，可以运行同配置、同代码版本的 `--finalize-only`，只核对及重建汇总，不构造模型客户端。重复 finalize 幂等；轨迹不全、原始文件变化、快照/身份不符时停止，需要人工检查，不盲目再跑。
- 若新旧代码或 Prompt 不同，应作为独立实验记录，不可冒充原实验的技术补跑。新运行器不会自动升级旧目录。

## 历史日志离线重算

该命令仅使用 JSONL Reader，不读取 Key、不构造 LLM Client；输出文件必须是新的独立审计路径，不覆盖原始日志或旧 summary：

```sh
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python scripts/reconcile_s7.py --source logs/s7-full/C2 --retry logs/s7-full/C2-retry --compare logs/s7-full/C1 --out artifacts/s7-reconciliation.json
```

旧日志没有完整运行身份清单，工具仅核验日志中已有的 task/seed/model/execution/code/environment 等信息；null 的历史版本不能补造。会话 stages 和原 Skill 快照未提供，不能据此宣称已验证门控评审或快照正文。实际重算结果和全部修复验证见 [S7 修复复验](reviews/S7-REPAIR-VALIDATION-2026-12-11.md)。
