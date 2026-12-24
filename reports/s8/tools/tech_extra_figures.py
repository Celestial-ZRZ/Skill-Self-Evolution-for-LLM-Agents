"""Supplementary charts and tables for 技术创新报告（报告正文之外的可选材料）.

Reads only local frozen S7 data (data/metrics.json and data/first-evaluations.csv).
Run from repository root:
  python -B reports/s8/tools/tech_extra_figures.py
"""
from __future__ import annotations

import csv
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib as mpl
import numpy as np
from matplotlib import font_manager, pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "s8"
OUT = REPORT / "figures" / "tech-extra"
METRICS = json.loads((REPORT / "data" / "metrics.json").read_text(encoding="utf-8"))

COURSE = "s7-course-r1"
ROUNDS = [("s7-course-r1", "课程轮"), ("s7-gate-expansion-r1", "扩样 R1"), ("s7-gate-expansion-r2", "扩样 R2")]
TOPK = "s7-topk-v1-main"

INK, GRID = "#18232C", "#CFD6DB"
GREY, BLUE, ORANGE, TEAL, YELLOW = "#83909C", "#345F94", "#BF5626", "#00736C", "#C89B2C"
PALETTE = {"A": GREY, "B": BLUE, "C1": ORANGE, "C2": TEAL}
FONT = 10
WIDTH = 172 / 25.4
PDF_META = {"Creator": "S8 / Matplotlib", "CreationDate": None, "ModDate": None}


def configure() -> None:
    language = os.environ.get("S8_PAPER_FONT")
    available = set(font_manager.get_font_names())
    if not language:
        language = next((f for f in ("SimSun", "Noto Serif CJK SC", "Noto Serif SC",
                                      "Source Han Serif SC", "Songti SC") if f in available), None)
    if language not in available:
        raise RuntimeError("请用 S8_PAPER_FONT 指定 Matplotlib 能识别的中文字体名称")
    mpl.rcdefaults()
    mpl.rcParams.update({
        "font.family": ["STIXGeneral", language], "font.size": FONT, "mathtext.fontset": "stix",
        "text.color": INK, "axes.labelcolor": INK, "axes.edgecolor": INK,
        "xtick.color": INK, "ytick.color": INK, "axes.linewidth": .7,
        "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
        "axes.labelpad": 4, "axes.titlesize": 10.5, "axes.titlepad": 8,
        "xtick.major.width": .6, "ytick.major.width": .6,
        "xtick.major.size": 3, "ytick.major.size": 3,
        "grid.color": GRID, "grid.linewidth": .45, "grid.linestyle": (0, (3, 3)),
        "legend.frameon": False, "legend.fontsize": 8.8,
        "pdf.fonttype": 42, "pdf.use14corefonts": False, "pdf.compression": 6,
        "savefig.facecolor": "white", "figure.facecolor": "white", "figure.dpi": 120,
    })


def save(fig, name: str) -> None:
    fig.savefig(OUT / f"{name}.png", dpi=300)
    fig.savefig(OUT / f"{name}.pdf", metadata=PDF_META)
    plt.close(fig)
    print("wrote", name)


def tradeoff() -> None:
    data = METRICS["groups"][COURSE]
    fig = plt.figure(figsize=(WIDTH, 2.65))
    ax = fig.add_axes([0.105, 0.19, 0.865, 0.72])
    ax.grid(axis="both")
    xs, ys, toks = [], [], []
    offsets = {"A": (11, 5, "left"), "B": (-10, 6, "right"),
               "C1": (20, 4, "left"), "C2": (-18, 5, "right")}
    for g in ("A", "B", "C1", "C2"):
        d = data[g]
        x = d["steps"]
        y = 100 * d["wins"] / d["n"]
        tok = (d["inputs"] + d["outputs"]) / d["n"]
        xs.append(x); ys.append(y); toks.append(tok)
        size = 80 + (tok - 10000) / 21000 * 520
        ax.scatter(x, y, s=size, color=PALETTE[g], edgecolor=INK, linewidth=.8, alpha=.88, zorder=3)
        dx, dy, ha = offsets[g]
        ax.annotate(f"{g}\n{tok/1000:.1f}k Token", (x, y), xytext=(dx, dy),
                    textcoords="offset points", ha=ha, va="bottom" if dy >= 0 else "top",
                    fontsize=8.8, linespacing=1.15)
    ax.set_xlim(9.6, 14.2)
    ax.set_ylim(36, 72)
    ax.set_xlabel("平均决策步")
    ax.set_ylabel("首评成功率（%）")
    ax.set_title("气泡面积表示每关累计已知 Token；每组 60 关", loc="left", fontsize=9.6)
    leg = [Line2D([], [], marker="o", linestyle="", markerfacecolor=PALETTE[g],
                  markeredgecolor=INK, markersize=6, label=g) for g in ("A", "B", "C1", "C2")]
    ax.legend(handles=leg, ncol=4, loc="lower right", handletextpad=.2, columnspacing=1.0)
    save(fig, "extra-course-tradeoff")


