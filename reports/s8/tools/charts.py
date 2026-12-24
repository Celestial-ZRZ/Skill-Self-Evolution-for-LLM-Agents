"""Draw the ten presentation figures from collect.py outputs using Pillow and a CJK font."""
from functools import lru_cache
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

if __package__:
    from .collect import COURSE, EXPANSIONS, GROUPS, REPORT, TOPK, TYPES, load_metrics
else:
    from collect import COURSE, EXPANSIONS, GROUPS, REPORT, TOPK, TYPES, load_metrics

__all__ = ["main"]

D = load_metrics()
C = D["groups"][COURSE]
K = D["groups"][TOPK]
OUT = REPORT / "figures"
S = 2
INK, TEXT, MUTED = "#132E43", "#29465E", "#4C6476"
PAPER, SOFT, RULE = "#FFFFFF", "#F1F6F8", "#D5E1E7"
TEAL, BLUE, ORANGE, SLATE, RED = "#00786F", "#275AA5", "#B95319", "#647B90", "#AD3A39"
COL = dict(zip(GROUPS, (SLATE, BLUE, ORANGE, TEAL)))
NAME = dict(zip(GROUPS, ("无 Skill", "静态 Skill", "动态 · 仅 L0", "动态 · 加门控")))
ROUNDS = [(COURSE, "课程轮"), (EXPANSIONS[0], "扩样 R1"), (EXPANSIONS[1], "扩样 R2")]


@lru_cache(None)
def font(size, bold):
    f = os.getenv("S8_FONT_BOLD" if bold else "S8_FONT", "msyhbd.ttc" if bold else "msyh.ttc")
    return ImageFont.truetype(f, size * S)


class Chart:
    def __init__(self, i, tag, title, subtitle):
        self.i = i
        self.img = Image.new("RGB", (1920 * S, 1080 * S), PAPER)
        self.d = ImageDraw.Draw(self.img)
        self.box(0, 0, 1920, 11, TEAL)
        self.box(82, 51, 104, 74, TEAL)
        self.t(123, 62, "ALFWorld     /     Skill 自进化     /     " + tag, 27, TEAL, True)
        self.t(1834, 62, f"FIG.   {i:02d}    /    10", 26, MUTED, True, "r")
        self.t(80, 141, title, 57, INK, True, limit=1756)
        self.t(84, 219, subtitle, 30, MUTED, limit=1750)
        self.line(82, 272, 1838, 272, RULE, 2)

    def t(self, x, y, s, size=32, color=INK, bold=False, align="l", limit=None):
        f = font(size, bold)
        xy = (int(x * S), int(y * S))
        s = str(s)
        kw = dict(font=f, anchor=align + "m")
        l, top, r, bot = self.d.textbbox(xy, s, **kw)
        if min(l, top) < 0 or r > self.img.width or bot > self.img.height or (limit and r-l > limit*S):
            raise ValueError((self.i, s, (r-l)/S, limit))
        self.d.text(xy, s, fill=color, **kw)

    def box(self, x1, y1, x2, y2, color, radius=0):
        self.d.rounded_rectangle(tuple(round(x*S) for x in (x1, y1, x2, y2)), radius*S, fill=color)

    def line(self, x1, y1, x2, y2, color=RULE, w=2):
        self.d.line(tuple(round(x*S) for x in (x1, y1, x2, y2)), fill=color, width=w*S)

    def dot(self, x, y, color, radius=9):
        self.d.ellipse(tuple(round(a*S) for a in (x-radius, y-radius, x+radius, y+radius)),
                       fill=color, outline=PAPER, width=2*S)

    def group(self, x, y, g):
        self.t(x, y, g, 35, COL[g], True)
        self.t(x + 83, y, NAME[g], 31, TEXT)

    def key(self, x, y, color, label, size=28):
        self.box(x, y-10, x+21, y+11, color, 3)
        self.t(x+36, y, label, size, TEXT)

    def center(self, x, y, s, size=32, color=INK, bold=False):
        self.t(x, y, s, size, color, bold, "m")

    def finish(self, stem, note, source):
        self.box(82, 913, 1838, 1000, SOFT, 12)
        self.box(82, 913, 91, 1000, TEAL)
        self.t(119, 955, note, 31, INK, True, limit=1690)
        self.t(83, 1038, source, 23, MUTED, limit=1720)
        self.img.resize((1920, 1080), Image.Resampling.LANCZOS).save(OUT / f"{self.i:02d}-{stem}.png")


