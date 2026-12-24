#!/usr/bin/env python3
"""生成 S8 结项答辩 PPT 与答辩讲稿（南京大学模板版）。

依据 reports/s8/结项答辩PPT大纲.md、figures/ 与 data/ 下的冻结数据。
使用 reports/s8/assets/nju-template.pptx 的封面 / 目录 / 1_节标题 / 普通内容 / 结束页版式。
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
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

__all__ = ["build"]

ROOT = Path(__file__).resolve().parents[3]
S8_DIR = ROOT / "reports" / "s8"
FIG_DIR = S8_DIR / "figures"
SLIDES_DIR = S8_DIR / "slides"
TEMPLATE_PATH = S8_DIR / "assets" / "nju-template.pptx"
PPTX_PATH = SLIDES_DIR / "结项答辩PPT.pptx"
SCRIPT_PATH = SLIDES_DIR / "答辩讲稿.md"

FONT = "微软雅黑"
CODE_FONT = "Consolas"

# 与 figures/slide 插图一致的配色，外加模板主色紫
INK = RGBColor(0x13, 0x2E, 0x43)
BODY = RGBColor(0x2A, 0x3E, 0x52)
MUTED = RGBColor(0x6B, 0x7A, 0x8A)
TEAL = RGBColor(0x00, 0x78, 0x6F)
BLUE = RGBColor(0x27, 0x5A, 0xA5)
ORANGE = RGBColor(0xB9, 0x53, 0x19)
PURPLE = RGBColor(0x85, 0x00, 0x63)
RED = RGBColor(0xB0, 0x3A, 0x2E)
LINE = RGBColor(0xDD, 0xE3, 0xE8)
SOFT = RGBColor(0xF2, 0xF5, 0xF7)
SOFT_TEAL = RGBColor(0xE6, 0xF3, 0xF1)
SOFT_BLUE = RGBColor(0xE8, 0xEF, 0xF9)
SOFT_ORANGE = RGBColor(0xFB, 0xF0, 0xE6)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

W, H = 13.333, 7.5

NOTES: dict[int, tuple[str, str]] = {}
prs = None
LAYOUT_COVER = None
LAYOUT_TOC = None
LAYOUT_SECTION = None
LAYOUT_CONTENT = None
LAYOUT_END = None


# ---------------------------------------------------------------------------
# 基础绘图工具
# ---------------------------------------------------------------------------

def R(text, size=16, color=INK, bold=False, font=FONT, italic=False):
    return {
        "text": text,
        "size": size,
        "color": color,
        "bold": bold,
        "font": font,
        "italic": italic,
    }


def P(*runs, align=PP_ALIGN.LEFT, line_spacing=1.0, space_after=0, space_before=0):
    return {
        "runs": list(runs),
        "align": align,
        "line_spacing": line_spacing,
        "space_after": space_after,
        "space_before": space_before,
    }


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


def shape(slide, kind, x, y, w, h, fill=None, line=None, line_w=1.0, dash=None, adj=None):
    shp = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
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
        if dash is not None:
            shp.line.dash_style = dash
    if adj is not None and kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        try:
            shp.adjustments[0] = adj
        except Exception:
            pass
    shp.text_frame.word_wrap = True
    return shp


def rect(slide, x, y, w, h, fill=None, line=None, line_w=1.0, dash=None, adj=None):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if adj is not None else MSO_SHAPE.RECTANGLE
    return shape(slide, kind, x, y, w, h, fill=fill, line=line, line_w=line_w, dash=dash, adj=adj)


def line(slide, x1, y1, x2, y2, color=MUTED, w=1.5, dash=None, arrow=False):
    conn = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2)
    )
    conn.line.color.rgb = color
    conn.line.width = Pt(w)
    if dash is not None:
        conn.line.dash_style = dash
    if arrow:
        ln = conn.line._get_or_add_ln()
        tail = ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"})
        ln.append(tail)
    return conn


def page_title(slide, title, subtitle=None):
    txt(slide, 0.65, 0.82, 12.1, 0.62, title, size=28, color=INK, bold=True,
        anchor=MSO_ANCHOR.MIDDLE)
    if subtitle:
        txt(slide, 0.65, 1.44, 12.1, 0.4, subtitle, size=15.5, color=MUTED,
            anchor=MSO_ANCHOR.TOP)


def content_slide(num, section):
    """新建一页「普通内容」版式，并填入左上角的序号与小节名。"""
    slide = prs.slides.add_slide(LAYOUT_CONTENT)
    put_header(slide, num, section)
    return slide


def put_header(slide, num, section):
    for ph in slide.placeholders:
        idx = ph.placeholder_format.idx
        if idx == 12:
            tf = ph.text_frame
            tf.text = str(num)
            tf.word_wrap = False
            tf.margin_left = tf.margin_right = 0
            tf.margin_top = tf.margin_bottom = 0
            for para in tf.paragraphs:
                for run in para.runs:
                    run.font.size = Pt(12.5 if num >= 10 else 16)
        elif idx == 13:
            ph.text_frame.text = section


def set_notes(slide, key, title, text):
    slide.notes_slide.notes_text_frame.text = text.strip()
    NOTES[key] = (title, text.strip())


def set_cell(cell, paras, fill, anchor=MSO_ANCHOR.MIDDLE, margin_lr=0.08, margin_tb=0.04):
    cell.fill.solid()
    cell.fill.fore_color.rgb = fill
    cell.margin_left = cell.margin_right = Inches(margin_lr)
    cell.margin_top = cell.margin_bottom = Inches(margin_tb)
    cell.vertical_anchor = anchor
    tf = cell.text_frame
    tf.clear()
    tf.word_wrap = True
    for i, pdef in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = pdef.get("align", PP_ALIGN.LEFT)
        p.line_spacing = pdef.get("line_spacing", 1.0)
        if pdef.get("space_after"):
            p.space_after = Pt(pdef["space_after"])
        for spec in pdef["runs"]:
            run = p.add_run()
            run.text = spec["text"]
            _apply_run_font(run, spec)


def add_table(slide, x, y, w, h, col_widths, row_heights, cell_specs):
    nr = len(cell_specs)
    nc = len(cell_specs[0])
    tbl_shape = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(h))
    table = tbl_shape.table
    for ci, cw in enumerate(col_widths):
        table.columns[ci].width = Inches(cw)
    for ri, rh in enumerate(row_heights):
        table.rows[ri].height = Inches(rh)
    for ri in range(nr):
        for ci in range(nc):
            paras, fill = cell_specs[ri][ci]
            set_cell(table.cell(ri, ci), paras, fill or WHITE)
    return table


def add_slide_figure(slide, filename, x, y, w):
    return slide.shapes.add_picture(str(FIG_DIR / "slide" / filename),
                                    Inches(x), Inches(y), width=Inches(w))


# ---------------------------------------------------------------------------
# 01 封面
# ---------------------------------------------------------------------------

def slide_cover():
    slide = prs.slides.add_slide(LAYOUT_COVER)
    for ph in slide.placeholders:
        idx = ph.placeholder_format.idx
        if idx == 0:
            ph.text_frame.text = "经验怎样成为可靠的技能？"
            ph.left, ph.top = Inches(0.98), Inches(2.62)
            ph.width, ph.height = Inches(10.4), Inches(1.05)
            for para in ph.text_frame.paragraphs:
                for run in para.runs:
                    run.font.size = Pt(40)
        elif idx == 13:
            ph.text_frame.text = "基于证据质量门控的 LLM 智能体 Skill 自进化"
            ph.left, ph.top = Inches(0.98), Inches(3.80)
            ph.width, ph.height = Inches(9.6), Inches(0.48)
            for para in ph.text_frame.paragraphs:
                for run in para.runs:
                    run.font.size = Pt(19)
        elif idx == 14:
            ph.text_frame.text = "汇报人：赵睿哲"
    txt(slide, 1.05, 5.46, 6.0, 0.36, "小组成员：赵睿哲、蒋豪、李子珅",
        size=13, color=MUTED)
    txt(slide, 1.05, 5.92, 8.0, 0.36, "组号：【2】    成员：【赵睿哲、蒋豪、李子珅】",
        size=12.5, color=MUTED)
    txt(slide, 1.05, 6.30, 8.0, 0.34, "Skill-Self-Evolution-for-LLM-Agents",
        size=12, color=MUTED)

    set_notes(slide, 1, "01 封面：经验怎样成为可靠的技能？", """
【建议用时】约 30 秒

各位老师好。我们的项目题目是《经验怎样成为可靠的技能？——基于证据质量门控的 LLM 智能体 Skill 自进化》。

我们想回答一个具体的问题：智能体怎样把一次任务里的成功或失败，沉淀成下一次可用的经验，同时又避免把一次巧合写成通用规则。接下来按“问题提出、系统设计、实验验证、结论边界”四部分汇报。
""")


# ---------------------------------------------------------------------------
# 02 内容大纲（目录）
# ---------------------------------------------------------------------------

TOC_ITEMS = [
    ("01", "问题提出", "同一个任务，两种结果", PURPLE),
    ("02", "系统设计", "门控、版本与核心代码", TEAL),
    ("03", "实验验证", "四组对照与作用边界", BLUE),
    ("04", "结论与边界", "优势、局限与下一步", ORANGE),
]


def slide_toc():
    slide = prs.slides.add_slide(LAYOUT_TOC)
    for i, (num, title, sub, accent) in enumerate(TOC_ITEMS):
        cx = 1.10 + i * 2.95
        txt(slide, cx, 4.05, 1.8, 0.75, num, size=36, color=accent, bold=True)
        line(slide, cx, 4.86, cx + 0.62, 4.86, color=accent, w=2.2)
        txt(slide, cx, 4.99, 2.55, 0.5, title, size=22, color=INK, bold=True)
        txt(slide, cx, 5.55, 2.6, 0.7, sub, size=13.5, color=MUTED, line_spacing=1.25,
            anchor=MSO_ANCHOR.TOP)

    set_notes(slide, 2, "02 内容大纲", """
【建议用时】约 20 秒

