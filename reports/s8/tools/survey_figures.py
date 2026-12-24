"""Generate figures for the S8 survey report (offline, read-only inputs).

Outputs (in reports/s8/figures/survey/):
  fig-literature.pdf / .png : literature corpus by theme and year (n = 66)
  fig-evidence.pdf / .png   : representative skill-condition contrasts
                              (data transcribed from paper abstracts)

Run from repository root:
  python -B reports/s8/tools/survey_figures.py
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.ticker import MultipleLocator

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "reports" / "s8" / "figures" / "survey"
FONT_PATH = Path("C:/Windows/Fonts/simsun.ttc")

if FONT_PATH.exists():
    _fp = fm.FontProperties(fname=str(FONT_PATH))
    _family = _fp.get_name()
    matplotlib.rcParams["font.family"] = _family
else:  # pragma: no cover - fallback for non-Windows machines
    matplotlib.rcParams["font.family"] = ["SimSun", "Microsoft YaHei", "DejaVu Sans"]

matplotlib.rcParams["axes.unicode_minus"] = False

# Light-mode palette from the dataviz reference guidance (validated blue pair;
# gray is the de-emphasis context color, not a categorical hue).
BLUE = "#257de0"
BLUE_LIGHT = "#84b9f3"
GRAY = "#8c8c8c"
INK = "#191919"
INK2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SURFACE = "#ffffff"

# 66 references in the survey bibliography, classified by theme and arXiv
# submission year. Keys match reports/s8/综述报告.tex bibitem keys.
REFERENCES = [
    ("gao2025survey", 2025, "综述与框架"),
    ("fang2025survey", 2025, "综述与框架"),
    ("li2026lifecycle", 2026, "综述与框架"),
    ("zhou2026skillsurvey", 2026, "综述与框架"),
    ("ding2026evalsurvey", 2026, "综述与框架"),
    ("luo2026storage", 2026, "综述与框架"),
    ("hu2025memory", 2025, "综述与框架"),
    ("du2026memory", 2026, "综述与框架"),
    ("zheng2025lifelong", 2025, "综述与框架"),
    ("zheng2024lifelong", 2024, "综述与框架"),
    ("jiang2024ltm", 2024, "综述与框架"),
    ("shinn2023reflexion", 2023, "经验与记忆"),
    ("zhao2023expel", 2023, "经验与记忆"),
    ("park2023generative", 2023, "经验与记忆"),
    ("wang2024awm", 2024, "经验与记忆"),
    ("suzgun2025dc", 2025, "经验与记忆"),
    ("zhang2025ace", 2025, "经验与记忆"),
    ("ouyang2025reasoningbank", 2025, "经验与记忆"),
    ("wu2025evolver", 2025, "经验与记忆"),
    ("zhou2025memento", 2025, "经验与记忆"),
    ("packer2023memgpt", 2023, "经验与记忆"),
    ("xu2025amem", 2025, "经验与记忆"),
    ("chhikara2025mem0", 2025, "经验与记忆"),
    ("zhong2023memorybank", 2023, "经验与记忆"),
    ("zhang2026usefulmemories", 2026, "经验与记忆"),
    ("wang2023voyager", 2023, "技能与治理"),
    ("zheng2025skillweaver", 2025, "技能与治理"),
    ("li2026skillsbench", 2026, "技能与治理"),
    ("zhong2026skilllearnbench", 2026, "技能与治理"),
    ("liu2026wild", 2026, "技能与治理"),
    ("zhang2026coevoskills", 2026, "技能与治理"),
    ("zhang2026skillevolver", 2026, "技能与治理"),
    ("zhang2026ratchet", 2026, "技能与治理"),
    ("hu2026selm", 2026, "技能与治理"),
    ("wei2026skillsmith", 2026, "技能与治理"),
    ("xu2026evolib", 2026, "技能与治理"),
    ("zhang2026evoagent", 2026, "技能与治理"),
    ("lin2026muse", 2026, "技能与治理"),
    ("liu2026vise", 2026, "技能与治理"),
    ("zweiger2025seal", 2025, "自进化范式"),
    ("zhang2025dgm", 2025, "自进化范式"),
    ("yin2024godel", 2024, "自进化范式"),
    ("hu2024adas", 2024, "自进化范式"),
    ("robeyns2025sica", 2025, "自进化范式"),
    ("zelikman2023stop", 2023, "自进化范式"),
    ("zhao2025absolutezero", 2025, "自进化范式"),
    ("huang2025rzero", 2025, "自进化范式"),
    ("xia2025agent0", 2025, "自进化范式"),
    ("zhai2025agentevolver", 2025, "自进化范式"),
    ("yang2026engram", 2026, "自进化范式"),
    ("madaan2023selfrefine", 2023, "验证与评审"),
    ("gou2023critic", 2023, "验证与评审"),
    ("huang2023cannot", 2023, "验证与评审"),
    ("panickssery2024selfpref", 2024, "验证与评审"),
    ("zheng2023judge", 2023, "验证与评审"),
    ("yuan2024selfrewarding", 2024, "验证与评审"),
    ("dhuliawala2023cove", 2023, "验证与评审"),
    ("lightman2023verify", 2023, "验证与评审"),
    ("bai2022constitutional", 2022, "验证与评审"),
    ("yang2023opro", 2023, "验证与评审"),
    ("yuksekgonul2024textgrad", 2024, "验证与评审"),
    ("shridhar2021alfworld", 2020, "环境与基础"),
    ("yao2023react", 2022, "环境与基础"),
    ("yao2022webshop", 2022, "环境与基础"),
    ("wang2022scienceworld", 2022, "环境与基础"),
    ("wei2022cot", 2022, "环境与基础"),
]

# Percent pass rate reported in each paper's abstract. Panels are separate
# studies; absolute values are not comparable across panels.
EVIDENCE = {
    "SkillsBench": [("无技能", 33.9, GRAY), ("人工整理技能", 50.5, BLUE)],
    "SkillEvolver": [
        ("无技能", 29.9, GRAY),
        ("人工整理技能", 43.6, BLUE_LIGHT),
        ("SkillEvolver", 56.8, BLUE),
    ],
}


def _style_axes(ax: plt.Axes) -> None:
    ax.set_facecolor(SURFACE)
    ax.figure.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
        ax.spines[side].set_linewidth(0.8)
    ax.tick_params(colors=INK2, labelsize=8.5, width=0.0, length=3)
    for label in ax.get_xticklabels() + ax.get_yticklabels():
        label.set_color(INK)


def make_literature_figure() -> None:
    theme_order = [
        "技能与治理",
        "经验与记忆",
        "综述与框架",
        "自进化范式",
        "验证与评审",
        "环境与基础",
    ]
    theme_counts = Counter(t for _, _, t in REFERENCES)
    years = sorted({y for _, y, _ in REFERENCES})
    year_counts = Counter(y for _, y, _ in REFERENCES)

    fig, axes = plt.subplots(
        1, 2, figsize=(7.3, 2.85), gridspec_kw={"width_ratios": [1.05, 1.0]}
    )
    fig.patch.set_facecolor(SURFACE)
    ax1, ax2 = axes

    values = [theme_counts[t] for t in theme_order]
    ypos = list(range(len(theme_order)))[::-1]
    ax1.barh(ypos, values, height=0.58, color=BLUE, edgecolor="none", zorder=3)
    for y, v in zip(ypos, values):
        ax1.text(v + 0.35, y, str(v), va="center", ha="left", fontsize=8.5, color=INK)
    ax1.set_yticks(ypos)
    ax1.set_yticklabels(theme_order)
    ax1.set_xlim(0, max(values) + 3.5)
    ax1.xaxis.set_major_locator(MultipleLocator(4))
    ax1.set_xlabel("文献数（篇）", fontsize=9, color=INK2)
    ax1.set_title("(a) 按主题", fontsize=10, color=INK, loc="left", pad=8)
    ax1.xaxis.grid(True, color=GRID, linewidth=0.6, zorder=0)
    ax1.set_axisbelow(True)
    _style_axes(ax1)

    x = list(range(len(years)))
    yv = [year_counts[y] for y in years]
    ax2.bar(x, yv, width=0.62, color=BLUE, edgecolor="none", zorder=3)
    for xi, v in zip(x, yv):
        ax2.text(xi, v + 0.4, str(v), ha="center", va="bottom", fontsize=8.5, color=INK)
    ax2.set_xticks(x)
    ax2.set_xticklabels([str(y) for y in years])
    ax2.set_ylim(0, max(yv) + 4.5)
    ax2.set_ylabel("文献数（篇）", fontsize=9, color=INK2)
    ax2.set_title("(b) 按 arXiv 提交年份", fontsize=10, color=INK, loc="left", pad=8)
    ax2.yaxis.grid(True, color=GRID, linewidth=0.6, zorder=0)
    ax2.set_axisbelow(True)
    _style_axes(ax2)

    fig.subplots_adjust(left=0.15, right=0.985, top=0.88, bottom=0.19, wspace=0.38)
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "fig-literature.pdf", facecolor=SURFACE)
    fig.savefig(OUT / "fig-literature.png", dpi=300, facecolor=SURFACE)
    plt.close(fig)


def make_evidence_figure() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.3, 2.75))
    fig.patch.set_facecolor(SURFACE)
    titles = {
        "SkillsBench": "(a) SkillsBench：人工整理技能",
        "SkillEvolver": "(b) SkillEvolver：迭代验证后的技能",
    }
    for ax, (name, rows) in zip(axes, EVIDENCE.items()):
        labels = [r[0] for r in rows]
        vals = [r[1] for r in rows]
        colors = [r[2] for r in rows]
        ypos = list(range(len(rows)))[::-1]
        ax.barh(ypos, vals, height=0.5, color=colors, edgecolor="none", zorder=3)
        for y, v, c in zip(ypos, vals, colors):
            ax.text(
                v + 1.2, y, f"{v:.1f}%", va="center", ha="left",
                fontsize=8.5, color=INK,
            )
        ax.set_yticks(ypos)
        ax.set_yticklabels(labels)
        ax.set_xlim(0, 70)
        ax.set_xlabel("任务通过率（%）", fontsize=9, color=INK2)
        ax.set_title(titles[name], fontsize=10, color=INK, loc="left", pad=8)
        ax.xaxis.grid(True, color=GRID, linewidth=0.6, zorder=0)
        ax.set_axisbelow(True)
        _style_axes(ax)
    fig.text(
        0.5, 0.015,
        "注：两项研究的任务、模型与评测配置不同，仅支持各自面板内的条件对照，不可跨面板比较绝对值。",
        ha="center", va="bottom", fontsize=7.8, color=INK2,
    )
    fig.subplots_adjust(left=0.135, right=0.975, top=0.88, bottom=0.245, wspace=0.52)
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "fig-evidence.pdf", facecolor=SURFACE)
    fig.savefig(OUT / "fig-evidence.png", dpi=300, facecolor=SURFACE)
    plt.close(fig)


def main() -> None:
    if len(REFERENCES) != 66 or len({k for k, _, _ in REFERENCES}) != 66:
        raise SystemExit("expected 66 unique references")
    make_literature_figure()
    make_evidence_figure()
    print("wrote:", OUT / "fig-literature.pdf", OUT / "fig-evidence.pdf")


if __name__ == "__main__":
    main()