def success():
    p = Chart(1, "课程主实验", "静态组成功 38 关，两个动态组各成功 37 关",
              "四组使用相同的 60 个 valid_seen 项目保留任务，每类 10 关。只统计首次评估，分母含技术失败。")
    x, w = 438, 1100
    for i in range(5):
        xx = x + i*w/4
        p.center(xx, 334, f"{i*25}%", 26, MUTED)
        p.line(xx, 363, xx, 849)
    p.t(1832, 334, "成功数 / 总数", 27, MUTED, align="r")
    for j, g in enumerate(GROUPS):
        y = 425 + j*122
        p.group(90, y, g)
        a = C[g]
        r = a["wins"]/a["n"]
        p.box(x, y-34, x+w*r, y+34, COL[g], 6)
        p.t(x+w*r+28, y, f"{r:.1%}", 42, COL[g], True)
        p.t(1832, y, f"{a['wins']} / {a['n']}", 40, INK, True, "r")
    p.finish("success", "相对无 Skill，静态组多完成 12 关，动态两组各多完成 11 关。静态与动态只相差 1 关。",
             "来源   s7-course-r1   /   A、B、C1、C2 各 60 条首评轨迹   /   成功依据为环境 won=true")


def categories():
    p = Chart(2, "课程主实验", "门控组冷却多赢 2 关，清洗和灯光各少赢 1 关",
              "单元格给出每类 10 关的成功率。颜色越深，完成任务越多。最右列为开启门控后的成功数变化。")
    xs = [545, 808, 1071, 1334]
    p.t(112, 331, "任务类型", 29, MUTED, True)
    for x, g in zip(xs, GROUPS):
        p.center(x, 331, g + "  " + ("仅 L0" if g == "C1" else "加门控" if g == "C2" else NAME[g]), 29, COL[g], True)
    p.center(1650, 331, "C2 − C1", 29, TEXT, True)
    palette = ["#F1F6F9", "#E4F2F4", "#D0E9EC", "#BCE1E4", "#9BD4D7", "#7DC5C4",
               "#57B6B0", "#167F7B", "#096A69", "#00575C", "#063C49"]
    for j, t in enumerate(TYPES.values()):
        y = 412 + j*82
        p.t(112, y, t, 32, TEXT, True)
        for x, g in zip(xs, GROUPS):
            num = C[g]["by_type"][t]
            p.box(x-127, y-37, x+127, y+37, palette[num], 4)
            p.center(x, y, f"{num*10}%", 35, PAPER if num >= 7 else INK, True)
        delta = C["C2"]["by_type"][t] - C["C1"]["by_type"][t]
        p.center(1650, y, f"{delta:+d} 关" if delta else "持平", 31,
                 TEAL if delta > 0 else RED if delta < 0 else MUTED, bool(delta))
    p.finish("task-types", "每多完成 1 关，该类成功率就变动 10 个百分点。类别差异用于定位案例，不能直接外推。",
             "来源   s7-course-r1   /   6 类任务 × 10 关 × 4 组   /   右列按成功关数相减")


