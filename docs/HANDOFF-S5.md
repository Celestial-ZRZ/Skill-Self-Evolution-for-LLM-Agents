# S5 交接单：Experience、静态 Skill 与检索

> 交接对象：S6 主负责人李子坤；也给 S7 实验负责人。
> 本文件只描述**已实现并可调用**的东西；未完成项单独列在第 6 节。

## 1. 分支与状态

- 分支：`feat/s5-static-skill`（从 `main@bdf8bf6` 创建）。
- 状态：`In Review`（TASK 003），PR #1，**技术审查需修改 R1–R8，未批准合并**。审查提交 `7d771af`；详见 [审查记录](reviews/S5-2026-11-09.md)。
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
| `skillevo.evidence` | service | `build_summary` / `export_evidence` 汇总运行、Experience 和快照；归档一致性问题待修复 |

依赖方向：`core ← infra ← domains ← service`，`tests/test_boundaries.py` 会拒绝反向依赖。

## 3. 给 S6 的接入点（已预留，未实现演化）

- `Skill.status` 已支持 `candidate / probation / active / retired`，S5 只产出 `active`；S6 可直接写入新状态，不需要改 Schema。
- `Skill.version` 为 `int >= 1`；同 `skill_id` 多版本目前**不能共存于同一快照**（快照是"某时刻的版本集合"）。S6 需要独立版本历史及新快照目录；`overwrite=True` 只用于重建人工种子，不得覆盖已参与实验的历史快照。
- `Skill.source_experience_ids` 已存在且可为空；S6 自动候选应填真实 Experience ID。
- 检索与注入只依赖 `SkillSnapshot`。当前 Retriever **不按 status 过滤**，S6 普通任务必须传入 Active 集合，候选验证应隔离处理。
- `render_context` 固定返回 `mode=static_skill`。S6 调用层应从已校验文本及来源构造 `InjectedContext(mode="dynamic_skill", ...)`，复用 `run_logged_task`；直接调用 `run_static_task` 仍会记录成静态模式。
- 评测隔离：`load_snapshot` 返回冻结对象，`run_static_task` 运行前后校验 `digest` 不变。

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
loop = AgentLoop(env, MockClient(), max_steps=settings.max_steps)   # env 由调用方按 S4 方式构造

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

实测结果（失败案例，Mock 策略）：`run_id=5b961e30-b549-4f33-8459-c70fcf00d85a`，`mode=static_skill`，快照 `seed-v1`，注入 3 条技能，4 步后 `step_limit`。

实测结果（成功案例，oracle 回放，仅用于证明流水线可产出成功记录）：

```sh
python scripts/run_static_skill.py --script configs/s5-static-success-demo.json
```

`run_id=73c48498-8d73-4994-aadc-4b0ce51cb842`，`success=true`、`termination_reason=success`、4 步、`policy=scripted-oracle`。**不得作为模型能力或 Skill 贡献的证据。**

日志在 `logs/s5/static/`（被 `.gitignore` 忽略，提交课程材料时需单独打包）。

上述为原开发运行记录。本次审查另复跑 Mock `ff7b8c92-64b5-44fc-b015-cc58b27d505d` 与 oracle `ad8b1717-139f-4e86-b11a-22a5212329cf`，分别限步/成功；日志在 `logs/s5-review/`。当前 CLI 存在 S5 max_steps/experiment_id 被 task-config 覆盖的问题，见审查 R4；在修复前不能假定仅修改 S5 配置就改变了实际运行预算。

生成可交付证据包（只读，含 summary/runs/cases/experiences/快照清单）：

```sh
python -m skillevo.evidence --logs logs/s4 --logs logs/s5/static   --experiences data/s5/experiences/experiences.jsonl   --snapshot skills/seed-v1 --output artifacts/s5-evidence
```

原开发记录：4 次运行、成功 1、失败 3、3 条 Experience、`splits=["train"]`、`uses_test_split=false`。旧证据未在本审查工作区提供；本次复跑的独立包为 `artifacts/s5-review/current-evidence/`（2 次运行、2 条 Experience）。归档边界校验尚有 R1/R2/R7，不能只看摘要就断言来源完整或无测试集数据。

自检命令（不需要 ALFWorld、不需要网络）：

```sh
python -m skillevo.static_skill --config configs/s5-static.yaml --check
python -m skillevo.static_skill --config configs/s5-static.yaml \
  --preview "Put a clean mug in the cabinet." --task-type pick_clean_then_place_in_recep
```

## 5. 种子快照说明（重要）

- 位置：`skills/seed-v1/`（`manifest.json` + `skills.jsonl`），由 `scripts/build_seed_snapshot.py` 生成，`overwrite=True` 重建。
- 内容：5 条人工整理的 ALFWorld 通用原则（定位、拿取、放置、状态改变、双物体）。
- `snapshot_id=seed-v1`，`digest` 记录在清单中；加载时校验，手改 `skills.jsonl` 会被拒绝。
- **不是自动演化产物**，报告中必须如实标注为"人工预构建种子库"。

## 6. 未完成 / 已知限制

**合并前必须处理**：[审查记录](reviews/S5-2026-11-09.md) R1–R8，包括经验追加损坏、快照/注入一致性、证据来源/重复/残留、CLI 参数及故障退出码。已有测试通过不覆盖这些边界。

1. **Top-k 正式值未定**：默认 3 仅用于调试，S7 在验证集上确定。
2. **静态模式成功率未统计**：S5 只有 1 个 train 关卡、3 次运行（2 Mock + 1 oracle），不构成统计；正式三组实验归 S7。
3. **无向量检索**：只实现关键词 baseline，`sentence-transformers`/FAISS 未引入，留作 S7 可选对比。
4. **真实模型未在静态模式验证**：执行入口支持 `--allow-paid-api`，但 S5 只跑了 Mock；真实调用需负责人批准预算。
5. **现有执行入口只跑单个关卡**：批量任务、重复次数与统计脚本留给 S7。

S6 已确认先 Mock、真实预算另批；需要的最小多任务学习/门控编排属于 TASK 004，S7 再做正式批量统计。任务池、生命周期规则和预算方案见 [S6 讨论稿](reviews/S6-PLANNING-2026-11-09.md)，不以该稿替代正式批准。

## 7. 测试

```sh
# 容器内全量回归（Linux，2026-11-09 独立复跑：Ran 108 tests, OK）
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T \
  app python -m unittest discover -s tests

# 宿主机可跑的部分（无 ALFWorld；日志测试会跳过）
PYTHONPATH=src python -m unittest tests.test_s5_experience tests.test_s5_skill_store \
  tests.test_s5_retrieval tests.test_s5_static_loop tests.test_module_api tests.test_boundaries
```
