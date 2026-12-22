"""Matplotlib figures for the frozen S7 experiments. No network or model calls.

Run collect.py and test_metrics.py first. The combined PDF and the individual
figures use the same drawing functions and physical dimensions.
"""
import csv
import os
from collections import defaultdict
from functools import lru_cache
from itertools import combinations
from random import Random

import matplotlib as mpl
import numpy as np
from matplotlib import font_manager, pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

if __package__:
    from .collect import COURSE, EXPANSIONS, GROUPS, REPORT, TOPK, TYPES, load_course_metrics, load_metrics
else:
    from collect import COURSE, EXPANSIONS, GROUPS, REPORT, TOPK, TYPES, load_course_metrics, load_metrics

__all__ = ["FIGURES", "OUT", "WIDTH", "configure", "main", "room_intervals"]

OUT = REPORT / "figures/paper"
METRICS = load_metrics()
C = METRICS["groups"][COURSE]
ROUNDS = (COURSE, *EXPANSIONS)
ROUND_NAMES = ("课程轮", "扩样 R1", "扩样 R2")
INK = "#18232C"
GRID = "#CFD6DB"
GREY, BLUE, ORANGE, TEAL = "#83909C", "#345F94", "#BF5626", "#00736C"
PALETTE = dict(zip(GROUPS, (GREY, BLUE, ORANGE, TEAL)))
HATCH = ("", "//", "\\\\", "")
FONT = 10
WIDTH = 172 / 25.4  # mm to inches
PDF_META = {"Creator": "S8 / Matplotlib", "CreationDate": None, "ModDate": None}


def configure():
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
        "legend.frameon": False, "legend.fontsize": 9.4, "hatch.linewidth": .4,
        "pdf.fonttype": 42, "pdf.use14corefonts": False, "pdf.compression": 6,
        "savefig.facecolor": "white", "figure.facecolor": "white", "figure.dpi": 120,
    })


def panel(fig, rect, title="", grid="y"):
    ax = fig.add_axes(rect)
    if title:
        ax.set_title(title, loc="left")
    if grid:
        ax.grid(axis=grid)
    return ax


def bars(ax, pos, values, fmt, dy, colors=None):
    colors = colors or list(PALETTE.values())
    plotted = ax.bar(pos, values, width=.60, color=colors, edgecolor=INK, linewidth=.6)
    for x, val, block, hatch in zip(pos, values, plotted, HATCH):
        block.set_hatch(hatch)
        ax.text(x, val + dy, fmt.format(val), va="bottom", ha="center", fontsize=9.5)


@lru_cache(maxsize=1)
def room_intervals():
    """Extend the archived paired bootstrap to all six contrasts, using identical draws."""
    course = load_course_metrics()
    rooms = defaultdict(list)
    for row in course["tasks"]:
        rooms[row["room"]].append([int(row[g]["success"]) for g in GROUPS])
    if not np.array_equal(np.sum([x for r in rooms.values() for x in r], axis=0), [C[g]["wins"] for g in GROUPS]):
        raise ValueError("归档不一致：四组获胜数")
    if len(rooms) != 46 or sum(map(len, rooms.values())) != 60:
        raise ValueError("归档不一致：课程评估房间")
    # Sampling entire rooms preserves task pairs and within-room dependence.
    totals = np.array([[len(r), *np.sum(r, axis=0)] for r in rooms.values()])
    rng = Random(20261219)
    draws = [rng.choices(range(len(rooms)), k=len(rooms)) for _ in range(10_000)]
    sums = totals[draws].sum(axis=1)
    contrasts = []
    for i, j in combinations(range(len(GROUPS)), 2):
        a, b = GROUPS[i], GROUPS[j]
        observed = METRICS["paired"][COURSE][a + "/" + b]["success_delta_pp"]
        series = np.sort(100 * (sums[:, j+1] - sums[:, i+1]) / sums[:, 0])
        low, high = series[[249, 9749]]
        contrasts.append((a, b, observed, float(low), float(high)))
    if list(contrasts[-1][-2:]) != course["bootstrap"]["success_delta_pp_pct95"]:
        raise ValueError("归档不一致：C2 与 C1 区间")
    return contrasts