def steps():
    p = Chart(3, "执行效率", "门控组更早完成一批任务，最终成功数持平",
              "左图统计每关平均决策次数，含失败终止。右图统计两支动态组在不同步数上限内已完成的关卡数。")
    p.t(90, 333, "平均决策次数  /  步", 32, INK, True)
    p.t(995, 333, "累计成功数  /  关", 32, INK, True)
    p.key(1430, 333, ORANGE, "C1 仅 L0")
    p.key(1622, 333, TEAL, "C2 加门控")
    p.line(920, 315, 920, 850)
    for i, g in enumerate(GROUPS):
        y = 430+109*i
        v = C[g]["steps"]
        p.t(95, y, g, 35, COL[g], True)
        p.box(190, y-23, 190+31*v, y+23, COL[g], 4)
        p.t(862, y, f"{v:.2f}", 36, COL[g], True, "r")
    p.line(190, 813, 810, 813)
    for v in (0, 5, 10, 15, 20):
        p.center(190+v*31, 849, v, 25, MUTED)
    X = lambda n: 1060+35*n
    Y = lambda n: 802-9.6*n
    for v in range(0, 41, 10):
        p.line(1060, Y(v), 1760, Y(v))
        p.t(1036, Y(v), v, 24, MUTED, align="r")
    for n in (0, 5, 10, 15, 20):
        p.center(X(n), 850, f"{n} 步", 25, MUTED)
    for g in ("C1", "C2"):
        a = C[g]["by_step"]
        for i in range(1, 21):
            p.line(X(i-1), Y(a[i-1]), X(i), Y(a[i]), COL[g], 6)
        for i in (5, 10, 15, 20):
            p.dot(X(i), Y(a[i]), COL[g])
            if g == "C1" and i == 20:
                continue
            p.center(X(i), Y(a[i])+(-38 if g == "C2" else 40), a[i], 31, COL[g], True)
    p.finish("steps", "第 9 步时 C2 最多领先 7 关。第 10 步时 C2 已赢 31 关，C1 赢 25 关。第 20 步时两组均为 37 关。",
             "来源   s7-course-r1   /   C1 与 C2 共同成功的 32 关平均决策次数为 8.63 和 7.75   /   非法动作也会提前终止")


def tokens():
    p = Chart(4, "推理用量", "门控组单次输入更长，每关累计用量却更低",
              "课程首评每关平均已知 Token。输入与输出分列并各用独立刻度，最右列显示两者合计，均按每组 60 关计算。")
    for x, s in [(90, "组别"), (335, "输入  /  关"), (1035, "输出  /  关"), (1570, "合计  /  关")]:
        p.t(x, 341, s, 31, TEXT, True)
    for i, g in enumerate(GROUPS):
        a = C[g]
        y = 440 + i*116
        p.t(90, y, g, 39, COL[g], True)
        p.t(184, y, { "A":"无", "B":"静态", "C1":"仅 L0", "C2":"门控"}[g], 28, MUTED)
        for x, key, width, mx in [(335, "inputs", 460, 32000), (1035, "outputs", 292, 150)]:
            v = a[key]/a["n"]
            p.box(x, y-21, x+width, y+21, SOFT, 3)
            p.box(x, y-21, x+width*v/mx, y+21, COL[g], 3)
            p.t(x+width+166 if key=="inputs" else x+width+124, y, f"{v:,.1f}", 31, INK, True, "r")
        p.t(1820, y, f"{(a['inputs']+a['outputs'])/a['n']:,.1f}", 40, COL[g], True, "r")
    p.t(335, 855, "0 – 32,000 Token", 25, MUTED)
    p.t(1035, 855, "0 – 150 Token", 25, MUTED)
    p.finish("tokens", "从 C1 到 C2，单次已知输入均值从 2,520 增至 2,664 Token，首评请求数从 733 降至 618。",
             "来源   s7-course-r1  首评账本   /   C2 有 1 次请求用量未知，按已知量汇总   /   不含学习与补跑")

def topk():
    p = Chart(5, "检索条数对照", "K=3 成功数最高，20 关在 K=5 时检索结果不变",
              "Top-k 专项实验使用一份含 5 条活跃 Skill 的冻结快照。每个 K 评估同样的 60 个 train 来源任务。")
    for j, (label, color) in enumerate((("成功率", BLUE), ("每关累计 Token", TEAL))):
        off = j*915
        p.t(90+off, 333, label, 32, INK, True)
        xs = [310+off, 569+off, 828+off]
        vals = [K[f"C-K{k}"] for k in (1, 3, 5)]
        nums = [v["wins"]/60 if j == 0 else (v["inputs"]+v["outputs"])/60 for v in vals]
        mx = 1 if j == 0 else 40000
        Y = lambda n: 752 - 350*n/mx
        for n in range(5):
            v = mx*n/4
            p.line(225+off, Y(v), 877+off, Y(v))
            p.t(205+off, Y(v), f"{v:.0%}" if not j else f"{v:,.0f}", 25, MUTED, align="r")
        for i in (1, 2):
            p.line(xs[i-1], Y(nums[i-1]), xs[i], Y(nums[i]), color, 6)
        for i, (x, v) in enumerate(zip(xs, nums)):
            p.dot(x, Y(v), color, 13)
            p.center(x, Y(v)-48, f"{v:.1%}" if not j else f"{v:,.0f}", 37, color, True)
            p.center(x, 802, "K=" + str((1, 3, 5)[i]), 31, INK, True)
            p.center(x, 855, f"{vals[i]['wins']} / 60 关" if not j else f"注入 {vals[i]['injected']:.2f} 条", 26, MUTED)
    p.line(956, 312, 956, 862)
    room_p = D["topk_room_sensitivity"]["room_sign_flip_two_sided_p"]
    task_p = D["paired"][TOPK]["C-K1/C-K5"]["p"]
    p.finish("topk", "主比较 K=1 对 K=5 有 6 关成败不同（来自 5 个房间），均由 K=5 获胜。",
             f"来源   s7-topk-v1-main   /   K=1 对 5：任务级 McNemar p={task_p:g}；房间级探索性符号翻转 p={room_p:g}")


