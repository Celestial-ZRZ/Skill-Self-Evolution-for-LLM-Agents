# S7 团队简报（2026-12-10）

> **[会话证据复核（2026-12-12）](S7-SESSION-EVIDENCE-AUDIT-2026-12-11.md)**　组员已补齐日志与快照。full 追平包含 12 次技术补跑，7 次获准发布的修订仅 1 次改变操作步骤。已有结果不足以认定门控带来稳定收益。

> **后续修复更新（2026-12-11）**：原始日志已拉取，确认 C1 27/48、C2 补跑后 27/48；已确认代码问题修复并通过 382 项禁网测试，当前仅本地提交。下文保留当时的简报；“库质量有明确收益”仍缺独立证据，见 [修复复验](S7-REPAIR-VALIDATION-2026-12-11.md)，新入口要求见 [运行与补跑说明](../S7_RUN_REPRODUCIBILITY.md)。

> **后续独立复核提示（2026-12-10）**：本简报的原始表述保留供追溯；“无可检测差异”不等于方法等价，跨版本 D2 变化不能直接证明门控独立收益。同池开发反馈、学习技术失败不均和复现缺口见 [独立诊断](S7-INDEPENDENT-AUDIT-2026-12-10.md)。诊断建议先补齐证据和对照设计，再讨论是否改变 Skill 合并或门控机制。

> 给组员看的一页速览：S7 现在交付到什么程度、怎么跑、结论是什么、还有哪些问题需要一起定。
> 详细记录见各专题文档（文末列出）。分支：`feat/s7-experiments`（**未合并 main**）。

## 1. 一句话现状

S7 的实验框架、四组运行器、统计与出图、诊断工具都已就绪；**C1（动态 Naive）与 C2（动态 Gated）在 48 关大样本上没有可检测的成功率差异（p=1.0）**，而质量门控在"库质量"这一侧有明确收益（D2 通过率 46% → 63%）。

## 2. 已完成的能力

| 能力 | 入口 | 说明 |
|---|---|---|
| 多任务池构建 | `scripts/build_pool.py` | 按任务类型均衡抽样 + 探测目标文本，产出可复现 manifest |
| 多关卡环境调度 | `src/skillevo/alfworld_pool.py` | 按 `task_id` 路由到单关环境；S3–S6 的单关冒烟不受影响 |
| 四组实验编排 | `scripts/run_s7_experiment.py` | A / B / C1 / C2，统一元数据与目录隔离 |
| 结果统计与出图 | `scripts/analyze_s7.py`、`scripts/plot_s7.py` | 成功率表、按类型分解、演化统计；6 张图 |
| 逐段归因 | `scripts/analyze_pipeline.py` | 把一次学习会话拆成 GENERATE / L0 / L1 / L2 / REVISION / COMMIT |
| 门控负面效果诊断 | `scripts/analyze_gate_harm.py` | 四层取证 + 决策重放 |
| 技术失败补跑 | `scripts/rerun_failed.py` | 只重跑 `model_error` 等，不动学习阶段与冻结快照 |

**权威实验配置**：`configs/s7-full.yaml`（36 学习 / 48 测试）。
其余 `s7-v7*.yaml`、`s7-v8.yaml`、`s7-v9.yaml`、`s7-small.yaml` 是历次消融用的对照配置，保留以便复现。

## 3. 当前主要结果（同一批 48 个测试任务）

| 组 | 成功率 | 平均步数 | Skill 数 | 说明 |
|---|---|---|---|---|
| C1 动态 Naive | 56.2%（27/48） | 10.9 | 6 | 仅 L0 把关 |
| C2 动态 Gated | 56.2%（27/48） | 12.3 | 6 | L0+L1+L2，D2 通过率 62.8% |

**配对比较**：双成功 23 / 双失败 17 / C1 独赢 4 / C2 独赢 4 → 符号检验 **p ≈ 1.000**。

中间指标：C2 的 `invalid_action` 从修复前的 27.1% 降到 **12.5%**；Skill 文本中的实例级命令从 **87 处降到 0**。

## 4. 这一阶段修正了一个早先的错误结论

早期（r2）我们得出"质量门控有害（C2 52.1% < C1 64.6%）"。后续定位到：门控放行了"逐字复述单次经验"的 Skill（含 87 处实例命令），模型照抄后触发 `invalid_action` 直接终止整关。修掉文本绑定 + 用同类多实例驱动泛化后，**该差异消失**。

即：**"门控有害"是坏 Skill 文本的中介现象，不是门控机制的必然结果。**

## 5. 需要组内讨论/决策的四件事