def success(fig):
    ax = panel(fig, [.093, .194, .362, .672], "(a)  首评成功率")
    vals = [100 * C[g]["wins"] / C[g]["n"] for g in GROUPS]
    bars(ax, range(4), vals, "{:.1f}", 1.7)
    ax.set(ylim=(0, 100), ylabel="成功率（%）", yticks=range(0, 101, 20))
    ax.set_xticks(range(4), ("A\n无技能", "B\n静态", "C1\n仅 L0", "C2\n加门控"))
    ax.tick_params(axis="x", length=0, pad=6)
    ax = panel(fig, [.600, .194, .375, .672], "(b)  同关配对差异及 95% 区间", "x")
    ax.axvline(0, color=INK, lw=.85, ls="--")
    contrasts = room_intervals()
    for i, (_, b, obs, lo, hi) in enumerate(contrasts):
        ax.errorbar(obs, i, xerr=[[obs-lo], [hi-obs]], fmt="o", ms=5.4, color=PALETTE[b],
                    ecolor=INK, markeredgecolor=INK, markeredgewidth=.7, capsize=3, lw=1.1)
    ax.set_yticks(range(len(contrasts)), [f"{b} − {a}" for a, b, *_ in contrasts])
    ax.tick_params(axis="y", length=0, pad=6)
    ax.set(xlim=(-20, 40), ylim=(5.5, -.5), xlabel="成功率差（百分点）", xticks=range(-20, 41, 10))


def categories(fig):
    kinds = list(TYPES.values())
    mat = np.array([[C[g]["by_type"][t] for g in GROUPS] for t in kinds])
    ax = panel(fig, [.121, .16, .504, .72], "(a)  各类任务成功率（%）", None)
    cmap = LinearSegmentedColormap.from_list("success", ["#F6F9FB", "#BDDDE3", "#4C9BA6", "#00485A"])
    # Use vector cells so PDF scaling does not blur the heatmap.
    ax.pcolormesh(mat * 10, cmap=cmap, vmin=0, vmax=100, edgecolors="white", linewidth=1.1)
    for (y, x), v in np.ndenumerate(mat):
        ax.text(x+.5, y+.5, str(10*v), color="white" if v >= 7 else INK,
                va="center", ha="center", fontsize=11)
    ax.invert_yaxis()
    ax.set_xticks(np.arange(4)+.5, ["A", "B", "C1", "C2"])
    ax.set_yticks(np.arange(6)+.5, kinds)
    ax.tick_params(length=0, pad=5)
    ax.spines[:].set_visible(False)
    ax = panel(fig, [.70, .16, .268, .72], "(b)  门控净变化", "x")
    ax.axvline(0, lw=.7, color=INK)
    for y, delta in enumerate(mat[:, 3]-mat[:, 2]):
        color = TEAL if delta > 0 else ORANGE if delta < 0 else GREY
        ax.plot([0, delta], [y, y], color=color, lw=2.2)
        ax.scatter(delta, y, color=color, s=29, marker="o" if delta else "D", zorder=3)
        ax.text(delta + (.25 if delta >= 0 else -.25), y, f"{delta:+d}" if delta else "0",
                ha="left" if delta >= 0 else "right", va="center")
    ax.set(yticks=[], ylim=(5.5, -.5), xlim=(-1.75, 2.75), xticks=[-1, 0, 1, 2],
           xlabel="C2 − C1（关）")
    ax.spines["left"].set_visible(False)