def pairs():
    p = Chart(6, "门控消融", "开启门控后，三轮净变化分别为 0、−3、+1 关",
              "同关配对，按每轮实际关数归一化。条内为关数，右侧按 C2 减 C1 计算。橙色和青色区段决定净差。")
    colors = ("#BECFD9", ORANGE, TEAL, "#E7EDF1")
    for x, color, name in zip([325, 591, 906, 1258], colors, ["共同成功", "仅 C1 成功", "仅 C2 成功", "共同失败"]):
        p.key(x, 350, color, name)
    p.t(1821, 350, "成功率差", 29, TEXT, True, "r")
    for i, (key, label) in enumerate(ROUNDS):
        y = 477 + i*151
        rec = D["paired"][key]["C1/C2"]
        a, b, c, d = rec["counts"]
        n = a+b+c+d
        p.t(90, y-21, label, 34, INK, True)
        p.t(90, y+28, f"{a+b}/{n}  vs  {a+c}/{n}", 25, MUTED)
        x = 324
        for j, v in enumerate((a, b, c, d)):
            dx = 1152*v/n
            p.box(x+1, y-38, x+dx-1, y+38, colors[j])
            p.center(x+dx/2, y, v, 26 if dx<35 else 34, PAPER if j in (1, 2) else INK, True)
            x += dx
        delta = rec["success_delta_pp"]
        p.t(1821, y-16, f"{delta:+.2f} 个百分点" if delta else "持平", 31,
            TEAL if delta>0 else RED if delta<0 else INK, True, "r")
        p.t(1821, y+30, f"p = {rec['p']:.3f}", 26, MUTED, align="r")
    p.finish("gate-pairs", "课程轮都有 37 关成功，其中 32 关是共同成功。另有 10 关胜负互换，单看总分会遗漏这些差异。",
             "来源   s7-course-r1 与 s7-gate-expansion-r1/r2   /   R1 和 R2 共用 48 关，学习池不同   /   p 值为双侧精确 McNemar 检验")


def evolution():
    p = Chart(7, "技能库演化", "两组都保留 5 条 Skill，修订集中在不同技能",
              "课程轮从同一份人工种子开始，沿每个任务结束后的 Active 快照追踪。台阶上升一次代表该条 Skill 升级一个版本。")
    order = ["locate-object", "transform-object", "two-objects", "place-object", "take-object"]
    labels = ["定位目标", "加工物体", "双物体", "放置物体", "拿取物体"]
    p.t(94, 333, "技能", 30, MUTED, True)
    for left, g in [(332,"C1"),(1104,"C2")]:
        p.t(left, 333, g + ("  仅 L0    /    27 次修订" if g=="C1" else "  加门控    /    26 次修订"), 31, COL[g], True)
        for n in range(0,49,12):
            x = left+n*12
            p.line(x, 388, x, 807)
            p.center(x, 854, "种子" if n==0 else f"第 {n} 关", 24, MUTED)
        for j, stem in enumerate(order):
            y = 455+j*88
            if g=="C1":
                p.t(94, y-26, labels[j], 30, TEXT, True)
            history = D["versions"][g]["alfworld-"+stem]
            p.line(left, y, left+576, y, RULE)
            for i in range(1,len(history)):
                x = left+12*i
                y0 = y-5*(history[i-1]-1)
                y1 = y-5*(history[i]-1)
                p.line(x-12, y0, x, y0, COL[g], 5)
                if y0 != y1:
                    p.line(x, y0, x, y1, COL[g], 5)
            p.dot(left+576, y1, COL[g], 8)
            p.t(left+615, y-23, f"v{history[-1]}", 32, COL[g], True)
    p.finish("versions", "定位技能在 C2 从 v1 变为 v12，加工技能在 C1 从 v1 变为 v11。版本号反映修订频率，不能衡量质量。",
             "来源   data/s7-course-r1/sessions   /   每组 48 个学习任务，按原顺序展示   /   各行使用相同纵向尺度 v1 至 v12")


