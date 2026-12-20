# S7 Top-k 对比实验结果（无质量门控）

2026-12-20 · `s7-topk-v1`（验证 `s7-topk-v1-pilot` + 正式 `s7-topk-v1-main`） · [预注册计划](S7-TOPK-V1-PLAN-2026-12-19.md) · [验证门槛](../../logs/s7-topk-v1-pilot/topk/validation_gate.md) · [正式统计报告](../../logs/s7-topk-v1-main/topk_report.md)

**K=3 的成功率最高，成功 41/60（68.3%）。K=1 为 32/60（53.3%），主比较 K=1 vs K=5（38/60，63.3%）在 6 个不一致对上全部由 K=5 获胜（双侧精确 McNemar p = 0.0312）。K=3 与 K=5 无显著差异（p = 0.375）。** 本轮 K 从 1 增到 3 时成功数增幅最大。K 从 3 增到 5 时，首步输入和累计 Token 均只小幅增加。

本轮为单轮 60 关评估，冻结快照只有 5 条 active Skill，测试池来自官方 `train` 的项目独立采集关卡，不能作为官方 `valid_unseen` 成绩。

## 1. 组别与冻结条件

| 组别 | 正式评估（60 关） | 说明 |
|---|---|---|
| A 无 Skill | 同时提供 | 无注入基线 |
| B 静态 | 同时提供 | `skills/seed-v1`，K=3 |
| C-K1 | 同时提供 | 验证阶段冻结的动态快照，K=1 |
| C-K3 | 同时提供 | 同一快照，K=3 |
| C-K5 | 同时提供 | 同一快照，K=5 |

- 代码固定为 `8931400`（分支 `feat/s7-topk-no-gate`，未改运行器、门控或 Agent 算法）。配置由 `configs/s7-topk-v1-pilot.example.yaml`、`configs/s7-topk-v1-main.example.yaml` 复制到本地忽略目录后执行，未修改示例文件。
- 模型与参数：`deepseek-flash`、thinking disabled、temperature 0、`max_steps=20`、环境种子 7、动作提示 `s4-actions-json-v1`、生成器 `s6-proposal-json-v9`。动态学习为 `gate_mode=naive`（无 L1/L2/质量修订，Reviewer 为 Mock，`quality_revisions=0`）；评估阶段只读冻结快照。
- 数据：学习池 `data/s7/pool-train-course-48.json`（官方 `train` 48 关，六类各 8）。验证池 `data/s7/pool-topk-v1-validation-12.json`（`train` 12 关，六类各 2）；正式测试池 `data/s7/pool-topk-v1-test-60.json`（`train` 60 关，六类各 10）。两份清单 SHA-256 与计划一致（`aa8cbff…`、`51d9949…`），与学习池房间互斥，并排除全部历史 `data/s7/pool-*.json`、同模板与相同游戏文件哈希及烟测关卡。验证集仅用于门槛检查。
- 验证阶段学习（48 关，从 `seed-v1` 新开会话）：UPDATED 21（全部 REVISE）、UNCHANGED 16、REJECTED 4（L0）、UPDATE_ERROR 7（提案生成两次尝试失败，保留原终局）。冻结快照 `logs/s7-topk-v1-pilot/C1/snapshot`，snapshot_id `s6-cc3bd4920d0c642d640e2b68ce2deff563827c75d2ef19923cf650025bcceb16`，5 条 active Skill：`alfworld-locate-object` v13、`alfworld-place-object` v4、`alfworld-take-object` v1、`alfworld-transform-object` v3、`alfworld-two-objects` v5。正式阶段只读复用该快照，未重新学习、未重新读取 Active。

### 选关复核与并行实验边界

按预注册时的主线 `b69b696` 固定[排除清单](../../configs/s7-topk-v1-history.json)，共 13 个历史任务池和 S3 冒烟配置。后加入的清单不参与回溯选关。没有本地 ALFWorld 文件时只检查清单、trial、模板和房间，游戏文件哈希检查需要本地数据。

