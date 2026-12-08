"""从 S7 实验的 summary.json 生成 Markdown 报告（成功率表 + 演化统计）。

用法：
    python scripts/analyze_s7.py --summary logs/s7/summary.json --out logs/s7/report.md
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

GROUP_NAMES = {
    "A": "无 Skill 基线",
    "B": "静态 Skill",
    "C1": "动态 Naive（无质量门控）",
    "C2": "动态 Gated（L1+L2 质量门控）",
}


def _rate(success: int, n: int) -> str:
    return f"{success / n * 100:.1f}%" if n else "—"


def _overall_table(report: dict) -> list[str]:
    lines = ["## 总体成功率", "", "| 组 | 任务数 | 成功 | 成功率 | 平均步数 | 输入 Token | 输出 Token |",
             "|---|---|---|---|---|---|---|"]
    for group in ("A", "B", "C1", "C2"):
        item = report.get("groups", {}).get(group)
        if not item:
            continue
        summary = item.get("summary", item)
        lines.append(
            f"| {group}（{GROUP_NAMES[group]}） | {summary['n']} | {summary['success']} | "
            f"{_rate(summary['success'], summary['n'])} | {summary['avg_steps']:.1f} | "
            f"{summary['input_tokens']} | {summary['output_tokens']} |"
        )
    return lines


def _per_type_table(report: dict) -> list[str]:
    groups = {g: report["groups"][g] for g in ("A", "B", "C1", "C2") if g in report.get("groups", {})}
    if not groups:
        return ["## 按任务类型", "", "（无数据）", ""]
    all_types = sorted({
        task_type
        for item in groups.values()
        for task_type in item.get("summary", item).get("by_task_type", {})
    })
    header = ["## 按任务类型成功率", "", "| 任务类型 | " + " | ".join(groups) + " |", "|---|" + "---|" * len(groups)]
    lines = list(header)
    for task_type in all_types:
        cells = []
        for group in groups:
            bucket = groups[group].get("summary", groups[group]).get("by_task_type", {}).get(task_type)
            cells.append(_rate(bucket["success"], bucket["n"]) if bucket else "—")
        lines.append(f"| {task_type} | " + " | ".join(cells) + " |")
    return lines


def _evolution_table(report: dict) -> list[str]:
    lines = [
        "## Skill 演化统计（学习阶段）", "",
        "| 组 | 最终快照 | Skill 数 | UPDATED | UNCHANGED | REJECTED | UPDATE_ERROR | RUN_ERROR |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for group in ("C1", "C2"):
        item = report.get("groups", {}).get(group)
        if not item or "final_snapshot" not in item:
            continue
        info = item["final_snapshot"]
        counts = Counter(info.get("updates", []))
        lines.append(
            f"| {group} | {info.get('snapshot_id')} | {info.get('skill_count', 0)} | "
            f"{counts.get('UPDATED', 0)} | {counts.get('UNCHANGED', 0)} | {counts.get('REJECTED', 0)} | "
            f"{counts.get('UPDATE_ERROR', 0)} | {counts.get('RUN_ERROR', 0)} |"
        )
    lines += [
        "",
        "> UPDATED 包含 ADD/REVISE/RETIRE/REVISE_RETIRE 等具体操作；操作分布见下表（仅当汇总包含 operations 时）。",
        "",
    ]
    if any("operations" in report.get("groups", {}).get(g, {}).get("final_snapshot", {}) for g in ("C1", "C2")):
        lines += ["| 组 | ADD | REVISE | RETIRE | REVISE_RETIRE |", "|---|---|---|---|---|"]
        for group in ("C1", "C2"):
            item = report.get("groups", {}).get(group)
            if not item or "final_snapshot" not in item:
                continue
            ops = Counter(item["final_snapshot"].get("operations", []))
            lines.append(
                f"| {group} | {ops.get('ADD', 0)} | {ops.get('REVISE', 0)} | "
                f"{ops.get('RETIRE', 0)} | {ops.get('REVISE_RETIRE', 0)} |"
            )
    return lines


def render_report(report: dict) -> str:
    sections = [
        [f"# S7 实验报告（{report.get('experiment_id')}）", "",
         f"- gate_mode：{report.get('gate_mode')}", f"- code_revision：{report.get('code_revision')}", ""],
        _overall_table(report),
        _per_type_table(report),
        _evolution_table(report),
    ]
    return "\n".join(line for section in sections for line in section) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, default=Path("logs/s7/summary.json"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    report = json.loads(args.summary.read_text(encoding="utf-8"))
    text = render_report(report)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"报告已写入 {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
