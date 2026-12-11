# S7 运行身份、汇总与补跑说明

本文件记录 2026-12-10 起已授权的工程修复，不构成新实验或付费调用授权，也不改变门控方案。历史结果保留原样。

## 运行身份与种子

- `scripts/run_s7_experiment.py` 首次运行保存 `output_dir/experiment.json`，包含完整无密钥配置、代码 SHA、当前 Python 源文件摘要、Python/ALFWorld/TextWorld 版本、环境配置摘要、实际任务池、种子快照和 Prompt 内容摘要。
- `--code-revision` 传入宿主机 `git rev-parse HEAD` 的结果。未传时尝试读取 Git；容器缺少 Git 时明确报错，不能再留下 null。源码摘要额外标识未提交修改，不能用 SHA 隐藏脏工作树。
- `S7Settings.seed` 作为本次环境 seed 覆盖任务池条目的 seed，保留任务顺序且不改原始 manifest。它不改变抽样集合，也不是供应商 LLM 的随机种子，不保证模型重复执行完全一致。
- Prompt 版本必须绑定已注册正文；当前 Generator v9 / Reviewer v2 不变，v1 使用 S6 合并 `2d167ea` 的原文。中间 v3–v8 需检出对应历史代码；单改版本标签不能重现旧实验。完整复现还需历史配置及构造消息的代码。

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

## 补跑与历史核对进度

补跑映射、次数限制与有效汇总重建正在本轮后续子任务实现，完成前不要用旧 `rerun_failed.py` 发起新补跑。现有原始日志已经拉取，评估元数据可核对；学习阶段完整 stages 和 Skill 快照尚未提供，不能据此复核门控评审次数或质量变化。