与并行门控扩样 `502dc35` 有 10 个相同模板，其中 4 个是同一 trial。[逐关记录](S7-TOPK-V1-OVERLAP.tsv)使用清单中从 1 开始的关卡编号。正式第 60 关与扩样评估第 37 关相同，第 39 关与 R1 学习第 32 关相同。验证第 4、12 关分别与 R2 学习第 23、16 关相同。轮内学习与评估房间互斥，结果按实验分别报告，避免将复用关卡计为独立样本。

## 2. 验证阶段与门槛（12 关，正式运行前）

- 门槛结果：**PASS**。K=5 实际注入条数多于 K=1 的任务 **12/12**（门槛 ≥ 9）；K=5/K=1 逐关 Skill 文本字符数比值中位数 **4.94**（门槛 ≥ 1.5，范围 1.33–6.05）。K=1 每关注入 1 条；K=5 每关注入 3–4 条。
- 验证评估 12 关：K=1、K=3（基线）、K=5 均为 7/12 成功，逐关成败完全一致（success 7、step_limit 3、invalid_action 2）；平均注入条数 K=1 为 1.00、K=5 为 3.67。12 关只用于运行性/注入/预算验证，不据此判断成功率。
- 明细见 [validation_gate.md](../../logs/s7-topk-v1-pilot/topk/validation_gate.md)。

## 3. 正式首次评估结果（60 关，`won=true`）

每组分母固定为 60。终止原因括号内依次为 success / step_limit / invalid_action；各组技术故障（model_error、environment_error、interrupted）均为 0。

| 组 | 成功 | 成功率 | 平均步数 | 终止原因 | 平均注入条数 | 平均 Skill 字符 | 首步输入 Token 均值 / 中位 | 每关累计 Token 均值 / 中位 |
|---|---:|---:|---:|---|---:|---:|---:|---:|
| A 无 Skill | 24/60 | 40.0% | 13.10 | 24 / 24 / 12 | 0.00 | – | 630.3 / 589.5 | 11,319 / 9,926 |
| B 静态 seed-v1，K=3 | 33/60 | 55.0% | 12.82 | 33 / 23 / 4 | 3.00 | 1,626 | 982.0 / 939.0 | 15,485 / 12,013 |
| C-K1 | 32/60 | 53.3% | 12.40 | 32 / 18 / 10 | 1.00 | 2,394 | 1,137.6 / 1,106.5 | 16,914 / 12,890 |
| C-K3 | 41/60 | **68.3%** | 11.13 | 41 / 14 / 5 | 3.00 | 9,721 | 2,539.0 / 2,576.0 | 30,462 / 23,991 |
| C-K5 | 38/60 | 63.3% | 11.08 | 38 / 14 / 8 | 3.67 | 10,026 | 2,605.7 / 2,676.0 | 30,936 / 25,876 |

指标口径：Skill 文本字符数为 `render_context` 渲染后的注入文本长度（无命中记 0）；首步输入 Token 取第 0 步响应 `usage.input_tokens`；每关累计 Token 为该关全部动作请求输入+输出 Token 之和。

| 每类 10 关 | A | B | C-K1 | C-K3 | C-K5 |
|---|---:|---:|---:|---:|---:|
| look_at_obj_in_light | 3 | 5 | 5 | 5 | 5 |
| pick_and_place_simple | 6 | 7 | 6 | 8 | 8 |
| pick_clean_then_place_in_recep | 6 | 8 | 6 | 9 | 7 |
| pick_cool_then_place_in_recep | 3 | 5 | 6 | 6 | 7 |
| pick_heat_then_place_in_recep | 3 | 3 | 3 | 7 | 5 |
| pick_two_obj_and_place | 3 | 5 | 6 | 6 | 6 |

## 4. 配对比较（同一批 60 关，双侧精确 McNemar）