1. **是否继续追求"综合型 Skill"**
   现状：`avg_task_types` 恒为 1.0，仍是一任务类型一条。纯提示词措辞已三次证明无效，要么改流程（先出流程骨架再定覆盖类型），要么加正向校验（动作序列相似度达标强制合并）。**这是课程"Skill 泛化"加分点，但需要设计决策。**

2. **D2 阻断开关的去留**
   实测：开启后 12 关里拒 8 关，最终 Skill 从 6 条掉到 2 条。建议**保持关闭**，或先实现"证据可得性豁免"（同类实例 <2 时不阻断）。

3. **实验最终口径**
   是否补跑 A（无 Skill）与 B（静态）在同一提示词版本下，凑齐三组基础实验的完整对照？目前 A/B 的数据来自旧版本（B 58.3%），与 C 组不完全同口径。

4. **报告需要哪些图**
   现有 6 张（成功率、按类型、步数、演化、成本、相对基线）。若报告要"曲线"，还需要**更新阈值 / Top-k** 的扫描实验，各需额外 2–3 组运行。

## 6. 复现命令（容器内）

```sh
# 构建任务池（首次）
docker compose run --rm -T app python scripts/build_pool.py \
  --pool-dir data/alfworld/full/json_2.1.1/train --split train --num-per-type 6 --out data/s7/pool-train-36.json
docker compose run --rm -T app python scripts/build_pool.py \
  --pool-dir data/alfworld/full/json_2.1.1/valid_unseen --split test --num-per-type 8 --out data/s7/pool-test-48.json

# 跑大容量实验（真实 API，需 .env 与 --allow-paid-api）
docker compose run --rm -T --env-from-file .env app python scripts/run_s7_experiment.py \
  --config configs/s7-full.yaml --groups C1,C2 --allow-paid-api

# 归因与出图
docker compose run --rm -T app python scripts/analyze_pipeline.py \
  --session data/s7-full/sessions/s7-c2 --logs logs/s7-full/C2
python scripts/plot_s7.py --summary logs/s7-full/summary.json --out logs/s7-full/figures
```

> 网络注意：真实调用走宿主机 Clash（`bash scripts/start_clash.sh`）。本轮出现过代理掉线导致的 25% `model_error`，**结论必须基于补跑后的数据**。

## 7. 专题文档索引

| 文档 | 内容 |
|---|---|
| [S7-EXPERIMENT-RESULT-2026-12-08](S7-EXPERIMENT-RESULT-2026-12-08.md) | 第一/二轮四组结果（含早期口径问题） |
| [S7-GATE-HARM-ANALYSIS-2026-12-08](S7-GATE-HARM-ANALYSIS-2026-12-08.md) | 门控负面效果的四层取证与机制 |
| [S7-GATE-FIX-PLAN-2026-12-08](S7-GATE-FIX-PLAN-2026-12-08.md) | 修改方案（P0/P1 + 2×2 消融矩阵） |
| [S7-GATE-FIX-SMALL-VALIDATION-2026-12-08](S7-GATE-FIX-SMALL-VALIDATION-2026-12-08.md) | 小样本验证（含早期过度拦截） |
| [S7-V7-PROMPT-VALIDATION-2026-12-08](S7-V7-PROMPT-VALIDATION-2026-12-08.md) | 写作契约验证 |
| [S7-V7-RERUN-ATTRIBUTION-2026-12-08](S7-V7-RERUN-ATTRIBUTION-2026-12-08.md) | 逐段归因（阻断开打掉 2/3 学习能力） |
| [S7-AGGREGATION-2026-12-08](S7-AGGREGATION-2026-12-08.md) | 证据聚合（D2 29%→58%） |
| [S7-FULL-SCALE-2026-12-10](S7-FULL-SCALE-2026-12-10.md) | **大容量最终对比（p=1.0）** |

## 8. 代码改动边界（审查要点）

- 新增模块：`taskpool`（有契约文档 + 边界测试）、`alfworld_pool`、`experiment`。
- 唯一改动的既有文件：`alfworld_env.py`（新增可选 `trial` / `dataset_split` 参数，**默认行为不变**，S3/S4 冒烟已回归）。
- S6 机制改动全部**藏在配置开关后面、默认关闭**：`blocking_dimensions`、`forbid_instance_commands`、`l2_pass_threshold`。
- 提示词升级：生成器 v1 → v9、Reviewer v1 → v2（均为 Schema/风格合规性修复，未改 L0/L1/L2 判据与预算上限；详见 [D031](../DECISIONS.md)）。
- 容器内 **338 项测试通过**；`main` 未被改动。