def terminations() -> None:
    cats = [("success", "成功", TEAL), ("step_limit", "步数上限", GREY),
            ("invalid_action", "非法动作", ORANGE), ("model_error", "模型错误", YELLOW)]
    fig = plt.figure(figsize=(WIDTH, 3.15))
    panels = [
        ("(a) 课程轮（每组 60 关）", [.115, .24, .34, .60], COURSE,
         ["A", "B", "C1", "C2"], ["A\n无技能", "B\n静态", "C1\n仅 L0", "C2\n加门控"]),
        ("(b) Top-k 专项（每组 60 关）", [.565, .24, .415, .60], TOPK,
         ["A", "B", "C-K1", "C-K3", "C-K5"], ["A", "B", "K=1", "K=3", "K=5"]),
    ]
    for title, rect, exp, groups, labels in panels:
        ax = fig.add_axes(rect)
        data = METRICS["groups"][exp]
        left = np.zeros(len(groups))
        for key, _, color in cats:
            vals = np.array([100 * data[g]["ends"].get(key, 0) / data[g]["n"] for g in groups])
            ax.barh(np.arange(len(groups)), vals, left=left, height=.56, color=color,
                    edgecolor="white", linewidth=.7)
            for i, (v, base) in enumerate(zip(vals, left)):
                if v >= 7:
                    ax.text(base + v/2, i, f"{v:.0f}", ha="center", va="center",
                            color="white" if key != "step_limit" else INK, fontsize=8)
            left += vals
        ax.set_title(title, loc="left", fontsize=9.8)
        ax.set_yticks(range(len(groups)), labels)
        ax.set_xlim(0, 100)
        ax.set_xticks([0, 25, 50, 75, 100])
        ax.set_xlabel("占全部首评比例（%）")
        ax.invert_yaxis()
        ax.tick_params(axis="y", length=0, pad=4)
        ax.grid(axis="x")
    handles = [Patch(facecolor=c, edgecolor="none", label=l) for _, l, c in cats]
    fig.legend(handles=handles, ncol=4, loc="lower center", bbox_to_anchor=(.5, .005),
               columnspacing=1.2, handlelength=1.2)
    save(fig, "extra-terminations")


def paired_steps() -> None:
    rows = list(csv.DictReader((REPORT / "data" / "first-evaluations.csv").open(encoding="utf-8-sig")))
    paired: dict[tuple[str, str], dict[str, dict]] = defaultdict(dict)
    for r in rows:
        if r["experiment"] == COURSE and r["group"] in ("C1", "C2"):
            paired[(r["index"], r["game_id"])][r["group"]] = r
    diffs = [int(v["C1"]["steps"]) - int(v["C2"]["steps"]) for v in paired.values()
             if len(v) == 2 and v["C1"]["won"] == "1" and v["C2"]["won"] == "1"]
    less = sum(d > 0 for d in diffs)
    same = sum(d == 0 for d in diffs)
    more = sum(d < 0 for d in diffs)
    fig = plt.figure(figsize=(WIDTH, 2.6))
    ax = fig.add_axes([0.10, 0.20, 0.87, 0.68])
    ax.grid(axis="y")
    lo, hi = -11.5, 12.5
    bins = np.arange(lo, hi + 1, 1)
    counts, edges, patches = ax.hist(diffs, bins=bins, color=GREY, edgecolor="white", linewidth=.8)
    for p, c, left, right in zip(patches, counts, edges[:-1], edges[1:]):
        mid = (left + right) / 2
        p.set_facecolor(TEAL if mid > 0 else ORANGE if mid < -0.5 else GREY)
        if c:
            ax.text(mid, c + .25, str(int(c)), ha="center", va="bottom", fontsize=8.5)
    mean = float(np.mean(diffs))
    ax.axvline(mean, color=INK, lw=.9, ls="--")
    ax.text(3.2, ax.get_ylim()[1] * .88, f"平均节省 {mean:.2f} 步", fontsize=8.8, ha="left")
    ax.set_xlabel("C1 步数 − C2 步数（正值表示 C2 更少）")
    ax.set_ylabel("关数")
    ax.set_xticks(range(-11, 13, 2))
    ax.set_title(f"共同成功的 {len(diffs)} 关：C2 更少 {less} 关、持平 {same} 关、更多 {more} 关",
                 loc="left", fontsize=9.8)
    save(fig, "extra-paired-steps")