def review():
    p = Chart(8, "门控过程", "27 份首稿进入 L2 评审，3 份被要求修订",
              "课程 C2 从 48 个学习任务中形成 41 份有判定的首稿。12 份无需更新，2 份在 L0 被拒，余下 27 份进入五维评审。")
    gate = D["gates"][COURSE]
    p.t(94, 334, "首轮门控决策    /    27 份有 L2 证据的首稿", 31, INK, True)
    p.box(94, 394, 1618, 484, TEAL, 6)
    p.box(1624, 394, 1826, 484, ORANGE, 6)
    p.center(855, 438, f"接受   {gate['first']['ACCEPT']} 份    ·    88.9%", 38, PAPER, True)
    p.center(1725, 438, "修订 11.1%", 30, PAPER, True)
    p.t(94, 539, "首轮直接拒绝 0 份。修订后再次核验，2 份通过、1 份被拒。", 30, MUTED)
    p.line(94, 592, 1826, 592)
    p.t(94, 651, "最终去向", 29, MUTED, True)
    for i,(title,share,color,detail) in enumerate([
        ("发布", "26 / 27", TEAL, "24 份直接接受，2 份修订后接受"),
        ("拒绝", "1 / 27", RED, "学习第 23 关仍缺少完成动作证据"),
        ("通过稿仍有保留意见", "13 / 26", INK, "至少一个维度未获 PASS")]):
        x=94+i*598
        if i:
            p.line(x-38, 697, x-38, 858)
        p.t(x, 747, share, 52, color, True)
        p.t(x+247, 754, title, 27, TEXT, True, limit=295)
        p.t(x, 831, detail, 26, MUTED, limit=540)
    p.finish("review", "27 份首稿都达到 3/5。第 15、23 关因完成动作缺乏获胜证据退修，第 39 关因 L1 发现反馈矛盾退修。",
             "来源   s7-course-r1 / C2 / stages.jsonl   /   采用 3/5 阈值，无单项必过   /   决策由程序综合 L1 与 L2 作出")

def failures():
    p = Chart(9, "失败诊断", "74 次失败中，有 46 次未能拿到第一件目标物",
              "按扩样两轮、两组首评失败轨迹的首个未完成阶段归类。以下为失败尝试次数，重复任务可能多次出现。")
    f = D["failures"]
    values = [f["no_target_pickup_available"]+f["pickup_available_not_taken"], f["target_picked_no_lamp_on"],
              f["second_item_not_picked"], f["target_not_processed"], f["destination_not_reached"]]
    labels = ["首件目标未拿到", "拿到目标但未观察到开灯", "未拿到第二件", "未正确加工目标", "未完成最终交付"]
    for j, (title, v) in enumerate(zip(labels, values)):
        y = 372 + j*107
        p.t(90, y, title, 31, INK, j==0)
        p.box(524, y-26, 1536, y+26, SOFT, 3)
        p.box(524, y-26, 524+22*v, y+26, ORANGE if j==0 else BLUE, 3)
        p.t(1632, y, v, 36, INK, True, "r")
        p.t(1822, y, f"{v/sum(values):.1%}", 32, MUTED, True, "r")
    p.t(523, 865, "首件未拿到的 46 次中，43 次未出现合法拾取命令，3 次有命令却没拿。", 27, TEXT)
    p.finish("failures", "卡在取物之前的轨迹最多。缺少合法拾取命令并不能证明模型从未在文字观察中看到目标。",
             "来源   s7-expansion-analysis.json   /   四组共 192 条首评，成功 118 次，失败 74 次   /   根据实际命令和环境反馈识别")