| 比较 | 共同任务 | 都成功 | 仅左成功 | 仅右成功 | 都失败 | 不一致对 | p |
|---|---:|---:|---:|---:|---:|---:|---:|
| **C-K1 vs C-K5（主比较）** | 60 | 32 | 0 | 6 | 22 | 6 | **0.0312** |
| C-K1 vs C-K3 | 60 | 31 | 1 | 10 | 18 | 11 | 0.0117 |
| C-K3 vs C-K5 | 60 | 37 | 4 | 1 | 18 | 5 | 0.3750 |
| A vs C-K1 | 60 | 21 | 3 | 11 | 25 | 14 | 0.0574 |
| A vs C-K5 | 60 | 23 | 1 | 15 | 21 | 16 | 0.0005 |
| A vs B | 60 | 21 | 3 | 12 | 24 | 15 | 0.0352 |
| B vs C-K1 | 60 | 25 | 8 | 7 | 20 | 15 | 1.0000 |
| B vs C-K5 | 60 | 30 | 3 | 8 | 19 | 11 | 0.2266 |

## 5. 分析

- **本轮 K=3 和 K=5 的首评成功数均高于 K=1。** 仅注入 1 条 Skill 时成功率 53.3%；K=3 为 68.3%（+15.0 个百分点，p=0.0117），K=5 为 63.3%（+10.0 个百分点，p=0.0312，6 个不一致对全部由 K=5 获胜）。这些差异仅适用于本轮任务与冻结库。除预注册的 K=1 与 K=5 主比较外，其余比较均为探索性分析，未校正多重比较。
- **K=3 的观测成功率最高，现有证据不足以确定最优 K。** K=3 41/60 对 K=5 38/60（−5.0 个百分点，p=0.375，不显著）；分类型看差额集中在清洗（9/10→7/10）与加热（7/10→5/10），双物体放置持平。冻结快照只有 5 条 Skill，单任务实际可命中 3–4 条，K=5 平均只注入 3.67 条（K=3 为 3.00 条）。
- **本轮 K=3 到 K=5 的上下文开销增幅较小。** K=1 平均注入 1 条、2,394 字符、首步 1,138 Token、每关累计 16,914 Token；K=3 为 3 条、9,721 字符、2,539 Token、30,462 Token（每关累计约为 K=1 的 1.8 倍）；K=5 为 3.67 条、10,026 字符、2,606 Token、30,936 Token（相对 K=3 仅 +1.6%）。K=1 最省上下文，但成功率低 10–15 个百分点。
- **与静态和无 Skill 的关系。** 动态学习快照 K=3（41/60）高于静态 seed-v1 K=3（33/60）与无 Skill（24/60）；A vs C-K5、A vs B 显著（p=0.0005、0.0352），A vs C-K1 未达 0.05（p=0.0574）。学习后的 Skill 文本明显变长（K=3 时 9,721 字符 vs seed 1,626 字符），相同 K 下动态快照的上下文成本约为静态种子的 2 倍。
- **验证集与正式集对比。** 验证 12 关在 K=1/3/5 下逐关成败完全一致（均 7/12），而正式 60 关出现显著差异，说明 12 关只适合检查注入与运行性，不足以判断成功率。

## 6. 请求量与费用

| 阶段 | 请求 | 错误 | 实际输入 / 输出 Token | 实际费用估算 | 预留费用 / 上限 |
|---|---:|---:|---:|---:|---:|
| 验证 `s7-topk-v1-pilot` | 1,040（action 976、generator 64） | 0 | 5,094,249 / 171,979 | USD 1.73（约 ¥5.78 谷时价） | $26.62 / $70；87,587,072 / 180,000,000 预留 Token |
| 正式 `s7-topk-v1-main` | 3,632（全部为 action） | 0 | 6,270,921 / 36,003 | USD 1.92（约 ¥6.41 谷时价） | $55.04 / $120；182,064,896 / 350,000,000 预留 Token |
| **合计** | **4,672** | **0** | **11,365,170 / 207,982** | **USD 3.65（约 ¥12.2）** | — |

- 正式阶段用时 69.2 分钟；无预算暂停、无未知用量记录。验证阶段使用独立预留账本，正式阶段复用验证冻结快照且不重新学习（因此正式阶段无生成/评审请求）。
- 预留费用按峰时无缓存价（输入 $0.30/M、输出 $1.20/M）计；实际费用估算按峰时 USD 价与谷时无缓存价（输入 ¥1/M、输出 ¥4/M）分别给出，实际扣款以供应商账单为准。

