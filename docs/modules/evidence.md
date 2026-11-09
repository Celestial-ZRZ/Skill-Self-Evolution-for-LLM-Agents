# skillevo.evidence

## 1. 职责

把一次或多次实验的 `TaskRun`、`Experience` 与 `SkillSnapshot` 汇总成一个**只读、可交付**的证据包，用于课程提交、同伴审查与 S7 统计的基础输入。

- 不修改原始日志，不访问网络，不写密钥。
- 输出字段固定、排序稳定，同一输入可复现。
- 不计算"Skill 贡献"或统计显著性，只做事实汇总；`uses_test_split` 用于显式暴露数据泄漏风险。
- 汇总前拒绝重复 Run / Experience ID，核对每条 Experience 的来源 Run 及 task_id、split、task_type、结果、步数、来源 Schema。提供快照时，所有注入模式 Run 的快照 ID/注入 ID 必须与之对应。
- 导出目标必须不存在或为空。先在临时目录写完一整批再发布，禁止覆盖非空输出目录，避免残留旧材料；写入或发布失败清理本次临时文件，保留已有证据包。

## 2. 数据结构

证据包目录（默认 `artifacts/s5-evidence/`）：

```text
summary.json            EvidenceSummary，机器可读
runs.jsonl              每条 TaskRun 一行（与原始日志字段一致）
cases.json              典型成功 / 失败案例（各一条，含动作序列）
experiences.jsonl       Experience（提供时生成）
snapshot/manifest.json  快照标识、版本清单、digest（提供时生成）
README.md               使用说明与限制声明
```

`EvidenceSummary`（`frozen=True`）：

| 字段 | 类型 | 含义 |
|---|---|---|
| `schema_version` | `str` | 证据包格式版本，当前 `"1.0"` |
| `generated_at` | `datetime`（UTC） | 生成时间 |
| `total_runs` / `successes` / `failures` | `int` | 运行数与成功/失败数 |
| `by_mode` | `dict[str, int]` | 按 `execution.mode` 计数，键名排序 |
| `by_termination` | `dict[str, int]` | 按终止原因计数，键名排序 |
| `splits` | `tuple[str, ...]` | 出现过的数据划分，排序去重 |
| `uses_test_split` | `bool` | 是否包含 `test` 结果；只能用于冻结配置下最终评估，不能反哺学习或调参 |
| `run_ids` | `tuple[str, ...]` | 全部运行 ID，排序 |
| `experience_count` | `int` | 纳入的 Experience 数 |
| `snapshot_id` / `snapshot_digest` | `str \| None` | 快照标识与内容摘要 |

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `EvidenceSummary` | 证据包摘要模型 | `**fields` | `EvidenceSummary` | `pydantic.ValidationError` |
| `build_summary` | 校验来源并计算摘要（纯函数） | `runs: Iterable[TaskRun]`；`experiences: Iterable[Experience] = ()`；`snapshot: SkillSnapshot \| None = None`；`generated_at: datetime \| None = None` | `EvidenceSummary` | `TypeError`（对象类型错误）；`ValueError`（重复 ID、缺少来源或事实/快照不一致） |
| `export_evidence` | 向新目录完整发布证据包 | `output_dir: Path`；`runs: Iterable[TaskRun]`；`experiences: Iterable[Experience] = ()`；`snapshot: SkillSnapshot \| None = None`；`generated_at: datetime \| None = None` | `Path` | `TypeError` / `ValueError`（输入校验）；`FileExistsError`（目标非空、为文件或符号链接）；`OSError`（写盘/发布失败） |
| `main` | CLI：从日志/经验/快照生成证据包 | `argv: list[str] \| None = None` | `int`（0 成功，2 输入或输出错误） | 捕获 `OSError`/`TypeError`/`ValueError`/`RuntimeError` |

CLI 默认值：`--logs logs/s5/static`（可重复）、`--experiences data/s5/experiences/experiences.jsonl`、`--snapshot skills/seed-v1`、`--output artifacts/s5-evidence`。

省略经验/快照参数且默认路径不存在时可不纳入；显式指定的路径缺失会报错。重复 `--logs` 不得覆盖同一 Run；经验文件内的每条记录都必须能在传入日志中找到来源。每次导出选择新的 `--output`，重跑同一非空目录会拒绝。包含多个不同快照的运行应分批提供对应快照。

## 4. 最小可运行示例

```sh
# 容器内或宿主机（日志读取不需要 Linux 文件锁）
python -m skillevo.evidence \
  --logs logs/s4 --logs logs/s5/static \
  --experiences data/s5/experiences/experiences.jsonl \
  --snapshot skills/seed-v1 \
  --output artifacts/s5-evidence
```

```python
from pathlib import Path

from skillevo.evidence import build_summary, export_evidence
from skillevo.runlog import read_task_runs

runs = list(read_task_runs(Path("logs/s5/static")))
summary = build_summary(runs)
print(summary.total_runs, summary.successes, summary.by_mode, summary.uses_test_split)
export_evidence(Path("artifacts/s5-evidence"), runs)
```