def cost():
    p = Chart(10, "全流程开销", "三轮门控组的首评用量都较低，计入学习后都更高",
              "每组已知 Token 总量，单位为百万。各轮学习与首评任务数不同，只在同一轮内横向比较。")
    colors = ["#788DA6", BLUE, ORANGE, TEAL]
    for x,label,c in zip([276,592,992,1358],["学习动作", "生成、修订及重试", "Reviewer 评审", "冻结首评"],colors):
        p.key(x, 332, c, label)
    for i, (name,title) in enumerate(ROUNDS):
        p.t(90, 458+i*156, title, 30, INK, True)
        values = D["costs"][name]
        for j, g in enumerate(("C1","C2")):
            y = 424+i*156+j*68
            p.t(261, y, g, 29, COL[g], True)
            x=346
            for color,k in zip(colors, ("action", "generator", "reviewer", "evaluation")):
                v=values[g][k]/1e6
                if not v:
                    continue
                w=v*158
                p.box(x, y-26, x+w-2, y+26, color, 2)
                if w>84:
                    p.center(x+w/2, y, f"{v:.2f}", 25, PAPER, True)
                x+=w
            p.t(x+15, y, f"{values[g]['total']/1e6:.3f}", 29, INK, True)
        change=values["C2"]["total"]/values["C1"]["total"]-1
        p.t(1828, 458+i*156, f"{change:+.1%}", 37, ORANGE, True, "r")
    p.finish("cost", "课程轮首评少用约 20.5 万 Token，学习却多用约 139.3 万，其中评审占约 92.9 万。",
             "来源   各轮 API 用量账本   /   仅比较 C1 与 C2，剔除补跑   /   课程 C2 学习与首评各有 1 次用量未知   /   条内数字已舍入")


# ---------------------------------------------------------------------------
# 幻灯版插图：与答辩模板配套，无页眉 / 页脚 / 来源注记，直接嵌入 16:9 页面
# ---------------------------------------------------------------------------

SLIDE_OUT = OUT / "slide"
SW, SH = 1680, 730


class SlideChart:
    def __init__(self):
        self.img = Image.new("RGB", (SW * S, SH * S), PAPER)
        self.d = ImageDraw.Draw(self.img)

    def t(self, x, y, s, size=30, color=INK, bold=False, align="l", limit=None):
        f = font(size, bold)
        xy = (int(x * S), int(y * S))
        s = str(s)
        kw = dict(font=f, anchor=align + "m")
        l, top, r, bot = self.d.textbbox(xy, s, **kw)
        if min(l, top) < 0 or r > self.img.width or bot > self.img.height or (limit and r - l > limit * S):
            raise ValueError((s, (r - l) / S, limit))
        self.d.text(xy, s, fill=color, **kw)

    def box(self, x1, y1, x2, y2, color, radius=0):
        self.d.rounded_rectangle(tuple(round(x * S) for x in (x1, y1, x2, y2)), radius * S, fill=color)

    def line(self, x1, y1, x2, y2, color=RULE, w=2):
        self.d.line(tuple(round(x * S) for x in (x1, y1, x2, y2)), fill=color, width=w * S)

    def dot(self, x, y, color, radius=9):
        self.d.ellipse(tuple(round(a * S) for a in (x - radius, y - radius, x + radius, y + radius)),
                       fill=color, outline=PAPER, width=2 * S)

    def center(self, x, y, s, size=30, color=INK, bold=False):
        self.t(x, y, s, size, color, bold, "m")

    def group(self, x, y, g, size=31):
        self.t(x, y, g, size, COL[g], True)
        self.t(x + 76, y, NAME[g], size - 4, TEXT)

    def key(self, x, y, color, label, size=25):
        self.box(x, y - 10, x + 20, y + 10, color, 3)
        self.t(x + 34, y, label, size, TEXT)

    def save(self, stem):
        SLIDE_OUT.mkdir(parents=True, exist_ok=True)
        self.img.resize((SW, SH), Image.Resampling.LANCZOS).save(SLIDE_OUT / f"{stem}.png")


def slide_success():
    p = SlideChart()
    x, w = 360, 1080
    for i in range(5):
        xx = x + i * w / 4
        p.center(xx, 60, f"{i * 25}%", 26, MUTED)
        p.line(xx, 92, xx, 655)
    for j, g in enumerate(GROUPS):
        y = 180 + j * 125
        p.group(60, y, g)
        a = C[g]
        r = a["wins"] / a["n"]
        p.box(x, y - 36, x + w * r, y + 36, COL[g], 8)
        p.t(x + w * r + 26, y, f"{r:.1%}", 40, COL[g], True)
        p.t(1640, y, f"{a['wins']} / {a['n']}", 38, INK, True, "r")
    p.save("success")