汇报分四部分：先用一个 ALFWorld 任务说明为什么需要“可迁移、可审查的经验”；第二部分讲系统设计，重点是证据质量门控、版本化快照和两页核心代码；第三部分是实验验证，包括四组对照、总体结果、门控的作用边界与检索上限；最后是结论与边界。
""")


# ---------------------------------------------------------------------------
# 章节页
# ---------------------------------------------------------------------------

def slide_section(num, title, en, key, note, title_text):
    slide = prs.slides.add_slide(LAYOUT_SECTION)
    for ph in slide.placeholders:
        idx = ph.placeholder_format.idx
        if idx == 10:
            ph.text_frame.text = num
        elif idx == 11:
            ph.text_frame.text = title
        elif idx == 12:
            ph.text_frame.text = en
    set_notes(slide, key, title_text, note)


# ---------------------------------------------------------------------------
# 04 问题提出
# ---------------------------------------------------------------------------

def slide_problem():
    slide = content_slide(1, "研究问题")
    page_title(slide, "同样放对位置，为什么结果不同？",
               "同一关任务，两次执行：差别不在最后那个动作。")

    rect(slide, 0.65, 1.98, 12.03, 0.68, fill=SOFT, line=None, adj=0.1)
    rect(slide, 0.65, 2.12, 0.08, 0.4, fill=ORANGE, adj=0.5)
    textbox(slide, 0.95, 1.98, 11.6, 0.68, [
        P(R("put a ", 24, INK, bold=True, font=CODE_FONT),
          R("clean", 24, ORANGE, bold=True, font=CODE_FONT),
          R(" soapbar in toilet.", 24, INK, bold=True, font=CODE_FONT)),
    ], anchor=MSO_ANCHOR.MIDDLE)

    # A 无 Skill（左侧色条 + 浅底，不用重边框）
    rect(slide, 0.65, 2.95, 5.85, 2.55, fill=SOFT, line=None, adj=0.05)
    rect(slide, 0.65, 3.2, 0.08, 2.05, fill=MUTED, adj=0.5)
    txt(slide, 1.0, 3.10, 3.6, 0.42, "A  无 Skill", size=21, color=MUTED, bold=True)
    txt(slide, 1.0, 4.98, 5.2, 0.34, "20 步仍未获胜", size=16, color=MUTED,
        align=PP_ALIGN.CENTER)
    rect(slide, 1.0, 3.68, 5.2, 0.62, fill=WHITE, line=LINE, line_w=0.9, adj=0.12)
    txt(slide, 1.05, 3.68, 5.1, 0.62, "move soapbar 1 to toilet 1", size=15,
        color=INK, bold=True, font=CODE_FONT, align=PP_ALIGN.CENTER)
    txt(slide, 1.0, 4.38, 5.2, 0.56, "won = false", size=28, color=MUTED,
        bold=True, font=CODE_FONT, align=PP_ALIGN.CENTER)

    # B 静态 Skill
    rect(slide, 6.83, 2.95, 5.85, 2.55, fill=SOFT_BLUE, line=None, adj=0.05)
    rect(slide, 6.83, 3.2, 0.08, 2.05, fill=BLUE, adj=0.5)
    txt(slide, 7.18, 3.10, 3.6, 0.42, "B  静态 Skill", size=21, color=BLUE, bold=True)
    txt(slide, 7.18, 4.98, 5.2, 0.34, "第 6 步获胜", size=16, color=MUTED,
        align=PP_ALIGN.CENTER)
    rect(slide, 7.18, 3.68, 2.52, 0.62, fill=WHITE, line=LINE, line_w=0.9, adj=0.12)
    txt(slide, 7.23, 3.68, 2.42, 0.62, "clean soapbar 1", size=13, color=INK,
        bold=True, font=CODE_FONT, align=PP_ALIGN.CENTER)
    line(slide, 9.78, 3.99, 10.0, 3.99, color=MUTED, w=1.4, arrow=True)
    rect(slide, 10.02, 3.68, 2.42, 0.62, fill=WHITE, line=LINE, line_w=0.9, adj=0.12)
    txt(slide, 10.06, 3.68, 2.34, 0.62, "move to toilet 1", size=13, color=INK,
        bold=True, font=CODE_FONT, align=PP_ALIGN.CENTER)
    txt(slide, 7.18, 4.38, 5.2, 0.56, "won = true", size=28, color=TEAL,
        bold=True, font=CODE_FONT, align=PP_ALIGN.CENTER)

    rect(slide, 0.65, 5.72, 12.03, 0.66, fill=INK, line=None, adj=0.12)
    textbox(slide, 0.90, 5.72, 11.6, 0.66, [
        P(R("关键差别  ", 14, RGBColor(0x7F, 0xD6, 0xCB), bold=True),
          R("任务里的 clean：先满足状态条件，再交付。", 19, WHITE, bold=True)),
    ], anchor=MSO_ANCHOR.MIDDLE)
    txt(slide, 0.65, 6.52, 12.03, 0.42,
        "核心问题：怎样把一次经历，变成可迁移、可审查的 Skill？",
        size=19, color=PURPLE, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, 4, "04 问题提出：同样放对位置，为什么结果不同？", """
【建议用时】约 1 分钟

先看 ALFWorld 第 41 关。任务原文是 put a clean soapbar in toilet，注意其中一个词：clean。

A 组没有 Skill。它第 3 步直接走到 toilet，第 4 步执行 move soapbar 1 to toilet 1。环境反馈说已经把肥皂放进去了，但 won=false。它之后反复拿放，直到第 20 步限步失败。

B 组使用静态 Skill：同样先拿到肥皂，但它第 3 步去了洗手池，第 4 步执行 clean soapbar 1 with sinkbasin 1，第 6 步再执行同一个动作 move soapbar 1 to toilet 1，环境返回 won=true。

所以关键差别不在最后那个动作，而在任务里的隐藏条件：先把物体变成 clean 状态，再交付。由此引出我们的核心问题：怎样让智能体把这类经历写成可迁移、可审查的 Skill，而不是记住第 41 关的台面编号？

【转场】下面进入系统设计，说明我们如何把经历变成 Skill，并决定什么经验值得写入。
""")


# ---------------------------------------------------------------------------
# 06 系统总览（两条横向流程 + 右侧只读栏）
# ---------------------------------------------------------------------------

def slide_overview():
    slide = content_slide(2, "系统设计")
    page_title(slide, "系统总览：让技能在任务之间更新",
               "模型参数固定；经历存入外部技能库，一关结束后才更新。")

    rect(slide, 0.65, 1.98, 8.65, 1.85, fill=SOFT, line=LINE, line_w=1.0, adj=0.05)
    txt(slide, 0.92, 2.10, 4.0, 0.34, "单关执行", size=17, color=TEAL, bold=True)
    exec_steps = ["观察与目标", "检索 Skill", "选择动作", "环境反馈"]
    xs = [0.92, 3.0, 5.08, 7.16]
    for i, label in enumerate(exec_steps):
        bx = xs[i]
        fill = SOFT_TEAL if i in (1, 3) else WHITE
        edge = TEAL if i in (1, 3) else MUTED
        rect(slide, bx, 2.58, 1.72, 0.92, fill=fill, line=edge, line_w=1.1, adj=0.12)
        txt(slide, bx + 0.05, 2.58, 1.62, 0.92, label, size=15.5, color=INK,
            bold=True, align=PP_ALIGN.CENTER)
        if i < 3:
            line(slide, bx + 1.74, 3.04, xs[i + 1] - 0.04, 3.04, color=MUTED, w=1.3, arrow=True)

    rect(slide, 0.65, 4.05, 8.65, 2.1, fill=WHITE, line=TEAL, line_w=1.2, adj=0.05)
    txt(slide, 0.92, 4.17, 6.0, 0.34, "跨关学习（一关结束后）", size=17, color=TEAL, bold=True)
    learn_steps = ["轨迹", "经验", "提案", "审查", "新快照"]
    lxs = [0.92, 2.66, 4.40, 6.14, 7.88]
    for i, label in enumerate(learn_steps):
        bx = lxs[i]
        fill = SOFT_ORANGE if i == 3 else SOFT_TEAL
        edge = ORANGE if i == 3 else TEAL
        rect(slide, bx, 4.68, 1.52, 0.92, fill=fill, line=edge, line_w=1.1, adj=0.12)
        txt(slide, bx + 0.05, 4.68, 1.42, 0.92, label, size=15.5, color=INK,
            bold=True, align=PP_ALIGN.CENTER)
        if i < 4:
            line(slide, bx + 1.54, 5.14, lxs[i + 1] - 0.04, 5.14, color=MUTED, w=1.2, arrow=True)
    txt(slide, 0.92, 5.74, 8.1, 0.3, "ADD · REVISE · RETIRE · NO_CHANGE，由确定性更新器原子提交",
        size=14.5, color=MUTED)

    rect(slide, 9.6, 1.98, 3.08, 4.17, fill=SOFT_TEAL, line=TEAL, line_w=1.2,
         dash=MSO_LINE_DASH_STYLE.DASH, adj=0.05)
    txt(slide, 9.86, 2.20, 2.6, 0.5, "测试只读", size=24, color=TEAL, bold=True)
    txt(slide, 9.86, 2.78, 2.6, 0.4, "冻结快照", size=18, color=INK, bold=True)
    line(slide, 9.86, 3.30, 12.42, 3.30, color=TEAL, w=0.9)
    txt(slide, 9.86, 3.52, 2.6, 0.4, "评估期间不更新", size=16.5, color=BODY)
    txt(slide, 9.86, 4.10, 2.6, 0.4, "学习池与评估池分离", size=15.5, color=BODY)
    txt(slide, 9.86, 4.80, 2.6, 0.8, "只读使用\n不回流更新", size=16.5, color=MUTED,
        line_spacing=1.25)

    set_notes(slide, 6, "06 系统总览：让技能在任务之间更新", """
【建议用时】约 1 分 15 秒

系统分成两条闭环。上面是单关执行：每一步，智能体拿到任务目标和当前观察，从技能库检索 Top-k 条 Skill 注入上下文，模型选择一个合法动作，环境返回新的观察和 won 等反馈，反馈进入下一步。这里模型参数保持固定，学习发生在外部技能库里。

下面是跨关学习：一关结束后，完整轨迹先保存为 TaskRun，再由规则派生 Experience；生成器根据当前经验和最多 5 条相关历史经验提出更新提案；提案经过质量门控审查，接受后发布新的不可变快照，供下一学习任务使用。没有修改就记为 UNCHANGED，不创建新 Active 快照。ADD、REVISE、RETIRE 和原子合并 REVISE+RETIRE 由确定性更新器执行，每个快照都带父链和摘要。

