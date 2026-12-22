# S5 交接单：Experience、静态 Skill 与检索

> 交接对象：S6 主负责人李子珅；也给 S7 实验负责人。
> 本文件只描述**已实现并可调用**的东西；未完成项单独列在第 6 节。

> **当前交接状态（2026-11-16，2026-11-25 更新）：S5 TASK 003 Done。** 使用者此前确认验收和 PR 合并，已核实 [PR #1](https://github.com/Celestial-ZRZ/Skill-Self-Evolution-for-LLM-Agents/pull/1) 合并提交 `0d8d50c73eea55c84af01157dc3dcdea90cb8b32` 位于 main 祖先链。S6 TASK 004 已进入 In Review（PR #3，Reviewer 赵睿哲），实施分支 `feat/s6-skill-evolution` 从 `main@39d93ae` 建立；T6.0 G1 已于 2026-11-18 通过，T6.1–T6.7 已实现，T6.8 离线材料完成且人工审查已于 2026-11-25 通过。以下内容保留 S5 交接时的接口与历史证据；139 项回归等数字不是本次重新运行的结果，当前 S6 机制以 [实施规格](S6_IMPLEMENTATION_SPEC.md) 为准。

## 1. 分支与状态（2026-11-09 历史交接时点）

- 分支：`feat/s5-static-skill`（从 `main@bdf8bf6` 创建）。
- 状态：`In Review`（TASK 003），PR #1，**负责人审核通过，待 PR 合并**。修复提交 `a81f808`、`6f7f191`、`12be531`、`bfe27af` 及复验文档 `b8a98ee` 已按使用者授权推送到功能分支；详见 [修复记录](reviews/S5-2026-11-09.md#7-后续修复记录)。
- 模块契约：`docs/modules/README.md` 及同目录七份文档；`tests/test_module_api.py` 保证文档与 `__all__` 双向一致。

## 2. 新增模块一览

| 模块 | 层 | 你该怎么用 |
|---|---|---|
| `skillevo.experience` | core | `build_experience(run)` 把 S4 `TaskRun` 变成 `Experience` |
| `skillevo.skill` | core | `Skill(...)`、`build_snapshot([...], snapshot_id=..., source=...)` |
| `skillevo.experience_store` | infra | `ExperienceStore(root).append/read_all` |
| `skillevo.skill_store` | infra | `load_snapshot(dir)` / `save_snapshot(snapshot, dir)` |
| `skillevo.retrieval` | domains | `KeywordRetriever(config).retrieve(task, snapshot)`、`render_context(hits, snapshot)` |
| `skillevo.static_skill` | service | `run_static_task(loop, task, snapshot, output_dir)`，或用 `python -m skillevo.static_skill --check/--preview` 自检 |
| `skillevo.evidence` | service | `build_summary` / `export_evidence` 核对来源事实、重复 ID 和快照关联，向新空目录完整发布一批证据 |

依赖方向：`core ← infra ← domains ← service`，`tests/test_boundaries.py` 会拒绝反向依赖。

## 3. 给 S6 的接入点（已预留，未实现演化）

- `Skill.status` 已支持 `candidate / probation / active / retired`，S5 只产出 `active`；S6 可直接写入新状态，不需要改 Schema。
- `Skill.version` 为严格 `int >= 1`，Schema 只接受 `1.0`；同 `skill_id` 多版本目前**不能共存于同一快照**（快照是"某时刻的版本集合"）。S6 需要独立版本历史及新快照目录；`overwrite=True` 只用于重建人工种子，不得覆盖已参与实验的历史快照。
- `Skill.source_experience_ids` 已存在且可为空；S6 自动候选应填真实 Experience ID。
- 检索与注入只依赖 `SkillSnapshot`。当前 Retriever **不按 status 过滤**，S6 普通任务必须传入 Active 集合，候选验证应隔离处理。
- `render_context` 固定返回 `mode=static_skill`。S6 调用层应从已校验文本及来源构造 `InjectedContext(mode="dynamic_skill", ...)`，复用 `run_logged_task`；直接调用 `run_static_task` 仍会记录成静态模式。
- 评测隔离：`load_snapshot` 返回冻结对象，`run_static_task` 运行前后校验 `digest` 不变。
- 来源完整性：自定义/缓存检索器返回的每个 `RetrievalHit.skill` 必须与快照中的对应 Skill 完全相等，不能只复用 ID；同 ID 不同版本/内容或重复命中会被拒绝。
- 经验与归档：`ExperienceStore.append` 保持单写进程约束，采用校验后整文件原子替换。证据包中的每条 Experience 必须有对应 TaskRun，事实字段一致；重复 Run/Experience ID 被拒绝，重叠的 `--logs` 输入也会报错。每次导出使用不存在或为空的目录。

## 4. 最小调用示例

```python
from pathlib import Path

from skillevo.agent import AgentLoop
from skillevo.contracts import TaskSpec
from skillevo.llm import MockClient
from skillevo.skill_store import load_snapshot
from skillevo.static_skill import load_settings, run_static_task

settings = load_settings(Path("configs/s5-static.yaml"))
snapshot = load_snapshot(settings.snapshot_dir)
loop = AgentLoop(
    env, MockClient(), max_steps=settings.max_steps, experiment_id=settings.experiment_id,
)   # env 由调用方按 S4 方式构造

task = TaskSpec(
    task_id="alfworld:train/...",
    task_text="put a clean mug in the cabinet",
    environment="alfworld-text",
    dataset_split="train",
    task_type="pick_clean_then_place_in_recep",
)
run = run_static_task(loop, task, snapshot, settings.output_dir, config=settings.retrieval)
print(run.execution.mode, run.execution.skill_snapshot_id, run.execution.injected_skill_ids)
```

真实关卡执行（容器内，默认 Mock）：

```sh
python scripts/run_static_skill.py   --config configs/s5-static.yaml   --task-config configs/s4-baseline.yaml
```

**配置优先级**：预算 `max_steps`、实验标识 `experiment_id` 为 CLI > S5 配置；任务配置只提供关卡、模型、seed 等信息。默认 S5 预算为 **20 步**；S4 示例里的 `max_steps: 4` 不再覆盖它。经批准运行真实模型前，应通过 S5 配置或 `--max-steps` 明确预算。`--experiment-id` 可覆盖分组，`--code-revision <Git Hash>` 可写入代码版本。

退出码：0 表示正常完成，可能限步或未取胜；1 表示有日志的模型/环境/清理故障；2 表示配置/输入输出错误。任务是否成功读取 `success`，不能只看退出码。

实测结果（成功案例，oracle 回放，仅用于证明流水线可产出成功记录）：

```sh
python scripts/run_static_skill.py --script configs/s5-static-success-demo.json --max-steps 4
```

修复后使用 `code_revision=bfe27af` 独立复验，均为 `mode=static_skill`、`seed-v1`、注入 3 条技能：

| 配置 / 策略 | run_id | 实际结果 |
|---|---|---|
| 默认 S5 / Mock | `81e207c7-1a6d-43f4-afe9-a2579876884a` | 20 步，`step_limit` |
| 一步 S5 配置 / Mock | `ff6571dd-98f9-47b6-85f1-164c52a3bdbb` | 1 步，`step_limit` |
| CLI 四步 / oracle | `63f600b5-4aa3-45c7-9324-e640894b1918` | 4 步，`success=true` |

日志在 `logs/s5-fixes/`，完整复现命令见 [审查记录第 7 节](reviews/S5-2026-11-09.md#7-后续修复记录)。原开发与初审日志保留独立历史记录。**oracle 仅证明流水线，不能作为模型能力或 Skill 贡献的证据。**

生成可交付证据包（只读，含 summary/runs/cases/experiences/快照清单）：

```sh
python -m skillevo.evidence \
  --logs logs/s5-fixes/default --logs logs/s5-fixes/one-step --logs logs/s5-fixes/oracle \
  --experiences artifacts/s5-fixes/experiences.jsonl \
  --snapshot skills/seed-v1 --output artifacts/s5-fixes/evidence
```

以上命令要求先有对应日志及使用 `build_experience` / `write_experiences` 生成的经验文件；这些产物被 Git 忽略，需随交接单独提供。此目录本次已生成，再次导出请换新输出目录。

本次修复验证包：3 次运行、成功 1、限步 2、3 条 Experience、`splits=["train"]`、`uses_test_split=false`；已独立核对完整 Run 与原日志相等、Experience 来源事实及快照版本清单。历史包 `artifacts/s5-review/current-evidence/` 为初审的 2 次运行；原开发包 `artifacts/s5-evidence/` 未在当前工作区提供，未冒充核验。

自检命令（不需要 ALFWorld、不需要网络）：

```sh
python -m skillevo.static_skill --config configs/s5-static.yaml --check
python -m skillevo.static_skill --config configs/s5-static.yaml \
  --preview "Put a clean mug in the cabinet." --task-type pick_clean_then_place_in_recep
```

## 5. 种子快照说明（重要）

- 位置：`skills/seed-v1/`（`manifest.json` + `skills.jsonl`），由 `scripts/build_seed_snapshot.py` 生成，`overwrite=True` 重建。
- 内容：5 条人工整理的 ALFWorld 通用原则（定位、拿取、放置、状态改变、双物体）。
- `snapshot_id=seed-v1`，加载时核对 Schema、ID/版本集合和 digest；手改单条内容或版本清单均会被拒绝。本次运行前后摘要保持 `24fecadc20a1d7282c530cffd8b90bf0cf90144a8f67765ff84a5d9e6997fc34`。
- **不是自动演化产物**，报告中必须如实标注为"人工预构建种子库"。

## 6. 未完成 / 已知限制

R1–R8 均已修复并补入正式回归，未发现这些条目的剩余未修复项；使用者已确认审核通过，修复已推送。GitHub PR 的实际批准/合并操作由使用者完成，合并前保持 In Review。

1. **Top-k 正式值未定**：默认 3 仅用于调试，S7 在验证集上确定。
2. **静态模式成功率未统计**：当前验证仍只覆盖 1 个 train 关卡，本次修复复验 3 次（2 Mock + 1 oracle），不构成跨任务统计；正式三组实验归 S7。
3. **无向量检索**：只实现关键词 baseline，`sentence-transformers`/FAISS 未引入，留作 S7 可选对比。
4. **真实模型未在静态模式验证**：执行入口支持 `--allow-paid-api`，但 S5 只跑了 Mock；真实调用需负责人批准预算。
5. **现有执行入口只跑单个关卡**：批量任务、重复次数与统计脚本留给 S7。

S6 已确认先 Mock、真实预算另批；需要的最小多任务学习/门控编排属于 TASK 004，S7 再做正式批量统计。任务池、生命周期规则和预算方案见 [S6 讨论稿](reviews/S6-PLANNING-2026-11-09.md)，不以该稿替代正式批准。

## 7. 测试

```sh
# 容器内全量回归（Linux，2026-11-09 修复后：Ran 139 tests, OK，无跳过）
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T \
  app python -m unittest discover -s tests

# R1–R8 审查场景：8/8 通过，失败或跳过返回非零
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T \
  app python docs/reviews/reproduce_s5_review.py

# 宿主机可跑的部分（无 ALFWorld；日志测试会跳过）
PYTHONPATH=src python -m unittest tests.test_s5_experience tests.test_s5_skill_store \
  tests.test_s5_retrieval tests.test_s5_static_loop tests.test_module_api tests.test_boundaries
```
