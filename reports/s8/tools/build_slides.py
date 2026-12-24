#!/usr/bin/env python3
"""生成 S8 结项答辩 PPT 与答辩讲稿（国际学术汇报风格 · 23 页）。

依据 reports/s8/结项答辩PPT大纲.md、figures/ 与 data/ 下的冻结数据。
视觉规范：16:9 白底；深海军蓝 #163A5F 主色、科技蓝 #2676A8 辅助、橙色 #E69A42 强调；
微软雅黑正文 + Consolas 代码；统一页眉 / 页脚 / 页码；页面只放关键文字与数字。

输出：
  reports/s8/slides/结项答辩PPT.pptx
  reports/s8/slides/答辩讲稿.md

在仓库根目录运行：
  python -B reports/s8/tools/build_slides.py
"""

from __future__ import annotations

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
SLIDES_DIR = S8_DIR / "slides"
PPTX_PATH = SLIDES_DIR / "结项答辩PPT.pptx"
SCRIPT_PATH = SLIDES_DIR / "答辩讲稿.md"

FONT = "微软雅黑"
CODE_FONT = "Consolas"

NAVY = RGBColor(0x16, 0x3A, 0x5F)     # 主色：深海军蓝
TECH = RGBColor(0x26, 0x76, 0xA8)     # 辅助色：科技蓝
ORANGE = RGBColor(0xE6, 0x9A, 0x42)   # 强调色：橙
INK = RGBColor(0x1F, 0x2A, 0x37)
BODY = RGBColor(0x33, 0x47, 0x5B)
MUTED = RGBColor(0x6B, 0x7A, 0x8A)
LINE = RGBColor(0xD9, 0xE2, 0xEA)
BG = RGBColor(0xF4, 0xF6, 0xF8)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
# 组别色（与 figures/slide 插图一致）
GRAY_A = RGBColor(0x8C, 0x99, 0xA6)
BLUE_B = NAVY
ORANGE_C1 = TECH
TEAL_C2 = ORANGE

W, H = 13.333, 7.5
TOTAL = 23
X0, X1 = 0.75, 12.65          # 内容左右边界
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
# 页面骨架：页眉 / 页脚 / 页码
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
    line(slide, X0, 7.02, X1, 7.02, color=LINE, w=1.0)
    txt(slide, X0, 7.08, 7.0, 0.26, "经验怎样成为可靠的技能？｜S8 结项答辩",
        size=9.5, color=MUTED)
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

    txt(slide, 0.9, 1.78, 8.6, 1.05, "经验怎样成为可靠的技能？", size=42, color=NAVY, bold=True)
    txt(slide, 0.9, 2.92, 8.6, 0.6, "基于证据质量门控的 LLM 智能体 Skill 自进化",
        size=22, color=TECH)
    rect(slide, 0.92, 3.74, 1.5, 0.06, fill=ORANGE)
    txt(slide, 0.9, 4.14, 8.4, 0.42, "汇报人：赵睿哲", size=17, color=NAVY, bold=True)
    txt(slide, 0.9, 4.62, 8.4, 0.38, "组号：【2】　成员：【赵睿哲、蒋豪、李子珅】",
        size=14, color=BODY)
    txt(slide, 0.9, 5.04, 8.4, 0.36, "2026 年 12 月", size=13, color=MUTED)
    txt(slide, 0.9, 6.42, 8.4, 0.34, "Skill-Self-Evolution-for-LLM-Agents",
        size=11, color=MUTED)

    # 右侧关键数字栏
    line(slide, 9.7, 1.9, 9.7, 5.2, color=LINE, w=1.0)
    facts = [("60 关", "项目保留评估集"), ("48 关", "课程轮学习池"), ("4 组", "A / B / C1 / C2 对照")]
    for i, (big, label) in enumerate(facts):
        fy = 1.95 + i * 1.1
        txt(slide, 10.05, fy, 2.6, 0.5, big, size=27, color=NAVY, bold=True)
        txt(slide, 10.05, fy + 0.5, 2.6, 0.32, label, size=12, color=MUTED)

    set_notes(slide, "01 封面", """
【建议用时】约 30 秒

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
    ("04", "讨论、创新与结论", "17 – 20"),
    ("05", "参考文献与附录", "21 – 22"),
]


def slide_toc():
    slide = new_page("汇报目录", "CONTENTS")
    for i, (num, title, pages) in enumerate(TOC):
        ry = 1.58 + i * 1.02
        txt(slide, X0, ry, 0.9, 0.8, num, size=26, color=NAVY, bold=True)
        txt(slide, X0 + 0.95, ry, 7.6, 0.8, title, size=22, color=INK, bold=True)
        txt(slide, 10.3, ry, 2.3, 0.8, f"P.{pages}", size=14, color=MUTED,
            align=PP_ALIGN.RIGHT)
        line(slide, X0, ry + 0.86, X1, ry + 0.86, color=LINE, w=1.0)

    set_notes(slide, "02 汇报目录", """
【建议用时】约 20 秒

汇报分四部分加附录：先说明背景与研究现状，提出核心科学问题；再讲系统设计与方法，重点是三层证据质量门控和版本化快照；第三部分是四组对照实验与结果；最后是讨论、创新点、结论与局限。参考文献与附录放在最后。
""")


# ---------------------------------------------------------------------------
# 03 研究背景与研究意义
# ---------------------------------------------------------------------------

def slide_background():
    slide = new_page("研究背景：LLM 智能体需要可复用的经验", "研究背景与问题")

    blocks = [
        ("背景", "LLM 智能体以“观察—动作—反馈”循环完成长程任务，任务之间的经验目前只存在于上下文里。"),
        ("瓶颈", "任务结束轨迹随之丢弃，同类任务无法复用已有做法，错误也难以被记录和避免。"),
        ("需求", "把经验写入外部技能库才能跨任务复用；但写入之前，必须先判断这条经验是否可信。"),
    ]
    for i, (label, text) in enumerate(blocks):
        by = 1.42 + i * 1.48
        rect(slide, X0, by + 0.06, 0.06, 0.34, fill=NAVY)
        txt(slide, X0 + 0.18, by, 2.4, 0.34, label, size=15, color=NAVY, bold=True)
        txt(slide, X0 + 0.18, by + 0.4, 5.6, 0.9, text, size=16.5, color=BODY,
            line_spacing=1.35, anchor=MSO_ANCHOR.TOP)

    # 右侧示意图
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
【建议用时】约 1 分钟

大模型智能体在执行任务时，靠的是“观察—动作—反馈”的循环：它看到环境描述，选一个动作，环境返回新观察。问题是，任务一结束，这次任务的完整轨迹就留在上下文里，下一个同类任务又要从零开始。

如果把过往经验写进外部的技能库，下一个任务就能先检索再执行；但这里有一个关键环节：写入之前必须判断这条经验是否可信。一次成功可能只是偶然走通，如果直接写成通用规则，就会污染整个技能库。这就是我们这项工作的出发点。
""")


# ---------------------------------------------------------------------------
# 04 国内外研究现状（对比表）
# ---------------------------------------------------------------------------