def steps(fig):
    with (REPORT / "data/first-evaluations.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["experiment"] == COURSE]
    values = [[int(r["steps"]) for r in rows if r["group"] == g] for g in GROUPS]
    ax = panel(fig, [.096, .17, .355, .68], "(a)  每关决策步数分布")
    bp = ax.boxplot(values, widths=.56, patch_artist=True, showmeans=True, whis=1.5,
                    meanprops=dict(marker="D", markersize=4.8, mfc="white", mec=INK, mew=.9),
                    medianprops=dict(color=INK, lw=1.4),
                    flierprops=dict(marker=".", markersize=3, mec=INK))
    for box, color in zip(bp["boxes"], PALETTE.values()):
        box.set_facecolor(mpl.colors.to_rgba(color, .36))
        box.set_edgecolor(color)
    ax.set(ylim=(0, 21.5), ylabel="决策步数（步）", yticks=[0, 5, 10, 15, 20])
    ax.set_xticks(range(1, 5), GROUPS)
    ax = panel(fig, [.58, .17, .390, .68], "(b)  累计成功数")
    for g, ls, mk in [("C1", "--", "s"), ("C2", "-", "o")]:
        y = C[g]["by_step"]
        ax.step(range(len(y)), y, where="post", ls=ls, color=PALETTE[g], lw=1.45,
                marker=mk, ms=4.8, markevery=[5, 10, 15, 20], mfc="white", label=g)
    ax.set(xlim=(0, 20.6), ylim=(0, 41), xticks=[0, 5, 10, 15, 20], yticks=[0, 10, 20, 30, 40],
           xlabel="决策步数（步）", ylabel="累计成功数（关）")
    ax.legend(loc="upper left", borderaxespad=.25)


def tokens(fig):
    for i, (title, limit, unit) in enumerate([("(a)  输入", 40000, 1000),
                                              ("(b)  输出", 180, 1), ("(c)  总用量", 40000, 1000)]):
        ax = panel(fig, [.068 + i*.324, .185, .262, .66], title, "x")
        for y, g in enumerate(GROUPS):
            r = C[g]
            amount = (r["inputs"], r["outputs"], r["inputs"] + r["outputs"])[i] / r["n"] / unit
            ax.barh(y, amount, height=.55, color=PALETTE[g], hatch=HATCH[y], edgecolor=INK, lw=.5)
            ax.text(amount + limit/unit*.026, y, f"{amount:.1f}", va="center", fontsize=9.2)
        ax.set_yticks(range(4), GROUPS)
        ax.tick_params(axis="y", length=0, pad=4)
        ax.set(xlim=(0, limit/unit), ylim=(3.55, -.55),
               xticks=[0, 50, 100, 150] if unit == 1 else [0, 10, 20, 30, 40],
               xlabel="Token / 关" if unit == 1 else "千 Token / 关")


def topk(fig):
    ks = [1, 3, 5]
    data = [METRICS["groups"][TOPK][f"C-K{k}"] for k in ks]
    for i, (title, color) in enumerate([("(a)  任务成功率", BLUE), ("(b)  推理用量", TEAL)]):
        ax = panel(fig, [.099+i*.49, .19, .379, .647], title)
        ys = [(r["outputs"]+r["inputs"])/r["n"]/1000 if i else 100*r["wins"]/r["n"] for r in data]
        ax.plot(ks, ys, color=color, lw=1.4, marker="s" if i else "o", ms=6, mfc="white", mew=1.4)
        for x, y in zip(ks, ys):
            ax.annotate(f"{y:.2f}" if i else f"{y:.1f}", (x, y), xytext=(0, 7),
                        ha="center", textcoords="offset points")
        ax.set(xlim=(.48, 5.52), xticks=ks, xlabel="检索上限 K",
               ylabel="每关用量（千 Token）" if i else "成功率（%）",
               ylim=(0, 40) if i else (40, 80))

def paired(fig):
    pairs = [METRICS["paired"][r]["C1/C2"] for r in ROUNDS]
    ax = panel(fig, [.106, .20, .544, .57], "(a)  同关配对结果", "x")
    colors = ["#B4CCDC", ORANGE, TEAL, "#F3F4F5"]
    names = ["共同成功", "仅 C1 成功", "仅 C2 成功", "共同失败"]
    for y, pair in enumerate(pairs):
        counts = pair["counts"]
        left = 0
        for col, (v, color) in enumerate(zip(counts, colors)):
            width = v * 100 / sum(counts)
            ax.barh(y, width, height=.52, left=left, color=color, edgecolor=INK, lw=.42,
                    hatch="//" if col == 1 else "")
            ax.text(left+width/2, y, str(v), color="white" if col in (1, 2) else INK,
                    bbox=dict(facecolor=color, edgecolor="none", pad=.25) if col == 1 else None,
                    ha="center", va="center", fontsize=8.1 if width < 3 else 10)
            left += width
    ax.set_yticks(range(3), ROUND_NAMES)
    ax.tick_params(axis="y", length=0)
    ax.set(xlim=(0, 100), ylim=(2.48, -.48), xlabel="占本轮任务的比例（%）")
    fig.legend(handles=[Patch(facecolor=c, edgecolor=INK, lw=.45, label=n,
                              hatch="//" if c == ORANGE else "") for c, n in zip(colors, names)], ncol=4, loc="upper center",
               bbox_to_anchor=(.53, .985), handlelength=1.35, columnspacing=1.7)
    ax = panel(fig, [.721, .20, .249, .57], "(b)  成功率净变化", "x")
    ax.axvline(0, lw=.75, color=INK)
    for i, pair in enumerate(pairs):
        x = pair["success_delta_pp"]
        color = TEAL if x > 0 else ORANGE if x < 0 else GREY
        ax.plot([0, x], [i, i], color=color, lw=2.1)
        ax.plot(x, i, marker="o", color=color, ms=5.5)
        ax.annotate(f"{x:+.2f}" if x else "0.00", (x, i), xytext=(0, 6),
                    textcoords="offset points", ha="center", fontsize=9.3,
                    bbox=dict(facecolor="white", edgecolor="none", pad=.4))
    ax.spines["left"].set_visible(False)
    ax.set(ylim=(2.48, -.48), xlim=(-8.3, 4.3), xlabel="C2 − C1（百分点）", yticks=[], xticks=[-8, -4, 0, 4])


def versions(fig):
    data = METRICS["versions"]
    series = [("locate-object", "定位目标"), ("transform-object", "状态加工"),
              ("place-object", "放置物体"), ("two-objects", "双物体"),
              ("take-object", "拿取物体"), (None, "累计发布次数")]
    for i, (name, label) in enumerate(series):
        row, col = divmod(i, 3)
        ax = panel(fig, [.09 + .313*col, .56-.40*row, .245, .258])
        ax.set_title(f"({chr(97+i)})  {label}", fontsize=9.5, loc="left", pad=3)
        for g in ("C2", "C1"):
            y = data[g]["alfworld-"+name] if name else np.sum(np.array(list(data[g].values()))-1, axis=0)
            ax.step(range(len(y)), y, where="post", lw=1.2, color=PALETTE[g],
                    ls="-" if g == "C2" else (0, (3, 1.5)))
        ax.set(xlim=(0, 48), xticks=[0, 12, 24, 36, 48],
               ylim=(.35, 12.85) if name else (-1.3, 30),
               yticks=[1, 6, 12] if name else [0, 15, 30])
        ax.tick_params(labelsize=8.4, pad=2, length=2, labelbottom=bool(row))
        if col == 0:
            ax.set_ylabel("版本号", fontsize=9.4)
    keys = [Line2D([], [], color=ORANGE, ls="--", lw=1.5, label="C1  仅 L0"),
            Line2D([], [], color=TEAL, lw=1.5, label="C2  加门控")]
    fig.legend(handles=keys, loc="upper center", ncol=2, bbox_to_anchor=(.53, .985))
    fig.text(.53, .014, "学习任务序号", ha="center", va="bottom", fontsize=9.5)


def decisions(fig):
    gate = METRICS["gates"][COURSE]
    first = gate["first"]
    counts = [first[k] for k in ("ACCEPT", "UNCHANGED", "REQUEST_REVISION", "REJECT")]
    axes = [
        ("(a)  首轮判定", .13, .305, ["接受", "不变", "退修", "拒绝"], counts, 29, [0, 8, 16, 24]),
        ("(b)  发布稿的非 PASS 维度", .661, .299,
         ["D1  证据一致性", "D2  可泛化性", "D3  可执行性", "D4  适用条件", "D5  库内一致性"],
         gate["nonpass_by_dim"], 15, [0, 4, 8, 12]),
    ]
    for i, (title, left, w, labels, vals, limit, ticks) in enumerate(axes):
        ax = panel(fig, [left, .192, w, .654], title, "x")
        for j, v in enumerate(vals):
            ax.barh(j, v, color=TEAL if i else BLUE, height=.5, edgecolor=INK, lw=.5)
            ax.text(v+limit*.025, j, str(v), va="center")
        ax.set_yticks(range(len(vals)), labels)
        ax.tick_params(axis="y", length=0, pad=5)
        ax.set(xlim=(0, limit), xticks=ticks, ylim=(len(vals)-.45, -.55),
               xlabel=f"稿件数（共 {gate['approved_l2'] if i else sum(counts)} 份）")


def failures(fig):
    data = METRICS["failures"]
    labels = ["未取得首件目标", "取到后未观察到开灯", "未取得第二件", "未正确加工目标", "未完成最终交付"]
    values = [data["no_target_pickup_available"] + data["pickup_available_not_taken"],
              data["target_picked_no_lamp_on"], data["second_item_not_picked"],
              data["target_not_processed"], data["destination_not_reached"]]
    ax = panel(fig, [.206, .187, .769, .78], grid="x")
    for i, v in enumerate(values):
        ax.barh(i, v, height=.54, color=BLUE, edgecolor=INK, lw=.55)
        ax.text(v+1, i, f"{v}  ({v/sum(values):.1%})", va="center")
    ax.set_yticks(range(len(labels)), labels)
    ax.tick_params(axis="y", length=0, pad=6)
    ax.set(xlim=(0, 57), xticks=range(0, 51, 10), xlabel="失败尝试数（次）", ylim=(4.5, -.5))


def costs(fig):
    ax = panel(fig, [.167, .165, .809, .69], grid="x")
    components = [("action", "学习动作", "#A6BBD1"), ("generator", "生成与修订", BLUE),
                  ("reviewer", "评审", ORANGE), ("evaluation", "冻结首评", TEAL)]
    stages, labels = [], []
    for i, r in enumerate(ROUNDS):
        for k, g in enumerate(("C1", "C2")):
            v = METRICS["costs"][r][g]
            y = 2.5*i+k
            stages.append(y)
            labels.append(ROUND_NAMES[i]+"   "+g)
            x = 0
            for key, _, color in components:
                width = v[key]/1e6
                if width:
                    ax.barh(y, width, height=.71, left=x, color=color, edgecolor=INK, lw=.45,
                            hatch="//" if key == "generator" else "")
                x += width
            ax.text(x+.11, y, f"{v['total']/1e6:.3f}", va="center", fontsize=9.6)
    ax.set_yticks(stages, labels)
    ax.tick_params(axis="y", length=0, pad=6)
    ax.set(xlim=(0, 8.1), xticks=range(9), xlabel="已知用量（百万 Token）", ylim=(6.62, -.62))
    for y in [1.75, 4.25]:
        ax.axhline(y, lw=.55, color=GRID)
    fig.legend(handles=[Patch(facecolor=c, edgecolor=INK, lw=.45, label=n,
                              hatch="//" if k == "generator" else "") for k, n, c in components],
               loc="upper center", ncol=4, bbox_to_anchor=(.54, .985), handlelength=1.25, columnspacing=1.45)


# stem, height (mm), drawing function, title, caption in the print collection
FIGURES = [
    ("01-success", 78, success, "课程轮四组成功率及组间配对差异",
     "每组 60 关。右图以 46 个房间为簇重抽 10,000 次，横线表示配对差的 95% 百分位区间。"),
    ("02-task-types", 82, categories, "六类任务的表现与门控增量",
     "每类各 10 关。左图单元格为成功率，右图为相同任务上 C2 相对 C1 增减的成功关数。"),
    ("03-steps", 78, steps, "首评决策步数与累计成功任务数",
     "箱体为四分位距，横线为中位数，菱形为均值。右图基于同一批最多 20 步的运行。"),
    ("04-tokens", 72, tokens, "课程轮每关平均输入、输出和总用量",
     "仅计冻结首评已知用量，各组均除以 60。输入和总量以千为单位，C2 缺一笔请求用量。"),
    ("05-topk", 76, topk, "同一冻结库下检索上限与表现的关系",
     "每个设置各评估 60 关。实际平均注入 1.00、3.00、3.67 条。连线只连接三个已测设置。"),
    ("06-gate-pairs", 79, paired, "质量门控三轮对照的成败配对",
     "条段内为关数，条宽按各轮任务数归一化。课程轮为 60 关，扩样两轮复用同一批 48 关。"),
    ("07-versions", 96, versions, "课程轮活跃技能的版本变化与累计发布",
     "序号 0 为种子。前五图跟踪单条技能版本，末图统计累计修订次数。版本高低不代表质量。"),
    ("08-review", 74, decisions, "门控组的首轮判定及发布稿中的评审意见",
     "41 份首轮判定中 27 份进入 L2，最终 26 份获准发布。其中 13 份至少一维非 PASS，可跨维重复。"),
    ("09-failures", 72, failures, "扩样两轮首评失败时的首个未完成阶段",
     "192 次首评中有 74 次失败，按失败尝试计数。46 次未取得首件，其中 43 次未出现合法拾取命令。"),
    ("10-cost", 86, costs, "动态组学习与冻结首评的分阶段用量",
     "仅计已知 Token，不含补跑。课程轮 C2 学习和首评各缺一笔用量，C1 与 C2 仅在同一轮内比较。"),
]


def print_collection():
    """Lay out two vector figures per A4 page at their original print size."""
    pw, ph = 210/25.4, 297/25.4
    margin = (1 - WIDTH/pw) / 2
    with PdfPages(OUT/"figures.pdf", metadata=PDF_META) as pdf:
        for start in range(0, len(FIGURES), 2):
            page = plt.figure(figsize=(pw, ph))
            page.text(margin, .955, "ALFWorld   /   Skill 自进化实验图集", fontsize=10.5)
            page.text(1-margin, .955, f"{start//2 + 1}  /  5", ha="right", fontsize=10)
            page.add_artist(Line2D([margin, 1-margin], [.942, .942], color=INK, lw=.6,
                                   transform=page.transFigure))
            for i, (_, mm, plot, title, note) in enumerate(FIGURES[start:start+2], start):
                center = .746 - .44*(i % 2)
                half = mm/297/2
                spec = page.add_gridspec(3, 3, wspace=0, hspace=0, left=0, right=1, bottom=0, top=1,
                                         width_ratios=[margin, 1 - 2*margin, margin],
                                         height_ratios=[1-center-half, 2*half, center-half])
                plot(page.add_subfigure(spec[1, 1]))
                page.text(.5, center-half-.027, f"图 {i+1}　{title}", ha="center", fontsize=10.6)
                page.text(.5, center-half-.051, note, ha="center", fontsize=8.9)
            page.text(margin, .036, "S7  实验归档     ·     9cb528b", fontsize=8.5, color="#465461")
            page.text(1-margin, .036, "A  无技能     B  静态     C1  仅 L0     C2  加门控",
                      ha="right", fontsize=8.5, color="#465461")
            pdf.savefig(page)
            plt.close(page)


def write_intervals():
    target = REPORT / "data/paired-room-intervals.csv"
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["group", "reference", "difference_pp", "lower_95_pp", "upper_95_pp"])
        for a, b, obs, lo, hi in room_intervals():
            writer.writerow([b, a, f"{obs:.6f}", f"{lo:.6f}", f"{hi:.6f}"])


def main():
    configure()
    OUT.mkdir(parents=True, exist_ok=True)
    write_intervals()
    for name, mm, plot, _, _ in FIGURES:
        fig = plt.figure(figsize=(WIDTH, mm/25.4))
        plot(fig)
        fig.savefig(OUT/f"{name}.png", dpi=600)
        fig.savefig(OUT/f"{name}.pdf", metadata=PDF_META)
        plt.close(fig)
        print(name)
    print_collection()
    print("figures.pdf")


if __name__ == "__main__":
    main()