def gate_rounds() -> None:
    fig = plt.figure(figsize=(WIDTH, 3.5))
    ax = fig.add_axes([0.125, .36, .36, .52])
    dec = [("ACCEPT", "直接接受", BLUE), ("UNCHANGED", "无需更新", GREY),
           ("REQUEST_REVISION", "要求退修", YELLOW), ("REJECT", "拒绝", ORANGE)]
    left = np.zeros(len(ROUNDS))
    for key, label, color in dec:
        vals = np.array([METRICS["gates"][r]["first"].get(key, 0) for r, _ in ROUNDS], dtype=float)
        ax.barh(np.arange(len(ROUNDS)), vals, left=left, height=.52, color=color,
                edgecolor="white", linewidth=.7, label=label)
        for i, (v, base) in enumerate(zip(vals, left)):
            if v >= 2:
                ax.text(base + v/2, i, f"{int(v)}", ha="center", va="center",
                        color=INK if key in ("UNCHANGED", "REQUEST_REVISION") else "white", fontsize=8)
        left += vals
    ax.set_yticks(range(len(ROUNDS)), [name for _, name in ROUNDS])
    ax.invert_yaxis()
    ax.set_xlim(0, max(left) * 1.12)
    ax.set_xlabel("首轮判定稿数")
    ax.set_title("(a) 首轮判定构成", loc="left", fontsize=9.8)
    ax.tick_params(axis="y", length=0, pad=4)
    ax.grid(axis="x")

    ax = fig.add_axes([.645, .36, .33, .52])
    approved = np.array([METRICS["gates"][r]["approved_l2"] for r, _ in ROUNDS], dtype=float)
    nonpass = np.array([METRICS["gates"][r]["any_nonpass"] for r, _ in ROUNDS], dtype=float)
    clean = approved - nonpass
    ax.barh(np.arange(len(ROUNDS)), clean, height=.52, color=TEAL, edgecolor="white",
            linewidth=.7, label="五维均 PASS")
    ax.barh(np.arange(len(ROUNDS)), nonpass, left=clean, height=.52, color=ORANGE,
            edgecolor="white", linewidth=.7, label="至少一维非 PASS")
    for i in range(len(ROUNDS)):
        ax.text(clean[i] / 2, i, f"{int(clean[i])}", ha="center", va="center", color="white", fontsize=8)
        ax.text(clean[i] + nonpass[i] / 2, i, f"{int(nonpass[i])}", ha="center", va="center", color="white", fontsize=8)
    ax.set_yticks(range(len(ROUNDS)), ["" for _ in ROUNDS])
    ax.invert_yaxis()
    ax.set_xlim(0, approved.max() * 1.15)
    ax.set_xlabel("发布稿数")
    ax.set_title("(b) 发布稿的评审结果", loc="left", fontsize=9.8)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x")
    handles = [Patch(facecolor=c, edgecolor="none", label=l) for _, l, c in dec]
    handles += [Patch(facecolor=TEAL, edgecolor="none", label="五维均 PASS"),
                Patch(facecolor=ORANGE, edgecolor="none", label="至少一维非 PASS")]
    fig.legend(handles=handles, ncol=3, loc="lower center", bbox_to_anchor=(.5, .005),
               columnspacing=.9, handlelength=1.1, fontsize=7.9)
    save(fig, "extra-gate-rounds")