右边是测试只读边界：正式评估只读取学习结束后冻结的快照，评估期间不更新技能库，学习池和评估池的房间互斥。这样同一关的成绩可以逐关配对，后续也能回溯当时到底注入了哪个版本。

【转场】既然所有更新都落到快照上，我们来看一条 Skill 在实际学习里究竟怎么变化。
""")


# ---------------------------------------------------------------------------
# 07 版本演化（分支图）
# ---------------------------------------------------------------------------

def slide_evolution():
    slide = content_slide(3, "系统设计")
    page_title(slide, "同一个技能，两组演化出两个版本", "以「定位目标」技能为例（中文意译）")

    rect(slide, 0.65, 2.02, 3.05, 3.72, fill=SOFT, line=None, adj=0.05)
    rect(slide, 0.65, 2.26, 0.08, 3.2, fill=MUTED, adj=0.5)
    txt(slide, 0.98, 2.22, 2.5, 0.32, "种子 v1", size=14, color=MUTED, bold=True)
    txt(slide, 0.98, 2.60, 2.5, 0.5, "定位目标", size=25, color=INK, bold=True)
    line(slide, 0.98, 3.18, 3.42, 3.18, color=LINE, w=1.0)
    txt(slide, 0.98, 3.48, 2.4, 1.6, "逐个检查可能放置物体的位置",
        size=22, color=INK, bold=True, line_spacing=1.2)

    line(slide, 3.70, 3.55, 4.55, 2.98, color=ORANGE, w=1.8, arrow=True)
    line(slide, 3.70, 4.35, 4.55, 4.95, color=TEAL, w=1.8, arrow=True)

    rect(slide, 4.65, 1.98, 8.03, 1.95, fill=SOFT_ORANGE, line=None, adj=0.05)
    rect(slide, 4.65, 2.26, 0.09, 3.2 if False else 1.4, fill=ORANGE, adj=0.5)
    txt(slide, 5.05, 2.16, 7.3, 0.36, "C1 · 仅 L0   ｜   定位目标 v9", size=18, color=ORANGE, bold=True)
    txt(slide, 5.05, 2.66, 7.3, 1.1, "建议尽早检查任务指定的目的地",
        size=22, color=INK, bold=True)

    rect(slide, 4.65, 4.10, 8.03, 1.95, fill=SOFT_TEAL, line=None, adj=0.05)
    rect(slide, 4.65, 4.38, 0.09, 1.4, fill=TEAL, adj=0.5)
    txt(slide, 5.05, 4.28, 7.3, 0.36, "C2 · 加门控   ｜   定位目标 v12", size=18, color=TEAL, bold=True)
    txt(slide, 5.05, 4.78, 7.3, 1.1, "优先检查可能冷藏食物的设备；其他情形先查看开放表面",
        size=20, color=INK, bold=True, line_spacing=1.2)

    txt(slide, 0.65, 6.24, 12.03, 0.42,
        "两组最终各 5 条 Skill · 版本号反映修订频率，不代表质量。",
        size=16.5, color=INK, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, 7, "07 Skill 真的会变化：同一个技能长出两个版本", """
【建议用时】约 50 秒

左边是人工种子 v1 的「定位目标」技能，意思是在房间里逐个检查可能放置物体的位置。经过 48 个学习任务，两组从同一份种子副本出发，但走成了两个版本。

C1 只做 L0 合法性检查，它的 v9 更强调尽早检查任务指定的目的地；C2 增加了 L1 和 L2 质量门控，它的 v12 更强调优先检查可能冷藏食物的设备，其他情形先看开放表面。

这里说明两点：第一，这些句子是中文意译，原始 Skill 文本和版本号保存在各自的 snapshot 中；第二，两组最终都保留 5 条 Skill，只看条数会以为没有变化，真正要看版本内容。课程轮实际发布全部是 REVISE，同一更新器也支持 ADD、RETIRE、NO_CHANGE 以及原子合并。版本号只反映修订频率，不代表质量高低。

【转场】那什么经验值得写入？下一张是门控的核心流程。
""")


# ---------------------------------------------------------------------------
# 08 证据质量门控（纵向三层，与前两页的横向流程区分）
# ---------------------------------------------------------------------------

def slide_gate():
    slide = content_slide(4, "系统设计")
    page_title(slide, "证据质量门控：什么样的经验值得写入？",
               "Generator 提案 → 独立 Reviewer 评审 → 程序按规则裁决。")

    # 顶部：输入与提案
    rect(slide, 0.65, 1.90, 2.25, 0.78, fill=WHITE, line=INK, line_w=1.1, adj=0.12)
    txt(slide, 0.65, 1.90, 2.25, 0.78, "当前经验", size=16.5, color=INK, bold=True,
        align=PP_ALIGN.CENTER)
    txt(slide, 2.96, 2.08, 0.34, 0.42, "+", size=24, color=MUTED, bold=True, align=PP_ALIGN.CENTER)
    rect(slide, 3.35, 1.90, 2.75, 0.78, fill=WHITE, line=INK, line_w=1.1, adj=0.12)
    txt(slide, 3.35, 1.90, 2.75, 0.78, "历史经验（最多 5 条）", size=16, color=INK, bold=True,
        align=PP_ALIGN.CENTER)
    line(slide, 6.14, 2.29, 6.42, 2.29, color=MUTED, w=1.5, arrow=True)
    rect(slide, 6.46, 1.90, 2.2, 0.78, fill=SOFT_BLUE, line=BLUE, line_w=1.2, adj=0.12)
    txt(slide, 6.46, 1.90, 2.2, 0.78, "Generator\n生成提案", size=16, color=BLUE, bold=True,
        align=PP_ALIGN.CENTER, line_spacing=1.05)
    line(slide, 8.70, 2.29, 8.98, 2.29, color=MUTED, w=1.5, arrow=True)
    rect(slide, 9.02, 1.90, 1.95, 0.78, fill=WHITE, line=BLUE, line_w=1.1, adj=0.12)
    txt(slide, 9.02, 1.90, 1.95, 0.78, "更新提案", size=16.5, color=INK, bold=True,
        align=PP_ALIGN.CENTER)
    line(slide, 11.35, 2.29, 11.6, 2.29, color=MUTED, w=1.5, arrow=True)
    txt(slide, 11.64, 1.90, 1.04, 0.78, "送审", size=16, color=MUTED, bold=True,
        align=PP_ALIGN.CENTER)

    # 三层检查：纵向堆叠
    layers = [
        (2.96, "L0  基础合法性", "格式 · 来源 · 版本 · 操作枚举", MUTED, SOFT),
        (4.04, "L1  事实核验", "动作 · 反馈 · 任务要求（回看原始运行）", ORANGE, SOFT_ORANGE),
        (5.12, "L2  五维评审", "证据一致性 · 可泛化性 · 可执行性 · 适用条件 · 库内一致性（≥ 3/5）", TEAL, SOFT_TEAL),
    ]
    for ly, label, desc, accent, fill in layers:
        rect(slide, 0.65, ly, 12.03, 0.86, fill=fill, line=None, adj=0.08)
        rect(slide, 0.65, ly, 2.55, 0.86, fill=accent, line=None, adj=0.08)
        txt(slide, 0.72, ly, 2.42, 0.86, label, size=18, color=WHITE, bold=True,
            align=PP_ALIGN.CENTER)
        txt(slide, 3.40, ly, 9.1, 0.86, desc, size=16.5, color=INK, bold=True)

    for ay in (3.82, 4.90):
        line(slide, 1.92, ay, 1.92, ay + 0.22, color=MUTED, w=1.3, arrow=True)

    # 出口
    line(slide, 1.92, 5.98, 1.92, 6.20, color=MUTED, w=1.3)
    line(slide, 1.92, 6.20, 10.7, 6.20, color=MUTED, w=1.3)
    for dx in (1.92, 6.65, 10.7):
        line(slide, dx, 6.20, dx, 6.40, color=MUTED, w=1.3, arrow=True)
    exits = [
        (0.65, 3.95, "接受 → 发布新快照", TEAL, SOFT_TEAL),
        (4.68, 3.95, "退回修订一次", ORANGE, SOFT_ORANGE),
        (8.71, 3.97, "拒绝 → 保留当前库", MUTED, SOFT),
    ]
    for ex, ew, label, accent, fill in exits:
        rect(slide, ex, 6.42, ew, 0.66, fill=fill, line=accent, line_w=1.15, adj=0.12)
        txt(slide, ex + 0.15, 6.42, ew - 0.3, 0.66, label, size=16.5, color=accent, bold=True,
            align=PP_ALIGN.CENTER)

    set_notes(slide, 8, "08 证据质量门控：什么样的经验值得写入？", """
【建议用时】约 1 分 20 秒

更新提案的输入是当前任务的经验，加上从本会话已持久化训练历史里选出的最多 5 条相关经验；注意这个 Top-5 是给提案用的历史证据，和执行时注入的 Top-k 条 Skill 是两回事。Generator 只负责提出修改建议。

门控分三层。L0 是确定性基础检查：格式、操作枚举、来源是否存在、数据划分、目标版本和基线快照是否合法。L1 是确定性事实核验：沿着提案声明的来源回看原始运行，检查任务结果、具体动作、环境反馈、任务要求和当时实际注入的 Skill 引用；无法唯一核验时返回 UNVERIFIED。C1 只过 L0，所以它可以发布；C2 还要过 L1 和 L2。

L2 由独立 Reviewer 从五个维度评审：证据一致性、可泛化性、可执行性、适用条件和库内一致性。S7 使用至少 3/5 且没有必过维度的阈值。程序按规则综合：不可修复的事实矛盾或 L2 不可修复 FAIL 直接拒绝；可修复问题或完成动作缺证据时，退回修订一次；修订稿仍需修改则拒绝；通过则接受。每次任务最多一次质量修订，发布采用 PREPARE/COMMIT/RECOVER 原子流程，未提交快照不会自动激活；每任务更新请求还有 12 次尝试硬上限。