预留 Token 按账本逐次合计输入与输出上界。验证阶段为 87,200,000 + 387,072，正式阶段为 181,600,000 + 464,896。此前表格漏计输出预留，此更正不改变实际用量与费用估算。

## 7. 复现与核验

**离线复算。** 在当前版本的仓库根目录使用已有镜像，以下命令不发起真实模型请求。输出目录须为新路径。复算工具检查 36 条验证评估与 300 条正式评估轨迹，按任务配对，读取两阶段完整用量账本，并生成两份 Markdown 和三份 JSON。详见[分析接口](../modules/analyze_s7_topk.md)。

```sh
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python scripts/analyze_s7_topk.py --out artifacts/topk-audit
```

**原付费运行的命令记录。** 仅供核查。实际重复须另获授权，在冻结提交 `8931400a6e666bb679ac366487f9bd6df1fb0666` 的独立、无旧输出的容器工作区运行。下列变量指向两份已获授权的本地配置副本，示例 YAML 默认关闭付费。保留四条命令各自的配置和代码版本，先验证再决定是否进行正式运行。

```sh
REV=8931400a6e666bb679ac366487f9bd6df1fb0666
PILOT=artifacts/s7-topk-v1-pilot.yaml
MAIN=artifacts/s7-topk-v1-main.yaml
python scripts/run_s7_experiment.py --groups C1 --config "$PILOT" --code-revision "$REV" --allow-paid-api
python scripts/run_s7_topk.py --config "$PILOT" --from-session data/s7-topk-v1/pilot-sessions/s7-c1 --ks 1,5 --out logs/s7-topk-v1-pilot/topk --code-revision "$REV" --allow-paid-api
```

只有在独立核对验证门槛为 PASS 后，才进入本轮正式阶段。

```sh
python scripts/run_s7_experiment.py --groups A,B --config "$MAIN" --code-revision "$REV" --allow-paid-api
python scripts/run_s7_topk.py --config "$MAIN" --snapshot logs/s7-topk-v1-pilot/C1/snapshot --ks 1,3,5 --out logs/s7-topk-v1-main/topk --code-revision "$REV" --allow-paid-api
```

- 离线核验：预检测试 `tests/test_s7_topk_plan.py` 4 项通过；全量离线回归 458 项通过；两个清单 SHA-256 校验通过；验证 12 关与正式 60 关逐关 ALFWorld reset 全部通过（72/72）；付费授权闸门在配置未授权时拒绝执行。
- 逐关原始轨迹与汇总见 `logs/s7-topk-v1-pilot/`（含 `C1/snapshot`、`topk/k1`、`topk/k5`、`topk/validation_gate.md`）与 `logs/s7-topk-v1-main/`（`A/`、`B/`、`topk/k1`、`topk/k3`、`topk/k5`、`topk_report.md` 与 `topk_report.json`）；两阶段预留/用量账本分别在各自 `_runtime/s7-budget/`。验证阶段学习会话证据（`session.json`、`outcomes.jsonl`、`updates.jsonl`、`stages.jsonl`、各快照的 `manifest.json`/`skills.jsonl`/`s6_meta.json` 等）归档在 `data/s7-topk-v1/pilot-sessions/s7-c1/`。

## 8. 限制与偏离

- 无预注册偏离：验证门槛先于正式阶段记录，正式阶段未重新学习、未换关卡、未修改计划固定条件。
- 单轮、每关 1 条轨迹、60 关测试池（全部来自官方 `train` 且与学习/验证池房间互斥），结果不称官方 `valid_unseen`；未做重复试验与方差估计。
- 冻结快照只有 5 条 active Skill。K=5 有 40 关实际注入 4 条，其余 20 关与 K=3 的注入顺序和内容完全相同。单个快照和单轮测试不足以判断可重复性，更大的 Skill 库下可能得到不同结果。
- 验证阶段学习中有 7 个任务出现提案生成失败（两次尝试），保留原终局；评估阶段无技术故障、无补跑。
- 本轮运行授权仅覆盖验证与正式两阶段（`s7-topk-v1-pilot`、`s7-topk-v1-main`），不构成其他实验或后续重复运行的授权。
