"""S7 实验结果可视化：从 summary.json 生成图表。

只读取汇总 JSON，不导入项目包，便于在任何装好 matplotlib 的环境运行。
matplotlib 是**可选的开发期依赖**，不进入 requirements.txt（运行/测试不需要它）。

用法：
    python scripts/plot_s7.py --summary logs/s7-deepseek-r2/summary.json \
        --out logs/s7-deepseek-r2/figures
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

GROUPS = ("A", "B", "C1", "C2")
LABELS = {
    "A": "A 无 Skill",
    "B": "B 静态 Skill",
    "C1": "C1 动态 Naive",
    "C2": "C2 动态 Gated",
}
TYPE_LABELS = {
    "look_at_obj_in_light": "观察台灯下的物体",
    "pick_and_place_simple": "移动物体",
    "pick_clean_then_place_in_recep": "清洁后放置",
    "pick_cool_then_place_in_recep": "冷却后放置",
    "pick_heat_then_place_in_recep": "加热后放置",
    "pick_two_obj_and_place": "两个物体放置",
}
COLORS = {"A": "#8c8c8c", "B": "#4c72b0", "C1": "#2ca02c", "C2": "#d62728"}
NOISE_PP = 7.0  # 48 关单次运行的粗略 95% 噪声半宽（二项分布近似）


def _setup_fonts() -> None:
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def _groups(report: dict) -> dict[str, dict]:
    out = {}
    for key in GROUPS:
        item = report.get("groups", {}).get(key)
        if not item or "summary" not in item:
            continue
        out[key] = item
    return out


def fig_overall(report: dict, out: Path) -> Path:
    groups = _groups(report)
    fig, ax = plt.subplots(figsize=(8, 5))
    keys = [k for k in GROUPS if k in groups]
    rates = [groups[k]["summary"]["success_rate"] * 100 for k in keys]
    bars = ax.bar([LABELS[k] for k in keys], rates, color=[COLORS[k] for k in keys], width=0.6)
    baseline = rates[keys.index("A")] if "A" in keys else None
    if baseline is not None:
        ax.axhline(baseline, linestyle="--", color="#8c8c8c", linewidth=1.2,
                   label=f"A 基线 {baseline:.1f}%")
        ax.axhspan(baseline - NOISE_PP, baseline + NOISE_PP, color="#8c8c8c", alpha=0.12,
                   label=f"±{NOISE_PP:.0f}pp 噪声带")
    for bar, rate, key in zip(bars, rates, keys):
        n = groups[key]["summary"]["n"]
        succ = groups[key]["summary"]["success"]
        ax.text(bar.get_x() + bar.get_width() / 2, rate + 1.2, f"{rate:.1f}%\n({succ}/{n})",
                ha="center", va="bottom", fontsize=10)
    ax.set_ylabel("保留测试集成功率 (%)")
    ax.set_title("S7 总体成功率（48 关，deepseek-flash，单轮）")
    ax.set_ylim(0, max(rates) + 15)
    ax.legend(loc="lower right", fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    path = out / "fig1_overall_success.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def fig_delta(report: dict, out: Path) -> Path:
    groups = _groups(report)
    if "A" not in groups:
        raise ValueError("缺少 A 组基线")
    base = groups["A"]["summary"]["success_rate"] * 100
    fig, ax = plt.subplots(figsize=(8, 5))
    keys = [k for k in GROUPS if k in groups and k != "A"]
    deltas = [groups[k]["summary"]["success_rate"] * 100 - base for k in keys]
    ax.axhspan(-NOISE_PP, NOISE_PP, color="#8c8c8c", alpha=0.15, label=f"±{NOISE_PP:.0f}pp 噪声带")
    ax.axhline(0, color="#333333", linewidth=1)
    bars = ax.bar([LABELS[k] for k in keys], deltas, color=[COLORS[k] for k in keys], width=0.55)
    for bar, delta, key in zip(bars, deltas, keys):
        offset = 1.0 if delta >= 0 else -1.0
        ax.text(bar.get_x() + bar.get_width() / 2, delta + offset, f"{delta:+.1f}pp",
                ha="center", va="bottom" if delta >= 0 else "top", fontsize=11)
    ax.set_ylabel("相对 A 组的成功率变化 (百分点)")
    low, high = min(deltas + [0]), max(deltas + [0])
    span = max(high - low, 1.0)
    ax.set_ylim(low - span * 0.22, high + span * 0.30)
    ax.set_title("相对无 Skill 基线的增益（落入灰色噪声带即不可判定）", pad=12)
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    path = out / "fig2_delta_vs_baseline.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def fig_by_type(report: dict, out: Path) -> Path:
    groups = _groups(report)
    keys = [k for k in GROUPS if k in groups]
    types = sorted({t for k in keys for t in groups[k]["summary"].get("by_task_type", {})})
    fig, ax = plt.subplots(figsize=(12, 5.5))
    width = 0.8 / max(len(keys), 1)
    for index, key in enumerate(keys):
        values = [
            groups[key]["summary"].get("by_task_type", {}).get(t, {}).get("rate", 0) * 100
            for t in types
        ]
        positions = [i + (index - (len(keys) - 1) / 2) * width for i in range(len(types))]
        bars = ax.bar(positions, values, width=width, label=LABELS[key], color=COLORS[key])
        for bar, value in zip(bars, values):
            if value == 0:
                ax.text(bar.get_x() + bar.get_width() / 2, 1.5, "0", ha="center",
                        va="bottom", fontsize=8, color=COLORS[key], fontweight="bold")
    ax.set_xticks(range(len(types)))
    ax.set_xticklabels([TYPE_LABELS.get(t, t) for t in types], fontsize=10)
    ax.set_ylabel("成功率 (%)")
    ax.set_ylim(0, 108)
    ax.set_title("按任务类型的成功率（每类 8 关，1 关 = 12.5pp）")
    ax.legend(fontsize=9, ncol=4)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    path = out / "fig3_by_task_type.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def fig_steps(report: dict, out: Path) -> Path:
    groups = _groups(report)
    keys = [k for k in GROUPS if k in groups]
    fig, ax = plt.subplots(figsize=(8, 5))
    values = [groups[k]["summary"]["avg_steps"] for k in keys]
    bars = ax.bar([LABELS[k] for k in keys], values, color=[COLORS[k] for k in keys], width=0.6)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.15, f"{value:.1f}",
                ha="center", va="bottom", fontsize=10)
    if "A" in keys:
        base = values[keys.index("A")]
        for key, value in zip(keys, values):
            if key != "A":
                pct = (value - base) / base * 100
                ax.text(keys.index(key), value / 2, f"{pct:+.0f}%", ha="center",
                        va="center", color="white", fontsize=11, fontweight="bold")
    ax.set_ylabel("平均执行步数")
    ax.set_title("平均步数（越少越高效；上限 20 步）")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    path = out / "fig4_avg_steps.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def fig_evolution(report: dict, out: Path) -> Path:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))
    entries = [(k, report["groups"][k]["final_snapshot"]) for k in ("C1", "C2")
               if "final_snapshot" in report.get("groups", {}).get(k, {})]
    if not entries:
        raise ValueError("缺少学习阶段数据")
    names = [LABELS[k] for k, _ in entries]

    statuses = ["UPDATED", "UNCHANGED", "REJECTED", "UPDATE_ERROR", "RUN_ERROR"]
    colors = ["#2ca02c", "#7f7f7f", "#d62728", "#ff7f0e", "#9467bd"]
    bottom = [0, 0]
    for status, color in zip(statuses, colors):
        values = [Counter(info["updates"]).get(status, 0) for _, info in entries]
        if not any(values):
            continue
        ax1.bar(names, values, bottom=bottom, color=color, label=status, width=0.5)
        bottom = [b + v for b, v in zip(bottom, values)]
    for index, total in enumerate(bottom):
        ax1.text(index, total + 0.6, f"共 {total} 关", ha="center", fontsize=10)
    ax1.set_ylim(0, max(bottom) * 1.18)
    ax1.set_ylabel("任务数")
    ax1.set_title("学习阶段任务状态（36 关）")
    ax1.legend(fontsize=8)
    ax1.grid(axis="y", alpha=0.3)

    ops = ["ADD", "REVISE", "RETIRE", "REVISE_RETIRE"]
    op_colors = ["#1f77b4", "#ff7f0e", "#d62728", "#9467bd"]
    bottom = [0, 0]
    for op, color in zip(ops, op_colors):
        values = [Counter(info.get("operations", [])).get(op, 0) for _, info in entries]
        if not any(values):
            continue
        ax2.bar(names, values, bottom=bottom, color=color, label=op, width=0.5)
        bottom = [b + v for b, v in zip(bottom, values)]
    for index, (_, info) in enumerate(entries):
        ax2.text(index, bottom[index] + 0.6,
                 f"最终 {info.get('skill_count', 0)} 条 Skill", ha="center", fontsize=10)
    ax2.set_ylim(0, max(bottom) * 1.18)
    ax2.set_ylabel("更新次数")
    ax2.set_title("演化操作分布（仅统计已接受的更新）")
    ax2.legend(fontsize=8)
    ax2.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    path = out / "fig5_evolution.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def fig_tokens(report: dict, out: Path) -> Path:
    groups = _groups(report)
    keys = [k for k in GROUPS if k in groups]
    fig, ax = plt.subplots(figsize=(8, 5))
    values = [groups[k]["summary"]["input_tokens"] / 1_000_000 for k in keys]
    bars = ax.bar([LABELS[k] for k in keys], values, color=[COLORS[k] for k in keys], width=0.6)
    for bar, value, key in zip(bars, values, keys):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.04, f"{value:.2f}M",
                ha="center", va="bottom", fontsize=10)
    if "A" in keys:
        base = values[keys.index("A")]
        for key, value in zip(keys, values):
            if key != "A" and base:
                ax.text(keys.index(key), value / 2, f"×{value / base:.1f}", ha="center",
                        va="center", color="white", fontsize=11, fontweight="bold")
    ax.set_ylabel("输入 Token（百万）")
    ax.set_title("输入 Token 消耗（C 组含学习阶段的生成与评审调用）")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    path = out / "fig6_token_cost.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path




def fig_topk(report: dict, out: Path) -> Path:
    """Top-k 扫描：成功率与平均输入 Token 随 k 的变化。"""
    runs = report.get("runs") or {}
    if not runs:
        raise ValueError("汇总里没有 topk runs")
    ks = sorted(int(key[1:]) for key in runs)
    rates = [runs[f"k{k}"]["success_rate"] * 100 for k in ks]
    tokens = [runs[f"k{k}"]["avg_input_tokens"] for k in ks]
    injected = [runs[f"k{k}"]["avg_injected"] for k in ks]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))
    bars = ax1.bar([f"k={k}" for k in ks], rates, color="#4c72b0", width=0.55)
    for bar, rate, n, succ in zip(bars, rates, [runs[f"k{k}"]["n"] for k in ks],
                                  [runs[f"k{k}"]["success"] for k in ks]):
        ax1.text(bar.get_x() + bar.get_width() / 2, rate + 1.5, f"{rate:.1f}%\n({succ}/{n})",
                 ha="center", va="bottom", fontsize=10)
    ax1.set_ylim(0, max(rates) + 18)
    ax1.set_ylabel("成功率 (%)")
    ax1.set_title("Top-k 与成功率（同一冻结快照）")
    ax1.grid(axis="y", alpha=0.3)

    ax2.plot([f"k={k}" for k in ks], tokens, marker="o", color="#d62728", linewidth=2)
    for x, value, inj in zip(range(len(ks)), tokens, injected):
        ax2.annotate(f"{value:.0f}\n({inj:.1f} 条)",
                     (x, value), textcoords="offset points", xytext=(0, 10),
                     ha="center", fontsize=9)
    ax2.set_ylabel("每关平均输入 Token")
    ax2.set_title("Top-k 与上下文成本（括号内为平均注入条数）")
    ax2.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    path = out / "fig7_topk.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


FIGURES = (
    ("fig1_overall_success.png", fig_overall, "四组总体成功率，灰色带为 ±7pp 噪声范围"),
    ("fig2_delta_vs_baseline.png", fig_delta, "相对 A 组的增益，落入灰色带即不可判定"),
    ("fig3_by_task_type.png", fig_by_type, "六种任务类型的分组对比"),
    ("fig4_avg_steps.png", fig_steps, "平均步数，柱内为相对 A 的变化百分比"),
    ("fig5_evolution.png", fig_evolution, "学习阶段状态与演化操作分布"),
    ("fig6_token_cost.png", fig_tokens, "输入 Token 消耗与相对 A 的倍数"),
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, default=Path("logs/s7-deepseek-r2/summary.json"))
    parser.add_argument("--out", type=Path, default=Path("logs/s7-deepseek-r2/figures"))
    args = parser.parse_args(argv)

    _setup_fonts()
    report = json.loads(args.summary.read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=True)

    lines = ["# S7 实验图表", "", f"数据来源：`{args.summary.as_posix()}`", ""]
    for name, func, desc in FIGURES:
        try:
            path = func(report, args.out)
        except ValueError as error:
            print(f"跳过 {name}: {error}")
            continue
        print(f"已生成 {path}")
        lines += [f"## {name}", "", desc, "", f"![{name}]({name})", ""]
    if report.get("runs"):
        try:
            path = fig_topk(report, args.out)
            print(f"已生成 {path}")
            lines += ["## fig7_topk.png", "", "Top-k 扫描：成功率与上下文成本", "",
                      "![fig7_topk.png](fig7_topk.png)", ""]
        except ValueError as error:
            print(f"跳过 topk 图: {error}")
    (args.out / "README.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"图表说明已写入 {args.out / 'README.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