【转场】规则上会不会真的拦住模型？看课程轮 C2 的真实记录。
""")


# ---------------------------------------------------------------------------
# 09 门控干预：真实审查案例（大数字 + 案例条）
# ---------------------------------------------------------------------------

def slide_gate_case():
    slide = content_slide(5, "系统设计")
    page_title(slide, "门控干预：五维都通过，为什么还会拒绝？",
               "课程轮 C2：27 份首稿进入 L2 五维评审。")

    cards = [
        (0.65, "进入 L2 评审", "27 份", [P(R("首稿全部达到 3/5", 15, MUTED))], TEAL, SOFT_TEAL),
        (4.68, "被要求修订", "3 份", [P(R("2 份修订后发布 · 1 份拒绝", 15, MUTED))], ORANGE, SOFT_ORANGE),
        (8.71, "发布稿仍有非 PASS", "13 / 26", [P(R("至少一个维度未获 PASS", 15, MUTED))], BLUE, SOFT_BLUE),
    ]
    for cx, tag, big, sub, accent, fill in cards:
        rect(slide, cx, 1.98, 3.97, 1.72, fill=fill, line=None, adj=0.07)
        rect(slide, cx, 1.98, 3.97, 0.09, fill=accent)
        txt(slide, cx + 0.26, 2.18, 3.45, 0.32, tag, size=15, color=accent, bold=True)
        txt(slide, cx + 0.26, 2.52, 3.45, 0.62, big, size=34, color=accent, bold=True)
        textbox(slide, cx + 0.26, 3.18, 3.45, 0.36, sub)

    rect(slide, 0.65, 4.00, 12.03, 1.62, fill=SOFT_ORANGE, line=None, adj=0.06)
    rect(slide, 0.65, 4.24, 0.09, 1.14, fill=ORANGE, adj=0.5)
    txt(slide, 0.98, 4.16, 8.0, 0.34, "真实案例｜学习第 23 关", size=16, color=ORANGE, bold=True)
    txt(slide, 0.98, 4.60, 11.4, 0.86,
        "5/5 通过  →  缺完成动作获胜证据  →  修订  →  仍缺证据  →  拒绝",
        size=21, color=INK, bold=True)

    rect(slide, 0.65, 5.90, 12.03, 0.66, fill=INK, line=None, adj=0.12)
    textbox(slide, 0.90, 5.90, 11.6, 0.66, [
        P(R("阶段结论  ", 14, RGBColor(0x7F, 0xD6, 0xCB), bold=True),
          R("门控能拦住证据不足的提案；是否提升新任务成功率，进入实验验证。", 17.5, WHITE, bold=True)),
    ], anchor=MSO_ANCHOR.MIDDLE)

    set_notes(slide, 9, "09 门控干预：五维都通过，为什么还会拒绝？", """
【建议用时】约 1 分钟

课程轮 C2 的 48 个学习任务形成 41 份有判定的首稿：12 份无需更新，2 份在 L0 被拒，剩下 27 份进入 L2 五维评审。这 27 份首稿全部达到 3/5；首轮 24 份接受、3 份被要求修订。3 份退修稿里，2 份修订后发布，1 份被拒绝。最终 26 份发布、1 份拒绝。

最有代表性的是学习第 23 关：初稿五个维度都通过，但它声称某个动作可以完成任务，却给不出对应的获胜记录，也就是缺少完成动作的获胜证据；程序要求修订，修订稿仍然没有补上证据，最后被拒绝。C2 的学习阶段记录 stages.jsonl 第 86、88 行是 l2.completion_checks 的 missing_evidence，可以核到这一步。第 15 关也因缺少完成证据退修，第 39 关则是 L1 发现反馈矛盾后退修、修复后接受；对应记录在第 140、142 行。

这张页也给出边界：26 份最终发布的稿件里，有 13 份至少一个维度不是 PASS。因为没有独立人工真值，我们不能把这 13 份直接算成误放，也不能说三维阈值一定最优，本轮没有对照不同阈值。结论是：门控确实改变了发布决策，但它能不能提高新任务成功率，必须看后面的配对实验。
""")


# ---------------------------------------------------------------------------
# 10 / 11 核心代码
# ---------------------------------------------------------------------------

def code_panel(slide, x, y, w, h, title, lines, *, size=10.0, title_color=BLUE):
    rect(slide, x, y, w, h, fill=RGBColor(0xF6, 0xF8, 0xFA), line=LINE, line_w=1.0, adj=0.03)
    txt(slide, x + 0.2, y + 0.10, w - 0.4, 0.32, title, size=13, color=title_color, bold=True)
    paras = [P(R(line if line else " ", size, INK, font=CODE_FONT), line_spacing=1.06)
             for line in lines]
    textbox(slide, x + 0.22, y + 0.50, w - 0.36, h - 0.60, paras)


def slide_code_contract():
    slide = content_slide(6, "核心代码")
    page_title(slide, "核心代码 ①：Skill 是可校验、可版本化的 JSON 契约",
               "固定 Schema（frozen + extra=forbid）· 快照带 SHA-256 摘要 · 注入只给原则")

    code_panel(slide, 0.65, 1.98, 6.05, 4.72, "src/skillevo/skill.py — Skill / SkillSnapshot", [
        "class Skill(BaseModel):",
        "    model_config = ConfigDict(frozen=True,",
        "                        extra=\"forbid\")",
        "    skill_id: str;  skill_name: str",
        "    description: str",
        "    applicable_conditions: tuple[str, ...]",
        "    procedure: tuple[str, ...]",
        "    pitfalls: tuple[str, ...] = ()",
        "    keywords: tuple[str, ...] = ()",
        "    task_types: tuple[str, ...] = ()",
        "    version: int",
        "    status: SkillStatus = \"active\"",
        "",
        "class SkillSnapshot(BaseModel):   # 冻结集合",
        "    skills: tuple[Skill, ...]",
        "    @property",
        "    def digest(self) -> str:       # 防篡改",
        "        return sha256(canonical_json(...))",
    ], size=11.2)

    code_panel(slide, 6.88, 1.98, 5.80, 4.72, "src/skillevo/retrieval.py — 检索与注入渲染", [
        "def render_context(hits, snapshot, config):",
        "    lines = [f\"Retrieved skills (snapshot",
        "               {snapshot.snapshot_id}):\"]",
        "    for i, hit in enumerate(hits, 1):",
        "        s = hit.skill",
        "        lines.append(f\"{i}. {s.skill_id}@v{s.version}\")",
        "        lines.append(\"   When: \" +",
        "                     \"; \".join(s.applicable_conditions))",
        "        lines.append(\"   Do: \" +",
        "                     \"; \".join(s.procedure))",
        "    return InjectedContext(",
        "        content=\"\\n\".join(lines) + \"\\n\",",
        "        skill_snapshot_id=snapshot.snapshot_id,",
        "        skill_ids=tuple(h.skill.skill_id for h in hits),",
        "        mode=\"static_skill\")",
    ], size=10.6, title_color=TEAL)

    set_notes(slide, 10, "10 核心代码 ①：Skill 契约与检索注入", """
【建议用时】约 50 秒

这一页给老师看两个最关键的数据结构。左边是 Skill 与 SkillSnapshot：Skill 是固定 Schema 的 Pydantic 模型，frozen 且 extra=forbid——模型生成的提案如果多了字段或格式不对，校验会直接拒绝；每条技能带 version 和 status，快照每次加载都校验 SHA-256 digest，并保留父链。右边是执行期的检索与注入渲染：命中的技能会被渲染成 When / Do / Avoid 三段原则文本，装进 InjectedContext 交给 Agent Loop；文本里不含任何具体实例命令，这类写法在 L0 校验里会被拒绝。
""")


def slide_code_gate():
    slide = content_slide(7, "核心代码")
    page_title(slide, "核心代码 ②：LLM 只提供证据，代码做裁决",
               "decide_gate 是纯函数；快照用 PREPARE / COMMIT 原子切换，可回滚、幂等。")

    code_panel(slide, 0.65, 1.98, 7.18, 4.72,
               "src/skillevo/evolution_loop.py — decide_gate（确定性决策表）", [
        "def decide_gate(gate_mode, l0, proposal, *, l1, l2,",
        "                revision_attempt=0, l2_pass_threshold=5,",
        "                blocking=()):",
        "    if not l0.passed:                return \"REJECT\"",
        "    if proposal.operation == \"NO_CHANGE\": return \"UNCHANGED\"",
        "    if gate_mode == \"naive\":         return \"ACCEPT\"   # C1：仅 L0",
        "    if any(c.status == \"CONTRADICTED\" and not c.repairable",
        "           for c in l1):             return \"REJECT\"",
        "    if any(d.status == \"FAIL\" and not d.repairable",
        "           for d in l2.dimensions):  return \"REJECT\"",
        "    if repairable_l1 or any(c.issue is not None",
        "           for c in l2.completion_checks or ()):",
        "        return \"REQUEST_REVISION\" if revision_attempt == 0 else \"REJECT\"",
        "    if any(getattr(l2, k).status != \"PASS\" for k in blocking):",
        "        return \"REQUEST_REVISION\" if revision_attempt == 0 else \"REJECT\"",
        "    if pass_count >= l2_pass_threshold: return \"ACCEPT\"",
        "    return \"REQUEST_REVISION\" if revision_attempt == 0 else \"REJECT\"",
    ], size=10.2)

    code_panel(slide, 8.02, 1.98, 4.66, 2.16, "L1 确定性核验：完成动作必须真的发生过", [
        "step = run.steps[evidence.step_index]",
        "if evidence.action not in step.admissible_actions:",
        "    issue = \"action_not_admissible\"",
        "elif evidence.action != step.action:",
        "    issue = \"action_not_executed\"",
        "elif not (step.won and run.result.success):",
        "    issue = \"no_win\"",
    ], size=9.8, title_color=ORANGE)

    code_panel(slide, 8.02, 4.28, 4.66, 2.42, "原子发布：PREPARE → COMMIT → RECOVER", [
        "prepared = self.prepare(proposal,",
        "                        gate_result)  # 写快照 + pending",
        "return self.commit(prepared)  # 锁内复核",
        "                              # base_digest → 切换 Active",
    ], size=9.8, title_color=TEAL)

    set_notes(slide, 11, "11 核心代码 ②：门控决策表与原子提交", """
【建议用时】约 1 分钟