def slide_related():
    slide = new_page("研究现状：经验学习已有多种路线，更新环节缺少校验", "研究背景与问题")

    headers = ["工作", "经验来源与存储", "更新校验", "版本管理"]
    rows = [
        ("ReAct", "上下文内推理轨迹", "无", "无"),
        ("Reflexion", "语言化反思，情景记忆", "无", "无"),
        ("ExpeL", "多任务轨迹抽取经验条目", "无独立评审", "无"),
        ("Voyager", "自主探索生成技能代码", "执行反馈自校验", "无不可变版本"),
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
        p = cell.text_frame.paragraphs[0]
        run = p.add_run(); run.text = h
        _apply_run_font(run, R(h, 14, WHITE, True))
    for ri, row in enumerate(rows, start=1):
        last = ri == len(rows)
        for ci, value in enumerate(row):
            cell = tbl.cell(ri, ci)
            cell.fill.solid(); cell.fill.fore_color.rgb = (BG if ri % 2 else WHITE)
            if last:
                cell.fill.solid(); cell.fill.fore_color.rgb = RGBColor(0xFD, 0xF3, 0xE6)
            cell.margin_left = cell.margin_right = Inches(0.1)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            run = p.add_run(); run.text = value
            _apply_run_font(run, R(value, 13.5, NAVY if last or ci == 0 else BODY, last))
    txt(slide, X0, 5.52, CW, 0.42, "切入点：把“经验能否写入”做成可核验、可拒绝、可回溯的决策。",
        size=17, color=NAVY, bold=True)
    caption(slide, X0, 6.02, CW, "表 1　代表性经验学习方法与本工作的对比")

    set_notes(slide, "04 国内外研究现状", """
【建议用时】约 50 秒

围绕大模型智能体的经验学习，已有几条路线。ReAct 把推理和行动交替写在上下文里，没有持久存储；Reflexion 把反思写进情景记忆，供后续任务参考；ExpeL 从多条任务轨迹里抽取经验条目；Voyager 让智能体自主探索并积累技能代码，并用执行反馈做自校验。

它们的共同点是：经验写入后都会持续影响后续行为，但写入本身很少经过独立的证据核验，也大多没有不可变版本和回滚机制。这正是我们工作的切入点：在“写入”这个环节加上可核验、可拒绝、可回溯的决策。
""")


# ---------------------------------------------------------------------------
# 05 现有研究存在的问题
# ---------------------------------------------------------------------------

def slide_problems():
    slide = new_page("现有研究存在的问题", "研究背景与问题")

    cols = [
        ("01", "经验未必可信", "一次成功可能只是偶然走通；把个例写成通用规则，会污染技能库。"),
        ("02", "更新缺少把关", "没有独立评审与事实核验，证据不足或自相矛盾的提案无法被拦下。"),
        ("03", "更新难以回溯", "缺少不可变版本与父链，无法判断成绩差异来自哪一种技能版本。"),
    ]
    for i, (num, head, body) in enumerate(cols):
        cx = X0 + i * 4.0
        line(slide, cx, 1.55, cx + 0.75, 1.55, color=ORANGE, w=2.4)
        txt(slide, cx, 1.72, 2.0, 0.62, num, size=34, color=NAVY, bold=True)
        txt(slide, cx, 2.44, 3.55, 0.44, head, size=19, color=INK, bold=True)
        txt(slide, cx, 2.96, 3.55, 1.2, body, size=15.5, color=BODY, line_spacing=1.38,
            anchor=MSO_ANCHOR.TOP)

    line(slide, X0, 5.10, X1, 5.10, color=LINE, w=1.0)
    txt(slide, X0, 5.40, CW, 0.5,
        "核心需求：让经验更新成为受控、可审计的知识更新过程。",
        size=19, color=NAVY, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, "05 现有研究存在的问题", """
【建议用时】约 45 秒

把上面的现状落到三个问题。第一，经验未必可信：一次任务成功，可能只是偶然走通，如果把它写成通用规则，后面所有任务都会被误导。第二，更新缺少把关：多数方法让经验直接写入，缺少独立评审和事实核验，证据不足甚至自相矛盾的提案拦不下来。第三，更新难以回溯：没有不可变版本和父链，看到成绩差异时无法判断它来自哪个版本的技能库。

所以我们的核心需求是：让经验更新成为一个受控、可审计的知识更新过程。
""")


# ---------------------------------------------------------------------------
# 06 核心科学问题
# ---------------------------------------------------------------------------

def slide_question():
    slide = new_page("核心科学问题", "研究背景与问题")

    box(slide, 3.65, 1.52, 6.0, 1.40,
        "怎样把单次任务经验，变成可信、可迁移、可审查的 Skill 更新？",
        size=19, color=NAVY, bold=True, edge=NAVY, edge_w=1.4, fill=BG, line_spacing=1.25)

    branches = [
        ("Q1", "经验可信吗？", "需要哪些证据？如何核验？"),
        ("Q2", "更新可控吗？", "何时接受、修订或拒绝？能否回滚？"),
        ("Q3", "增益可测吗？", "如何与无技能、仅 L0 组分离？"),
    ]
    xs = [X0, 4.75, 8.75]
    line(slide, 6.65, 2.92, 6.65, 3.36, color=MUTED, w=1.0)
    line(slide, 2.62, 3.36, 10.62, 3.36, color=MUTED, w=1.0)
    for (q, head, body), bx in zip(branches, xs):
        line(slide, bx + 1.87, 3.36, bx + 1.87, 3.86, color=MUTED, w=1.0, arrow=True)
        rect(slide, bx, 3.90, 3.75, 1.90, fill=WHITE, line=LINE, line_w=1.0)
        rect(slide, bx, 3.90, 0.07, 1.90, fill=NAVY)
        txt(slide, bx + 0.22, 4.06, 0.6, 0.34, q, size=13.5, color=ORANGE, bold=True)
        txt(slide, bx + 0.78, 4.06, 2.85, 0.40, head, size=18.5, color=NAVY, bold=True)
        txt(slide, bx + 0.22, 4.58, 3.35, 1.0, body, size=15, color=BODY,
            line_spacing=1.35, anchor=MSO_ANCHOR.TOP)

    caption(slide, X0, 5.98, CW, "图 2　核心科学问题与三个子问题")

    set_notes(slide, "06 核心科学问题", """
【建议用时】约 45 秒

由此引出核心科学问题：怎样把单次任务经验，变成可信、可迁移、可审查的 Skill 更新？

拆成三个子问题：Q1，经验可信吗——需要哪些证据，怎么核验；Q2，更新可控吗——什么时候接受、修订或拒绝，出问题能否回滚；Q3，增益可测吗——如何把“技能库本身的作用”和“门控的作用”分开测量，而不是混在一起说。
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
        gy = 2.05 + i * 1.28
        txt(slide, X0, gy, 0.55, 0.5, str(i + 1), size=22, color=ORANGE, bold=True)
        txt(slide, X0 + 0.55, gy, 4.85, 0.9, g, size=16.5, color=INK, bold=True,
            line_spacing=1.3, anchor=MSO_ANCHOR.TOP)

    txt(slide, 6.85, 1.42, 4.0, 0.36, "研究内容", size=16, color=NAVY, bold=True)
    line(slide, 6.85, 1.82, 6.85 + 1.0, 1.82, color=NAVY, w=1.4)
    contents = [
        ("A", "执行闭环", "Agent Loop · 任务日志 · 经验派生"),
        ("B", "质量门控", "L0 / L1 / L2 · 确定性裁决 · 原子发布"),
        ("C", "配对评估", "A / B / C1 / C2 · 配对检验 · 步数与成本"),
    ]
    for i, (code, head, body) in enumerate(contents):
        cy = 2.05 + i * 1.28
        txt(slide, 6.85, cy, 0.42, 0.4, code, size=18, color=ORANGE, bold=True)
        txt(slide, 7.32, cy, 4.5, 0.36, head, size=16.5, color=INK, bold=True)
        txt(slide, 7.32, cy + 0.40, 4.9, 0.72, body, size=14, color=BODY,
            line_spacing=1.3, anchor=MSO_ANCHOR.TOP)

    set_notes(slide, "07 研究目标与研究内容", """
【建议用时】约 45 秒

研究目标有三条：一是建立可运行的单关执行与跨关学习闭环；二是建立三层证据质量门控和版本化发布机制；三是用四组对照量化门控的增益与作用边界。

对应三项研究内容：A 是执行闭环，包括 Agent Loop、任务日志和经验派生；B 是质量门控，包括 L0/L1/L2 三层检查、确定性裁决和原子发布；C 是配对评估，包括 A/B/C1/C2 四组、配对检验以及步数和 Token 成本。
""")


# ---------------------------------------------------------------------------
# 08 总体技术路线
# ---------------------------------------------------------------------------

def slide_route():
    slide = new_page("总体技术路线：执行—学习—评估三闭环", "系统设计与方法")

    # ① 单关执行
    txt(slide, X0, 1.36, 3.0, 0.34, "① 单关执行", size=16, color=NAVY, bold=True)
    steps1 = ["观察与目标", "检索 Skill", "选择动作", "环境反馈"]
    xs1 = [X0, 2.85, 4.95, 7.05]
    for i, label in enumerate(steps1):
        box(slide, xs1[i], 1.82, 1.80, 0.92, label, size=15, edge=NAVY if i == 1 else LINE)
        if i < 3:
            line(slide, xs1[i] + 1.80, 2.28, xs1[i + 1] - 0.02, 2.28, color=MUTED, w=1.0, arrow=True)

    # ② 跨关学习
    txt(slide, X0, 3.12, 5.0, 0.34, "② 跨关学习（一关结束后）", size=16, color=NAVY, bold=True)
    steps2 = ["轨迹", "经验", "提案", "审查", "新快照"]
    xs2 = [X0, 2.45, 4.15, 5.85, 7.55]
    for i, label in enumerate(steps2):
        edge = ORANGE if i == 3 else LINE
        color = ORANGE if i == 3 else INK
        box(slide, xs2[i], 3.58, 1.52, 0.92, label, size=15, color=color,
            bold=(i == 3), edge=edge, edge_w=1.4 if i == 3 else 1.0)
        if i < 4:
            line(slide, xs2[i] + 1.52, 4.04, xs2[i + 1] - 0.02, 4.04, color=MUTED, w=1.0, arrow=True)

    # ③ 评估只读
    line(slide, 9.85, 1.36, 9.85, 6.15, color=LINE, w=1.0)
    txt(slide, 10.15, 1.36, 2.5, 0.34, "③ 评估（只读）", size=16, color=NAVY, bold=True)
    line(slide, 10.15, 1.80, 10.15 + 1.0, 1.80, color=NAVY, w=1.4)
    items = ["冻结快照", "评估期间不更新", "学习池与评估池分离", "成功 = 环境 won=true"]
    for i, label in enumerate(items):
        txt(slide, 10.15, 2.10 + i * 0.74, 2.5, 0.44, label, size=14.5,
            color=INK if i == 0 else BODY, bold=(i == 0))

    txt(slide, X0, 5.05, 7.5, 0.7,
        "学习发生在技能库：模型参数固定，一关结束后只更新外部快照。",
        size=14.5, color=BODY, line_spacing=1.3, anchor=MSO_ANCHOR.TOP)
    caption(slide, X0, 6.05, CW, "图 3　单关执行、跨关学习与只读评估的关系")

    set_notes(slide, "08 总体技术路线", """
【建议用时】约 1 分钟

技术路线分三段。第一段是单关执行：智能体拿到任务目标和当前观察，从技能库检索 Top-k 条 Skill 注入上下文，模型选择动作，环境返回观察和 won 等反馈，反馈进入下一步；这里模型参数固定，学习发生在外部技能库里。

第二段是跨关学习，发生在一关结束之后：完整轨迹保存为 TaskRun，规则派生 Experience；生成器根据当前经验和最多 5 条相关历史经验提出更新提案；提案经过质量门控审查，接受后发布不可变快照，供下一个学习任务使用。ADD、REVISE、RETIRE、NO_CHANGE 和原子合并都由确定性更新器执行。

第三段是只读评估：正式评估只读学习结束后冻结的快照，评估期间不更新技能库，学习池和评估池的房间互斥；这样同一关可以逐关配对，也能回溯当时注入了哪个版本。
""")


# ---------------------------------------------------------------------------
# 09 关键设计：版本化快照与检索注入
# ---------------------------------------------------------------------------

def slide_design_version():
    slide = new_page("关键设计：版本化快照与检索注入", "系统设计与方法")

    # 左：版本演化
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
    caption(slide, X0, 4.94, 5.95, "图 4　课程轮 48 个学习任务后的技能版本（两组各保留 5 条）")

    # 右：检索注入
    line(slide, 6.95, 1.38, 6.95, 6.2, color=LINE, w=1.0)
    txt(slide, 7.2, 1.38, 5.0, 0.34, "检索注入（InjectedContext）", size=14.5,
        color=MUTED, bold=True)
    rect(slide, 7.2, 1.85, 5.45, 3.0, fill=BG, line=LINE, line_w=1.0)
    code = [
        "Retrieved skills (snapshot 3f2a...):",
        "1. alfworld-locate-object@v9",
        "   When: 需要定位任务目标物体时",
        "   Do:   尽早检查任务指定的目的地",
        "2. alfworld-transform-object@v7",
        "   When: 目标需要清洗 / 冷却 / 加热时",
        "   Do:   先满足状态条件，再交付",
    ]
    paras = [P(R(s if s else " ", 12.5, INK, font=CODE_FONT), line_spacing=1.35) for s in code]
    textbox(slide, 7.42, 2.02, 5.05, 2.7, paras)
    caption(slide, 7.2, 4.94, 5.45, "代码 1　注入文本只给原则（When / Do），不含具体实例命令")

    set_notes(slide, "09 关键设计：版本化快照与检索注入", """
【建议用时】约 1 分 10 秒

左边是技能版本演化。人工种子 v1 的「定位目标」技能是“逐个检查可能放置物体的位置”。经过 48 个学习任务，两组从同一份种子副本出发，走成了两个版本：C1 只做 L0 合法性检查，定位技能到 v9，更强调尽早检查任务指定的目的地；C2 增加 L1、L2 门控，到 v12，更强调优先检查可能冷藏食物的设备。两组最终都保留 5 条 Skill，所以只看条数会以为没有变化，真正要看版本内容。版本号只反映修订频率，不代表质量。

右边是执行期的注入渲染：命中的技能被渲染成 When / Do 原则文本，装进 InjectedContext 交给 Agent Loop。注意文本里没有具体实例命令，这类写法在 L0 校验时会被拒绝；快照本身带 SHA-256 摘要和父链，每次加载都会校验。
""")


# ---------------------------------------------------------------------------
# 10 方法核心：三层证据质量门控
# ---------------------------------------------------------------------------

def slide_gate():
    slide = new_page("方法核心：三层证据质量门控与确定性裁决", "系统设计与方法")

    box(slide, X0, 1.38, 4.55, 0.70, "当前经验 ＋ 历史经验（最多 5 条）", size=14.5, edge=LINE)
    line(slide, 5.32, 1.73, 5.60, 1.73, color=MUTED, w=1.0, arrow=True)
    box(slide, 5.63, 1.38, 2.65, 0.70, "Generator 生成提案", size=14.5, edge=LINE)
    line(slide, 8.30, 1.73, 8.58, 1.73, color=MUTED, w=1.0, arrow=True)
    box(slide, 8.61, 1.38, 2.05, 0.70, "更新提案", size=14.5, edge=NAVY, edge_w=1.4)

    layers = [
        ("L0", "基础合法性", "格式 · 来源 · 版本 · 操作枚举"),
        ("L1", "事实核验", "动作 · 反馈 · 任务要求（回看原始运行）"),
        ("L2", "五维评审", "证据一致性 · 可泛化性 · 可执行性 · 适用条件 · 库内一致性（≥ 3/5）"),
    ]
    for i, (code, head, desc) in enumerate(layers):
        ly = 2.42 + i * 0.98
        txt(slide, X0, ly, 0.62, 0.6, code, size=19, color=NAVY, bold=True)
        txt(slide, X0 + 0.62, ly, 1.9, 0.6, head, size=18.5, color=NAVY, bold=True)
        txt(slide, X0 + 2.55, ly, 9.4, 0.6, desc, size=15.5, color=BODY)
        line(slide, X0, ly + 0.70, X1, ly + 0.70, color=LINE, w=1.0)
        if i < 2:
            line(slide, X0 + 0.25, ly + 0.74, X0 + 0.25, ly + 0.94, color=MUTED, w=1.0, arrow=True)

    txt(slide, X0, 5.42, CW, 0.46,
        "接受 → 发布新快照　　｜　　退回修订一次　　｜　　拒绝 → 保留当前库",
        size=17.5, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
    caption(slide, X0, 5.98, CW, "图 5　三层检查与三个出口；接受 / 修订 / 拒绝由代码按规则计算")

    set_notes(slide, "10 方法核心：三层证据质量门控", """
【建议用时】约 1 分 30 秒

更新提案的输入是当前任务的经验，加上从本会话已持久化训练历史里选出的最多 5 条相关经验；这个 Top-5 是给提案用的历史证据，和执行时注入的 Top-k 条 Skill 是两回事。Generator 只负责提出修改建议。

门控分三层。L0 是确定性基础检查：格式、操作枚举、来源是否存在、数据划分、目标版本和基线快照是否合法。L1 是确定性事实核验：沿着提案声明的来源回看原始运行，检查任务结果、具体动作、环境反馈、任务要求和当时实际注入的 Skill 引用；无法唯一核验时返回 UNVERIFIED。C1 只过 L0，所以它可以发布；C2 还要过 L1 和 L2。

L2 由独立 Reviewer 从五个维度评审：证据一致性、可泛化性、可执行性、适用条件和库内一致性；阈值是至少 3/5 且没有必过维度。程序按规则综合：不可修复的事实矛盾或 L2 不可修复 FAIL 直接拒绝；可修复问题或完成动作缺证据时退回修订一次；修订稿仍需修改则拒绝；通过则接受。每次任务最多一次质量修订，发布采用 PREPARE / COMMIT / RECOVER 原子流程，未提交快照不会自动激活，每任务更新请求还有 12 次尝试硬上限。
""")


# ---------------------------------------------------------------------------
# 11 关键实现：契约、裁决与原子发布
# ---------------------------------------------------------------------------

def code_panel(slide, x, y, w, h, title, lines, *, size=9.6):
    rect(slide, x, y, w, h, fill=BG, line=LINE, line_w=1.0)
    txt(slide, x + 0.16, y + 0.08, w - 0.3, 0.28, title, size=11, color=NAVY, bold=True)
    paras = [P(R(s if s else " ", size, INK, font=CODE_FONT), line_spacing=1.14) for s in lines]
    textbox(slide, x + 0.18, y + 0.42, w - 0.30, h - 0.5, paras)


def slide_code():
    slide = new_page("关键实现：Skill 契约、门控裁决与原子发布", "系统设计与方法")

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

    caption(slide, X0, 6.44, CW, "代码 2　核心实现节选：契约校验、确定性裁决、事实核验与原子发布")

    set_notes(slide, "11 关键实现：契约、裁决与原子发布", """
【建议用时】约 1 分 10 秒

这一页给老师看四段关键实现。最左是 Skill 与 SkillSnapshot：Skill 是固定 Schema 的 Pydantic 模型，frozen 且 extra=forbid，模型生成的提案如果多了字段或格式不对会被直接拒绝；每条技能带 version 和 status；快照每次加载都校验 SHA-256 digest，并保留父链。

中间 decide_gate 是纯函数：输入是 L0 结果、L1 检查列表和 L2 五维状态，输出只有 ACCEPT / REQUEST_REVISION / REJECT / UNCHANGED。注意所有中止与修订条件都是代码算的，LLM 只给出维度状态，不能直接决定通过。

右上角是 L1 对完成动作证据的确定性核验：引用的动作必须在合法动作列表里、与执行记录逐字一致，并且真的触发了 won=true，否则记 action_not_admissible / action_not_executed / no_win 并要求修订。右下角是发布：prepare 写不可变快照和 pending，commit 在单写者锁内复核基线摘要后原子切换 Active，重复提交幂等，父链可回溯。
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

    # 右侧：评价指标与评估集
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
    txt(slide, 8.85, 4.94, 3.75, 1.2,
        "60 关 valid_seen 项目保留集\n六类各 10 关；学习池 48 关，房间互斥\n评估冻结快照，不回流更新",
        size=13.5, color=BODY, line_spacing=1.45, anchor=MSO_ANCHOR.TOP)

    caption(slide, X0, 5.22, 7.5, "表 2　四组实验设计：A 对 B 看技能库，C1 对 C2 看门控")

    set_notes(slide, "12 实验设计及评价指标", """
【建议用时】约 1 分钟

实验在同一批 60 个 ALFWorld valid_seen 项目保留关卡上评估，六类任务各 10 关；学习池是另外 48 关，六类各 8 关，学习池与评估池房间互斥。按真实来源报告，这是项目保留集，不能当作官方 valid_unseen 成绩。

四组设计是为了拆开两个因素：A 无 Skill 是基线；B 使用固定的人工种子 5 条，评估时只读；C1 和 C2 从相同种子副本出发，都在 48 关学习，但 C1 只做 L0 合法性，C2 做 L0+L1+L2 完整门控。这样 A 对 B 看技能库本身有没有帮助，C1 对 C2 看门控的增量。

统一配置是 deepseek-flash、温度 0、最多 20 次决策、动作提示 v2；成功只认环境首次判定 won=true，学习、首评、技术补跑分开记录。评价指标包括首次评估成功率、配对检验、步数、Token 以及检索上限 K 的专项对照。
""")


# ---------------------------------------------------------------------------
# 13 结果一：总体成功率
# ---------------------------------------------------------------------------

def slide_result1():
    slide = new_page("结果一：技能库有效，两个动态组与静态组仅差 1 关", "实验设计与结果")

    slide.shapes.add_picture(str(FIG_DIR / "slide" / "success.png"),
                             Inches(X0), Inches(1.42), width=Inches(8.05))
    caption(slide, X0, 4.80, 8.05, "图 6　四组首次评估成功率（每组 60 关，分母含技术失败）")

    line(slide, 9.15, 1.42, 9.15, 5.0, color=LINE, w=1.0)
    txt(slide, 9.45, 1.42, 3.2, 0.3, "静态 Skill vs 无 Skill", size=13, color=MUTED, bold=True)
    txt(slide, 9.45, 1.76, 3.2, 0.62, "+18.3pp", size=32, color=ORANGE, bold=True)
    txt(slide, 9.45, 2.40, 3.2, 0.34, "38 / 60 vs 26 / 60 · p=0.0075", size=13, color=BODY)

    line(slide, 9.45, 2.86, 12.55, 2.86, color=LINE, w=1.0)
    txt(slide, 9.45, 2.98, 3.2, 0.3, "门控组 vs 仅 L0 组", size=13, color=MUTED, bold=True)
    txt(slide, 9.45, 3.32, 3.2, 0.62, "37 = 37", size=32, color=NAVY, bold=True)
    txt(slide, 9.45, 3.96, 3.2, 0.6, "配对 32 / 5 / 5 / 18，p=1.000", size=13, color=BODY,
        line_spacing=1.25, anchor=MSO_ANCHOR.TOP)

    txt(slide, X0, 5.4, CW, 0.44,
        "净增 12 关，主要来自清洗、冷却和加热三类（+11 关）。",
        size=17, color=NAVY, bold=True)
    txt(slide, X0, 5.90, CW, 0.36,
        "两个动态组总分持平；逐关配对仍有 5 换 5 的差异，需要看配对检验。",
        size=14, color=BODY)
    txt(slide, X0, 6.34, CW, 0.36,
        "示例（课程轮第 8 关）：仅 L0 组 20 步未完成；门控组 9 步完成（拿盘 → 冷却 → 交付）。",
        size=14, color=NAVY, bold=True)

    set_notes(slide, "13 结果一：总体成功率", """
【建议用时】约 1 分 10 秒

课程轮首次评估：A 无 Skill 成功 26/60，B 静态 Skill 38/60，C1 和 C2 都是 37/60。相对 A，固定技能多完成 12 关，配对差值约 +18.3 个百分点、p=0.0075；净增主要来自清洗、冷却和加热这三类，它们都要求先把物体变成指定状态。

两个动态组在课程轮都完成 37 关，和静态组的 38 关只差 1 关；C1 与 C2 之间总分持平，逐关配对是共同成功 32、仅 C1 成功 5、仅 C2 成功 5、共同失败 18，p=1.000。所以不能宣称门控提升了总体成功率，也不能把打平说成严格等效。

逐关示例看课程轮第 8 关：任务是把一个盘子冷却后放进柜子。C1 只做 L0 合法性更新，20 步未完成，反复在台面和柜子之间搜索，最后 step_limit 失败；C2 加门控后 9 步完成——第 4 步 take plate 3 from diningtable 1，第 6 步 cool plate 3 with fridge 1，第 9 步 move plate 3 to cabinet 1 得到 won=true。同类正向信号还有：冷却类 C2 比 C1 多完成 2 关，另有 5 关只有 C2 成功；单个案例只用于说明改进如何发生，不能替代总体统计。
""")


# ---------------------------------------------------------------------------
# 14 结果二：门控干预
# ---------------------------------------------------------------------------

def slide_result2():
    slide = new_page("结果二：门控拦下证据不足的提案，并改变发布决策", "实验设计与结果")

    cols = [
        ("进入 L2 评审", "27 份", "首稿全部达到 3/5"),
        ("被要求修订", "3 份", "2 份修订后发布 · 1 份拒绝"),
        ("发布稿仍有非 PASS", "13 / 26", "至少一个维度未获 PASS"),
    ]
    xs = [X0, 4.75, 8.75]
    for i, (tag, big, sub) in enumerate(cols):
        cx = xs[i]
        txt(slide, cx, 1.55, 3.4, 0.32, tag, size=13.5, color=MUTED, bold=True)
        txt(slide, cx, 1.90, 3.4, 0.78, big, size=38, color=NAVY, bold=True)
        txt(slide, cx, 2.72, 3.6, 0.34, sub, size=13.5, color=BODY)
        if i < 2:
            line(slide, cx + 3.82, 1.58, cx + 3.82, 3.14, color=LINE, w=1.0)

    line(slide, X0, 3.70, X1, 3.70, color=LINE, w=1.0)
    txt(slide, X0, 3.96, 3.0, 0.32, "案例｜学习第 23 关", size=13.5, color=MUTED, bold=True)
    txt(slide, X0, 4.40, CW, 0.7,
        "5/5 通过　→　缺完成动作获胜证据　→　修订　→　仍缺证据　→　拒绝",
        size=21, color=NAVY, bold=True)
    txt(slide, X0, 5.32, CW, 0.36,
        "26 份最终发布的稿件中，13 份至少一个维度不是 PASS；无独立人工真值，不计为误放。",
        size=13.5, color=BODY)

    caption(slide, X0, 5.94, CW, "表 3　课程轮 C2 的门控决策与实际干预")

    set_notes(slide, "14 结果二：门控干预", """
【建议用时】约 1 分 10 秒

课程轮 C2 的 48 个学习任务形成 41 份有判定的首稿：12 份无需更新，2 份在 L0 被拒，剩下 27 份进入 L2 五维评审。这 27 份首稿全部达到 3/5；首轮 24 份接受、3 份被要求修订。3 份退修稿里，2 份修订后发布，1 份被拒绝。最终 26 份发布、1 份拒绝。

最有代表性的是学习第 23 关：初稿五个维度都通过，但它声称某个动作可以完成任务，却给不出对应的获胜记录，也就是缺少完成动作的获胜证据；程序要求修订，修订稿仍然没有补上证据，最后被拒绝。学习阶段记录 stages.jsonl 第 86、88 行是 l2.completion_checks 的 missing_evidence，可以核到这一步。

同时如实说明边界：26 份最终发布的稿件里，有 13 份至少一个维度不是 PASS；因为没有独立人工真值，不能把这 13 份直接算成误放，本轮也没有对照不同阈值。结论是：门控确实改变了发布决策，但它能不能提高新任务成功率，要看后面的配对实验。
""")


# ---------------------------------------------------------------------------
# 15 结果三：执行效率与首评成本
# ---------------------------------------------------------------------------

def slide_result3():
    slide = new_page("结果三：成功率持平下，门控组步数更少、首评更省", "实验设计与结果")

    slide.shapes.add_picture(str(FIG_DIR / "slide" / "steps.png"),
                             Inches(X0), Inches(1.42), width=Inches(7.85))
    caption(slide, X0, 4.95, 7.85, "图 7　四组每关平均决策步数（含失败终止）")

    line(slide, 8.95, 1.42, 8.95, 6.15, color=LINE, w=1.0)
    stats = [
        ("平均决策步数", "−1.92 步", "C2 10.30 vs C1 12.22"),
        ("共同成功 32 关", "−0.88 步", "8.63 → 7.75"),
        ("首评已知 Token", "−20.5 万", "185.4 万 → 165.0 万"),
    ]
    for i, (tag, big, sub) in enumerate(stats):
        sy = 1.42 + i * 1.58
        txt(slide, 9.25, sy, 3.2, 0.3, tag, size=13, color=MUTED, bold=True)
        txt(slide, 9.25, sy + 0.32, 3.3, 0.66, big, size=30, color=ORANGE if i == 2 else NAVY,
            bold=True)
        txt(slide, 9.25, sy + 1.00, 3.3, 0.34, sub, size=13.5, color=BODY)
        if i < 2:
            line(slide, 9.25, sy + 1.40, 12.55, sy + 1.40, color=LINE, w=1.0)

    txt(slide, X0, 5.42, 7.85, 0.72,
        "第 9 步时 C2 最多领先 7 关（31 vs 25）；第 20 步两组同为 37 关。",
        size=14.5, color=BODY, line_spacing=1.3, anchor=MSO_ANCHOR.TOP)

    set_notes(slide, "15 结果三：执行效率与首评成本", """
【建议用时】约 1 分钟

效率方面，课程轮平均决策步数 A 13.43、B 11.60、C1 12.22、C2 10.30，C2 比 C1 平均少约 1.92 步。要说明口径：失败得早也会让平均值更低，总少掉的 115 步里有 55 步来自双方都失败的关；只看共同成功的 32 关，C1 平均 8.63 步、C2 平均 7.75 步，门控组依然每关平均少约 0.88 步。

在课程轮两组都是 37 关成功的前提下，门控组更早完成了一批任务：第 9 步时 C2 最多领先 7 关，到第 20 步两者重合。

首评成本上，按已归档 API 账本，C1 首评已知 Token 合计约 185.4 万，C2 约 165.0 万，少用约 20.5 万、约 −11.0%。C2 单次请求的输入更长，但请求次数更少，累计用量更低。这里仅列首评阶段，学习阶段因为有生成、修订和 Reviewer 调用，用量更高，这一点放在局限页说明；步数差异也不能推断墙钟耗时更短。
""")


# ---------------------------------------------------------------------------
# 16 结果四：检索上限 Top-k
# ---------------------------------------------------------------------------

def slide_result4():
    slide = new_page("结果四：检索上限 K 影响可观察，K=3 观察最高", "实验设计与结果")

    slide.shapes.add_picture(str(FIG_DIR / "slide" / "topk.png"),
                             Inches(1.25), Inches(1.40), width=Inches(10.4))
    caption(slide, X0, 5.92, CW, "图 8　Top-k 专项：成功率与每关累计 Token（同一冻结快照，60 关）",
            align=PP_ALIGN.CENTER)
    line(slide, X0, 6.32, X1, 6.32, color=LINE, w=1.0)
    txt(slide, X0, 6.42, CW, 0.42,
        "K=5 对 K=1：6 个不一致对全部由 K=5 获胜（任务级 p=0.03125，房间级探索性 p=0.0625）。",
        size=14.5, color=NAVY, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, "16 结果四：检索上限 Top-k", """
【建议用时】约 1 分钟

第三个问题只看检索条数。在同一个冻结的 5 条 Skill 库上，使用官方 train 来源的 60 关任务池，动作提示 v1，只改变检索上限 K，分别评估 K=1、3、5。成功率分别是 32/60、41/60、38/60，K=3 是观察值最高的一档。

预先约定的主比较是 K=1 对 K=5：32 对 38，有 6 关结果不同，全部由 K=5 获胜，任务级双侧精确 McNemar p=0.03125。这 6 关来自 5 个房间；按房间成组翻转的探索性 p=0.0625，不宜宣称结果对房间聚类稳健。K=1 对 K=3 的任务级 p=0.0117；K=3 对 K=5 只差 3 关，任务级 p=0.375。实际注入条数分别是 1.00、3.00、3.67；同一快照命中不足会少注入，所以 K=5 和 K=3 在 20 关上的注入完全相同，另外 40 关也只多一条。这说明增加 K 能带来可观察的改善信号，但还定不出普遍最优 K；这个专项池与扩样池有交叉，结果单列报告。
""")


# ---------------------------------------------------------------------------
# 17 综合讨论：门控的作用边界与改进空间
# ---------------------------------------------------------------------------

def slide_discussion():
    slide = new_page("综合讨论：门控的作用边界与改进空间", "讨论、创新与结论")

    rows = [
        ("01", "阈值 3/5 偏宽松",
         "27 份进 L2：24 接受、3 退修（2 过 1 拒）；26 份发布中 13 份带非 PASS → 阈值仍可收紧"),
        ("02", "从库到行为还隔着执行期",
         "执行期相同；课程轮 5 换 5 净 0；扩样 74 次失败中 46 次（62.2%）未拿到首件"),
        ("03", "生成与证据是另两个杠杆",
         "动态与静态接近（B 63.3% vs C1 61.7%）→ 发布全为 REVISE、库恒为 5 条；同类多实例聚合后 D2 通过率 29% → 58%"),
        ("04", "模型与任务条件",
         "单一 deepseek-flash、温度 0、20 步、不微调；无 Skill 43.3% → 加 Skill +18.3pp；60 关聚类 95% 区间 ±10.3pp"),
    ]
    y = 1.40
    for idx, lead, body in rows:
        txt(slide, X0, y, 0.7, 0.42, idx, size=18, color=ORANGE, bold=True)
        txt(slide, X0 + 0.72, y, 11.2, 0.4, lead, size=17.5, color=NAVY, bold=True)
        txt(slide, X0 + 0.72, y + 0.40, 11.2, 0.44, body, size=14, color=BODY)
        line(slide, X0, y + 0.98, X1, y + 0.98, color=LINE, w=1.0)
        y += 1.12

    txt(slide, X0, 6.10, CW, 0.42,
        "门控的价值在证据把关与可审计；进一步提分需要更严阈值、更充分证据与执行期优化。",
        size=15, color=NAVY, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, "17 综合讨论：门控的作用边界与改进空间", """
【建议用时】约 1 分 20 秒

这一页把「门控自身」和「门控之外」放在一起看。

第一，阈值 3/5 是偏宽松的折中：27 份进入 L2 的首稿全部达阈值，24 份直接接受、3 份退修（2 过 1 拒），26 份发布中 13 份还带某一维非 PASS。阈值仍可收紧，但需要更充分的证据支持。

第二，从库到行为还隔着执行期：两组执行期完全相同，课程轮逐关 5 换 5、净 0；扩样两轮 74 次失败里 46 次（62.2%）没拿到第一件目标，43 次连合法拾取命令都没出现——搜索、状态追踪和 20 步预算，是成功率更直接的制约。

第三，门控之外还有两个杠杆：动态与静态接近（B 63.3%、C1 61.7%），发布全部是 REVISE、库恒为 5 条；把同类多实例聚合后，D2 通过率从 29% 提升到 58%，证据质量还有提升空间。

第四，模型与任务条件：单一 deepseek-flash、温度 0、20 步、不微调；无 Skill 43.3%，加 Skill +18.3pp 已是主要增益；60 关按房间聚类的 95% 区间约 ±10.3 个百分点。

结论：门控在本轮的价值是证据把关与可审计；进一步提分需要更严阈值、更充分的证据与执行期优化共同发力。
""")


# ---------------------------------------------------------------------------
# 18 研究创新点
# ---------------------------------------------------------------------------

def slide_innovation():
    slide = new_page("研究创新点", "讨论、创新与结论")

    items = [
        ("方法", "三层证据质量门控", "L0 合法性 → L1 事实核验 → L2 五维评审；LLM 只提供语义证据与维度判断。"),
        ("机制", "确定性裁决与完成证据核验", "decide_gate 是纯函数；L1 核验动作是否合法、确实执行并触发 won=true。"),
        ("工程", "不可变快照与原子发布", "SHA-256 摘要与父链；PREPARE / COMMIT / RECOVER 原子发布，幂等可回滚。"),
        ("评估", "配对对照与作用边界量化", "四组对照分离技能与门控；配对检验 + 房间聚类区间，量化局限。"),
    ]
    for i, (tag, head, body) in enumerate(items):
        col, row = i % 2, i // 2
        bx = X0 + col * 6.0
        by = 1.42 + row * 2.62
        rect(slide, bx, by, 5.85, 2.32, fill=WHITE, line=LINE, line_w=1.0)
        rect(slide, bx, by, 0.08, 2.32, fill=ORANGE if row == 0 else NAVY)
        txt(slide, bx + 0.28, by + 0.16, 1.2, 0.3, tag, size=12.5, color=MUTED, bold=True)
        txt(slide, bx + 0.28, by + 0.50, 5.2, 0.44, head, size=19, color=NAVY, bold=True)
        txt(slide, bx + 0.28, by + 1.06, 5.3, 1.1, body, size=14.5, color=BODY,
            line_spacing=1.35, anchor=MSO_ANCHOR.TOP)

    caption(slide, X0, 6.68, CW, "图 9　研究创新点及对应证据")

    set_notes(slide, "18 研究创新点", """
【建议用时】约 1 分钟

研究创新点可以归为四点。方法上，提出三层证据质量门控：L0 合法性、L1 事实核验、L2 五维评审，LLM 只提供语义证据和维度判断。机制上，把裁决从模型收回代码：decide_gate 是纯函数，L1 还要核验完成动作是否合法、确实执行过并真的触发 won=true。工程上，用不可变快照、摘要与父链，加上 PREPARE / COMMIT / RECOVER 原子发布，保证幂等和可回滚。评估上，用四组对照把“技能库的作用”和“门控的作用”分开，并用配对检验与房间聚类区间如实报告作用边界。
""")


# ---------------------------------------------------------------------------
# 19 主要研究结论
# ---------------------------------------------------------------------------

def slide_conclusion():
    slide = new_page("主要研究结论", "讨论、创新与结论")

    rows = [
        ("01", "外部技能库带来可复核的增益",
         "B 38/60 vs A 26/60（+18.3 个百分点，p=0.0075）；清洗、冷却、加热三类合计 +11 关。"),
        ("02", "门控可拦截并改变发布决策",
         "27 份进 L2、3 份退修、1 份拒绝；同为 37/60 时首评少 20.5 万 Token，共同成功关少 0.88 步。"),
        ("03", "门控的总体增益尚未稳定，检索上限影响可观察",
         "三轮净变 0、−3、+1 关（配对 p=1.000）；K=3 观察最高 41/60，尚无普遍最优 K。"),
    ]
    y = 1.48
    for idx, head, body in rows:
        txt(slide, X0, y, 0.85, 0.62, idx, size=26, color=ORANGE, bold=True)
        txt(slide, X0 + 0.95, y, 11.0, 0.46, head, size=19, color=NAVY, bold=True)
        txt(slide, X0 + 0.95, y + 0.48, 11.0, 0.7, body, size=14.5, color=BODY,
            line_spacing=1.35, anchor=MSO_ANCHOR.TOP)
        line(slide, X0, y + 1.38, X1, y + 1.38, color=LINE, w=1.0)
        y += 1.52

    txt(slide, X0, 6.10, CW, 0.42,
        "结论回答开篇问题：经验要写入技能库，必须先经过可核验、可拒绝、可回溯的门控。",
        size=15, color=NAVY, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, "19 主要研究结论", """
【建议用时】约 1 分钟

结论有三条。第一，外部技能库带来可复核的增益：课程轮固定技能 B 38/60 对比无技能 A 26/60，净增 12 关，配对差值 +18.3 个百分点，p=0.0075，主要来自清洗、冷却和加热三类（+11 关）；并且动态学习不是摆设，定位技能从种子 v1 演化到 C1 v9、C2 v12。

第二，门控确实改变发布决策、能够拦截证据不足的提案：27 份进 L2、3 份退修、2 份发布、1 份拒绝；在成功率同为 37/60 的情况下，共同成功关平均少 0.88 步，首评已知 Token 少约 20.5 万。

第三，门控对总体成功率的增益尚未稳定：三轮净变 0、−3、+1 关，课程轮配对 p=1.000；检索上限 K 的影响可观察（K=3 观察最高 41/60，K=5 对 K=1 任务级 p=0.03125、房间级 p=0.0625），但还没有普遍最优 K。这条也回应了开篇的问题：经验要写入技能库，必须先经过可核验、可拒绝、可回溯的门控。
""")


# ---------------------------------------------------------------------------
# 20 不足与未来展望
# ---------------------------------------------------------------------------

def slide_limits():
    slide = new_page("不足与未来展望", "讨论、创新与结论")

    line(slide, 6.45, 1.42, 6.45, 6.1, color=LINE, w=1.0)

    txt(slide, X0, 1.40, 3.0, 0.34, "不足与局限", size=15.5, color=NAVY, bold=True)
    line(slide, X0, 1.78, X0 + 1.0, 1.78, color=NAVY, w=1.4)
    limits = [
        ("总体增益", "三轮净变 0、−3、+1 关；配对 32 / 5 / 5 / 18，p=1；房间聚类 −10.3 至 +10.3 个百分点，打平不等于等效。"),
        ("学习成本", "学习阶段多约 139.3 万 Token（Reviewer 92.9 万）；三轮总用量 +19.8%、+4.9%、+13.8%；首评省 20.5 万，课程轮合计仍多约 118.9 万。"),
        ("适用边界", "单模型与单提示词；项目保留集与交叉任务池；13/26 非 PASS 不计为误放；Top-k 无普遍最优 K。"),
    ]
    y = 2.00
    for tag, body in limits:
        txt(slide, X0, y, 5.5, 0.32, tag, size=15, color=NAVY, bold=True)
        txt(slide, X0, y + 0.36, 5.5, 1.05, body, size=14, color=BODY,
            line_spacing=1.38, anchor=MSO_ANCHOR.TOP)
        y += 1.55

    txt(slide, 6.85, 1.40, 3.0, 0.34, "未来工作", size=15.5, color=NAVY, bold=True)
    line(slide, 6.85, 1.78, 6.85 + 1.0, 1.78, color=NAVY, w=1.4)
    future = [
        ("更大独立样本与阈值对照", "验证门控在更多任务与不同阈值下的稳定性。"),
        ("证据聚合与生成质量", "同类多实例聚合后再评审，提高证据充分性。"),
        ("检索与规划协同优化", "在固定快照下研究 K、动作提示与步数预算的组合。"),
    ]
    for i, (head, body) in enumerate(future):
        fy = 2.00 + i * 1.55
        txt(slide, 6.85, fy, 0.45, 0.36, f"{i + 1}", size=18, color=ORANGE, bold=True)
        txt(slide, 7.30, fy, 5.2, 0.38, head, size=15.5, color=INK, bold=True)
        txt(slide, 7.30, fy + 0.42, 5.2, 0.9, body, size=14, color=BODY,
            line_spacing=1.38, anchor=MSO_ANCHOR.TOP)

    set_notes(slide, "20 不足与未来展望", """
【建议用时】约 1 分钟

不足有三点。第一，总体增益尚未稳定：门控组相对仅 L0 组，课程轮、扩样 R1、R2 三轮净变化分别是 0、−3、+1 关；课程轮逐关配对为共同成功 32、仅 C1 成功 5、仅 C2 成功 5、共同失败 18，p=1；C2−C1 的房间聚类 95% 区间约为 −10.3 到 +10.3 个百分点，所以不能宣称门控提升了总体成功率，也不能把打平说成严格等效。

第二，学习成本更高：课程轮学习阶段 C2 比 C1 多用约 139.3 万 Token，其中 Reviewer 约 92.9 万；三轮总已知用量分别增加约 19.8%、4.9%、13.8%；虽然首评省了约 20.5 万，课程轮合计仍多约 118.9 万，是否划算取决于技能库的复用次数。

第三，适用边界较窄：结论来自单一模型与提示词配置、项目保留集和存在交叉的任务池；26 份发布稿中 13 份非 PASS 不能直接算误放；Top-k 尚无普遍最优 K。

未来工作有三条：更大且独立的样本与阈值对照；把同类多实例聚合起来再做证据评审，提高证据充分性；以及在固定快照下研究检索上限、动作提示与步数预算的协同优化。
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
        ("[4]", "Zhao A, Huang D, Xu Q, et al. ExpeL: LLM Agents Are Experiential Learners. AAAI 2024, 38(17): 19632–19642."),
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

    caption(slide, X0, 6.24, CW, "注：上游 ALFWorld / TextWorld 负责文本环境与关卡，DeepSeek 提供模型服务。")

    set_notes(slide, "21 参考文献", """
【用法】
被问及引用或相关工作边界时展示。强调上游（ALFWorld、TextWorld、DeepSeek）负责文本环境和模型服务；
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
        ("实验模型", "deepseek-flash"), ("归档数据", "9cb528b"),
    ]
    for i, (name, ver) in enumerate(versions):
        col, row = i % 2, i // 2
        vx = 6.85 + col * 2.88
        vy = 1.88 + row * 0.60
        txt(slide, vx, vy, 1.42, 0.32, name, size=12, color=MUTED)
        txt(slide, vx + 1.42, vy, 1.30, 0.32, ver, size=12, color=INK, bold=True,
            font=CODE_FONT if name not in ("实验模型", "归档数据") else FONT,
            align=PP_ALIGN.RIGHT)

    line(slide, X0, 4.88, X1, 4.88, color=LINE, w=1.0)
    txt(slide, X0, 5.00, 12.0, 0.3,
        "仓库现有阶段分工记录 · TASK 006 统筹：赵睿哲",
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
【用法】
被问到“哪些是团队做的”时使用：上游负责文本环境与模型；团队实现执行循环、证据与版本管理、分层审查、异常恢复和配对评估。
版本口径：Python 3.11.18、ALFWorld 0.4.2、TextWorld 1.7.0、Fast Downward 20.6.4、Jericho 3.3.1、PyYAML 6.0.3；实验模型 deepseek-flash。
分工：S4 赵睿哲，S5 蒋豪，S6 李子珅，S7 赵睿哲、蒋豪、李子珅；S8 的 TASK 006 由赵睿哲统筹，报告与答辩材料由蒋豪制作。组号 2，成员赵睿哲、蒋豪、李子珅。最终学号以团队确认名单为准。
""")


# ---------------------------------------------------------------------------
# 23 致谢
# ---------------------------------------------------------------------------

def slide_thanks():
    slide = new_page()
    rect(slide, 0, 0, W, 0.14, fill=NAVY)
    rect(slide, 0, H - 0.14, W, 0.14, fill=NAVY)

    txt(slide, 1.0, 2.30, 10.0, 1.0, "谢谢聆听", size=46, color=NAVY, bold=True)
    rect(slide, 1.02, 3.46, 1.5, 0.06, fill=ORANGE)
    txt(slide, 1.0, 3.70, 10.0, 0.5, "敬请各位老师批评指正", size=21, color=TECH)
    txt(slide, 1.0, 4.52, 10.5, 0.4, "2 / 赵睿哲、蒋豪、李子珅", size=14, color=BODY)
    txt(slide, 1.0, 5.40, 10.5, 0.36,
        "Skill-Self-Evolution-for-LLM-Agents · 数据版本 9cb528b",
        size=11, color=MUTED)

    set_notes(slide, "23 致谢", """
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

    slide_cover()        # 01
    slide_toc()          # 02
    slide_background()   # 03
    slide_related()      # 04
    slide_problems()     # 05
    slide_question()     # 06
    slide_goals()        # 07
    slide_route()        # 08
    slide_design_version()  # 09
    slide_gate()         # 10
    slide_code()         # 11
    slide_design()       # 12
    slide_result1()      # 13
    slide_result2()      # 14
    slide_result3()      # 15
    slide_result4()      # 16
    slide_discussion()   # 17
    slide_innovation()   # 18
    slide_conclusion()   # 19
    slide_limits()       # 20
    slide_refs()         # 21
    slide_appendix()     # 22
    slide_thanks()       # 23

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
        "> 与 `reports/s8/slides/结项答辩PPT.pptx` 的演讲者备注同步；建议总时长约 12–14 分钟（不含问答）。",
        "",
        "## 汇报结构与时序建议",
        "",
        "| 章节 | 页码 | 建议用时 | 讲述重点 |",
        "|---|---|---|---|",
        "| 封面与目录 | 01–02 | 约 1 分钟 | 题目、团队与汇报路线 |",
        "| 一 · 背景与问题 | 03–07 | 约 3 分钟 | 研究背景、研究现状、存在问题、核心科学问题与目标 |",
        "| 二 · 系统设计与方法 | 08–11 | 约 4 分钟 | 技术路线、版本化与注入、三层门控、核心实现 |",
        "| 三 · 实验设计与结果 | 12–16 | 约 4 分 30 秒 | 四组设计、总体成功率、门控干预、效率与成本、Top-k |",
        "| 四 · 讨论、创新与结论 | 17–23 | 约 2 分 30 秒 | 作用边界、创新点、结论、局限与展望、参考文献与致谢 |",
        "",
        "当前 PPT 共 23 页；讲稿中的数字均来自仓库已归档的逐关轨迹、快照与账本。",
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

    print(f"已生成：{PPTX_PATH.relative_to(ROOT)} ({len(prs.slides)} 页)")
    print(f"已生成：{SCRIPT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    build()