def slide_steps():
    p = SlideChart()
    p.t(60, 60, "平均决策次数 / 步", 28, INK, True)
    for i, g in enumerate(GROUPS):
        y = 175 + i * 120
        v = C[g]["steps"]
        p.t(60, y, g, 32, COL[g], True)
        p.t(118, y, NAME[g], 26, TEXT)
        p.box(360, y - 24, 360 + 26 * v, y + 24, COL[g], 6)
        p.t(360 + 26 * v + 22, y, f"{v:.2f}", 32, COL[g], True)
    for v in (0, 5, 10, 15):
        p.center(360 + 26 * v, 668, v, 24, MUTED)

    p.t(880, 60, "累计成功数 / 关", 28, INK, True)
    p.key(1210, 64, ORANGE, "C1 仅 L0", 24)
    p.key(1420, 64, TEAL, "C2 加门控", 24)
    X = lambda n: 940 + 33 * n
    Y = lambda n: 610 - 10.2 * n
    for v in range(0, 41, 10):
        p.line(X(0), Y(v), X(20), Y(v))
        p.t(922, Y(v), v, 24, MUTED, align="r")
    for n in (0, 5, 10, 15, 20):
        p.center(X(n), 650, f"{n} 步", 24, MUTED)
    for g in ("C1", "C2"):
        a = C[g]["by_step"]
        for i in range(1, 21):
            p.line(X(i - 1), Y(a[i - 1]), X(i), Y(a[i]), COL[g], 6)
        for i in (10, 20):
            p.dot(X(i), Y(a[i]), COL[g], 12)
            p.center(X(i), Y(a[i]) + (-36 if g == "C2" else 38), a[i], 28, COL[g], True)
    p.save("steps")


def slide_topk():
    p = SlideChart()
    ks = (1, 3, 5)
    base_y, top = 606, 112

    p.t(60, 60, "成功率", 28, INK, True)
    for v in (0, .2, .4, .6, .8):
        yy = base_y - (base_y - top) * v / 0.8
        p.line(110, yy, 720, yy)
        p.t(92, yy, f"{v:.0%}", 22, MUTED, align="r")
    for i, k in enumerate(ks):
        x = 180 + i * 185
        a = K[f"C-K{k}"]
        r = a["wins"] / 60
        h = (base_y - top) * r / 0.8
        p.box(x, base_y - h, x + 112, base_y, COL["B"], 6)
        p.center(x + 56, base_y - h - 34, f"{r:.1%}", 31, COL["B"], True)
        p.center(x + 56, 642, f"K={k}", 27, INK, True)
        p.center(x + 56, 686, f"{a['wins']} / 60 关", 23, MUTED)

    p.t(880, 60, "每关累计 Token", 28, INK, True)
    vals = [(K[f"C-K{k}"]["inputs"] + K[f"C-K{k}"]["outputs"]) / 60 for k in ks]
    for v in (0, 10000, 20000, 30000):
        yy = base_y - (base_y - top) * v / 35000
        p.line(930, yy, 1580, yy)
        p.t(912, yy, f"{v:,}", 22, MUTED, align="r")
    for i, k in enumerate(ks):
        x = 1010 + i * 185
        v = vals[i]
        h = (base_y - top) * v / 35000
        p.box(x, base_y - h, x + 112, base_y, COL["C2"], 6)
        p.center(x + 56, base_y - h - 34, f"{v:,.0f}", 30, COL["C2"], True)
        p.center(x + 56, 642, f"K={k}", 27, INK, True)
        p.center(x + 56, 686, f"注入 {K[f'C-K{k}']['injected']:.2f} 条", 23, MUTED)

    p.line(800, 84, 800, 700)
    p.save("topk")


def main():
    OUT.mkdir(exist_ok=True)
    for draw in (success, categories, steps, tokens, topk, pairs, evolution, review, failures, cost):
        draw()
        print(draw.__name__)
    for draw in (slide_success, slide_steps, slide_topk):
        draw()
        print(draw.__name__ + " (slide)")


if __name__ == "__main__":
    main()
