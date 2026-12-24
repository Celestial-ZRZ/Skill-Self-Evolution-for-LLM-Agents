"""S5 实验证据归档：把运行日志、Experience 与快照汇总成可交付的只读证据包。

公开面见 ``docs/modules/evidence.md``。不访问网络、不写密钥、不修改原始日志。
"""

# 创新点 1、7（见 reports/s8/技术创新报告.md 第 4.6 节）：
# - 创新点 1：把运行日志、Experience 与快照汇总为可追溯的只读证据包，校验来源事实与重复 ID。
# - 创新点 7：证据包整批写入后发布、拒绝覆盖，用于离线复核与复算。

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from pydantic import BaseModel, ConfigDict, Field

from skillevo.contracts import TaskRun
from skillevo.experience import EXPERIENCE_SCHEMA_VERSION, Experience
from skillevo.skill import SkillSnapshot

__all__ = ["EvidenceSummary", "build_summary", "export_evidence", "main"]

EVIDENCE_SCHEMA_VERSION = "1.0"

_README = """# S5 证据包

本目录由 `python -m skillevo.evidence` 生成，只读，可整体放入课程提交包。

| 文件 | 内容 |
|---|---|
| `summary.json` | 运行数、成功数、模式/终止原因分布、数据划分、快照标识与摘要 |
| `runs.jsonl` | 每条 `TaskRun` 一行，与原始日志字段一致（可直接用 `skillevo.runlog.read_task_runs` 读取） |
| `cases.json` | 典型成功与失败案例（各取一条，含动作序列） |
| `experiences.jsonl` | 由 `TaskRun` 派生的 `Experience`（若提供） |
| `snapshot/manifest.json` | 冻结快照的标识、版本清单与 digest（若提供） |

## 必须如实说明的限制

- 成功率只对本目录内 `runs.jsonl` 覆盖的任务成立，样本量见 `summary.json`。
- 若运行策略为 Mock 或脚本回放（oracle），成功不代表模型能力，也不代表 Skill 的因果贡献。
- 种子 Skill 若为人工整理，应标注为"预构建种子库"，不得声称是自动演化产物。
- `uses_test_split=true` 表示包含保留测试集结果，只能用于冻结配置下的最终评估，不得用于学习、调参或更新 Skill。
"""


