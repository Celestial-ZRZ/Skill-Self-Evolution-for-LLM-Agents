#!/usr/bin/env python3
"""生成 S8 结项答辩 PPT 与答辩讲稿（国际学术风格 · 精简版 25 页）。

依据 reports/s8/结项答辩PPT大纲.md、figures/ 与 data/ 下的冻结数据。
视觉：16:9 白底；深海军蓝 #163A5F、科技蓝 #2676A8、橙 #E69A42；微软雅黑 + Consolas。
原则：一页一个论断；页面只留关键数字、图表、流程与结论；解释、口径与细节写入讲稿备注。
可运行环境变量：S8_SLIDES_DIR（输出目录，默认 reports/s8/slides/）。

在仓库根目录运行：
  python -B reports/s8/tools/build_slides.py
"""

from __future__ import annotations

import os
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

__all__ = ["build"]

ROOT = Path(__file__).resolve().parents[3]
S8_DIR = ROOT / "reports" / "s8"
FIG_DIR = S8_DIR / "figures"
SLIDES_DIR = Path(os.environ.get("S8_SLIDES_DIR", str(S8_DIR / "slides")))
PPTX_PATH = SLIDES_DIR / "结项答辩PPT.pptx"
SCRIPT_PATH = SLIDES_DIR / "答辩讲稿.md"

FONT = "微软雅黑"
CODE_FONT = "Consolas"

NAVY = RGBColor(0x16, 0x3A, 0x5F)
TECH = RGBColor(0x26, 0x76, 0xA8)
ORANGE = RGBColor(0xE6, 0x9A, 0x42)
INK = RGBColor(0x1F, 0x2A, 0x37)
BODY = RGBColor(0x33, 0x47, 0x5B)
MUTED = RGBColor(0x6B, 0x7A, 0x8A)
LINE = RGBColor(0xD9, 0xE2, 0xEA)
BG = RGBColor(0xF4, 0xF6, 0xF8)
HILITE = RGBColor(0xFD, 0xF3, 0xE6)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
# 组别色（与 figures/slide 插图一致）
GRAY_A = RGBColor(0x8C, 0x99, 0xA6)
BLUE_B = NAVY
ORANGE_C1 = TECH
TEAL_C2 = ORANGE

W, H = 13.333, 7.5
TOTAL = 25
X0, X1 = 0.75, 12.65
CW = X1 - X0

NOTES: dict[int, tuple[str, str]] = {}
prs = None


# ---------------------------------------------------------------------------
# 基础绘图工具
# ---------------------------------------------------------------------------

def R(text, size=16, color=INK, bold=False, font=FONT, italic=False):
    return {"text": text, "size": size, "color": color, "bold": bold,
            "font": font, "italic": italic}


def P(*runs, align=PP_ALIGN.LEFT, line_spacing=1.0, space_after=0, space_before=0):
    return {"runs": list(runs), "align": align, "line_spacing": line_spacing,
            "space_after": space_after, "space_before": space_before}


def _apply_run_font(run, spec):
    f = run.font
    f.size = Pt(spec["size"])
    f.bold = spec["bold"]
    f.italic = spec.get("italic", False)
    f.color.rgb = spec["color"]
    name = spec["font"]
    f.name = name
    rPr = run._r.get_or_add_rPr()
    latin = rPr.find(qn("a:latin"))
    if latin is None:
        latin = rPr.makeelement(qn("a:latin"), {})
        rPr.append(latin)
    latin.set("typeface", name)
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = rPr.makeelement(qn("a:ea"), {})
        rPr.append(ea)
    ea.set("typeface", FONT if name == CODE_FONT else name)


def textbox(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.TOP, margin=0.0):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(margin)
    tf.margin_top = tf.margin_bottom = Inches(margin)
    tf.vertical_anchor = anchor
    for i, pdef in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = pdef.get("align", PP_ALIGN.LEFT)
        p.line_spacing = pdef.get("line_spacing", 1.0)
        if pdef.get("space_after"):
            p.space_after = Pt(pdef["space_after"])
        if pdef.get("space_before"):
            p.space_before = Pt(pdef["space_before"])
        for spec in pdef["runs"]:
            run = p.add_run()
            run.text = spec["text"]
            _apply_run_font(run, spec)
    return tb


def txt(slide, x, y, w, h, text, size=16, color=INK, bold=False, font=FONT,
        align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.MIDDLE, margin=0.0,
        line_spacing=1.0, italic=False):
    paras = [P(R(line, size, color, bold, font, italic), align=align, line_spacing=line_spacing)
             for line in text.split("\n")]
    return textbox(slide, x, y, w, h, paras, anchor=anchor, margin=margin)


def rect(slide, x, y, w, h, fill=None, line=None, line_w=1.0):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.shadow.inherit = False
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(line_w)
    return shp


def box(slide, x, y, w, h, text, size=16, color=INK, bold=False,
        edge=LINE, edge_w=1.0, fill=WHITE, align=PP_ALIGN.CENTER, line_spacing=1.1):
    shp = rect(slide, x, y, w, h, fill=fill, line=edge, line_w=edge_w)
    tf = shp.text_frame
    tf.margin_left = tf.margin_right = Inches(0.06)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    for i, line_text in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        run = p.add_run()
        run.text = line_text
        _apply_run_font(run, R(line_text, size, color, bold))
    return shp


def line(slide, x1, y1, x2, y2, color=LINE, w=1.0, arrow=False):
    conn = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    conn.line.color.rgb = color
    conn.line.width = Pt(w)
    if arrow:
        ln = conn.line._get_or_add_ln()
        tail = ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"})
        ln.append(tail)
    return conn


def caption(slide, x, y, w, text, align=PP_ALIGN.LEFT):
    txt(slide, x, y, w, 0.26, text, size=10.5, color=MUTED, align=align)


# ---------------------------------------------------------------------------
# 页面骨架：页眉 / 页码
# ---------------------------------------------------------------------------