这一页是门控的核心代码。左边 decide_gate 是纯函数：输入是 L0 结果、L1 检查列表、L2 五维状态，输出只有 ACCEPT / REQUEST_REVISION / REJECT / UNCHANGED。注意所有中止与修订条件都是代码算的，LLM 只负责给出维度状态，不能直接决定通过。右上角是 L1 对完成动作证据的确定性核验：引用的动作必须在合法动作表里、与执行记录逐字一致，并且真的触发了 won=true，否则记 action_not_admissible / action_not_executed / no_win 并要求修订。右下角是发布：prepare 写不可变快照和 pending_prepare，commit 在单写者锁内复核基线摘要后原子切换 Active，重复提交幂等，父链可回溯。
""")


# ---------------------------------------------------------------------------
# 13 实验设计（表格 + 右侧卡）
# ---------------------------------------------------------------------------

def slide_design():
    slide = content_slide(8, "实验验证")
    page_title(slide, "实验设计：把「加了技能」和「加了门控」分开",
               "四组共用同一批 60 关；门控的增量只在 C1 与 C2 之间看。")

    header_row = [
        [P(R("组别", 15, WHITE, bold=True))],
        [P(R("起点", 15, WHITE, bold=True))],
        [P(R("学习期", 15, WHITE, bold=True))],
        [P(R("正式评估", 15, WHITE, bold=True))],
    ]
    body = [
        ("A  无 Skill", MUTED, "无技能", "无", "无注入", WHITE),
        ("B  静态 Skill", BLUE, "人工种子 5 条", "固定", "只读", SOFT_BLUE),
        ("C1  动态 · 仅 L0", ORANGE, "相同种子副本", "48 关，仅 L0", "冻结快照", SOFT_ORANGE),
        ("C2  动态 · 加门控", TEAL, "相同种子副本", "48 关，L0 + L1 + L2", "冻结快照", SOFT_TEAL),
    ]
    specs = [[(cell, INK) for cell in header_row]]
    for label, col, start, learn, evalm, fill in body:
        specs.append([(row, fill) for row in (
            [P(R(label, 15, col, bold=True))],
            [P(R(start, 14.5, INK))],
            [P(R(learn, 14.5, INK))],
            [P(R(evalm, 14.5, INK))],
        )])
    add_table(slide, 0.65, 1.98, 8.60, 3.9, [2.40, 1.95, 2.15, 2.10],
              [0.62, 0.82, 0.82, 0.82, 0.82], specs)

    rect(slide, 9.48, 1.98, 3.20, 3.9, fill=SOFT_TEAL, line=None, adj=0.05)
    rect(slide, 9.48, 2.22, 0.09, 3.4, fill=TEAL, adj=0.5)
    txt(slide, 9.78, 2.18, 2.7, 0.32, "共同评估集", size=15, color=TEAL, bold=True)
    txt(slide, 9.78, 2.54, 2.7, 0.52, "同一批 60 关", size=25, color=INK, bold=True)
    txt(slide, 9.78, 3.08, 2.7, 0.36, "六类任务 · 每类 10 关", size=16, color=INK, bold=True)
    line(slide, 9.78, 3.56, 12.44, 3.56, color=TEAL, w=0.9)
    txt(slide, 9.78, 3.76, 2.7, 0.34, "valid_seen 项目保留集", size=14, color=BODY)
    txt(slide, 9.78, 4.26, 2.7, 0.34, "首次评估，按关配对", size=14, color=BODY)
    txt(slide, 9.78, 4.76, 2.7, 0.34, "成功 = 环境 won=true", size=14, color=BODY)
    txt(slide, 9.78, 5.26, 2.7, 0.34, "评估冻结，不回流更新", size=14, color=MUTED)

    txt(slide, 0.65, 6.12, 12.03, 0.46,
        "学习池 48 关 · 评估池 60 关 · 房间互斥 · 评估冻结快照",
        size=17, color=INK, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, 13, "13 实验设计：把「加了技能」和「加了门控」分开", """
【建议用时】约 1 分钟

实验在同一批 60 个 ALFWorld valid_seen 项目保留关卡上评估，六类任务各 10 关；学习池是另外 48 关，六类各 8 关，学习池与评估池房间互斥，避免直接背下评估关。按真实来源报告，这是项目保留集，不能当作官方 valid_unseen 成绩。

四组设计是为了拆开两个因素：A 无 Skill 是基线；B 使用固定的人工种子 5 条，评估时只读；C1 和 C2 从相同种子副本出发，都在 48 关学习，但 C1 只做 L0 合法性，C2 做 L0+L1+L2 完整门控。这样 A 对 B 看技能库本身有没有帮助，C1 对 C2 看额外门控有没有增量。

统一配置是 deepseek-flash、温度 0、最多 20 次决策、课程轮动作提示 v2；成功只认环境首次判定 won=true，学习、首评、技术补跑分开记录。技术补跑固定原评估快照，每个技术失败最多一次，不混入首评总数。下面先看总体成功率。
""")


# ---------------------------------------------------------------------------
# 14 总体结果（左图 + 右侧解读栏）
# ---------------------------------------------------------------------------

def slide_result():
    slide = content_slide(9, "实验结果")
    page_title(slide, "总体结果：静态组 38 关，动态两组各 37 关",
               "同一批 60 关项目保留集，只统计首次评估。")

    add_slide_figure(slide, "success.png", 0.65, 1.95, 8.55)
    txt(slide, 0.65, 5.74, 8.55, 0.34,
        "分母含技术失败；四组使用同一批任务，按关配对。", size=13, color=MUTED)

    # 右侧解读栏
    line(slide, 9.5, 1.95, 9.5, 6.3, color=LINE, w=1.0)
    txt(slide, 9.78, 1.95, 3.0, 0.3, "固定技能 vs 无技能", size=14, color=MUTED, bold=True)
    txt(slide, 9.78, 2.26, 3.0, 0.34, "26 / 60  →  38 / 60", size=18, color=INK, bold=True)
    txt(slide, 9.78, 2.66, 3.0, 0.62, "63.3%", size=36, color=BLUE, bold=True)
    txt(slide, 9.78, 3.28, 3.0, 0.34, "+18.3 个百分点 · p=0.0075", size=13.5, color=MUTED)

    line(slide, 9.78, 3.86, 12.55, 3.86, color=LINE, w=1.0)
    txt(slide, 9.78, 3.98, 3.0, 0.3, "两个动态组（课程轮）", size=14, color=MUTED, bold=True)
    txt(slide, 9.78, 4.30, 3.0, 0.7, "37 = 37", size=36, color=TEAL, bold=True)
    txt(slide, 9.78, 5.04, 3.0, 0.34, "与静态组仅差 1 关", size=15, color=BODY)
    txt(slide, 9.78, 5.44, 3.0, 0.62, "总分持平，逐关差异见下页。", size=13.5, color=MUTED,
        line_spacing=1.2, anchor=MSO_ANCHOR.TOP)

    rect(slide, 0.65, 6.42, 12.03, 0.55, fill=SOFT, line=None, adj=0.14)
    txt(slide, 0.85, 6.42, 11.65, 0.55,
        "技能库有效：相对无 Skill，固定技能多完成 12 关；门控的增量要看 C1 对 C2。",
        size=15, color=INK, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, 14, "14 总体结果：静态 Skill 多完成 12 关，动态两组各 37 关", """
【建议用时】约 45 秒

课程轮首次评估：A 无 Skill 成功 26/60，B 静态 Skill 38/60，C1 和 C2 都是 37/60。相对 A，固定技能多完成 12 关，配对差值约 +20 个百分点、p=0.0075；净增主要来自清洗、冷却和加热这三类，它们都要求先把物体变成指定状态，正好呼应开头那块肥皂。

两个动态组在课程轮都完成 37 关，和静态组的 38 关只差 1 关；两个动态组之间总分持平。总分持平不代表每关相同，下面先看一个可复核的改进样本，再比较效率与首评用量。
""")


# ---------------------------------------------------------------------------
# 15 质量门控的作用边界与改进空间（文字清单页）
# ---------------------------------------------------------------------------

def slide_gate_analysis():
    slide = content_slide(10, "结果分析")
    page_title(slide, "质量门控的作用边界与改进空间",
               "门控把关证据质量；成功率还受阈值、执行期与模型 / 任务条件共同影响。")

    rows = [
        (TEAL, "阈值 3/5 偏宽松（演化与筛选的折中）",
         "27 份进 L2：24 接受、3 退修（2 过 1 拒）；26 份发布中 13 份带非 PASS → 阈值仍可收紧，需配套更充分的证据"),
        (BLUE, "从库到行为还隔着执行期",
         "执行期相同（同一 Agent Loop、动作提示 v2、Top-3）；课程轮 5 换 5 净 0；扩样两轮 74 次失败中 46 次（62.2%）未拿到首件"),
        (ORANGE, "生成与证据：门控之外的两个杠杆",
         "动态与静态接近（B 63.3% vs C1 61.7%），发布全为 REVISE、库恒为 5 条；同类多实例聚合后 D2 通过率 29% → 58%"),
        (MUTED, "模型与任务条件",
         "单一 deepseek-flash、温度 0、20 步、不微调；无 Skill 43.3% → 加 Skill +18.3pp；60 关聚类 95% 区间 ±10.3pp"),
    ]
    y = 1.94
    for accent, lead, body in rows:
        rect(slide, 0.65, y, 12.03, 1.02, fill=SOFT, line=None, adj=0.08)
        rect(slide, 0.65, y + 0.16, 0.09, 0.70, fill=accent, adj=0.5)
        txt(slide, 0.96, y + 0.12, 11.5, 0.36, lead, size=16.5, color=accent, bold=True)
        txt(slide, 0.96, y + 0.52, 11.5, 0.40, body, size=14.5, color=BODY)
        y += 1.14

    rect(slide, 0.65, 6.60, 12.03, 0.52, fill=INK, line=None, adj=0.14)
    txt(slide, 0.90, 6.60, 11.6, 0.52,
        "结论：门控的价值是证据把关与可审计；进一步提分需要「更严阈值 + 更充分证据 + 执行期优化」。",
        size=15, color=WHITE, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, 15, "15 质量门控的作用边界与改进空间", """
【建议用时】约 1 分 30 秒

这一页把「门控自身」和「门控之外」放在一起看。

