# skillevo.static_skill

## 1. 职责

静态 Skill 模式的服务入口：读取配置、加载冻结快照、检索并注入上下文、调用 S4 `run_logged_task` 产出 `TaskRun`。

- 本模块只做"组装与调用"，不实现 Agent 循环、不实现环境适配、不修改 Skill 快照。
- 提供零依赖自检命令（`--check` / `--preview`），无需 ALFWorld 或 Docker 即可核对快照与检索结果。
- 不自动演化：整个运行期快照只读，符合课程"静态 Skill 组测试期间不允许更新库"的定义。

## 2. 数据结构

`StaticSkillSettings`（`frozen=True`）：

| 字段 | 类型 | 默认 | 含义 |
|---|---|---|---|
| `experiment_id` | `str` | `"s5-static"` | 写入 `TaskRun.experiment_id` |
| `snapshot_dir` | `Path` | 必需 | 冻结快照目录（含 `manifest.json`、`skills.jsonl`） |
| `output_dir` | `Path` | `"logs/s5/static"` | `run_logged_task` 的日志根目录 |
| `max_steps` | `int` | `20` | 单任务步数上限，`>= 1` |
| `retrieval` | `RetrievalConfig` | 默认配置 | Top-k、权重、兜底文本 |

配置 YAML（`configs/s5-static.yaml`）与 S4 配置风格一致，只含相对仓库根目录的路径：

```yaml
experiment_id: s5-static
snapshot_dir: skills/seed-v1
output_dir: logs/s5/static
max_steps: 20
retrieval:
  top_k: 3
  min_score: 0.0
```

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `StaticSkillSettings` | 静态模式配置模型 | `**fields` | `StaticSkillSettings` | `pydantic.ValidationError` |
| `load_settings` | 读取 YAML 配置 | `path: Path` | `StaticSkillSettings` | `FileNotFoundError`；`ValueError`（YAML 非法/顶层不是映射）；`pydantic.ValidationError`（字段非法） |
| `run_static_task` | 检索 + 注入 + 执行一次任务 | `loop: AgentLoop`；`task: TaskSpec`；`snapshot: SkillSnapshot`；`output_dir: Path`；`retriever: KeywordRetriever \| None = None`；`config: RetrievalConfig \| None = None`；`log: bool = True` | `TaskRun` | 快照为空时 `ValueError`；其余异常与 S4 `run_logged_task` 一致 |
| `main` | CLI：`--config` 加载配置；`--check` 输出快照信息；`--preview TEXT` 输出检索预览 | `argv: list[str] \| None = None` | `int`（0 成功，2 参数/配置错误） | 捕获 `FileNotFoundError`/`ValueError` 并打印结构化错误 |

`run_static_task` 的行为约定：

- 用 `task.task_type` 参与检索；`task` 的 `dataset_split` 原样保留，不做改写。
- 命中非空时注入技能块；零命中时注入 `RetrievalConfig.fallback_text`，使该 run 仍记为 `mode=static_skill`、`skill_ids=()`，便于 S7 按组统计。
- 检索与注入只读取 `snapshot`；运行前后 `snapshot.digest` 必须不变。
- 日志与 `TaskRun` 完全交给 S4 `run_logged_task`，本模块不另写文件；`log=False` 仅供不落盘的冒烟测试，正式运行保持默认 `True`。

## 4. 最小可运行示例

```python
from pathlib import Path

from skillevo.agent import AgentLoop
from skillevo.contracts import TaskSpec
from skillevo.llm import MockClient
from skillevo.skill_store import load_snapshot
from skillevo.static_skill import StaticSkillSettings, load_settings, run_static_task

settings = load_settings(Path("configs/s5-static.yaml"))
snapshot = load_snapshot(settings.snapshot_dir)

task = TaskSpec(
    task_id="alfworld:train/sample/1",
    task_text="Put a clean mug on the desk.",
    environment="alfworld-text",
    dataset_split="train",
    task_type="pick_clean_then_place_in_recep",
)
# loop 由调用方按 S4 方式构造，静态模块不负责环境/模型生命周期
run = run_static_task(loop, task, snapshot, settings.output_dir, config=settings.retrieval)
print(run.execution.mode, run.execution.skill_snapshot_id, run.execution.injected_skill_ids)
```

真实关卡执行（容器内；默认 Mock，`--allow-paid-api` 才允许真实模型）：

```sh
python scripts/run_static_skill.py --config configs/s5-static.yaml --task-config configs/s4-baseline.yaml
```

执行入口的参数归属：

- `max_steps` / `experiment_id`：命令行 `--max-steps` / `--experiment-id` 优先，否则读取 S5 配置。默认共享 S5 配置为 20 步、`s5-static`。任务配置中旧的同名字段不参与覆盖。
- `--task-config` 只提供环境配置、目标文本、seed、模型及可选环境版本；`--seed` 可显式覆盖为 0。`--output-dir` 覆盖 S5 日志目录，`--code-revision` 接受 Git Hash 并写入 TaskRun。
- 用 S4 DeepSeek 示例作为任务/模型配置时，其 `max_steps` 不再控制 S5 预算；真实调用获批后仍须明确配置 S5 的步数上限或传 `--max-steps`。
- 正常成功、限步或环境确认未取胜返回 0，成功与否看 `success`。已记录的模型、动作、环境及清理错误返回 1；配置或日志 IO 错误返回 2。输出包含实际预算、实验标识、结构化 `error` / `cleanup_error` 和日志路径；不回显原始配置异常值。
- 环境正常清理由 S4 AgentLoop 负责，清理失败保留在 TaskRun；入口不会再次关闭而掩盖已落盘的故障。付费模型仍必须显式 `--allow-paid-api`。

自检（无需 ALFWorld / 网络）：

```sh
python -m skillevo.static_skill --config configs/s5-static.yaml --check
python -m skillevo.static_skill --config configs/s5-static.yaml \
  --preview "Put a clean mug on the desk." --task-type pick_clean_then_place_in_recep
```