def write_tables() -> None:
    # 1. Group summary
    rows = []
    for exp, groups in METRICS["groups"].items():
        for g, d in groups.items():
            ends = d["ends"]
            rows.append({
                "experiment": exp, "group": g, "n": d["n"], "wins": d["wins"],
                "success_pct": round(100 * d["wins"] / d["n"], 2),
                "avg_steps": round(d["steps"], 2),
                "known_tokens_per_task": round((d["inputs"] + d["outputs"]) / d["n"]),
                "success": ends.get("success", 0), "step_limit": ends.get("step_limit", 0),
                "invalid_action": ends.get("invalid_action", 0), "model_error": ends.get("model_error", 0),
                "avg_injected": round(d["injected"], 2),
            })
    with (OUT / "extra-group-summary.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

    # 2. Gate summary
    grows = []
    for r, label in ROUNDS:
        g = METRICS["gates"][r]
        f1, f2 = g["first"], g["second"]
        grows.append({
            "round": r, "label": label,
            "first_accept": f1.get("ACCEPT", 0), "first_unchanged": f1.get("UNCHANGED", 0),
            "first_revision": f1.get("REQUEST_REVISION", 0), "first_reject": f1.get("REJECT", 0),
            "second_accept": f2.get("ACCEPT", 0), "second_reject": f2.get("REJECT", 0),
            "approved": g["approved_l2"], "at_least_one_nonpass": g["any_nonpass"],
            "nonpass_D1": g["nonpass_by_dim"][0], "nonpass_D2": g["nonpass_by_dim"][1],
            "nonpass_D3": g["nonpass_by_dim"][2], "nonpass_D4": g["nonpass_by_dim"][3],
            "nonpass_D5": g["nonpass_by_dim"][4],
        })
    with (OUT / "extra-gate-summary.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(grows[0])); w.writeheader(); w.writerows(grows)

    # 3. Cost breakdown
    crows = []
    for r, label in ROUNDS:
        for g in ("C1", "C2"):
            d = METRICS["costs"][r][g]
            crows.append({"round": r, "label": label, "group": g, **d})
    with (OUT / "extra-cost-breakdown.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(crows[0])); w.writeheader(); w.writerows(crows)

    # 4. Paired tests
    prows = []
    for exp, pairs in METRICS["paired"].items():
        for contrast, d in pairs.items():
            c = d["counts"]
            prows.append({
                "experiment": exp, "contrast": contrast,
                "both_success": c[0], "only_left": c[1], "only_right": c[2], "both_fail": c[3],
                "success_delta_pp": round(d["success_delta_pp"], 2), "mcnemar_p_exact": d["p"],
            })
    with (OUT / "extra-paired-tests.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(prows[0])); w.writeheader(); w.writerows(prows)

    # Markdown index tables
    lines = ["# 技术创新报告 · 额外可用图表与数据表", ""]
    lines += ["## 新增图（本目录，PDF + PNG）", "",
              "| 文件 | 内容 | 适用位置 |", "|---|---|---|",
              "| extra-course-tradeoff | 课程轮四组成功率—平均决策步—每关 Token 权衡（气泡图） | 5.3 节或讨论 |",
              "| extra-terminations | 课程轮与 Top-k 各组首评终止原因构成（100% 堆叠条形图） | 5.3 / 5.6 节 |",
              "| extra-paired-steps | 共同成功的 32 关中 C1 与 C2 的逐关步数差分布 | 5.7 节执行效率 |",
              "| extra-gate-rounds | 三轮门控首轮判定构成与发布稿评审结果 | 5.4 / 5.5 节 |",
              "", "## 已有但未放入正文的论文图（`figures/paper/`）", "",
              "| 文件 | 内容 |", "|---|---|",
              "| 03-steps.pdf / .png | 每关决策步数分布与按步累计成功曲线 |",
              "| 04-tokens.pdf / .png | 课程轮四组首评输入、输出与每关总 Token |",
              "| 08-review.pdf / .png | 课程轮 C2 首轮判定与发布稿非 PASS 维度 |",
              "| 09-failures.pdf / .png | 扩样两轮失败尝试的阶段分布 |",
              "", "## 数据表（本目录，UTF-8 CSV，可直接用 Excel 打开）", "",
              "| 文件 | 内容 |", "|---|---|",
              "| extra-group-summary.csv | 各实验组别样本量、成功数、成功率、平均步数、每关 Token、终止原因、平均注入条数 |",
              "| extra-gate-summary.csv | 三轮门控首轮/修订判定、发布数与非 PASS 维度计数 |",
              "| extra-cost-breakdown.csv | C1/C2 各轮动作、生成、评审、评估与合计已知 Token |",
              "| extra-paired-tests.csv | 各实验组间配对四格表、成功率差与精确 McNemar p 值 |",
              "", "> 数据均来自 `data/metrics.json` 与 `data/first-evaluations.csv`；未做新的统计推断。",
              ""]
    (OUT / "README.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    configure()
    tradeoff()
    terminations()
    paired_steps()
    gate_rounds()
    write_tables()
    print("done:", OUT)


if __name__ == "__main__":
    main()