第一，阈值 3/5 是偏宽松的折中：27 份进入 L2 的首稿全部达阈值，24 份直接接受、3 份退修（2 过 1 拒），26 份发布中 13 份还带某一维非 PASS。阈值仍可收紧，但需要更充分的证据支持。

第二，从库到行为还隔着执行期：两组执行期完全相同，课程轮逐关 5 换 5、净 0；扩样两轮 74 次失败里 46 次（62.2%）没拿到第一件目标，43 次连合法拾取命令都没出现——搜索、状态追踪和 20 步预算，是成功率更直接的制约。

第三，门控之外还有两个杠杆：动态与静态接近（B 63.3%、C1 61.7%），发布全部是 REVISE、库恒为 5 条；把同类多实例聚合后，D2 通过率从 29% 提升到 58%，证据质量还有提升空间。

第四，模型与任务条件：单一 deepseek-flash、温度 0、20 步、不微调；无 Skill 43.3%，加 Skill +18.3pp 已是主要增益；60 关按房间聚类的 95% 区间约 ±10.3 个百分点。

结论：门控在本轮的价值是证据把关与可审计；进一步提分需要更严阈值、更充分的证据与执行期优化共同发力。
""")


# ---------------------------------------------------------------------------
# 16 改进案例：第 8 关（左右对照 + 步骤链）
# ---------------------------------------------------------------------------

def slide_case():
    slide = content_slide(11, "案例分析")
    page_title(slide, "改进案例：加门控组 9 步完成，仅 L0 组 20 步未完成",
               "课程轮第 8 关：cool some plate and put it in cabinet.")

    rect(slide, 0.65, 1.98, 4.15, 3.5, fill=SOFT_ORANGE, line=None, adj=0.06)
    rect(slide, 0.65, 2.22, 0.09, 3.0, fill=ORANGE, adj=0.5)
    txt(slide, 0.98, 2.14, 3.5, 0.36, "C1 · 仅 L0", size=17, color=ORANGE, bold=True)
    txt(slide, 0.98, 2.58, 3.6, 0.62, "20 步 · 未完成", size=29, color=ORANGE, bold=True)
    line(slide, 0.98, 3.38, 4.50, 3.38, color=ORANGE, w=0.9)
    txt(slide, 0.98, 3.60, 3.6, 1.3,
        "反复搜索台面与柜子\n未完成「拿盘 → 冷却 → 交付」",
        size=15.5, color=INK, line_spacing=1.35)
    txt(slide, 0.98, 4.94, 3.5, 0.32, "终止原因：step_limit", size=14, color=MUTED)

    rect(slide, 5.02, 1.98, 7.66, 3.5, fill=SOFT_TEAL, line=None, adj=0.06)
    rect(slide, 5.02, 2.22, 0.09, 3.0, fill=TEAL, adj=0.5)
    txt(slide, 5.35, 2.14, 4.0, 0.36, "C2 · 加门控", size=17, color=TEAL, bold=True)
    txt(slide, 5.35, 2.58, 4.0, 0.62, "9 步 · 成功", size=29, color=TEAL, bold=True)

    steps = [
        (5.35, "第 4 步", "从餐桌拿盘"),
        (7.75, "第 6 步", "用冰箱冷却"),
        (10.15, "第 9 步", "放入柜子 → won=true"),
    ]
    for i, (sx, tag, label) in enumerate(steps):
        rect(slide, sx, 3.60, 2.18, 1.15, fill=WHITE, line=TEAL, line_w=1.0, adj=0.12)
        txt(slide, sx + 0.08, 3.72, 2.02, 0.30, tag, size=14, color=TEAL, bold=True,
            align=PP_ALIGN.CENTER)
        txt(slide, sx + 0.08, 4.08, 2.02, 0.46, label, size=14.5, color=INK, bold=True,
            align=PP_ALIGN.CENTER)
        if i < 2:
            line(slide, sx + 2.20, 4.17, sx + 2.38, 4.17, color=MUTED, w=1.4, arrow=True)
    txt(slide, 5.35, 4.92, 6.9, 0.34,
        "take plate 3 → cool plate 3 with fridge 1 → move plate 3 to cabinet 1",
        size=12, color=MUTED, font=CODE_FONT, align=PP_ALIGN.CENTER)

    rect(slide, 0.65, 5.68, 12.03, 0.66, fill=INK, line=None, adj=0.12)
    textbox(slide, 0.90, 5.68, 11.6, 0.66, [
        P(R("正向信号  ", 14, RGBColor(0x7F, 0xD6, 0xCB), bold=True),
          R("门控组冷却类多完成 2 关 · 另有 5 关仅门控组成功。", 17, WHITE, bold=True)),
    ], anchor=MSO_ANCHOR.MIDDLE)

    set_notes(slide, 16, "16 改进案例：加门控组 9 步完成，仅 L0 组 20 步未完成", """
【建议用时】约 1 分钟

看课程轮第 8 关，任务是把一个盘子冷却后放进柜子：cool some plate and put it in cabinet。

C1 只做 L0 合法性更新，评估时用了 20 步：它反复在台面和柜子之间搜索、开柜，始终没有拿到盘子，最后 step_limit 失败。

C2 加了证据质量门控，9 步就完成了：第 4 步 take plate 3 from diningtable 1，从餐桌拿起盘子；第 6 步 cool plate 3 with fridge 1，用冰箱冷却；第 9 步 move plate 3 to cabinet 1，放入柜子并得到 won=true。它把「拿到盘子、满足冷却条件、再交付」串成了一条完整路径。

这是逐关记录里可复核的真实改进样本。同类正向信号还包括：课程轮冷却类 C2 比 C1 多完成 2 关，另有 5 关只有 C2 成功。需要说明，单个案例只用于理解改进如何发生，不能替代总体统计；C1 也有 5 关单独成功，这些限制会在最后简要说明。
""")


# ---------------------------------------------------------------------------
# 17 效率（通栏图 + 副标题给结论）
# ---------------------------------------------------------------------------

def slide_efficiency():
    slide = content_slide(12, "执行效率")
    page_title(slide, "效率：门控组更早完成一批任务，最终成功数持平",
               "C2 比 C1 平均少 1.92 步；共同成功 32 关少 0.88 步，第 9 步最多领先 7 关。")

    add_slide_figure(slide, "steps.png", 0.65, 1.95, 12.03)

    set_notes(slide, 17, "17 效率：课程轮共同成功关的平均决策步数更少", """
【建议用时】约 45 秒

效率方面，课程轮平均决策步数 A 13.43、B 11.60、C1 12.22、C2 10.30，C2 比 C1 平均少约 1.92 步。要说明口径：失败得早也会让平均值更低，总少掉的 115 步里有 55 步来自双方都失败的关；只看共同成功的 32 关，C1 平均 8.63 步、C2 平均 7.75 步，门控组依然每关平均少约 0.88 步。

也就是说，在课程轮两组都是 37 关成功的前提下，门控组更早完成了一批任务。右图也能看到第 9 步时 C2 最多领先 7 关；到第 20 步两者重合。第 50 关是一个个例：两组前四步相同，C1 多次放入又取出杯子，第 19 步获胜；C2 直接加热，第 7 步获胜，两者都得 1 分。
""")


# ---------------------------------------------------------------------------
# 18 首评更省（两个大数字）
# ---------------------------------------------------------------------------

def slide_cost():
    slide = content_slide(13, "Token 成本")
    page_title(slide, "首评更省：门控组少用约 20.5 万 Token",
               "课程轮 C1 与 C2 均为 37/60；比较首评阶段的已知 Token 与共同成功关步数。")

    rect(slide, 0.65, 2.00, 5.95, 2.95, fill=SOFT_TEAL, line=None, adj=0.06)
    rect(slide, 0.65, 2.24, 0.09, 2.45, fill=TEAL, adj=0.5)
    txt(slide, 0.98, 2.16, 5.2, 0.34, "课程轮首评已知 Token", size=16, color=TEAL, bold=True)
    txt(slide, 0.98, 2.60, 5.2, 0.85, "−20.5 万", size=42, color=TEAL, bold=True)
    txt(slide, 0.98, 3.60, 5.2, 0.4, "C1 185.4 万  →  C2 165.0 万（约 −11.0%）",
        size=17, color=INK, bold=True)
    txt(slide, 0.98, 4.10, 5.2, 0.34, "请求更少，累计首评用量更低", size=15, color=MUTED)

    rect(slide, 6.73, 2.00, 5.95, 2.95, fill=SOFT_BLUE, line=None, adj=0.06)
    rect(slide, 6.73, 2.24, 0.09, 2.45, fill=BLUE, adj=0.5)
    txt(slide, 7.06, 2.16, 5.2, 0.34, "共同成功 32 关的平均决策数", size=16, color=BLUE, bold=True)
    txt(slide, 7.06, 2.60, 5.2, 0.85, "−0.88 步", size=42, color=BLUE, bold=True)
    txt(slide, 7.06, 3.60, 5.2, 0.4, "C1 8.63 步  →  C2 7.75 步", size=17, color=INK,
        bold=True)
    txt(slide, 7.06, 4.10, 5.2, 0.34, "仅比较决策步数，不代表墙钟耗时", size=15, color=MUTED)

    rect(slide, 0.65, 5.35, 12.03, 0.62, fill=SOFT, line=None, adj=0.12)
    txt(slide, 0.85, 5.35, 11.65, 0.62,
        "两组各成功 37/60；C2 首评 Token 更少，32 个共同成功关平均少 0.88 步。",
        size=17, color=INK, bold=True, align=PP_ALIGN.CENTER)
    txt(slide, 0.65, 6.18, 12.03, 0.36,
        "口径：仅首评阶段；学习阶段用量更高，见「不足与局限」。",
        size=14.5, color=MUTED, align=PP_ALIGN.CENTER)

    set_notes(slide, 18, "18 首评更省：门控组少用约 20.5 万 Token", """
【建议用时】约 45 秒

在课程轮成功率持平、同为 37/60 的前提下，门控组首评更省。按已归档 API 账本，C1 首评已知 Token 合计约 185.4 万，C2 约 165.0 万，C2 少用约 20.5 万，约少 11.0%。输入从约 184.7 万降到 164.3 万，输出从 7,475 降到 6,401。C2 单次请求的输入其实更长，但请求次数更少，累计用量更低。