class EvidenceSummary(BaseModel):
    """证据包的机器可读摘要。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = EVIDENCE_SCHEMA_VERSION
    generated_at: datetime
    total_runs: int = Field(ge=0)
    successes: int = Field(ge=0)
    failures: int = Field(ge=0)
    by_mode: dict[str, int] = Field(default_factory=dict)
    by_termination: dict[str, int] = Field(default_factory=dict)
    splits: tuple[str, ...] = ()
    uses_test_split: bool = False
    run_ids: tuple[str, ...] = ()
    experience_count: int = Field(default=0, ge=0)
    snapshot_id: str | None = None
    snapshot_digest: str | None = None


def build_summary(
    runs: Iterable[TaskRun],
    *,
    experiences: Iterable[Experience] = (),
    snapshot: SkillSnapshot | None = None,
    generated_at: datetime | None = None,
) -> EvidenceSummary:
    """汇总运行与经验；不读取磁盘、类别计数按键名排序以保证可复现。"""
    items = tuple(runs)
    experiences = tuple(experiences)
    if snapshot is not None and not isinstance(snapshot, SkillSnapshot):
        raise TypeError("snapshot 必须是 SkillSnapshot 或 None")
    by_id: dict[str, TaskRun] = {}
    for run in items:
        if not isinstance(run, TaskRun):
            raise TypeError(f"runs 只能包含 TaskRun，实际为 {type(run).__name__}")
        run_id = str(run.run_id)
        if run_id in by_id:
            raise ValueError(f"run_id 重复，拒绝重复统计：{run_id}")
        by_id[run_id] = run
        if snapshot is not None and run.execution.mode != "no_skill":
            ids = run.execution.injected_skill_ids
            if (run.execution.skill_snapshot_id != snapshot.snapshot_id
                    or not set(ids) <= set(snapshot.skill_ids) or len(ids) != len(set(ids))):
                raise ValueError(f"运行的快照/注入 ID 与提供的快照不符：{run_id}")

    experience_ids: set[str] = set()
    for experience in experiences:
        if not isinstance(experience, Experience):
            raise TypeError("experiences 只能包含 Experience")
        if experience.schema_version != EXPERIENCE_SCHEMA_VERSION:
            raise ValueError("Experience schema_version 不支持")
        if experience.experience_id in experience_ids:
            raise ValueError(f"experience_id 重复：{experience.experience_id}")
        experience_ids.add(experience.experience_id)
        source = by_id.get(experience.run_id)
        if source is None:
            raise ValueError(f"Experience 缺少来源 TaskRun：{experience.run_id}")
        facts = {
            "task_id": source.task.task_id,
            "dataset_split": source.task.dataset_split,
            "task_type": source.task.task_type,
            "success": source.result.success,
            "termination_reason": source.result.termination_reason,
            "step_count": source.result.step_count,
            "source_run_schema_version": source.schema_version,
        }
        for field, expected in facts.items():
            if getattr(experience, field) != expected:
                raise ValueError(f"Experience 事实字段与来源 TaskRun 不符：{field}")

    modes = Counter(run.execution.mode for run in items)
    terminations = Counter(run.result.termination_reason for run in items)
    splits = tuple(sorted({run.task.dataset_split for run in items}))
    successes = sum(1 for run in items if run.result.success)

    return EvidenceSummary(
        generated_at=generated_at or datetime.now(timezone.utc),
        total_runs=len(items),
        successes=successes,
        failures=len(items) - successes,
        by_mode=dict(sorted(modes.items())),
        by_termination=dict(sorted(terminations.items())),
        splits=splits,
        uses_test_split="test" in splits,
        run_ids=tuple(sorted(str(run.run_id) for run in items)),
        experience_count=len(experiences),
        snapshot_id=snapshot.snapshot_id if snapshot is not None else None,
        snapshot_digest=snapshot.digest if snapshot is not None else None,
    )


def _case(run: TaskRun) -> dict[str, object]:
    return {
        "run_id": str(run.run_id),
        "task_id": run.task.task_id,
        "dataset_split": run.task.dataset_split,
        "mode": run.execution.mode,
        "success": run.result.success,
        "termination_reason": run.result.termination_reason,
        "step_count": run.result.step_count,
        "skill_snapshot_id": run.execution.skill_snapshot_id,
        "injected_skill_ids": list(run.execution.injected_skill_ids),
        "actions": [step.action for step in run.steps],
    }


def _write_bundle(
    output_dir: Path,
    items: tuple[TaskRun, ...],
    experiences: tuple[Experience, ...],
    snapshot: SkillSnapshot | None,
    summary: EvidenceSummary,
) -> None:
    """只在本次拥有的临时目录中写入已校验材料。"""
    output_dir.mkdir()

    (output_dir / "summary.json").write_text(
        json.dumps(summary.model_dump(mode="json"), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    with (output_dir / "runs.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
        for run in items:
            handle.write(run.model_dump_json())
            handle.write("\n")
    if experiences:
        with (output_dir / "experiences.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
            for experience in experiences:
                handle.write(experience.model_dump_json())
                handle.write("\n")

    success_case = next((run for run in items if run.result.success), None)
    failure_case = next((run for run in items if not run.result.success), None)
    (output_dir / "cases.json").write_text(
        json.dumps(
            {
                "success": _case(success_case) if success_case else None,
                "failure": _case(failure_case) if failure_case else None,
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )

    if snapshot is not None:
        (output_dir / "snapshot").mkdir()
        (output_dir / "snapshot" / "manifest.json").write_text(
            json.dumps(
                {
                    "snapshot_id": snapshot.snapshot_id,
                    "source": snapshot.source,
                    "created_at": snapshot.created_at.isoformat(),
                    "skill_count": snapshot.skill_count,
                    "digest": snapshot.digest,
                    "skills": [
                        {"skill_id": skill.skill_id, "version": skill.version}
                        for skill in sorted(snapshot.skills, key=lambda skill: skill.skill_id)
                    ],
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
            newline="\n",
        )

    (output_dir / "README.md").write_text(_README, encoding="utf-8", newline="\n")


def export_evidence(
    output_dir: Path,
    runs: Iterable[TaskRun],
    *,
    experiences: Iterable[Experience] = (),
    snapshot: SkillSnapshot | None = None,
    generated_at: datetime | None = None,
) -> Path:
    """校验后完整发布一批证据；目标须不存在或为空，拒绝覆盖历史包。"""
    items = tuple(runs)
    experiences = tuple(experiences)
    summary = build_summary(items, experiences=experiences, snapshot=snapshot, generated_at=generated_at)
    items = tuple(sorted(items, key=lambda run: (run.task.task_id, str(run.run_id))))
    experiences = tuple(sorted(experiences, key=lambda experience: experience.experience_id))
    output_dir = Path(output_dir)
    if output_dir.is_symlink() or (output_dir.exists() and (
        not output_dir.is_dir() or any(output_dir.iterdir())
    )):
        raise FileExistsError(f"证据输出目录须为空或不存在，请为新批次选择新目录：{output_dir}")

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{output_dir.name}.", dir=output_dir.parent) as temporary:
        staged = Path(temporary) / "bundle"
        _write_bundle(staged, items, experiences, snapshot, summary)
        # 仅移除空目录；若其他写入者已放入内容，rmdir/rename 会拒绝覆盖。
        if output_dir.exists():
            output_dir.rmdir()
        staged.rename(output_dir)
    return output_dir


def main(argv: list[str] | None = None) -> int:
    """CLI：从日志目录、Experience 文件与快照目录生成证据包。"""
    parser = argparse.ArgumentParser(prog="python -m skillevo.evidence", description="生成 S5 实验证据包")
    parser.add_argument("--logs", type=Path, action="append", default=None, help="日志文件/运行目录/日志根目录，可重复")
    parser.add_argument("--experiences", type=Path, help="经验文件；省略时尝试 data/s5/experiences/experiences.jsonl")
    parser.add_argument("--snapshot", type=Path, help="快照目录；省略时尝试 skills/seed-v1")
    parser.add_argument("--output", type=Path, default=Path("artifacts/s5-evidence"))
    args = parser.parse_args(argv)

    from skillevo.experience_store import read_experiences
    from skillevo.runlog import read_task_runs
    from skillevo.skill_store import load_snapshot

    try:
        runs: list[TaskRun] = []
        for root in args.logs or [Path("logs/s5/static")]:
            runs.extend(read_task_runs(root))
        experience_path = args.experiences or Path("data/s5/experiences/experiences.jsonl")
        snapshot_path = args.snapshot or Path("skills/seed-v1")
        experiences = read_experiences(experience_path) if args.experiences or experience_path.exists() else ()
        snapshot = load_snapshot(snapshot_path) if args.snapshot or snapshot_path.exists() else None
        output = export_evidence(args.output, runs, experiences=experiences, snapshot=snapshot)
    except (OSError, TypeError, ValueError, RuntimeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2

    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    print(json.dumps({"output": str(output), **summary}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