def new_page(title=None, tag=None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    if title is not None:
        rect(slide, X0, 0.44, 0.075, 0.40, fill=ORANGE)
        txt(slide, X0 + 0.22, 0.32, 10.4, 0.64, title, size=27, color=NAVY, bold=True,
            anchor=MSO_ANCHOR.MIDDLE)
        if tag:
            txt(slide, 9.9, 0.46, 2.75, 0.34, tag, size=10.5, color=MUTED,
                align=PP_ALIGN.RIGHT)
        line(slide, X0, 1.18, X1, 1.18, color=LINE, w=1.0)
    page = len(prs.slides)
    txt(slide, 10.4, 7.08, 2.25, 0.26, f"{page:02d} / {TOTAL:02d}", size=9.5,
        color=MUTED, align=PP_ALIGN.RIGHT)
    return slide


def set_notes(slide, title, text):
    slide.notes_slide.notes_text_frame.text = text.strip()
    NOTES[len(prs.slides)] = (title, text.strip())


# ---------------------------------------------------------------------------
# 01 封面
# ---------------------------------------------------------------------------

def slide_cover():
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    rect(slide, 0, 0, W, 0.14, fill=NAVY)
    rect(slide, 0, H - 0.14, W, 0.14, fill=NAVY)

    txt(slide, 0.9, 1.95, 11.5, 1.05, "经验怎样成为可靠的技能？", size=42, color=NAVY, bold=True)
    txt(slide, 0.9, 3.10, 11.5, 0.6, "基于证据质量门控的 LLM 智能体 Skill 自进化",
        size=22, color=TECH)
    rect(slide, 0.92, 3.92, 1.5, 0.06, fill=ORANGE)
    txt(slide, 0.9, 4.34, 8.4, 0.42, "汇报人：蒋豪", size=17, color=NAVY, bold=True)
    txt(slide, 0.9, 4.84, 8.4, 0.38, "【第2组】　成员：【赵睿哲、蒋豪、李子珅】",
        size=14, color=BODY)
    txt(slide, 0.9, 5.28, 8.4, 0.36, "2026 年 12 月", size=13, color=MUTED)

    set_notes(slide, "01 封面", """
【建议用时】约 20 秒

各位老师好。我们的项目题目是《经验怎样成为可靠的技能？——基于证据质量门控的 LLM 智能体 Skill 自进化》。

我们想回答一个具体的问题：智能体怎样把一次任务里的成功或失败，沉淀成下一次可用的经验，同时又避免把一次巧合写成通用规则。接下来按“背景与问题、系统设计与方法、实验设计与结果、讨论与结论”四部分汇报。
""")


# ---------------------------------------------------------------------------
# 02 汇报目录
# ---------------------------------------------------------------------------

TOC = [
    ("01", "研究背景与科学问题", "03 – 07"),
    ("02", "系统设计与方法", "08 – 11"),
    ("03", "实验设计与结果", "12 – 16"),
    ("04", "讨论与结论", "17 – 20"),
]


def slide_toc():
    slide = new_page("汇报目录", "CONTENTS")
    for i, (num, title, pages) in enumerate(TOC):
        ry = 1.62 + i * 1.14
        txt(slide, X0, ry, 0.9, 0.82, num, size=26, color=NAVY, bold=True)
        txt(slide, X0 + 0.95, ry, 7.6, 0.82, title, size=22, color=INK, bold=True)
        txt(slide, 10.3, ry, 2.3, 0.82, f"P.{pages}", size=14, color=MUTED,
            align=PP_ALIGN.RIGHT)
        line(slide, X0, ry + 0.98, X1, ry + 0.98, color=LINE, w=1.0)
    txt(slide, X0, 6.38, CW, 0.32, "参考文献与附录　P.21 – 24（备查，不计入正式章节）",
        size=11, color=MUTED)

    set_notes(slide, "02 汇报目录", """
【建议用时】约 15 秒

汇报分四部分：研究背景与科学问题；系统设计与方法；实验设计与结果；讨论与结论。参考文献与附录放在最后备查。
""")


# ---------------------------------------------------------------------------
# 03 研究背景
# ---------------------------------------------------------------------------

def slide_background():
    slide = new_page("研究背景：LLM 智能体需要可复用的经验", "研究背景与问题")

    blocks = [
        ("背景", "LLM 智能体以“观察—动作—反馈”循环完成长程任务，经验目前只存在于上下文里。"),
        ("瓶颈", "任务结束轨迹随之丢弃，同类任务无法复用已有做法，错误也难以避免。"),
        ("需求", "把经验写入外部技能库才能跨任务复用；写入之前必须先判断经验是否可信。"),
    ]
    for i, (label, text) in enumerate(blocks):
        by = 1.42 + i * 1.48
        rect(slide, X0, by + 0.06, 0.06, 0.34, fill=NAVY)
        txt(slide, X0 + 0.18, by, 2.4, 0.34, label, size=15, color=NAVY, bold=True)
        txt(slide, X0 + 0.18, by + 0.4, 5.6, 0.9, text, size=16.5, color=BODY,
            line_spacing=1.35, anchor=MSO_ANCHOR.TOP)

    cx, cw = 7.55, 4.9
    box(slide, cx, 1.45, 2.0, 0.72, "任务轨迹", size=15, edge=LINE)
    line(slide, cx + 1.0, 2.17, cx + 1.0, 2.47, color=MUTED, w=1.0, arrow=True)
    box(slide, cx, 2.47, 2.0, 0.72, "经验条目", size=15, edge=LINE)
    line(slide, cx + 1.0, 3.19, cx + 1.0, 3.49, color=MUTED, w=1.0, arrow=True)
    box(slide, cx, 3.49, 2.0, 0.72, "写入前校验？", size=15, color=ORANGE, bold=True,
        edge=ORANGE, edge_w=1.3)
    line(slide, cx + 1.0, 4.21, cx + 1.0, 4.51, color=MUTED, w=1.0, arrow=True)
    box(slide, cx, 4.51, 2.0, 0.72, "技能库", size=15, color=NAVY, bold=True, edge=NAVY)
    line(slide, cx + 2.0, 4.87, cx + 2.45, 4.87, color=MUTED, w=1.0, arrow=True)
    box(slide, cx + 2.47, 4.51, 1.95, 0.72, "下一任务", size=15, edge=LINE)
    caption(slide, cx, 5.45, cw, "图 1　经验写入技能库的关键环节")

    set_notes(slide, "03 研究背景与研究意义", """
【建议用时】约 30 秒

大模型智能体执行任务时，靠的是“观察—动作—反馈”循环：它看到环境描述，选一个动作，环境返回新观察。问题是，任务一结束，这次任务的完整轨迹就留在上下文里，下一个同类任务又要从零开始。

如果把过往经验写进外部技能库，下一个任务就能先检索再执行；但这里有一个关键环节：写入之前必须判断这条经验是否可信。一次成功可能只是偶然走通，直接写成通用规则就会污染整个技能库。这就是本工作的出发点。
""")


# ---------------------------------------------------------------------------
# 04 国内外研究现状
# ---------------------------------------------------------------------------

def slide_related():
    slide = new_page("研究现状：经验学习已有多种路线，更新环节缺少校验", "研究背景与问题")

    headers = ["工作", "经验来源与存储", "更新校验", "版本管理"]
    rows = [
        ("ReAct", "上下文内推理轨迹", "未设置", "未设置"),
        ("Reflexion", "语言化反思，情景记忆", "未设置", "未设置"),
        ("ExpeL", "多任务轨迹抽取经验条目", "未设置独立评审", "未设置"),
        ("Voyager", "自主探索生成技能代码", "执行反馈自校验", "未设置不可变版本"),
        ("本工作", "单关轨迹 + 规则派生经验", "L0 / L1 / L2 三层证据门控", "不可变快照 + 原子发布"),
    ]
    col_w = [1.85, 3.55, 3.55, 3.05]
    tbl = slide.shapes.add_table(6, 4, Inches(X0), Inches(1.45), Inches(CW), Inches(3.85)).table
    for ci, w in enumerate(col_w):
        tbl.columns[ci].width = Inches(w)
    tbl.rows[0].height = Inches(0.55)
    for ri in range(1, 6):
        tbl.rows[ri].height = Inches(0.66)
    for ci, h in enumerate(headers):
        cell = tbl.cell(0, ci)
        cell.fill.solid(); cell.fill.fore_color.rgb = NAVY
        cell.margin_left = cell.margin_right = Inches(0.1)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        run = cell.text_frame.paragraphs[0].add_run(); run.text = h
        _apply_run_font(run, R(h, 14, WHITE, True))
    for ri, row in enumerate(rows, start=1):
        last = ri == len(rows)
        for ci, value in enumerate(row):
            cell = tbl.cell(ri, ci)
            cell.fill.solid()
            cell.fill.fore_color.rgb = HILITE if last else (BG if ri % 2 else WHITE)
            cell.margin_left = cell.margin_right = Inches(0.1)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            run = cell.text_frame.paragraphs[0].add_run(); run.text = value
            _apply_run_font(run, R(value, 13.5, NAVY if last or ci == 0 else BODY, last))
    txt(slide, X0, 5.52, CW, 0.42, "切入点：把“经验能否写入”做成可核验、可拒绝、可回溯的决策。",
        size=17, color=NAVY, bold=True)
    caption(slide, X0, 6.02, CW, "表 1　代表性经验学习方法与本工作的对比")

    set_notes(slide, "04 国内外研究现状", """
【建议用时】约 30 秒

现有研究已经探索了上下文反思、情景记忆、经验抽取和自主技能积累等不同路线；表中的“未设置”只表示本文比较范围内未涉及，并非对这些工作的绝对判断。可以看到，经验写入环节的独立证据核验、版本管理和回滚机制仍有进一步研究空间——这正是我们的切入点：把“经验能否写入”做成可核验、可拒绝、可回溯的决策。
""")


# ---------------------------------------------------------------------------
# 05 现有研究存在的问题
# ---------------------------------------------------------------------------

def slide_problems():
    slide = new_page("现有研究存在的问题", "研究背景与问题")

    cols = [
        ("01", "经验可信性", "单次成功不等于可靠经验"),
        ("02", "更新可控性", "缺少独立证据核验"),
        ("03", "版本可追溯性", "缺少版本管理与回滚"),
    ]
    for i, (num, head, body) in enumerate(cols):
        cx = X0 + i * 4.0
        line(slide, cx, 1.62, cx + 0.75, 1.62, color=ORANGE, w=2.4)
        txt(slide, cx, 1.80, 2.0, 0.62, num, size=34, color=NAVY, bold=True)
        txt(slide, cx, 2.56, 3.55, 0.46, head, size=20, color=NAVY, bold=True)
        txt(slide, cx, 3.14, 3.55, 0.9, body, size=16, color=BODY,
            line_spacing=1.35, anchor=MSO_ANCHOR.TOP)

    line(slide, X0, 5.02, X1, 5.02, color=LINE, w=1.0)
    txt(slide, X0, 5.36, CW, 0.5,
        "核心需求：建立受控、可审计的 Skill 更新机制。",
        size=19, color=NAVY, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, "05 现有研究存在的问题", """
【建议用时】约 30 秒

现有方法主要面临三个问题：经验可信性——单次成功不一定意味着经验可靠；更新可控性——缺少独立证据核验，证据不足的提案拦不下来；版本可追溯性——缺少版本管理与回滚，看到成绩差异时无法判断来自哪个版本。因此，我们希望建立受控、可审计的 Skill 更新机制。
""")


# ---------------------------------------------------------------------------
# 06 核心科学问题
# ---------------------------------------------------------------------------

def slide_question():
    slide = new_page("核心科学问题", "研究背景与问题")

    box(slide, 3.65, 1.55, 6.0, 1.45,
        "怎样把单次任务经验，变成可信、可迁移、可审查的 Skill 更新？",
        size=19.5, color=NAVY, bold=True, edge=NAVY, edge_w=1.4, fill=BG, line_spacing=1.25)

    branches = [
        ("Q1", "经验可信吗？"),
        ("Q2", "更新可控吗？"),
        ("Q3", "增益可测吗？"),
    ]
    xs = [X0, 4.75, 8.75]
    line(slide, 6.65, 3.00, 6.65, 3.50, color=MUTED, w=1.0)
    line(slide, 2.62, 3.50, 10.62, 3.50, color=MUTED, w=1.0)
    for (q, head), bx in zip(branches, xs):
        line(slide, bx + 1.87, 3.50, bx + 1.87, 4.00, color=MUTED, w=1.0, arrow=True)
        rect(slide, bx, 4.04, 3.75, 1.05, fill=WHITE, line=LINE, line_w=1.0)
        rect(slide, bx, 4.04, 0.07, 1.05, fill=NAVY)
        txt(slide, bx + 0.26, 4.04, 0.62, 1.05, q, size=14, color=ORANGE, bold=True)
        txt(slide, bx + 0.86, 4.04, 2.75, 1.05, head, size=20, color=NAVY, bold=True)

    caption(slide, X0, 5.44, CW, "图 2　核心科学问题与三个子问题")

    set_notes(slide, "06 核心科学问题", """
【建议用时】约 35 秒

核心科学问题是：怎样把单次任务经验，变成可信、可迁移、可审查的 Skill 更新？拆成三个子问题：Q1 经验可信吗，Q2 更新可控吗，Q3 增益可测吗。

重点解释第三个问题：技能库本身就能带来提升，质量门控是在其上叠加的；如果不把两者分开，实验中看到的差异就无法归因。所以我们需要对照组设计，把“技能库的作用”和“门控的增量作用”分开测量。
""")


# ---------------------------------------------------------------------------
# 07 研究目标与研究内容
# ---------------------------------------------------------------------------

def slide_goals():
    slide = new_page("研究目标与研究内容", "研究背景与问题")

    line(slide, 6.45, 1.45, 6.45, 6.1, color=LINE, w=1.0)

    txt(slide, X0, 1.42, 4.0, 0.36, "研究目标", size=16, color=NAVY, bold=True)
    line(slide, X0, 1.82, X0 + 1.0, 1.82, color=NAVY, w=1.4)
    goals = [
        "建立可运行的单关执行与跨关学习闭环",
        "建立三层证据质量门控与版本化发布机制",
        "用四组对照量化门控的增益与作用边界",
    ]
    for i, g in enumerate(goals):
        gy = 2.10 + i * 1.34
        txt(slide, X0, gy, 0.55, 0.5, str(i + 1), size=22, color=ORANGE, bold=True)
        txt(slide, X0 + 0.55, gy, 4.85, 0.9, g, size=16.5, color=INK, bold=True,
            line_spacing=1.3, anchor=MSO_ANCHOR.TOP)

    txt(slide, 6.85, 1.42, 4.0, 0.36, "研究内容", size=16, color=NAVY, bold=True)
    line(slide, 6.85, 1.82, 6.85 + 1.0, 1.82, color=NAVY, w=1.4)
    contents = [
        ("A", "执行闭环", "Agent Loop · 任务日志 · 经验派生"),
        ("B", "质量门控", "L0 / L1 / L2 · 确定性裁决 · 原子发布"),
        ("C", "配对评估", "四组对照 · 配对检验 · 步数与成本"),
    ]
    for i, (code, head, body) in enumerate(contents):
        cy = 2.10 + i * 1.34
        txt(slide, 6.85, cy, 0.42, 0.4, code, size=18, color=ORANGE, bold=True)
        txt(slide, 7.32, cy, 4.5, 0.38, head, size=16.5, color=INK, bold=True)
        txt(slide, 7.32, cy + 0.42, 4.9, 0.72, body, size=14, color=BODY,
            line_spacing=1.3, anchor=MSO_ANCHOR.TOP)

    set_notes(slide, "07 研究目标与研究内容", """
【建议用时】约 30 秒

研究目标有三条：建立可运行的单关执行与跨关学习闭环；建立三层证据质量门控与版本化发布机制；用四组对照量化门控的增益与作用边界。

对应三项研究内容：A 执行闭环、B 质量门控、C 配对评估。具体术语在后两页展开。
""")


# ---------------------------------------------------------------------------
# 08 总体技术路线
# ---------------------------------------------------------------------------

def slide_route():
    slide = new_page("总体技术路线：执行—学习—评估三闭环", "系统设计与方法")

    txt(slide, X0, 1.42, 3.0, 0.34, "① 单关执行", size=16, color=NAVY, bold=True)
    steps1 = ["观察与目标", "检索 Skill", "选择动作", "环境反馈"]
    xs1 = [X0, 2.85, 4.95, 7.05]
    for i, label in enumerate(steps1):
        box(slide, xs1[i], 1.92, 1.80, 0.95, label, size=15, edge=NAVY if i == 1 else LINE)
        if i < 3:
            line(slide, xs1[i] + 1.80, 2.39, xs1[i + 1] - 0.02, 2.39, color=MUTED, w=1.0, arrow=True)

    txt(slide, X0, 3.30, 5.0, 0.34, "② 跨关学习", size=16, color=NAVY, bold=True)
    steps2 = ["轨迹", "经验", "提案", "审查", "新快照"]
    xs2 = [X0, 2.45, 4.15, 5.85, 7.55]
    for i, label in enumerate(steps2):
        edge = ORANGE if i == 3 else LINE
        color = ORANGE if i == 3 else INK
        box(slide, xs2[i], 3.80, 1.52, 0.95, label, size=15, color=color,
            bold=(i == 3), edge=edge, edge_w=1.4 if i == 3 else 1.0)
        if i < 4:
            line(slide, xs2[i] + 1.52, 4.27, xs2[i + 1] - 0.02, 4.27, color=MUTED, w=1.0, arrow=True)

    line(slide, 9.85, 1.42, 9.85, 6.05, color=LINE, w=1.0)
    txt(slide, 10.15, 1.42, 2.5, 0.34, "③ 评估（只读）", size=16, color=NAVY, bold=True)
    line(slide, 10.15, 1.86, 10.15 + 1.0, 1.86, color=NAVY, w=1.4)
    items = ["冻结快照", "评估期间不更新", "学习池与评估池分离", "成功 = 环境 won=true"]
    for i, label in enumerate(items):
        txt(slide, 10.15, 2.16 + i * 0.78, 2.5, 0.44, label, size=14.5,
            color=INK if i == 0 else BODY, bold=(i == 0))

    caption(slide, X0, 5.58, CW, "图 3　单关执行、跨关学习与只读评估的关系")

    set_notes(slide, "08 总体技术路线", """
【建议用时】约 45 秒

技术路线分三段，三段之间是递进关系。第一段是单关执行：观察、检索、动作、反馈循环，模型参数固定，学习发生在外部技能库。第二段是跨关学习，发生在一关结束之后：轨迹沉淀为可审查的经验条目，生成更新提案，经质量门控审查后发布新的快照，供下一个学习任务使用；更新由确定性更新器执行，支持新增、修订、退役与不变。第三段是只读评估：只读学习结束后的冻结快照，评估期间不更新技能库，学习池与评估池房间互斥，保证同关可以逐关配对，也能回溯当时注入了哪个版本。
""")


# ---------------------------------------------------------------------------
# 09 关键设计：版本化快照与检索注入
# ---------------------------------------------------------------------------

def slide_design_version():
    slide = new_page("关键设计：版本化快照与检索注入", "系统设计与方法")

    txt(slide, X0, 1.38, 4.0, 0.34, "技能版本演化（定位目标，中文意译）",
        size=14.5, color=MUTED, bold=True)
    rect(slide, X0, 1.92, 2.25, 2.0, fill=BG, line=LINE, line_w=1.0)
    txt(slide, X0 + 0.18, 2.02, 1.9, 0.3, "种子 v1", size=12.5, color=MUTED, bold=True)
    txt(slide, X0 + 0.18, 2.38, 1.95, 1.3, "逐个检查可能放置物体的位置",
        size=17, color=INK, bold=True, line_spacing=1.3, anchor=MSO_ANCHOR.TOP)
    line(slide, X0 + 2.27, 2.64, X0 + 2.65, 2.30, color=ORANGE_C1, w=1.3, arrow=True)
    line(slide, X0 + 2.27, 3.26, X0 + 2.65, 3.60, color=ORANGE, w=1.3, arrow=True)
    rect(slide, X0 + 2.68, 1.92, 3.25, 1.32, fill=WHITE, line=LINE, line_w=1.0)
    txt(slide, X0 + 2.85, 2.00, 2.9, 0.3, "C1 · 仅 L0 ｜ v9", size=13, color=ORANGE_C1, bold=True)
    txt(slide, X0 + 2.85, 2.36, 2.95, 0.78, "建议尽早检查任务指定的目的地",
        size=15, color=INK, bold=True, line_spacing=1.25, anchor=MSO_ANCHOR.TOP)
    rect(slide, X0 + 2.68, 3.44, 3.25, 1.32, fill=WHITE, line=LINE, line_w=1.0)
    txt(slide, X0 + 2.85, 3.52, 2.9, 0.3, "C2 · 加门控 ｜ v12", size=13, color=ORANGE, bold=True)
    txt(slide, X0 + 2.85, 3.88, 2.95, 0.78, "优先检查可能冷藏食物的设备；其他情形先看开放表面",
        size=13.5, color=INK, bold=True, line_spacing=1.25, anchor=MSO_ANCHOR.TOP)
    caption(slide, X0, 4.94, 5.95, "图 4　课程轮学习后的技能版本")

    line(slide, 6.95, 1.38, 6.95, 6.2, color=LINE, w=1.0)
    txt(slide, 7.2, 1.38, 5.0, 0.34, "检索注入（InjectedContext）", size=14.5,
        color=MUTED, bold=True)
    rect(slide, 7.2, 1.88, 5.45, 2.35, fill=BG, line=LINE, line_w=1.0)
    code = [
        "InjectedContext",
        "1. alfworld-locate-object@v9",
        "   When: 需要定位任务目标物体时",
        "   Do:   尽早检查任务指定的目的地",
    ]
    paras = [P(R(s, 13, INK, font=CODE_FONT), line_spacing=1.45) for s in code]
    textbox(slide, 7.42, 2.08, 5.05, 2.0, paras)
    caption(slide, 7.2, 4.36, 5.45, "代码 1　注入文本只给原则（When / Do），不含实例命令")

    set_notes(slide, "09 关键设计：版本化快照与检索注入", """
【建议用时】约 45 秒

左边是技能版本演化：两组从同一份种子副本出发，经过 48 个学习任务，走成了两个版本——C1 做到 v9，C2 到 v12。两组最终都保留 5 条 Skill，只看条数会以为没有变化，真正要看版本内容；版本号只反映修订频率，不代表质量。

右边是执行期的注入渲染：这里采用 When / Do 形式注入抽象操作原则，不直接写入具体实例命令，从而保证技能具有一定的可迁移性；若提案包含不符合契约要求的具体实例命令，会在 L0 检查阶段被拒绝。快照带 SHA-256 摘要与父链，用于追溯当时注入的版本，具体校验实现放在附录第 23 页。
""")


# ---------------------------------------------------------------------------
# 10 方法核心：三层证据质量门控
# ---------------------------------------------------------------------------

def slide_gate():
    slide = new_page("方法核心：三层证据质量门控与确定性裁决", "系统设计与方法")

    txt(slide, X0, 1.36, CW, 0.36,
        "输入：当前经验 ＋ 历史经验（最多 5 条）　→　Generator 生成提案　→　更新提案",
        size=14.5, color=BODY)
    line(slide, X0, 1.92, X1, 1.92, color=LINE, w=1.0)

    layers = [
        ("L0", "基础合法性", "格式 · 来源 · 版本 · 操作枚举"),
        ("L1", "事实核验", "动作 · 反馈 · 任务要求（回看原始运行）"),
        ("L2", "五维评审", "证据一致性 · 可泛化性 · 可执行性 · 适用条件 · 库内一致性（≥ 3/5，且无必过维度失败）"),
    ]
    for i, (code, head, desc) in enumerate(layers):
        ly = 2.25 + i * 1.10
        txt(slide, X0, ly, 0.65, 0.66, code, size=20, color=NAVY, bold=True)
        txt(slide, X0 + 0.65, ly, 2.0, 0.66, head, size=19, color=NAVY, bold=True)
        txt(slide, X0 + 2.65, ly, 9.3, 0.66, desc, size=15.5, color=BODY)
        line(slide, X0, ly + 0.80, X1, ly + 0.80, color=LINE, w=1.0)
        if i < 2:
            line(slide, X0 + 0.25, ly + 0.84, X0 + 0.25, ly + 1.02, color=MUTED, w=1.0, arrow=True)

    txt(slide, X0, 5.86, CW, 0.5,
        "接受 → 发布新快照　　｜　　退回修订一次　　｜　　拒绝 → 保留当前库",
        size=18, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
    caption(slide, X0, 6.46, CW, "图 5　三层检查与三个出口；接受 / 修订 / 拒绝由代码按规则计算")

    set_notes(slide, "10 方法核心：三层证据质量门控", """
【建议用时】约 70 秒

更新提案的输入是当前任务的经验，加上从本会话已持久化训练历史里选出的最多 5 条相关经验；这个 Top-5 是给提案用的历史证据，和执行时注入的 Top-k 条 Skill 是两回事。Generator 只负责提出修改建议。

门控分三层。L0 是确定性基础检查：格式、操作枚举、来源是否存在、数据划分、目标版本和基线快照是否合法。L1 是确定性事实核验：沿着提案声明的来源回看原始运行，检查任务结果、具体动作、环境反馈、任务要求和当时实际注入的 Skill 引用；无法唯一核验时返回 UNVERIFIED。C1 只过 L0，所以它可以发布；C2 还要过 L1 和 L2。

L2 由独立 Reviewer 从五个维度评审：证据一致性、可泛化性、可执行性、适用条件和库内一致性；阈值是至少 3/5 且没有必过维度。程序按规则综合：不可修复的事实矛盾或 L2 不可修复 FAIL 直接拒绝；可修复问题或完成动作缺证据时退回修订一次；修订稿仍需修改则拒绝；通过则接受。每次任务最多一次质量修订，发布采用 PREPARE / COMMIT / RECOVER 原子流程，未提交快照不会自动激活，每任务更新请求还有 12 次尝试硬上限。
""")


# ---------------------------------------------------------------------------
# 11 关键实现：从经验提案到可信发布
# ---------------------------------------------------------------------------

def slide_impl():
    slide = new_page("关键实现：从经验提案到可信发布", "系统设计与方法")

    modules = [
        ("模块一", "Skill 契约与快照管理",
         "固定 Schema、不可变对象、快照摘要校验。", "code 1"),
        ("模块二", "确定性门控裁决",
         "程序执行接受、修订、拒绝决策，LLM 不直接发布。", "decide_gate"),
        ("模块三", "原子发布",
         "PREPARE / COMMIT / RECOVER，支持幂等与回溯。", "publish"),
    ]
    for i, (tag, head, body, _) in enumerate(modules):
        bx = X0 + i * 4.0
        line(slide, bx, 1.70, bx + 0.85, 1.70, color=ORANGE, w=2.4)
        txt(slide, bx, 1.86, 2.0, 0.32, tag, size=13, color=ORANGE, bold=True)
        txt(slide, bx, 2.24, 3.65, 0.62, head, size=20, color=NAVY, bold=True,
            line_spacing=1.2, anchor=MSO_ANCHOR.TOP)
        txt(slide, bx, 2.98, 3.55, 1.3, body, size=15, color=BODY,
            line_spacing=1.4, anchor=MSO_ANCHOR.TOP)

    line(slide, X0, 5.20, X1, 5.20, color=LINE, w=1.0)
    txt(slide, X0, 5.42, CW, 0.5,
        "LLM 负责提出与评审，确定性程序负责裁决与发布。",
        size=19, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
    txt(slide, X0, 6.04, CW, 0.34, "完整代码见附录 P.23", size=11, color=MUTED,
        align=PP_ALIGN.CENTER)

    set_notes(slide, "11 关键实现：从经验提案到可信发布", """
【建议用时】约 45 秒

实现上分三个模块：一是 Skill 契约与快照管理，固定数据结构、不可变对象、快照摘要校验；二是确定性门控裁决，接受、修订、拒绝由程序执行，LLM 只提供语义判断、不直接决定发布；三是原子发布，保证发布过程可恢复、可追踪。

一句话：LLM 负责提出与评审，确定性程序负责裁决与发布。完整代码与执行细节放在附录第 23 页，老师问到具体实现时可以翻过去看。
""")


# ---------------------------------------------------------------------------
# 12 实验设计及评价指标
# ---------------------------------------------------------------------------

def slide_design():
    slide = new_page("实验设计：四组对照与统一评价指标", "实验设计与结果")

    headers = ["组别", "起点", "学习期", "正式评估"]
    rows = [
        ("A  无 Skill", GRAY_A, "无技能", "无", "无注入"),
        ("B  静态 Skill", NAVY, "人工种子 5 条", "固定", "只读"),
        ("C1  动态 · 仅 L0", TECH, "相同种子副本", "48 关，仅 L0", "冻结快照"),
        ("C2  动态 · 加门控", ORANGE, "相同种子副本", "48 关，L0+L1+L2", "冻结快照"),
    ]
    col_w = [2.05, 1.80, 1.90, 1.75]
    tbl = slide.shapes.add_table(5, 4, Inches(X0), Inches(1.45), Inches(7.50), Inches(3.55)).table
    for ci, w in enumerate(col_w):
        tbl.columns[ci].width = Inches(w)
    tbl.rows[0].height = Inches(0.52)
    for ri in range(1, 5):
        tbl.rows[ri].height = Inches(0.74)
    for ci, h in enumerate(headers):
        cell = tbl.cell(0, ci)
        cell.fill.solid(); cell.fill.fore_color.rgb = NAVY
        cell.margin_left = Inches(0.1)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        run = cell.text_frame.paragraphs[0].add_run(); run.text = h
        _apply_run_font(run, R(h, 13.5, WHITE, True))
    for ri, row in enumerate(rows, start=1):
        values = [row[0], row[2], row[3], row[4]]
        for ci, value in enumerate(values):
            cell = tbl.cell(ri, ci)
            cell.fill.solid(); cell.fill.fore_color.rgb = (BG if ri % 2 == 0 else WHITE)
            cell.margin_left = Inches(0.1)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            color = row[1] if ci == 0 else BODY
            run = cell.text_frame.paragraphs[0].add_run(); run.text = value
            _apply_run_font(run, R(value, 13, color, ci == 0))

    line(slide, 8.55, 1.45, 8.55, 6.1, color=LINE, w=1.0)
    txt(slide, 8.85, 1.42, 3.4, 0.34, "评价指标", size=15, color=NAVY, bold=True)
    line(slide, 8.85, 1.80, 9.65, 1.80, color=NAVY, w=1.4)
    metrics = [
        "首次评估成功率（won = true）",
        "配对检验（McNemar 精确检验）",
        "每关决策步数",
        "每关已知 Token 用量",
        "检索上限 K 专项对照",
    ]
    for i, m in enumerate(metrics):
        txt(slide, 8.85, 1.98 + i * 0.46, 3.7, 0.4, "·  " + m, size=14, color=BODY)

    line(slide, 8.85, 4.44, 12.55, 4.44, color=LINE, w=1.0)
    txt(slide, 8.85, 4.56, 3.4, 0.34, "评估集", size=15, color=NAVY, bold=True)
    txt(slide, 8.85, 4.94, 3.75, 1.1,
        "60 关 valid_seen 项目保留集（六类各 10 关）\n学习池 48 关，房间互斥\n评估冻结快照",
        size=13.5, color=BODY, line_spacing=1.45, anchor=MSO_ANCHOR.TOP)

    caption(slide, X0, 5.22, 7.5, "表 2　四组实验设计：A 对 B 看技能库，C1 对 C2 看门控")

    set_notes(slide, "12 实验设计及评价指标", """
【建议用时】约 40 秒

实验在同一批 60 个 ALFWorld valid_seen 项目保留关卡上评估，六类任务各 10 关；学习池是另外 48 关，六类各 8 关，学习池与评估池房间互斥。按真实来源报告，这是项目保留集，不能当作官方 valid_unseen 成绩。

四组设计是为了拆开两个因素：A 无 Skill 是基线；B 使用固定的人工种子 5 条，评估时只读；C1 和 C2 从相同种子副本出发，都在 48 关学习，但 C1 只做 L0 合法性，C2 做 L0+L1+L2 完整门控。这样 A 对 B 看技能库本身有没有帮助，C1 对 C2 看门控的增量。

统一配置是 deepseek-flash、温度 0、最多 20 次决策、动作提示 v2；成功只认环境首次判定 won=true，学习、首评、技术补跑分开记录，技术补跑固定原评估快照、每个技术失败最多一次。评价指标包括首次评估成功率、配对检验、步数、Token 以及检索上限 K 的专项对照。
""")


# ---------------------------------------------------------------------------
# 13 结果一：总体成功率
# ---------------------------------------------------------------------------

def slide_result1():
    slide = new_page("结果一：技能库有效，但门控尚未带来总体提升", "实验设计与结果")

    slide.shapes.add_picture(str(FIG_DIR / "slide" / "success.png"),
                             Inches(X0), Inches(1.42), width=Inches(8.05))
    caption(slide, X0, 4.82, 8.05, "图 7　四组首次评估成功率（每组 60 关）")

    line(slide, 9.15, 1.42, 9.15, 5.0, color=LINE, w=1.0)
    txt(slide, 9.45, 1.42, 3.2, 0.3, "静态 Skill vs 无 Skill", size=13, color=MUTED, bold=True)
    txt(slide, 9.45, 1.76, 3.2, 0.62, "+20.0pp", size=32, color=ORANGE, bold=True)
    txt(slide, 9.45, 2.40, 3.2, 0.34, "38 / 60 vs 26 / 60 · p=0.0075", size=13, color=BODY)

    line(slide, 9.45, 2.86, 12.55, 2.86, color=LINE, w=1.0)
    txt(slide, 9.45, 2.98, 3.2, 0.3, "门控组 vs 仅 L0 组", size=13, color=MUTED, bold=True)
    txt(slide, 9.45, 3.32, 3.2, 0.62, "37 = 37", size=32, color=NAVY, bold=True)
    txt(slide, 9.45, 3.96, 3.2, 0.34, "配对 32 / 5 / 5 / 18 · p=1.000", size=13, color=BODY)

    line(slide, X0, 5.44, X1, 5.44, color=LINE, w=1.0)
    txt(slide, X0, 5.62, CW, 0.46,
        "结论：外部技能库有效，但门控尚未带来稳定的总体成功率提升。",
        size=18, color=NAVY, bold=True)

    set_notes(slide, "13 结果一：总体成功率", """
【建议用时】约 45 秒

课程轮首次评估：A 无 Skill 成功 26/60（43.3%），B 静态 Skill 38/60（63.3%），C1 和 C2 都是 37/60。B 相对 A 多完成 12 关，差值 12/60，即 +20.0 个百分点；逐关配对是共同成功 23、仅 A 成功 3、仅 B 成功 15、共同失败 19，配对净差值同样是 20.0 个百分点，McNemar p=0.0075。作为补充，A 到 C1、A 到 C2 都是 +18.3 个百分点（p=0.0074 和 0.0192）。净增主要来自清洗、冷却和加热三类，它们都要求先把物体变成指定状态。

两个动态组总分持平：门控组与仅 L0 组都是 37/60，逐关配对为共同成功 32、仅 C1 成功 5、仅 C2 成功 5、共同失败 18，p=1.000。所以结论是：外部技能库有效，但门控尚未带来稳定的总体成功率提升，也不能把打平说成严格等效。

再看一个逐关例子（课程轮第 8 关）：C1 在 20 步内未能完成任务；C2 通过更合理的物体定位与处理顺序，在 9 步内完成任务并获胜。这个案例说明技能更新可能改善具体任务的执行路径，但不能替代总体统计结果。详细命令与行号见附录补充统计页。
""")


# ---------------------------------------------------------------------------
# 14 结果二：门控干预
# ---------------------------------------------------------------------------

def slide_result2():
    slide = new_page("结果二：证据门控改变提案的审查与发布决策", "实验设计与结果")

    cols = [
        ("进入 L2 评审", "27 份", "首稿全部达到 3/5"),
        ("被要求修订", "3 份", "2 份修订后发布 · 1 份拒绝"),
        ("发布稿仍有非 PASS", "13 / 26", "至少一个维度未获 PASS"),
    ]
    xs = [X0, 4.75, 8.75]
    for i, (tag, big, sub) in enumerate(cols):
        cx = xs[i]
        txt(slide, cx, 3.42, 3.4, 0.32, tag, size=14, color=MUTED, bold=True)
        txt(slide, cx, 3.82, 3.4, 0.9, big, size=42, color=NAVY, bold=True)
        txt(slide, cx, 4.82, 3.6, 0.34, sub, size=14, color=BODY)
        if i < 2:
            line(slide, cx + 3.82, 3.46, cx + 3.82, 5.18, color=LINE, w=1.0)

    caption(slide, X0, 5.94, CW, "表 3　课程轮 C2 的门控决策")

    set_notes(slide, "14 结果二：门控干预", """
【建议用时】约 45 秒

课程轮 C2 的 48 个学习任务形成 41 份有判定的首稿：12 份无需更新，2 份在 L0 被拒，剩下 27 份进入 L2 五维评审。这 27 份首稿全部达到 3/5；首轮 24 份接受、3 份被要求修订；3 份退修稿里，2 份修订后发布、1 份被拒绝，最终 26 份发布、1 份拒绝。

最有代表性的是学习第 23 关：初稿五个维度都通过，但它声称某个动作可以完成任务，却给不出对应的获胜记录，也就是缺少完成动作的获胜证据；程序要求修订，修订稿仍然没有补上证据，最后被拒绝。可追溯的日志行号与字段放在附录补充统计页，供提问时核对。

同时如实说明边界：26 份最终发布的稿件里，有 13 份至少一个维度不是 PASS；因为没有独立人工真值，不能把这 13 份直接算成误放，本轮也没有对照不同阈值。结论是：门控确实改变了发布决策，但它能不能提高新任务成功率，要看后面的配对实验。
""")


# ---------------------------------------------------------------------------
# 15 结果三：执行效率与首评成本
# ---------------------------------------------------------------------------

def slide_result3():
    slide = new_page("结果三：成功率持平下，门控组步数更少、首评更省", "实验设计与结果")

    slide.shapes.add_picture(str(FIG_DIR / "slide" / "steps.png"),
                             Inches(X0), Inches(1.42), width=Inches(7.85))
    caption(slide, X0, 4.98, 7.85, "图 8　四组每关平均决策步数（含失败终止）")

    line(slide, 8.95, 1.42, 8.95, 6.15, color=LINE, w=1.0)
    stats = [
        ("平均决策步数（C1 → C2）", "12.22 → 10.30", "−1.92 步"),
        ("共同成功 32 关（C1 → C2）", "8.63 → 7.75", "−0.88 步"),
        ("首评已知 Token（C1 → C2）", "185.4 → 165.0 万", "−20.5 万"),
    ]
    for i, (tag, big, sub) in enumerate(stats):
        sy = 1.42 + i * 1.62
        txt(slide, 9.25, sy, 3.25, 0.3, tag, size=13, color=MUTED, bold=True)
        txt(slide, 9.25, sy + 0.34, 3.35, 0.56, big, size=25, color=NAVY, bold=True)
        txt(slide, 9.25, sy + 0.96, 3.3, 0.34, sub, size=14, color=ORANGE, bold=True)
        if i < 2:
            line(slide, 9.25, sy + 1.40, 12.55, sy + 1.40, color=LINE, w=1.0)

    set_notes(slide, "15 结果三：执行效率与首评成本", """
【建议用时】约 45 秒

效率方面，课程轮平均决策步数 A 13.43、B 11.60、C1 12.22、C2 10.30，C2 比 C1 平均少约 1.92 步。要说明口径：失败得早也会让平均值更低，总少掉的 115 步里有 55 步来自双方都失败的关；只看共同成功的 32 关，C1 平均 8.63 步、C2 平均 7.75 步，门控组依然每关平均少约 0.88 步。

在课程轮两组都是 37 关成功的前提下，门控组更早完成了一批任务：第 9 步时 C2 最多领先 7 关（31 vs 25），到第 20 步两者重合。

首评成本上，按已归档 API 账本，C1 首评已知 Token 合计约 185.4 万，C2 约 165.0 万，少用约 20.5 万、约 −11.0%。C2 单次请求的输入更长，但请求次数更少，累计用量更低。这里仅列首评阶段，学习阶段因为有生成、修订和 Reviewer 调用，用量更高，这一点放在局限页说明；步数差异也不能推断墙钟耗时更短。
""")


# ---------------------------------------------------------------------------
# 16 结果四：检索上限 Top-k
# ---------------------------------------------------------------------------

def slide_result4():
    slide = new_page("结果四：检索上限 K 影响可观察，K=3 观察最高", "实验设计与结果")

    slide.shapes.add_picture(str(FIG_DIR / "slide" / "topk.png"),
                             Inches(1.25), Inches(1.40), width=Inches(10.4))
    caption(slide, X0, 5.88, CW, "图 9　Top-k 专项：成功率与每关累计 Token（官方 train 来源 60 关；与扩样池存在交叉）",
            align=PP_ALIGN.CENTER)
    line(slide, X0, 6.26, X1, 6.26, color=LINE, w=1.0)
    txt(slide, X0, 6.34, CW, 0.36,
        "K=5 对 K=1：6 个不一致对全部由 K=5 获胜（任务级 p=0.03125）。",
        size=14, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
    txt(slide, X0, 6.70, CW, 0.3,
        "专项评估采用独立检索设置，结果尚不能确定普遍最优 K。",
        size=11, color=MUTED, align=PP_ALIGN.CENTER)

    set_notes(slide, "16 结果四：检索上限 Top-k", """
【建议用时】约 45 秒

第三个问题只看检索条数。在同一个冻结的 5 条 Skill 库上，使用官方 train 来源的 60 关任务池，只改变检索上限 K，分别评估 K=1、3、5。成功率分别是 32/60、41/60、38/60，K=3 是观察值最高的一档。

主比较是 K=1 对 K=5：6 关结果不同，全部由 K=5 获胜，任务级双侧精确 McNemar p=0.03125；这 6 关来自 5 个房间，按房间成组的探索性检验 p=0.0625，尚未达到显著，所以不宜宣称对房间聚类稳健。其余两两比较和注入条数细节见附录补充统计页。总的来说，增加 K 能带来可观察的改善信号，但还定不出普遍最优 K；这个专项池与扩样池存在交叉，结果单列报告。
""")


# ---------------------------------------------------------------------------
# 17 综合讨论：门控有效性与作用边界
# ---------------------------------------------------------------------------

def slide_discussion():
    slide = new_page("综合讨论：门控有效性与作用边界", "讨论与结论")

    rows = [
        ("讨论一", "证据质量", "现有阈值仍存在优化空间，部分发布稿件未获得全部维度 PASS。"),
        ("讨论二", "行为转化", "门控改变发布决策，但总体成功率增益尚不稳定。"),
        ("讨论三", "系统瓶颈", "经验生成与执行期规划仍限制性能提升。"),
    ]
    y = 1.55
    for idx, lead, body in rows:
        txt(slide, X0, y, 1.25, 0.42, idx, size=15, color=ORANGE, bold=True)
        txt(slide, X0 + 1.30, y, 4.0, 0.44, lead, size=20, color=NAVY, bold=True)
        txt(slide, X0 + 1.30, y + 0.52, 10.6, 0.46, body, size=16, color=BODY)
        line(slide, X0, y + 1.22, X1, y + 1.22, color=LINE, w=1.0)
        y += 1.50

    rect(slide, X0, 6.12, CW, 0.56, fill=BG, line=None)
    txt(slide, X0 + 0.2, 6.12, CW - 0.4, 0.56,
        "门控解决的是经验能否可信写入的问题，而不是直接解决智能体的全部执行问题。",
        size=16, color=NAVY, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, "17 综合讨论：门控有效性与作用边界", """
【建议用时】约 40 秒

围绕三个问题讨论。第一，门控是否改变了发布决策：从结果来看，26 份最终发布的稿件中，有 13 份至少一个维度不是 PASS。这说明现有阈值和审查机制仍有优化空间；但由于目前缺少独立人工真值，我们不能直接将这些稿件认定为错误发布，后续还需要通过不同阈值对照和人工标注进一步验证。

第二，发布决策是否转化成任务成功率提升：门控确实改变了发布决策，但总体成功率增益尚不稳定——课程轮逐关 5 换 5、净 0。进一步的扩样实验表明，系统瓶颈不仅在于经验质量控制，也在于经验生成和执行期规划能力（详细数据见附录补充统计页）。

第三，系统目前还受到哪些其他因素限制：除了门控阈值，证据生成（发布全为 REVISE、库恒为 5 条）和执行期的搜索与状态跟踪（20 步预算内未拿到首件目标）都是更直接的制约。所以结论是：门控解决的是经验能否可信写入的问题，而不是直接解决智能体的全部执行问题。
""")


# ---------------------------------------------------------------------------
# 18 研究创新点
# ---------------------------------------------------------------------------

def slide_innovation():
    slide = new_page("研究创新与主要贡献", "讨论与结论")

    items = [
        ("创新一", "三层证据质量门控",
         "建立 L0 合法性、L1 事实核验、L2 五维评审的分层证据审查机制。"),
        ("创新二", "确定性裁决与可信发布",
         "将最终更新裁决交由程序执行，实现证据核验、不可变快照与原子发布。"),
        ("创新三", "分离技能增益与门控作用",
         "通过四组对照和配对统计，分别评估技能库的作用与质量门控的增量效果。"),
    ]
    for i, (tag, head, body) in enumerate(items):
        bx = X0 + i * 4.0
        line(slide, bx, 1.62, bx + 0.85, 1.62, color=ORANGE, w=2.4)
        txt(slide, bx, 1.78, 2.0, 0.32, tag, size=13, color=ORANGE, bold=True)
        txt(slide, bx, 2.16, 3.65, 0.62, head, size=19, color=NAVY, bold=True,
            line_spacing=1.25, anchor=MSO_ANCHOR.TOP)
        txt(slide, bx, 2.90, 3.55, 1.5, body, size=15, color=BODY,
            line_spacing=1.45, anchor=MSO_ANCHOR.TOP)

    caption(slide, X0, 4.60, CW, "图 10　研究创新点")

    set_notes(slide, "18 研究创新与主要贡献", """
【建议用时】约 35 秒

研究贡献归为三项。第一，三层证据质量门控：建立 L0 合法性、L1 事实核验、L2 五维评审的分层证据审查机制。第二，确定性裁决与可信发布：把最终更新裁决交由程序执行，实现证据核验、不可变快照与原子发布。第三，评估设计上的贡献：通过四组对照和配对统计，把技能库本身的作用与质量门控的增量作用分开评估。实现细节已在前面两页讲过，这里不再展开。
""")


# ---------------------------------------------------------------------------
# 19 主要研究结论
# ---------------------------------------------------------------------------

def slide_conclusion():
    slide = new_page("主要研究结论", "讨论与结论")

    rows = [
        ("结论一", "外部 Skill 库能够提升任务表现",
         "静态 Skill 组达到 38/60，相比无 Skill 组的 26/60 提升 20.0 个百分点。"),
        ("结论二", "证据门控能够改变经验更新决策",
         "27 份提案进入 L2，3 份退修，最终 1 份拒绝。"),
        ("结论三", "门控的总体成功率增益尚未得到稳定验证",
         "三轮实验净变化为 0、−3、+1 关；共同成功任务中观察到步数减少，仍需更大规模实验验证。"),
    ]
    y = 1.52
    for idx, head, body in rows:
        txt(slide, X0, y, 1.35, 0.46, idx, size=17, color=ORANGE, bold=True)
        txt(slide, X0 + 1.45, y, 10.4, 0.48, head, size=19.5, color=NAVY, bold=True)
        txt(slide, X0 + 1.45, y + 0.54, 10.4, 0.72, body, size=15, color=BODY,
            line_spacing=1.4, anchor=MSO_ANCHOR.TOP)
        line(slide, X0, y + 1.42, X1, y + 1.42, color=LINE, w=1.0)
        y += 1.58

    txt(slide, X0, 6.34, CW, 0.46,
        "让智能体不仅能够积累经验，更能够判断经验是否值得被记住。",
        size=17, color=NAVY, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, "19 主要研究结论", """
【建议用时】约 40 秒

三条结论。结论一：外部 Skill 库能够提升任务表现——静态 Skill 组 38/60，相比无 Skill 组 26/60 提升 20.0 个百分点。

结论二：证据门控能够改变经验更新决策——27 份提案进入 L2，3 份退修，最终 1 份拒绝。

结论三：门控的总体成功率增益尚未得到稳定验证——三轮实验净变化为 0、−3、+1 关；在共同成功任务中观察到步数减少，但仍需更大规模实验验证。

最后用一句话收束：让智能体不仅能够积累经验，更能够判断经验是否值得被记住。
""")


# ---------------------------------------------------------------------------
# 20 不足与未来展望
# ---------------------------------------------------------------------------

def slide_limits():
    slide = new_page("不足与未来展望", "讨论与结论")

    line(slide, 6.45, 1.42, 6.45, 5.6, color=LINE, w=1.0)

    txt(slide, X0, 1.40, 3.0, 0.34, "研究局限", size=16, color=NAVY, bold=True)
    line(slide, X0, 1.80, X0 + 1.0, 1.80, color=NAVY, w=1.4)
    limits = [
        "总体成功率增益尚不稳定。",
        "学习阶段额外 Token 成本较高（课程轮 +139.3 万）。",
        "单一模型和有限评估规模限制了结论的外推性。",
    ]
    for i, text in enumerate(limits):
        ly = 2.14 + i * 1.34
        txt(slide, X0, ly, 0.45, 0.4, str(i + 1), size=17, color=ORANGE, bold=True)
        txt(slide, X0 + 0.48, ly, 5.30, 1.0, text, size=15, color=BODY,
            line_spacing=1.4, anchor=MSO_ANCHOR.TOP)

    txt(slide, 6.85, 1.40, 3.0, 0.34, "未来工作", size=16, color=NAVY, bold=True)
    line(slide, 6.85, 1.80, 6.85 + 1.0, 1.80, color=NAVY, w=1.4)
    future = [
        "扩大独立样本，开展不同门控阈值的对照实验。",
        "聚合同类多实例经验，提高证据充分性。",
        "联合优化检索策略与执行规划。",
    ]
    for i, text in enumerate(future):
        fy = 2.14 + i * 1.34
        txt(slide, 6.85, fy, 0.45, 0.4, str(i + 1), size=17, color=ORANGE, bold=True)
        txt(slide, 7.33, fy, 5.15, 1.0, text, size=15, color=BODY,
            line_spacing=1.4, anchor=MSO_ANCHOR.TOP)

    set_notes(slide, "20 不足与未来展望", """
【建议用时】约 35 秒

研究局限有三条。第一，总体成功率增益尚不稳定：门控组相对仅 L0 组，课程轮、扩样 R1、R2 三轮净变化分别是 0、−3、+1 关；课程轮逐关配对 32 / 5 / 5 / 18，p=1；房间聚类 95% 区间约为 −10.3 到 +10.3 个百分点，所以不能宣称门控提升了总体成功率，也不能把打平说成严格等效。

第二，学习阶段额外 Token 成本较高：课程轮学习阶段 C2 比 C1 多用约 139.3 万 Token，其中 Reviewer 约 92.9 万；尤其是课程轮整体学习成本仍增加约 118.9 万 Token，是否划算取决于技能库的复用次数。

第三，单一模型和有限评估规模限制了结论的外推性：结论来自 deepseek-flash 单一模型与提示词配置、项目保留集和存在交叉的任务池；没有独立人工真值，13/26 非 PASS 不计为误放；Top-k 尚无普遍最优 K。

未来工作对应三条：扩大独立样本并开展不同门控阈值的对照实验；聚合同类多实例经验，提高证据充分性；联合优化检索策略与执行规划。
""")


# ---------------------------------------------------------------------------
# 21 参考文献
# ---------------------------------------------------------------------------

def slide_refs():
    slide = new_page("参考文献", "参考文献与附录")

    refs_left = [
        ("[1]", "Shridhar M, Yuan X, Côté M A, et al. ALFWorld: Aligning Text and Embodied Environments for Interactive Learning. ICLR 2021. arXiv:2010.03768."),
        ("[2]", "Yao S, Zhao J, Yu D, et al. ReAct: Synergizing Reasoning and Acting in Language Models. ICLR 2023. arXiv:2210.03629."),
        ("[3]", "Shinn N, Cassano F, Gopinath A, et al. Reflexion: Language Agents with Verbal Reinforcement Learning. NeurIPS 36, 2023."),
        ("[4]", "Zhao A, Huang D, Xu Q, et al. ExpeL: LLM Agents Are Experiential Learners. AAAI 2024, 38(17): 19632–19642. DOI: 10.1609/aaai.v38i17.29936."),
    ]
    refs_right = [
        ("[5]", "Wang G, Xie Y, Jiang Y, et al. Voyager: An Open-Ended Embodied Agent with Large Language Models. TMLR 2024. arXiv:2305.16291."),
        ("[6]", "ALFWorld contributors. ALFWorld 官方代码仓库. github.com/alfworld/alfworld（实验版本 0.4.2）."),
        ("[7]", "Microsoft. TextWorld 官方代码仓库. github.com/microsoft/TextWorld（实验版本 1.7.0）."),
        ("[8]", "《专创融合课程项目要求——大模型智能体自进化》."),
    ]
    for col_i, refs in enumerate((refs_left, refs_right)):
        bx = X0 + col_i * 6.05
        for i, (num, text) in enumerate(refs):
            yy = 1.50 + i * 1.16
            txt(slide, bx, yy, 0.55, 0.34, num, size=14, color=NAVY, bold=True)
            txt(slide, bx + 0.62, yy, 5.15, 0.98, text, size=12, color=BODY,
                line_spacing=1.3, anchor=MSO_ANCHOR.TOP)
            line(slide, bx, yy + 1.02, bx + 5.75, yy + 1.02, color=LINE, w=0.75)

    set_notes(slide, "21 参考文献", """
【备用页，不计入讲解时间】

参考文献完整保留，不需要口播。被问及引用或相关工作边界时展示：
上游（ALFWorld、TextWorld、DeepSeek）负责文本环境和模型服务；
本项目的贡献集中在证据质量门控、版本化 Skill 快照与配对评估方法。
""")


# ---------------------------------------------------------------------------
# 22 附录：实现边界、依赖版本与团队分工
# ---------------------------------------------------------------------------

def slide_appendix():
    slide = new_page("附录：实现边界、依赖版本与团队分工", "参考文献与附录")

    txt(slide, X0, 1.42, 5.4, 0.32, "上游提供", size=14.5, color=NAVY, bold=True)
    line(slide, X0, 1.78, X0 + 0.9, 1.78, color=NAVY, w=1.4)
    txt(slide, X0, 1.92, 5.7, 0.85,
        "ALFWorld / TextWorld：文本关卡、动作转换与状态反馈\nDeepSeek 模型服务：动作决策与生成 / 评审",
        size=13, color=BODY, line_spacing=1.4, anchor=MSO_ANCHOR.TOP)

    txt(slide, X0, 3.02, 5.4, 0.32, "团队实现", size=14.5, color=NAVY, bold=True)
    line(slide, X0, 3.38, X0 + 0.9, 3.38, color=NAVY, w=1.4)
    txt(slide, X0, 3.52, 5.7, 1.05,
        "环境适配 · 模型客户端 · Agent Loop · 任务日志与 Reader\n"
        "Experience / Skill 库与检索 · 证据质量门控与版本更新\n评估调度与配对统计",
        size=12.5, color=BODY, line_spacing=1.4, anchor=MSO_ANCHOR.TOP)

    line(slide, 6.55, 1.42, 6.55, 4.72, color=LINE, w=1.0)
    txt(slide, 6.85, 1.42, 5.4, 0.32, "已验证依赖与版本", size=14.5, color=NAVY, bold=True)
    versions = [
        ("Python", "3.11.18"), ("ALFWorld", "0.4.2"), ("TextWorld", "1.7.0"),
        ("Fast Downward", "20.6.4"), ("Jericho", "3.3.1"), ("PyYAML", "6.0.3"),
        ("实验模型", "deepseek-flash"),
    ]
    for i, (name, ver) in enumerate(versions):
        col, row = i % 2, i // 2
        vx = 6.85 + col * 2.88
        vy = 1.88 + row * 0.62
        txt(slide, vx, vy, 1.42, 0.32, name, size=12, color=MUTED)
        txt(slide, vx + 1.42, vy, 1.30, 0.32, ver, size=12, color=INK, bold=True,
            font=CODE_FONT if name != "实验模型" else FONT,
            align=PP_ALIGN.RIGHT)

    line(slide, X0, 4.88, X1, 4.88, color=LINE, w=1.0)
    txt(slide, X0, 5.00, 12.0, 0.3,
        "仓库现有阶段分工记录 · 统筹：赵睿哲",
        size=12.5, color=MUTED, bold=True)
    roles = [
        ("S4 无 Skill Agent Loop", "赵睿哲", "TASK 002 · Done"),
        ("S5 Experience 与静态 Skill", "蒋豪", "TASK 003 · Done"),
        ("S6 动态 Skill 自进化", "李子珅", "TASK 004 · Done"),
        ("S7 实验与分析", "赵睿哲、蒋豪、李子珅", "TASK 005 · Done"),
        ("S8 报告与答辩材料", "蒋豪（制作）", "TASK 006 · In Progress"),
    ]
    for col_i, rows in enumerate((roles[:3], roles[3:])):
        bx = X0 + col_i * 6.05
        for ri, (stage, owner, status) in enumerate(rows):
            yy = 5.40 + ri * 0.38
            txt(slide, bx, yy, 2.20, 0.3, stage, size=11.5, color=INK, bold=True)
            txt(slide, bx + 2.20, yy, 2.05, 0.3, owner, size=11, color=BODY)
            txt(slide, bx + 4.25, yy, 1.90, 0.3, status, size=10.5,
                color=TECH if "Done" in status else ORANGE, bold=True)

    set_notes(slide, "22 附录：实现边界、依赖版本与团队分工", """
【备用页，不计入讲解时间】

被问到“哪些是团队做的”时使用：上游负责文本环境与模型；团队实现执行循环、证据与版本管理、分层审查、异常恢复和配对评估。
版本口径：Python 3.11.18、ALFWorld 0.4.2、TextWorld 1.7.0、Fast Downward 20.6.4、Jericho 3.3.1、PyYAML 6.0.3；实验模型 deepseek-flash。
分工：S4 赵睿哲，S5 蒋豪，S6 李子珅，S7 赵睿哲、蒋豪、李子珅；S8 由赵睿哲统筹，报告与答辩材料由蒋豪制作。组号 2，成员赵睿哲、蒋豪、李子珅。最终学号以团队确认名单为准；S8 的记录状态以仓库任务记录为准（当前显示 TASK 006 · In Progress），答辩前可按实际情况确认是否更新。
""")


# ---------------------------------------------------------------------------
# 23 附录：核心代码节选
# ---------------------------------------------------------------------------

def code_panel(slide, x, y, w, h, title, lines, *, size=9.6):
    rect(slide, x, y, w, h, fill=BG, line=LINE, line_w=1.0)
    txt(slide, x + 0.16, y + 0.08, w - 0.3, 0.28, title, size=11, color=NAVY, bold=True)
    paras = [P(R(s if s else " ", size, INK, font=CODE_FONT), line_spacing=1.14) for s in lines]
    textbox(slide, x + 0.18, y + 0.42, w - 0.30, h - 0.5, paras)


def slide_code_appendix():
    slide = new_page("附录：核心代码节选（答辩备查）", "参考文献与附录")

    code_panel(slide, X0, 1.40, 3.75, 4.95, "skillevo/skill.py — 契约与快照", [
        "class Skill(BaseModel):",
        "  model_config = ConfigDict(",
        "      frozen=True,",
        "      extra=\"forbid\")",
        "  skill_id: str; version: int",
        "  description: str",
        "  applicable_conditions: tuple[...]",
        "  procedure: tuple[str, ...]",
        "  pitfalls / keywords / task_types",
        "  status: SkillStatus = \"active\"",
        "",
        "class SkillSnapshot(BaseModel):",
        "  skills: tuple[Skill, ...]",
        "  digest: sha256(canonical_json)",
    ], size=9.8)

    code_panel(slide, 4.60, 1.40, 4.55, 4.95, "evolution_loop.py — decide_gate", [
        "def decide_gate(gate_mode, l0, proposal,",
        "                *, l1, l2,",
        "                revision_attempt=0):",
        "  if not l0.passed:",
        "    return \"REJECT\"",
        "  if proposal.operation == \"NO_CHANGE\":",
        "    return \"UNCHANGED\"",
        "  if gate_mode == \"naive\":",
        "    return \"ACCEPT\"   # C1: 仅 L0",
        "  if non_repairable(l1, \"CONTRADICTED\"):",
        "    return \"REJECT\"",
        "  if non_repairable(l2, \"FAIL\"):",
        "    return \"REJECT\"",
        "  if repairable or completion_issue:",
        "    return (\"REQUEST_REVISION\"",
        "            if revision_attempt == 0 else \"REJECT\")",
        "  if pass_count >= l2_threshold:",
        "    return \"ACCEPT\"",
        "  return (\"REQUEST_REVISION\"",
        "          if revision_attempt == 0 else \"REJECT\")",
    ], size=9.2)

    code_panel(slide, 9.25, 1.40, 3.40, 2.42, "L1：完成动作证据核验", [
        "step = run.steps[ev.step_index]",
        "if ev.action not in step.admissible:",
        "  issue = \"action_not_admissible\"",
        "elif ev.action != step.action:",
        "  issue = \"action_not_executed\"",
        "elif not (step.won and result.success):",
        "  issue = \"no_win\"",
    ], size=8.8)

    code_panel(slide, 9.25, 3.93, 3.40, 2.42, "原子发布：PREPARE → COMMIT", [
        "prepared = self.prepare(",
        "    proposal, gate_result)",
        "# 写不可变快照 + pending",
        "return self.commit(prepared)",
        "# 锁内复核 base_digest",
        "# 幂等，可 RECOVER 回滚",
    ], size=8.8)

    caption(slide, X0, 6.44, CW, "代码 2　附录：核心实现节选（Skill 契约、门控裁决、事实核验与原子发布）")

    set_notes(slide, "23 附录：核心代码节选", """
【备用页，不计入讲解时间】

老师问到具体实现时展示。左侧 Skill 是固定 Schema 的 Pydantic 模型，frozen 且 extra=forbid；快照带 SHA-256 摘要与父链。中间 decide_gate 是纯函数，输入 L0 结果、L1 检查列表、L2 五维状态，输出 ACCEPT / REQUEST_REVISION / REJECT / UNCHANGED；所有中止与修订条件都由代码计算。右上 L1 对完成动作证据做确定性核验：动作须在合法动作表内、与执行记录逐字一致并触发 won=true，否则记 action_not_admissible / action_not_executed / no_win 并要求修订。右下 prepare 写不可变快照和 pending，commit 在单写者锁内复核基线摘要后原子切换 Active，重复提交幂等，父链可回溯。
""")



# ---------------------------------------------------------------------------
# 24 附录：扩样实验与补充统计
# ---------------------------------------------------------------------------

def slide_appendix_stats():
    slide = new_page("附录：扩样实验与补充统计（答辩备查）", "参考文献与附录")

    txt(slide, X0, 1.40, 5.4, 0.32, "扩样实验与发布统计", size=15, color=NAVY, bold=True)
    line(slide, X0, 1.78, X0 + 1.2, 1.78, color=NAVY, w=1.4)
    left = [
        "扩样两轮（R1 / R2）共 192 次首评，失败 74 次",
        "首件目标未拿到 46/74（62.2%），其中 43 次无合法拾取命令",
        "扩样 R1：C1 32/48 vs C2 29/48（p=0.375）；R2：28/48 vs 29/48（p=1.000）",
        "课程轮两组发布全部为 REVISE，库恒为 5 条",
        "同类多实例聚合后 D2 通过率 29% → 58%（开发轮对照）",
    ]
    y = 1.96
    for t in left:
        txt(slide, X0, y, 0.25, 0.32, "·", size=14, color=NAVY, bold=True)
        txt(slide, X0 + 0.22, y, 5.45, 0.78, t, size=12.5, color=BODY,
            line_spacing=1.32, anchor=MSO_ANCHOR.TOP)
        y += 0.88 if len(t) > 32 else 0.68

    line(slide, 6.55, 1.40, 6.55, 6.4, color=LINE, w=1.0)
    txt(slide, 6.85, 1.40, 5.4, 0.32, "补充统计与追溯", size=15, color=NAVY, bold=True)
    line(slide, 6.85, 1.78, 6.85 + 1.2, 1.78, color=NAVY, w=1.4)
    right = [
        "A/B：+20.0pp，配对 23/3/15/19，p=0.0075",
        "A/C1、A/C2：各 +18.3pp（p=0.0074 / 0.0192）",
        "C1/C2 三轮净变 0、−3、+1 关；房间聚类 95% 区间 −10.3 至 +10.3pp",
        "Top-k：K=1 对 K=3 p=0.0117；K=3 对 K=5 p=0.375；房间级 p=0.0625",
        "成本：学习 +139.3 万（Reviewer 92.9 万）；三轮 +19.8% / +4.9% / +13.8%；课程轮合计净 +118.9 万",
        "第 8 关：C1 20 步未完成；C2 第 4 步 take plate 3 from diningtable 1 → 第 6 步 cool plate 3 with fridge 1 → 第 9 步 move plate 3 to cabinet 1",
        "第 23 关：stages.jsonl 第 86、88 行 l2.completion_checks = missing_evidence",
    ]
    ry = 1.92
    for t in right:
        txt(slide, 6.85, ry, 0.25, 0.3, "·", size=13, color=NAVY, bold=True)
        txt(slide, 7.05, ry, 5.55, 0.66, t, size=10.5, color=BODY,
            line_spacing=1.28, anchor=MSO_ANCHOR.TOP)
        ry += 0.66

    set_notes(slide, "24 附录：扩样实验与补充统计", """
【备用页，不计入讲解时间】

被问及补充实验或统计口径时展示。扩样两轮 R1 / R2 各 48 关（共用 48 关，学习池不同），共 192 次首评、失败 74 次；首件目标未拿到 46 次（62.2%），其中 43 次没有出现合法拾取命令、3 次有命令却未拿到。扩样 R1 是 C1 32/48 对 C2 29/48（配对 28/4/1/15，p=0.375）；R2 是 28/48 对 29/48（配对 24/4/5/15，p=1.000）。

课程轮两组发布全部是 REVISE，库恒为 5 条；把同类多实例聚合后再评审，D2 通过率从 29% 提升到 58%（开发轮对照，非正式实验结果）。

补充统计：A/B 配对四格 23/3/15/19，p=0.0075，差值 +20.0 个百分点；A/C1 与 A/C2 各 +18.3 个百分点（p=0.0074 / 0.0192）；C1/C2 三轮净变化 0、−3、+1 关，课程轮配对 32/5/5/18，p=1.000，房间聚类 95% 区间 −10.3 至 +10.3 个百分点。Top-k 任务级：K=1 对 K=3 p=0.0117，K=3 对 K=5 p=0.375，K=1 对 K=5 p=0.03125；K=1 对 K=5 的 6 个不一致对来自 5 个房间，房间级符号翻转 p=0.0625。成本：学习阶段 C2 比 C1 多约 139.3 万 Token（Reviewer 92.9 万），三轮总已知用量 +19.8%、+4.9%、+13.8%，课程轮合计仍多约 118.9 万。

技术追溯：第 8 关 C2 的动作链为 take plate 3 from diningtable 1 → cool plate 3 with fridge 1 → move plate 3 to cabinet 1，第 9 步得到 won=true；第 23 关的证据缺口在 C2 学习记录 stages.jsonl 第 86、88 行，l2.completion_checks 的 missing_evidence，第 15 关同类，第 39 关是 L1 反馈矛盾后退修、修复后接受（第 140、142 行）。
""")


# ---------------------------------------------------------------------------
# 25 致谢
# ---------------------------------------------------------------------------

def slide_thanks():
    slide = new_page()
    rect(slide, 0, 0, W, 0.14, fill=NAVY)
    rect(slide, 0, H - 0.14, W, 0.14, fill=NAVY)

    txt(slide, 1.0, 2.30, 10.0, 1.0, "谢谢聆听", size=46, color=NAVY, bold=True)
    rect(slide, 1.02, 3.46, 1.5, 0.06, fill=ORANGE)
    txt(slide, 1.0, 3.70, 10.0, 0.5, "敬请各位老师批评指正", size=21, color=TECH)
    txt(slide, 1.0, 4.62, 10.5, 0.36, "2 / 赵睿哲、蒋豪、李子珅", size=12, color=MUTED)

    set_notes(slide, "25 致谢", """
【建议用时】约 15 秒

我的汇报到这里结束，谢谢各位老师，欢迎批评指正和提问。
""")


# ---------------------------------------------------------------------------
# 组装、保存与讲稿导出
# ---------------------------------------------------------------------------

def build():
    global prs
    prs = Presentation()
    prs.slide_width = Emu(12192000)
    prs.slide_height = Emu(6858000)
    NOTES.clear()

    slide_cover()           # 01
    slide_toc()             # 02
    slide_background()      # 03
    slide_related()         # 04
    slide_problems()        # 05
    slide_question()        # 06
    slide_goals()           # 07
    slide_route()           # 08
    slide_design_version()  # 09
    slide_gate()            # 10
    slide_impl()            # 11
    slide_design()          # 12
    slide_result1()         # 13
    slide_result2()         # 14
    slide_result3()         # 15
    slide_result4()         # 16
    slide_discussion()      # 17
    slide_innovation()      # 18
    slide_conclusion()      # 19
    slide_limits()          # 20
    slide_refs()            # 21
    slide_appendix()        # 22
    slide_code_appendix()   # 23
    slide_appendix_stats()  # 24
    slide_thanks()          # 25

    cp = prs.core_properties
    cp.title = "经验怎样成为可靠的技能？——基于证据质量门控的 LLM 智能体 Skill 自进化"
    cp.subject = "S8 结项答辩"
    cp.author = "Skill Self-Evolution Project Team"
    cp.comments = "依据 reports/s8/结项答辩PPT大纲.md 生成；数据版本 9cb528b。"

    SLIDES_DIR.mkdir(parents=True, exist_ok=True)
    prs.save(str(PPTX_PATH))

    lines = [
        "# S8 结项答辩讲稿",
        "",
        "> 与 `reports/s8/slides/结项答辩PPT.pptx` 的演讲者备注同步；正式讲解约 13 分钟（目标区间 12–14 分钟，不含问答与备用页）。",
        "",
        "## 汇报结构与时序建议",
        "",
        "| 章节 | 页码 | 建议用时 | 讲述重点 |",
        "|---|---|---|---|",
        "| 封面与目录 | 01–02 | 约 0.5 分钟 | 题目、团队与汇报路线 |",
        "| 一 · 背景与科学问题 | 03–07 | 约 2.5 分钟 | 研究背景、现状对比、三个问题、核心科学问题与目标 |",
        "| 二 · 系统设计与方法 | 08–11 | 约 3.5 分钟 | 技术路线、版本化与注入、三层门控、关键实现三模块 |",
        "| 三 · 实验设计与结果 | 12–16 | 约 3.75 分钟 | 四组设计、总体成功率、门控干预、效率与成本、Top-k |",
        "| 四 · 讨论与结论 | 17–20、25 | 约 2.75 分钟 | 三个讨论、三项贡献、三条结论、局限与展望、致谢 |",
        "| 备用页（参考文献 / 附录） | 21–24 | 不计时 | 被问及引用、依赖版本、分工、代码实现或补充统计时展示 |",
        "",
        "当前 PPT 共 25 页：正式讲解 20 页 + 致谢 1 页 + 备用附录 4 页（21 参考文献、22 实现边界与分工、23 核心代码节选、24 扩样实验与补充统计）。逐页备注中的建议用时合计约 13 分钟；讲稿中的数字均来自仓库已归档的逐关轨迹、快照与账本。",
        "",
        "---",
        "",
    ]
    for key in range(1, TOTAL + 1):
        title, text = NOTES[key]
        lines.append(f"## {title}")
        lines.append("")
        lines.append(text)
        lines.append("")
    SCRIPT_PATH.write_text("\n".join(lines), encoding="utf-8")

    print(f"已生成：{PPTX_PATH} ({len(prs.slides)} 页)")
    print(f"已生成：{SCRIPT_PATH}")


if __name__ == "__main__":
    build()