同时，在双方共同成功的 32 关里，C1 平均 8.63 步、C2 平均 7.75 步，C2 每关平均少约 0.88 步。两组各成功 37/60，不是同一批 37 关；首评累计 Token 更少，不能推断墙钟耗时更短。

需要说明口径：这里只列首评阶段；学习阶段因为有生成、修订和 Reviewer 调用，用量会更高，这一点放在最后的局限页简要说明。课程轮学习与首评各有一笔缺失用量，上述为已知用量。
""")


# ---------------------------------------------------------------------------
# 19 Top-k（缩进通栏图 + 底部结论条）
# ---------------------------------------------------------------------------

def slide_topk():
    slide = content_slide(14, "检索实验")
    page_title(slide, "Top-k：K=3 观察最高，K=5 比 K=1 多成功 6 关",
               "同一份 5 条 Skill 的冻结快照；每个 K 评估同样的 60 关（train 来源任务池）。")

    add_slide_figure(slide, "topk.png", 1.0, 1.86, 11.3)

    rect(slide, 0.65, 6.86, 12.03, 0.5, fill=INK, line=None, adj=0.16)
    txt(slide, 0.85, 6.86, 11.65, 0.5,
        "主比较 K=1 对 K=5：6 个不一致对全部由 K=5 获胜（任务级 p=0.03125，房间级探索性 p=0.0625）",
        size=13.5, color=WHITE, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, 19, "19 Top-k：K=3 观察最高，K=5 比 K=1 多成功 6 关", """
【建议用时】约 1 分钟

第三个问题只看检索条数。在同一个冻结的 5 条 Skill 库上，使用官方 train 来源的 60 关任务池，动作提示 v1，只改变检索上限 K，分别评估 K=1、3、5。成功率分别是 32/60、41/60、38/60，K=3 是观察值最高的一档。

预先约定的主比较是 K=1 对 K=5：32 对 38，有 6 关结果不同，全部由 K=5 获胜，任务级双侧精确 McNemar p=0.03125。这 6 关来自 5 个房间；按房间成组翻转的探索性 p=0.0625，不宜宣称结果对房间聚类稳健。K=1 对 K=3 的任务级 p=0.0117；K=3 对 K=5 只差 3 关，任务级 p=0.375。实际注入条数分别是 1.00、3.00、3.67；同一快照命中不足会少注入，所以 K=5 和 K=3 在 20 关上的注入完全相同，另外 40 关也只多一条。这说明增加 K 能带来可观察的改善信号，但还定不出普遍最优 K；这个专项池与扩样池有交叉，结果单列报告。
""")


# ---------------------------------------------------------------------------
# 21 优势与改进（三栏大字报，无卡片）
# ---------------------------------------------------------------------------

def slide_summary():
    slide = content_slide(15, "总结")
    page_title(slide, "优势与改进：技能有效、门控可拦截、检索可调",
               "三条主张均有已归档实验数据支撑；适用边界与未证实部分集中在下一页。")

    cols = [
        (TEAL, "技能收益", "固定 Skill 补齐前置动作", "净增 12 关",
         "B 38/60 vs A 26/60；三类任务 +11 关"),
        (ORANGE, "质量门控", "拦截证据不足的提案", "3 份退修",
         "课程轮各赢 37 关；首评 −20.5 万 Token"),
        (BLUE, "检索上限", "同一冻结库对比 K", "K=3 · 41/60",
         "K=5 对 K=1：38 vs 32（单轮观察）"),
    ]
    for i, (accent, tag, lead, big, sub) in enumerate(cols):
        cx = 0.65 + i * 4.06
        line(slide, cx, 1.98, cx + 0.95, 1.98, color=accent, w=3.2)
        txt(slide, cx, 2.12, 3.65, 0.32, tag, size=14.5, color=accent, bold=True)
        txt(slide, cx, 2.48, 3.72, 0.62, lead, size=17.5, color=INK, bold=True,
            line_spacing=1.15)
        txt(slide, cx, 3.20, 3.72, 0.8, big, size=32 if len(big) < 9 else 27,
            color=accent, bold=True)
        txt(slide, cx, 4.10, 3.75, 0.7, sub, size=13, color=MUTED, line_spacing=1.2,
            anchor=MSO_ANCHOR.TOP)

    rect(slide, 0.65, 5.20, 12.03, 0.98, fill=SOFT, line=None, adj=0.1)
    rect(slide, 0.65, 5.42, 0.09, 0.54, fill=TEAL, adj=0.5)
    txt(slide, 0.98, 5.20, 11.5, 0.98,
        "可追溯、可审查、可复现：让每一次更新都能解释，也让每一点改进都能复核。",
        size=19, color=INK, bold=True)

    set_notes(slide, 21, "21 优势与改进：技能有效、门控可拦截、检索可调", """
【建议用时】约 1 分钟

把前面的结果收束为三条优势和改进。

第一，技能库有效。课程轮固定技能 B 成功 38/60，对比无技能 A 26/60，净增 12 关，配对差值约 +20 个百分点，p=0.0075；清洗、冷却和加热三类合计净增 11 关。并且动态学习不是摆设：两组各 48 个学习任务后都保留 5 条 Skill，但定位技能从种子 v1 演化到 C1 v9 和 C2 v12，版本内容确实发生了修订。

第二，质量门控可拦截、可解释。课程轮 C2 有 3 份首稿被退回修订，其中 2 份修订后发布、1 份因缺少完成动作证据被拒绝；在成功率同为 37/60 的情况下，共同成功关平均少 0.88 步，首评已知 Token 少约 20.5 万、约 −11.0%。系统还保留了从轨迹、经验、提案、门控到不可变快照的完整证据链，所有版本和评分都可回溯。

第三，检索可调。在同一冻结 Skill 库上，K=3 观察最高 41/60；主比较 K=5 对 K=1 为 38 对 32，6 个不一致对全部由 K=5 获胜。任务级 p=0.03125，按房间做探索性检验为 0.0625；这是当前任务池的观测差异，不代表稳健或普遍的增益。

当然，这些优势有边界：门控的总体成功率优势还不稳定，学习成本更高，部分结论受样本和配置限制，下面用一页简要说明。
""")


# ---------------------------------------------------------------------------
# 22 不足与局限
# ---------------------------------------------------------------------------

def slide_limits():
    slide = content_slide(16, "局限")
    page_title(slide, "不足与局限",
               "结论只在当前样本与配置内成立；以下边界不改变已验证的优势，但决定它们能走多远。")

    rows = [
        ("总体增益", "门控组相对仅 L0 组：三轮净变 0、−3、+1 关；课程轮配对 32 / 5 / 5 / 18，p=1；"
                     "房间聚类区间 −10.3 至 +10.3 个百分点。打平不等于等效。", ORANGE),
        ("学习成本", "学习阶段多约 139.3 万 Token（Reviewer 92.9 万）；三轮总用量 +19.8%、+4.9%、+13.8%；"
                     "课程轮首评省 20.5 万，合计仍多约 118.9 万。", BLUE),
        ("适用边界", "单模型与单提示词配置；项目保留集与交叉任务池；无独立人工真值（13/26 非 PASS 不计为误放）；"
                     "Top-k 尚无普遍最优 K；学习路径有差异，不做单一因果归因。", MUTED),
    ]
    for i, (tag, body, accent) in enumerate(rows):
        ry = 1.98 + i * 1.42
        rect(slide, 0.65, ry, 12.03, 1.22, fill=SOFT if i != 1 else WHITE, line=LINE,
             line_w=1.0, adj=0.07)
        rect(slide, 0.65, ry + 0.16, 0.09, 0.90, fill=accent, adj=0.5)
        txt(slide, 0.98, ry + 0.40, 1.9, 0.42, tag, size=16.5, color=accent, bold=True)
        txt(slide, 2.95, ry + 0.14, 9.55, 0.94, body, size=15, color=BODY, line_spacing=1.28)

    txt(slide, 0.65, 6.36, 12.03, 0.36,
        "边界不等于否定：已验证的收益仍可复核；下一步需要更大独立样本、阈值对照与成本分摊评估。",
        size=15, color=MUTED, align=PP_ALIGN.CENTER)

    set_notes(slide, 22, "22 不足与局限", """
【建议用时】约 45 秒

最后简要说明三点不足和局限。

第一，总体增益尚未稳定。门控组相对仅 L0 组，课程轮、扩样 R1、R2 三轮的净变化分别是 0、−3、+1 关；课程轮逐关配对为共同成功 32、仅 C1 成功 5、仅 C2 成功 5、共同失败 18，p=1；C2−C1 的房间聚类 95% 区间约为 −10.3 到 +10.3 个百分点。因此不能宣称门控提升了总体成功率，也不能把打平说成严格等效。

第二，学习成本更高。课程轮学习阶段 C2 比 C1 多用约 139.3 万 Token，其中 Reviewer 约 92.9 万；扩样两轮合计后，三轮总已知用量分别增加约 19.8%、4.9%、13.8%。虽然首评阶段省了约 20.5 万，课程轮合计仍多约 118.9 万，是否划算取决于技能库的复用次数。

