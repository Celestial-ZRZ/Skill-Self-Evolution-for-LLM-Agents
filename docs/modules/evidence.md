# skillevo.evidence

## 1. 职责

把一次或多次实验的 `TaskRun`、`Experience` 与 `SkillSnapshot` 汇总成一个**只读、可交付**的证据包，用于课程提交、同伴审查与 S7 统计的基础输入。

- 不修改原始日志，不访问网络，不写密钥。
- 输出字段固定、排序稳定，同一输入可复现。
- 不计算"Skill 贡献"或统计显著性，只做事实汇总；`uses_test_split` 用于显式暴露数据泄漏风险。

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
| `uses_test_split` | `bool` | 是否出现 `test` 划分（泄漏警告） |
| `run_ids` | `tuple[str, ...]` | 全部运行 ID，排序 |
| `experience_count` | `int` | 纳入的 Experience 数 |
| `snapshot_id` / `snapshot_digest` | `str \| None` | 快照标识与内容摘要 |

## 3. 接口

| 名字 | 作用 | 参数 | 返回 | 异常 |
|---|---|---|---|---|
| `EvidenceSummary` | 证据包摘要模型 | `**fields` | `EvidenceSummary` | `pydantic.ValidationError` |
| `build_summary` | 从运行/经验/快照计算摘要（纯函数） | `runs: Iterable[TaskRun]`；`experiences: Iterable[Experience] = ()`；`snapshot: SkillSnapshot \| None = None`；`generated_at: datetime \| None = None` | `EvidenceSummary` | `TypeError`（`runs` 含非 `TaskRun`） |
| `export_evidence` | 写出证据包目录 | `output_dir: Path`；`runs: Iterable[TaskRun]`；`experiences: Iterable[Experience] = ()`；`snapshot: SkillSnapshot \| None = None`；`generated_at: datetime \| None = None` | `Path` | `OSError`（写盘失败） |
| `main` | CLI：从日志/经验/快照生成证据包 | `argv: list[str] \| None = None` | `int`（0 成功，2 输入错误） | 捕获 `FileNotFoundError`/`ValueError`/`RuntimeError` |

CLI 默认值：`--logs logs/s5/static`（可重复）、`--experiences data/s5/experiences/experiences.jsonl`、`--snapshot skills/seed-v1`、`--output artifacts/s5-evidence`。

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