第三，适用边界较窄。结论来自单一模型与提示词配置、项目保留集和存在交叉的任务池；没有独立人工真值，26 份发布稿中 13 份非 PASS 不能直接算误放；Top-k 尚无普遍最优 K；学习路径差异也限制单一因果归因。后续需要更大且独立的样本、阈值对照，以及检索与规划的协同改进。
""")


# ---------------------------------------------------------------------------
# 23 备份页 B4：实现边界、依赖版本与团队分工
# ---------------------------------------------------------------------------

def backup_b4():
    slide = content_slide(17, "附录")
    page_title(slide, "实现边界、依赖版本与团队分工")

    rect(slide, 0.65, 1.72, 6.0, 1.45, fill=SOFT_BLUE, line=None, adj=0.05)
    rect(slide, 0.65, 1.94, 0.08, 1.0, fill=BLUE, adj=0.5)
    txt(slide, 0.98, 1.82, 5.4, 0.32, "上游提供", size=14.5, color=BLUE, bold=True)
    txt(slide, 0.98, 2.18, 5.45, 0.86,
        "ALFWorld / TextWorld：文本关卡、动作转换与状态反馈\nDeepSeek 模型服务：动作决策与生成 / 评审",
        size=13, color=BODY, line_spacing=1.28)

    rect(slide, 0.65, 3.30, 6.0, 1.62, fill=SOFT_TEAL, line=None, adj=0.05)
    rect(slide, 0.65, 3.52, 0.08, 1.18, fill=TEAL, adj=0.5)
    txt(slide, 0.98, 3.40, 5.4, 0.32, "团队实现", size=14.5, color=TEAL, bold=True)
    txt(slide, 0.98, 3.76, 5.45, 1.0,
        "环境适配 · 模型客户端 · Agent Loop · 任务日志与 Reader\n"
        "Experience / Skill 库与检索 · 证据质量门控与版本更新\n评估调度与配对统计",
        size=12.5, color=BODY, line_spacing=1.28)

    rect(slide, 6.73, 1.72, 5.95, 3.20, fill=WHITE, line=LINE, line_w=1.0, adj=0.05)
    txt(slide, 6.98, 1.84, 5.5, 0.32, "已验证依赖与版本", size=14.5, color=INK, bold=True)
    versions = [
        ("Python", "3.11.18"), ("ALFWorld", "0.4.2"), ("TextWorld", "1.7.0"),
        ("Fast Downward", "20.6.4"), ("Jericho", "3.3.1"), ("PyYAML", "6.0.3"),
        ("实验模型", "deepseek-flash"), ("归档数据", "9cb528b"),
    ]
    for i, (name, ver) in enumerate(versions):
        col = i % 2
        row = i // 2
        vx = 6.96 + col * 2.86
        vy = 2.28 + row * 0.64
        txt(slide, vx, vy, 1.42, 0.32, name, size=12, color=MUTED, bold=True)
        txt(slide, vx + 1.42, vy, 1.32, 0.32, ver, size=12, color=INK, bold=True,
            font=CODE_FONT if name not in ("实验模型", "归档数据") else FONT, align=PP_ALIGN.RIGHT)
    line(slide, 9.78, 2.24, 9.78, 4.80, color=LINE, w=0.9)

    txt(slide, 0.65, 5.08, 12.0, 0.3,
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
        bx = 0.65 + col_i * 6.05
        for ri, (stage, owner, status) in enumerate(rows):
            yy = 5.46 + ri * 0.36
            txt(slide, bx, yy, 2.20, 0.3, stage, size=11.5, color=INK, bold=True)
            txt(slide, bx + 2.20, yy, 2.05, 0.3, owner, size=11, color=BODY)
            txt(slide, bx + 4.30, yy, 1.95, 0.3, status, size=10.5,
                color=TEAL if "Done" in status else ORANGE, bold=True)

    set_notes(slide, 23, "B4 实现边界、依赖版本与团队分工", """
【用法】
被问到“哪些是团队做的”时使用：上游负责文本环境与模型；团队实现执行循环、证据与版本管理、分层审查、异常恢复和配对评估。
版本口径：Python 3.11.18、ALFWorld 0.4.2、TextWorld 1.7.0、Fast Downward 20.6.4、Jericho 3.3.1、PyYAML 6.0.3；实验模型 deepseek-flash。
分工：S4 赵睿哲，S5 蒋豪，S6 李子珅，S7 赵睿哲、蒋豪、李子珅；S8 的 TASK 006 由赵睿哲统筹，报告与答辩材料由蒋豪制作。组号 2，成员赵睿哲、蒋豪、李子珅。最终学号以团队确认名单为准。
""")


# ---------------------------------------------------------------------------
# 24 备份页 B5：主要参考文献
# ---------------------------------------------------------------------------

def backup_b5():
    slide = content_slide(18, "附录")
    page_title(slide, "主要参考文献与开源引用")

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
        bx = 0.65 + col_i * 6.20
        rect(slide, bx, 1.72, 5.95, 3.72, fill=SOFT if col_i == 0 else WHITE,
             line=LINE, line_w=1.0, adj=0.05)
        for i, (num, text) in enumerate(refs):
            yy = 1.92 + i * 0.86
            txt(slide, bx + 0.22, yy, 0.55, 0.34, num, size=14, color=TEAL, bold=True)
            txt(slide, bx + 0.78, yy, 5.0, 0.78, text, size=11.5, color=BODY, line_spacing=1.15,
                anchor=MSO_ANCHOR.TOP)

    rect(slide, 0.65, 5.62, 12.03, 0.88, fill=SOFT_TEAL, line=None, adj=0.08)
    rect(slide, 0.65, 5.80, 0.08, 0.52, fill=TEAL, adj=0.5)
    txt(slide, 0.96, 5.70, 11.5, 0.3, "开源引用与创新点边界", size=14, color=TEAL, bold=True)
    txt(slide, 0.96, 6.02, 11.5, 0.4,
        "上游负责文本环境、关卡与模型服务；本项目的创新点集中在证据质量门控、版本化 Skill 快照与配对评估方法。",
        size=13, color=BODY)

    set_notes(slide, 24, "B5 主要参考文献与开源引用", """
【用法】
被问及引用或相关工作边界时展示。强调上游（ALFWorld、TextWorld、DeepSeek）负责文本环境和模型服务；
本项目的创新点是证据质量门控、版本化 Skill 快照与配对评估。
""")


# ---------------------------------------------------------------------------
# 25 结束页
# ---------------------------------------------------------------------------

def slide_ending():
    slide = prs.slides.add_slide(LAYOUT_END)
    values = {
        0: "谢谢聆听",
        13: "THANK YOU.",
        15: "敬请各位老师批评指正",
        16: "2 / 赵睿哲、蒋豪、李子珅",
    }
    for ph in slide.placeholders:
        idx = ph.placeholder_format.idx
        if idx in values:
            ph.text_frame.text = values[idx]
    txt(slide, 1.05, 5.98, 6.0, 0.32,
        "Skill-Self-Evolution-for-LLM-Agents · 数据版本 9cb528b",
        size=11, color=MUTED)

    set_notes(slide, 25, "25 结尾：谢谢聆听", """
【建议用时】约 15 秒

我的汇报到这里结束，谢谢各位老师，欢迎批评指正和提问。
""")


# ---------------------------------------------------------------------------
# 组装、保存与讲稿导出
# ---------------------------------------------------------------------------

def build():
    _rebuild_in_order()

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
        "| 阶段 | 页码 | 建议用时 | 讲述重点 |",
        "|---|---|---|---|",
        "| 封面与目录 | 01–02 | 约 1 分钟 | 题目、团队与四部分的路线图 |",
        "| 一 · 问题提出 | 03–04 | 约 1 分 30 秒 | 第 41 关肥皂案例，引出核心问题 |",
        "| 二 · 系统设计 | 05–11 | 约 5 分钟 | 两条闭环、版本演化、三层门控、真实审查与两页核心代码 |",
        "| 三 · 实验验证 | 12–19 | 约 5 分钟 | 四组对照、总体结果、作用边界、案例、效率与 Top-k |",
        "| 四 · 结论与边界 | 20–25 | 约 1 分 30 秒 | 三条优势、局限、备份页与收束 |",
        "",
        "当前 PPT 共 25 页，含目录页与 4 个章节页，保留备份页 B4–B5；B1–B3 已由用户删除。讲稿中的数字均来自仓库已归档的逐关轨迹、快照与账本。",
        "",
        "---",
        "",
    ]
    ordered = [(key, NOTES[key]) for key in range(1, 26)]
    for key, (title, text) in ordered:
        lines.append(f"## {title}")
        lines.append("")
        lines.append(text)
        lines.append("")
    SCRIPT_PATH.write_text("\n".join(lines), encoding="utf-8")

    print(f"已生成：{PPTX_PATH.relative_to(ROOT)} ({len(prs.slides)} 页)")
    print(f"已生成：{SCRIPT_PATH.relative_to(ROOT)}")


def _rebuild_in_order():
    """按最终页面顺序逐页生成（章节页需精确插在对应位置）。"""
    global prs, LAYOUT_COVER, LAYOUT_TOC, LAYOUT_SECTION, LAYOUT_CONTENT, LAYOUT_END
    prs = Presentation(str(TEMPLATE_PATH))
    prs.slide_width = Emu(12192000)
    prs.slide_height = Emu(6858000)
    by_name = {layout.name: layout for layout in prs.slide_layouts}
    LAYOUT_COVER = by_name["封面"]
    LAYOUT_TOC = by_name["目录"]
    LAYOUT_SECTION = by_name["1_节标题"]
    LAYOUT_CONTENT = by_name["普通内容"]
    LAYOUT_END = by_name["结束页"]
    NOTES.clear()

    slide_cover()                                   # 01
    slide_toc()                                     # 02
    slide_section("01", "问题提出", "PROBLEM STATEMENT", 3,
                  "【建议用时】约 10 秒\n\n先看一个具体任务：同样的动作，为什么结果不同？",
                  "03 章节页 01｜问题提出")
    slide_problem()                                 # 04
    slide_section("02", "系统设计", "SYSTEM DESIGN", 5,
                  "【建议用时】约 10 秒\n\n第二部分：系统如何生成、审查并版本化 Skill。",
                  "05 章节页 02｜系统设计")
    slide_overview()                                # 06
    slide_evolution()                               # 07
    slide_gate()                                    # 08
    slide_gate_case()                               # 09
    slide_code_contract()                           # 10
    slide_code_gate()                               # 11
    slide_section("03", "实验验证", "EXPERIMENTS", 12,
                  "【建议用时】约 10 秒\n\n第三部分：四组对照实验与门控的作用边界。",
                  "12 章节页 03｜实验验证")
    slide_design()                                  # 13
    slide_result()                                  # 14
    slide_gate_analysis()                           # 15
    slide_case()                                    # 16
    slide_efficiency()                              # 17
    slide_cost()                                    # 18
    slide_topk()                                    # 19
    slide_section("04", "结论与边界", "CONCLUSION", 20,
                  "【建议用时】约 10 秒\n\n最后一部分：三条优势、局限与下一步工作。",
                  "20 章节页 04｜结论与边界")
    slide_summary()                                 # 21
    slide_limits()                                  # 22
    backup_b4()                                     # 23
    backup_b5()                                     # 24
    slide_ending()                                  # 25


if __name__ == "__main__":
    build()
