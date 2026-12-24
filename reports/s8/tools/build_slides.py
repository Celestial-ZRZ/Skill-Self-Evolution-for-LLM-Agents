#!/usr/bin/env python3
"""生成 S8 结项答辩 PPT 与答辩讲稿。

依据 reports/s8/结项答辩PPT大纲.md、figures/ 及 data/ 下的冻结数据。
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
PPTX_PATH = SLIDES_DIR / "结项答辩PPT.pptx"
SCRIPT_PATH = SLIDES_DIR / "答辩讲稿.md"

# 设计常量：与 figures/ 现有答辩证图配色一致
FONT = "Microsoft YaHei"
CODE_FONT = "Consolas"

NAVY = RGBColor(0x13, 0x2E, 0x43)
TEAL = RGBColor(0x00, 0x78, 0x6F)
TEAL_DARK = RGBColor(0x00, 0x5A, 0x53)
ORANGE = RGBColor(0xB9, 0x53, 0x19)
ORANGE_DARK = RGBColor(0x8F, 0x3E, 0x0F)
BLUE = RGBColor(0x27, 0x5A, 0xA5)
GRAY = RGBColor(0x64, 0x7B, 0x90)
GRAY_DARK = RGBColor(0x46, 0x58, 0x69)
RED = RGBColor(0xB0, 0x3A, 0x2E)
LINE = RGBColor(0xD8, 0xE3, 0xE8)
SOFT = RGBColor(0xF1, 0xF6, 0xF8)
SOFT_TEAL = RGBColor(0xE8, 0xF4, 0xF1)
SOFT_ORANGE = RGBColor(0xFB, 0xF0, 0xE8)
SOFT_BLUE = RGBColor(0xE8, 0xEF, 0xF9)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

W, H = 13.333, 7.5
MAIN_COUNT = 20
BACKUP_COUNT = 5

NOTES: dict[int, tuple[str, str]] = {}


# ---------------------------------------------------------------------------
# 基础绘图工具
# ---------------------------------------------------------------------------

def R(text, size=16, color=NAVY, bold=False, font=FONT, italic=False):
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
    # 中文统一回退到微软雅黑，代码字体只负责拉丁字符
    ea.set("typeface", FONT)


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


def txt(slide, x, y, w, h, text, size=16, color=NAVY, bold=False, font=FONT,
        align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.MIDDLE, margin=0.0,
        line_spacing=1.0, italic=False):
    paras = []
    for line in text.split("\n"):
        paras.append(P(R(line, size, color, bold, font, italic), align=align,
                       line_spacing=line_spacing))
    return textbox(slide, x, y, w, h, paras, anchor=anchor, margin=margin)


def shape(slide, kind, x, y, w, h, fill=None, line=None, line_w=1.0,
          dash=None, adj=None):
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
    return shape(slide, kind, x, y, w, h, fill=fill, line=line, line_w=line_w,
                 dash=dash, adj=adj)


def line(slide, x1, y1, x2, y2, color=GRAY, w=1.5, dash=None, arrow=False):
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


def stage_chip(slide, stage, x=7.05, y=0.255, w=3.25, h=0.34):
    """在页眉加入中性的阶段标签，显示当前页属于四个汇报阶段中的哪一段。"""
    if not stage:
        return
    rect(slide, x, y, w, h, fill=SOFT, line=NAVY, line_w=0.85, adj=0.5)
    txt(slide, x + 0.08, y, w - 0.16, h, stage, size=10.5, color=NAVY, bold=True,
        align=PP_ALIGN.CENTER)


def header(slide, index, title, subtitle, backup_label=None, stage=None):
    rect(slide, 0, 0, W, 0.06, fill=TEAL)
    rect(slide, 0.55, 0.335, 0.145, 0.145, fill=TEAL)
    txt(slide, 0.78, 0.22, 6.0, 0.37, "ALFWorld  /  Skill 自进化  /  结项答辩",
        size=12.5, color=TEAL, bold=True)
    stage_chip(slide, stage)
    label = backup_label or f"SLIDE {index:02d} / {MAIN_COUNT:02d}"
    txt(slide, 10.5, 0.22, 2.28, 0.37, label, size=11, color=GRAY, bold=True,
        align=PP_ALIGN.RIGHT)
    txt(slide, 0.55, 0.78, 12.23, 0.6, title, size=32, color=NAVY, bold=True)
    if subtitle:
        txt(slide, 0.55, 1.41, 12.23, 0.4, subtitle, size=15.5, color=GRAY_DARK)
    line(slide, 0.55, 1.88, 12.78, 1.88, color=LINE, w=1.0)


def footer(slide, source):
    line(slide, 0.55, 6.88, 12.78, 6.88, color=LINE, w=0.75)
    txt(slide, 0.55, 6.96, 12.23, 0.3, source, size=10.5, color=GRAY,
        anchor=MSO_ANCHOR.TOP)


def set_notes(slide, key, title, text):
    slide.notes_slide.notes_text_frame.text = text.strip()
    NOTES[key] = (title, text.strip())


def add_full_figure(slide, filename, key, title, notes, stage=None):
    pic = slide.shapes.add_picture(
        str(FIG_DIR / filename), 0, 0,
        width=prs.slide_width, height=prs.slide_height
    )
    pic.name = f"figure-{filename}"
    stage_chip(slide, stage)
    set_notes(slide, key, title, notes)
    return pic


def set_cell(cell, paras, fill, anchor=MSO_ANCHOR.MIDDLE, margin_lr=0.08,
             margin_tb=0.04):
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


def add_table(slide, x, y, w, h, rows, col_widths, row_heights,
              cell_specs, default_fill=WHITE):
    """rows/cols 数量由 cell_specs 决定；cell_specs[r][c] 为 (paras, fill)。"""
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
            set_cell(table.cell(ri, ci), paras, fill or default_fill)
    return table


# ---------------------------------------------------------------------------
# 01 封面页
# ---------------------------------------------------------------------------

def slide_01():
    slide = prs.slides.add_slide(BLANK)
    rect(slide, 0, 0, W, 0.08, fill=TEAL)
    rect(slide, 0, 0.08, 0.18, H - 0.08, fill=NAVY)
    rect(slide, 0.62, 0.42, 0.145, 0.145, fill=TEAL)
    txt(slide, 0.84, 0.34, 7.0, 0.34, "ALFWorld  /  Skill 自进化  /  结项答辩",
        size=12.5, color=TEAL, bold=True)
    txt(slide, 10.8, 0.34, 2.0, 0.34, "S8 · 2026.12", size=11.5, color=GRAY,
        bold=True, align=PP_ALIGN.RIGHT)

    txt(slide, 0.9, 1.55, 4.0, 0.34, "S8 结项答辩", size=14, color=TEAL, bold=True)
    txt(slide, 0.9, 1.98, 11.8, 0.9, "经验怎样成为可靠的技能？",
        size=42, color=NAVY, bold=True)
    txt(slide, 0.9, 2.95, 11.8, 0.5, "基于证据质量门控的 LLM 智能体 Skill 自进化",
        size=23, color=GRAY_DARK)
    rect(slide, 0.9, 3.72, 2.4, 0.06, fill=TEAL)
    txt(slide, 0.9, 3.98, 11.5, 0.36, "项目：Skill-Self-Evolution-for-LLM-Agents",
        size=14, color=NAVY, bold=True)
    txt(slide, 0.9, 4.47, 11.5, 0.36,
        "从一次轨迹，到一条可追溯的 Skill，再到一套可复核的证据。",
        size=16, color=GRAY_DARK)

    rect(slide, 0.9, 5.55, 11.53, 0.68, fill=SOFT, line=LINE, line_w=0.9, adj=0.12)
    txt(slide, 1.12, 5.55, 11.1, 0.68,
        "组号：【2】    成员：【赵睿哲、蒋豪、李子珅】",
        size=12.5, color=GRAY)

    set_notes(slide, 1, "01 封面：经验怎样成为可靠的技能？", """
【建议用时】约 30 秒

各位老师好。我们的项目题目是《经验怎样成为可靠的技能？——基于证据质量门控的 LLM 智能体 Skill 自进化》。

我们想回答一个具体的问题：智能体怎样把一次任务里的成功或失败，沉淀成下一次可用的经验，同时又避免把一次巧合写成通用规则。接下来我会按“问题提出、系统设计、实验验证、结论边界”四个阶段汇报。
""")


# ---------------------------------------------------------------------------
# 02 问题提出（压缩为一页）
# ---------------------------------------------------------------------------

def slide_02():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 2,
        "问题提出：同样放对位置，为什么结果不同？",
        "同一个任务，两次执行：差别不在最后那个动作。",
        stage="阶段 1 / 4 · 问题提出",
    )
    rect(slide, 0.55, 2.04, 12.23, 0.62, fill=SOFT, line=None, adj=0.1)
    rect(slide, 0.55, 2.18, 0.08, 0.34, fill=ORANGE, adj=0.5)
    textbox(slide, 0.86, 2.04, 11.7, 0.62, [
        P(R("put a ", 22, NAVY, bold=True, font=CODE_FONT),
          R("clean", 22, ORANGE, bold=True, font=CODE_FONT),
          R(" soapbar in toilet.", 22, NAVY, bold=True, font=CODE_FONT)),
    ], anchor=MSO_ANCHOR.MIDDLE)

    # A 无 Skill
    rect(slide, 0.55, 2.9, 5.93, 2.45, fill=WHITE, line=GRAY, line_w=1.3, adj=0.06)
    txt(slide, 0.84, 3.04, 3.0, 0.38, "A 无 Skill", size=20, color=GRAY, bold=True)
    txt(slide, 3.95, 3.12, 2.2, 0.28, "直接交付", size=13, color=GRAY, align=PP_ALIGN.RIGHT)
    rect(slide, 0.86, 3.58, 5.25, 0.58, fill=SOFT, line=LINE, line_w=0.9, adj=0.12)
    txt(slide, 0.96, 3.58, 5.05, 0.58, "move soapbar 1 to toilet 1",
        size=14, color=NAVY, bold=True, font=CODE_FONT, align=PP_ALIGN.CENTER)
    txt(slide, 0.86, 4.27, 5.25, 0.55, "won = false", size=27, color=GRAY_DARK,
        bold=True, font=CODE_FONT, align=PP_ALIGN.CENTER)
    txt(slide, 0.86, 4.9, 5.25, 0.3, "第 20 步仍未获胜", size=14.5, color=GRAY,
        align=PP_ALIGN.CENTER)

    # B 静态 Skill
    rect(slide, 6.85, 2.9, 5.93, 2.45, fill=SOFT_BLUE, line=BLUE, line_w=1.3, adj=0.06)
    txt(slide, 7.14, 3.04, 3.2, 0.38, "B 静态 Skill", size=20, color=BLUE, bold=True)
    txt(slide, 10.25, 3.12, 2.2, 0.28, "先清洗，再交付", size=13, color=GRAY,
        align=PP_ALIGN.RIGHT)
    rect(slide, 7.12, 3.58, 2.38, 0.58, fill=WHITE, line=LINE, line_w=0.9, adj=0.12)
    txt(slide, 7.17, 3.58, 2.28, 0.58, "clean soapbar", size=11.5, color=NAVY,
        bold=True, font=CODE_FONT, align=PP_ALIGN.CENTER)
    line(slide, 9.55, 3.87, 9.8, 3.87, color=GRAY, w=1.4, arrow=True)
    rect(slide, 9.84, 3.58, 2.64, 0.58, fill=WHITE, line=LINE, line_w=0.9, adj=0.12)
    txt(slide, 9.9, 3.58, 2.52, 0.58, "move to toilet", size=11.5, color=NAVY,
        bold=True, font=CODE_FONT, align=PP_ALIGN.CENTER)
    txt(slide, 7.16, 4.27, 5.25, 0.55, "won = true", size=27, color=TEAL,
        bold=True, font=CODE_FONT, align=PP_ALIGN.CENTER)
    txt(slide, 7.16, 4.9, 5.25, 0.3, "第 6 步获胜", size=14.5, color=GRAY,
        align=PP_ALIGN.CENTER)

    rect(slide, 0.55, 5.62, 12.23, 0.64, fill=NAVY, line=None, adj=0.12)
    textbox(slide, 0.78, 5.62, 11.8, 0.64, [
        P(R("关键差别  ", 13, RGBColor(0x7F, 0xD6, 0xCB), bold=True),
          R("任务里的 clean：先满足状态条件，再交付。", 18.5, WHITE, bold=True)),
    ], anchor=MSO_ANCHOR.MIDDLE)
    txt(slide, 0.55, 6.42, 12.23, 0.38,
        "核心问题：怎样把一次经历，变成可迁移、可审查的 Skill？",
        size=16.5, color=NAVY, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, 2, "02 问题提出：同样放对位置，为什么结果不同？", """
【建议用时】约 1 分钟

先看 ALFWorld 第 41 关。任务原文是 put a clean soapbar in toilet，注意其中一个词：clean。

A 组没有 Skill。它第 3 步直接走到 toilet，第 4 步执行 move soapbar 1 to toilet 1。环境反馈说已经把肥皂放进去了，但 won=false。它之后反复拿放，直到第 20 步限步失败。

B 组使用静态 Skill：同样先拿到肥皂，但它第 3 步去了洗手池，第 4 步执行 clean soapbar 1 with sinkbasin 1，第 6 步再执行同一个动作 move soapbar 1 to toilet 1，环境返回 won=true。

所以关键差别不在最后那个动作，而在任务里的隐藏条件：先把物体变成 clean 状态，再交付。由此引出我们的核心问题：怎样让智能体把这类经历写成可迁移、可审查的 Skill，而不是记住第 41 关的台面编号？

【转场】下面进入系统设计，说明我们如何把经历变成 Skill，并决定什么经验值得写入。
""")


# ---------------------------------------------------------------------------
# 03 系统总览
# ---------------------------------------------------------------------------

def slide_03():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 3,
        "系统总览：让技能在任务之间更新",
        "模型参数保持固定；经历存入外部技能库，一关结束后才允许更新。",
        stage="阶段 2 / 4 · 系统设计",
    )

    # 上：单关执行
    rect(slide, 0.55, 2.06, 8.55, 1.9, fill=SOFT, line=LINE, line_w=1.0, adj=0.05)
    txt(slide, 0.8, 2.18, 4.0, 0.32, "单关执行", size=15.5, color=TEAL, bold=True)
    exec_steps = ["观察与目标", "检索 Skill", "选择动作", "环境反馈"]
    xs = [0.82, 2.86, 4.90, 6.94]
    for i, label in enumerate(exec_steps):
        bx = xs[i]
        fill = SOFT_TEAL if i in (1, 3) else WHITE
        edge = TEAL if i in (1, 3) else GRAY
        rect(slide, bx, 2.62, 1.62, 0.9, fill=fill, line=edge, line_w=1.1, adj=0.12)
        txt(slide, bx + 0.07, 2.62, 1.48, 0.9, label, size=13.5, color=NAVY, bold=True,
            align=PP_ALIGN.CENTER)
        if i < 3:
            line(slide, bx + 1.64, 3.07, xs[i + 1] - 0.03, 3.07, color=GRAY, w=1.3, arrow=True)
    line(slide, 7.75, 3.54, 7.75, 3.8, color=TEAL, w=1.2)
    line(slide, 7.75, 3.8, 1.63, 3.8, color=TEAL, w=1.2)
    line(slide, 1.63, 3.8, 1.63, 3.56, color=TEAL, w=1.2, arrow=True)
    txt(slide, 3.2, 3.56, 3.0, 0.22, "反馈进入下一步", size=10.5, color=TEAL,
        bold=True, align=PP_ALIGN.CENTER)

    # 下：跨关学习
    rect(slide, 0.55, 4.13, 8.55, 2.12, fill=WHITE, line=TEAL, line_w=1.2, adj=0.05)
    txt(slide, 0.8, 4.25, 5.0, 0.32, "跨关学习（一关结束后）", size=15.5, color=TEAL, bold=True)
    learn_steps = ["轨迹", "经验", "提案", "审查", "新快照"]
    lxs = [0.78, 2.44, 4.10, 5.76, 7.42]
    for i, label in enumerate(learn_steps):
        bx = lxs[i]
        fill = SOFT_ORANGE if i == 3 else SOFT_TEAL
        edge = ORANGE if i == 3 else TEAL
        rect(slide, bx, 4.72, 1.42, 0.9, fill=fill, line=edge, line_w=1.1, adj=0.12)
        txt(slide, bx + 0.05, 4.72, 1.32, 0.9, label, size=15, color=NAVY, bold=True,
            align=PP_ALIGN.CENTER)
        if i < 4:
            line(slide, bx + 1.44, 5.17, lxs[i + 1] - 0.03, 5.17, color=GRAY, w=1.2, arrow=True)
    line(slide, 8.13, 5.64, 8.13, 6.02, color=TEAL, w=1.2)
    line(slide, 8.13, 6.02, 1.49, 6.02, color=TEAL, w=1.2)
    line(slide, 1.49, 6.02, 1.49, 5.66, color=TEAL, w=1.2, arrow=True)
    txt(slide, 3.55, 5.74, 2.7, 0.24, "进入下一学习任务", size=10.5, color=TEAL,
        bold=True, align=PP_ALIGN.CENTER)

    # 右：测试只读
    line(slide, 9.4, 2.06, 9.4, 6.25, color=TEAL, w=1.4, dash=MSO_LINE_DASH_STYLE.DASH)
    rect(slide, 9.62, 2.06, 3.16, 4.19, fill=SOFT_TEAL, line=TEAL, line_w=1.2,
         dash=MSO_LINE_DASH_STYLE.DASH, adj=0.05)
    txt(slide, 9.86, 2.3, 2.7, 0.45, "测试只读", size=22, color=TEAL, bold=True)
    txt(slide, 9.86, 2.86, 2.7, 0.38, "冻结快照", size=18, color=NAVY, bold=True)
    line(slide, 9.86, 3.38, 12.52, 3.38, color=TEAL, w=0.9)
    txt(slide, 9.86, 3.62, 2.65, 0.4, "评估期间不更新技能库", size=14.5, color=NAVY)
    txt(slide, 9.86, 4.28, 2.65, 0.4, "学习池与评估池分离", size=14.5, color=NAVY)
    txt(slide, 9.86, 5.05, 2.65, 0.7, "只读使用\n不回流更新", size=14.5, color=GRAY_DARK,
        line_spacing=1.2)

    set_notes(slide, 3, "03 系统总览：让技能在任务之间更新", """
【建议用时】约 1 分 15 秒

系统分成两条闭环。上面是单关执行：每一步，智能体拿到任务目标和当前观察，从技能库检索 Top-k 条 Skill 注入上下文，模型选择一个合法动作，环境返回新的观察和 won 等反馈，反馈进入下一步。这里模型参数保持固定，学习发生在外部技能库里。

下面是跨关学习：一关结束后，完整轨迹先保存为 TaskRun，再由规则派生 Experience；生成器根据当前经验和最多 5 条相关历史经验提出更新提案；提案经过质量门控审查，接受后发布新的不可变快照，供下一学习任务使用。没有修改就记为 UNCHANGED，不创建新 Active 快照。ADD、REVISE、RETIRE 和原子合并 REVISE+RETIRE 由确定性更新器执行，每个快照都带父链和摘要。

右边是测试只读边界：正式评估只读取学习结束后冻结的快照，评估期间不更新技能库，学习池和评估池的房间互斥。这样同一关的成绩可以逐关配对，后续也能回溯当时到底注入了哪个版本。

【转场】既然所有更新都落到快照上，我们来看一条 Skill 在实际学习里究竟怎么变化。
""")


# ---------------------------------------------------------------------------
# 04 Skill 版本演化
# ---------------------------------------------------------------------------

def slide_04():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 4,
        "Skill 真的会变化：同一个技能长出两个版本",
        "以「定位目标」技能为例（中文意译）",
        stage="阶段 2 / 4 · 系统设计",
    )

    rect(slide, 0.55, 2.25, 3.05, 3.55, fill=SOFT, line=GRAY, line_w=1.2, adj=0.08)
    txt(slide, 0.82, 2.45, 2.5, 0.3, "种子 v1", size=13, color=GRAY, bold=True)
    txt(slide, 0.82, 2.82, 2.5, 0.45, "定位目标", size=24, color=NAVY, bold=True)
    line(slide, 0.82, 3.36, 3.32, 3.36, color=LINE, w=1.0)
    txt(slide, 0.82, 3.62, 2.52, 1.4, "逐个检查可能放置物体的位置",
        size=20, color=NAVY, bold=True, line_spacing=1.15, anchor=MSO_ANCHOR.MIDDLE)

    line(slide, 3.6, 3.55, 4.45, 3.02, color=ORANGE, w=1.8, arrow=True)
    line(slide, 3.6, 4.35, 4.45, 4.98, color=TEAL, w=1.8, arrow=True)

    rect(slide, 4.55, 2.06, 8.23, 1.9, fill=SOFT_ORANGE, line=ORANGE, line_w=1.4, adj=0.07)
    rect(slide, 4.72, 2.28, 0.08, 1.46, fill=ORANGE, adj=0.5)
    txt(slide, 5.0, 2.22, 7.5, 0.34, "C1 · 仅 L0   ｜   定位目标 v9", size=17, color=ORANGE, bold=True)
    txt(slide, 5.0, 2.68, 7.45, 0.7, "建议尽早检查任务指定的目的地",
        size=21, color=NAVY, bold=True)

    rect(slide, 4.55, 4.2, 8.23, 1.9, fill=SOFT_TEAL, line=TEAL, line_w=1.4, adj=0.07)
    rect(slide, 4.72, 4.42, 0.08, 1.46, fill=TEAL, adj=0.5)
    txt(slide, 5.0, 4.36, 7.5, 0.34, "C2 · 加门控   ｜   定位目标 v12", size=17, color=TEAL, bold=True)
    txt(slide, 5.0, 4.82, 7.45, 0.7, "优先检查可能冷藏食物的设备；其他情形先查看开放表面",
        size=20, color=NAVY, bold=True)

    rect(slide, 0.55, 6.3, 12.23, 0.48, fill=SOFT, line=None, adj=0.12)
    txt(slide, 0.75, 6.3, 11.85, 0.48,
        "两组最终各 5 条 Skill  ·  版本号反映修改频繁程度，不代表质量。",
        size=15, color=NAVY, bold=True)

    set_notes(slide, 4, "04 Skill 真的会变化：同一个技能长出两个版本", """
【建议用时】约 50 秒

左边是人工种子 v1 的「定位目标」技能，意思是在房间里逐个检查可能放置物体的位置。经过 48 个学习任务，两组从同一份种子副本出发，但走成了两个版本。

C1 只做 L0 合法性检查，它的 v9 更强调尽早检查任务指定的目的地；C2 增加了 L1 和 L2 质量门控，它的 v12 更强调优先检查可能冷藏食物的设备，其他情形先看开放表面。

这里说明两点：第一，这些句子是中文意译，原始 Skill 文本和版本号保存在各自的 snapshot 中；第二，两组最终都保留 5 条 Skill，只看条数会以为没有变化，真正要看版本内容。课程轮实际发布全部是 REVISE，同一更新器也支持 ADD、RETIRE、NO_CHANGE 以及原子合并。版本号只反映修订频率，不代表质量高低。

【转场】那什么经验值得写入？下一张是门控的核心流程。
""")


# ---------------------------------------------------------------------------
# 05 证据质量门控
# ---------------------------------------------------------------------------

def slide_05():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 5,
        "证据质量门控：什么样的经验值得写入？",
        "Generator 提案，独立 Reviewer 评审，程序结合规则作决定。",
        stage="阶段 2 / 4 · 系统设计",
    )

    # 输入：
    rect(slide, 0.55, 2.06, 2.75, 0.9, fill=WHITE, line=NAVY, line_w=1.1, adj=0.12)
    txt(slide, 0.55, 2.06, 2.75, 0.9, "当前经验", size=16, color=NAVY, bold=True,
        align=PP_ALIGN.CENTER)
    txt(slide, 3.32, 2.26, 0.36, 0.4, "+", size=24, color=GRAY, bold=True, align=PP_ALIGN.CENTER)
    rect(slide, 3.68, 2.06, 2.95, 0.9, fill=WHITE, line=NAVY, line_w=1.1, adj=0.12)
    txt(slide, 3.68, 2.06, 2.95, 0.9, "历史经验（最多 5 条）", size=15, color=NAVY, bold=True,
        align=PP_ALIGN.CENTER)
    line(slide, 6.66, 2.51, 6.95, 2.51, color=GRAY, w=1.5, arrow=True)
    rect(slide, 7.0, 2.06, 2.58, 0.9, fill=SOFT_BLUE, line=BLUE, line_w=1.2, adj=0.12)
    txt(slide, 7.0, 2.06, 2.58, 0.9, "Generator\n生成提案", size=15, color=BLUE, bold=True,
        align=PP_ALIGN.CENTER, line_spacing=1.05)
    line(slide, 9.62, 2.51, 9.9, 2.51, color=GRAY, w=1.5, arrow=True)
    rect(slide, 9.95, 2.06, 2.83, 0.9, fill=WHITE, line=BLUE, line_w=1.1, adj=0.12)
    txt(slide, 9.95, 2.06, 2.83, 0.9, "更新提案", size=16, color=NAVY, bold=True,
        align=PP_ALIGN.CENTER)

    # 连接到三层检查
    line(slide, 11.36, 2.98, 11.36, 3.28, color=BLUE, w=1.3)
    line(slide, 11.36, 3.28, 2.2, 3.28, color=BLUE, w=1.3)
    line(slide, 2.2, 3.28, 2.2, 3.52, color=BLUE, w=1.3, arrow=True)

    checks = [
        (0.55, "L0  基础合法性", "格式 · 来源 · 版本", GRAY, SOFT),
        (4.51, "L1  事实核验", "动作 · 反馈 · 任务要求", ORANGE, SOFT_ORANGE),
        (8.47, "L2  五维评审", "证据 · 泛化 · 执行 · 条件 · 一致性\n至少 3/5 通过", TEAL, SOFT_TEAL),
    ]
    for cx, title, body, accent, fill in checks:
        cw = 4.31 if accent == TEAL else 3.72
        rect(slide, cx, 3.62, cw, 1.55, fill=fill, line=accent, line_w=1.25, adj=0.08)
        rect(slide, cx + 0.16, 3.82, 0.08, 1.15, fill=accent, adj=0.5)
        txt(slide, cx + 0.4, 3.78, cw - 0.56, 0.38, title, size=17, color=accent, bold=True)
        txt(slide, cx + 0.4, 4.27, cw - 0.56, 0.76, body, size=14.5, color=NAVY, bold=True,
            line_spacing=1.18)
    line(slide, 4.3, 4.4, 4.48, 4.4, color=GRAY, w=1.3, arrow=True)
    line(slide, 8.26, 4.4, 8.44, 4.4, color=GRAY, w=1.3, arrow=True)

    # 决策出口
    line(slide, 6.6, 5.2, 6.6, 5.42, color=GRAY, w=1.3)
    line(slide, 2.2, 5.42, 11.0, 5.42, color=GRAY, w=1.3)
    for dx in (2.2, 6.6, 11.0):
        line(slide, dx, 5.42, dx, 5.64, color=GRAY, w=1.3, arrow=True)

    decisions = [
        (0.55, 3.95, "接受 → 发布新快照", TEAL, SOFT_TEAL),
        (4.69, 3.95, "退回修订一次", ORANGE, SOFT_ORANGE),
        (8.83, 3.95, "拒绝 → 保留当前库", GRAY_DARK, SOFT),
    ]
    for dx, dw, label, accent, fill in decisions:
        rect(slide, dx, 5.68, dw, 0.8, fill=fill, line=accent, line_w=1.15, adj=0.12)
        txt(slide, dx + 0.15, 5.68, dw - 0.3, 0.8, label, size=16.5, color=accent, bold=True,
            align=PP_ALIGN.CENTER)

    set_notes(slide, 5, "05 证据质量门控：什么样的经验值得写入？", """
【建议用时】约 1 分 20 秒

更新提案的输入是当前任务的经验，加上从本会话已持久化训练历史里选出的最多 5 条相关经验；注意这个 Top-5 是给提案用的历史证据，和执行时注入的 Top-k 条 Skill 是两回事。Generator 只负责提出修改建议。

门控分三层。L0 是确定性基础检查：格式、操作枚举、来源是否存在、数据划分、目标版本和基线快照是否合法。L1 是确定性事实核验：沿着提案声明的来源回看原始运行，检查任务结果、具体动作、环境反馈、任务要求和当时实际注入的 Skill 引用；无法唯一核验时返回 UNVERIFIED。C1 只过 L0，所以它可以发布；C2 还要过 L1 和 L2。

L2 由独立 Reviewer 从五个维度评审：证据一致性、可泛化性、可执行性、适用条件和库内一致性。S7 使用至少 3/5 且没有必过维度的阈值。程序按规则综合：不可修复的事实矛盾或 L2 不可修复 FAIL 直接拒绝；可修复问题或完成动作缺证据时，退回修订一次；修订稿仍需修改则拒绝；通过则接受。每次任务最多一次质量修订，发布采用 PREPARE/COMMIT/RECOVER 原子流程，未提交快照不会自动激活；每任务更新请求还有 12 次尝试硬上限。

【转场】规则上会不会真的拦住模型？看课程轮 C2 的真实记录。
""")


# ---------------------------------------------------------------------------
# 06 门控干预：真实审查案例（原生精简版，取代整页图 08）
# ---------------------------------------------------------------------------

def slide_06():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 6,
        "门控干预：五维都通过，为什么还会拒绝？",
        "课程轮 C2：27 份首稿进入 L2 评审。",
        stage="阶段 2 / 4 · 系统设计",
    )

    cards = [
        (0.55, "进入 L2 评审", "27 份", "首稿全部达到 3/5", TEAL, SOFT_TEAL),
        (4.69, "被要求修订", "3 份", "2 份修订后发布 · 1 份拒绝", ORANGE, SOFT_ORANGE),
        (8.83, "发布稿仍有非 PASS", "13 / 26", "至少一个维度未获 PASS", BLUE, SOFT_BLUE),
    ]
    for cx, tag, big, sub, accent, fill in cards:
        rect(slide, cx, 2.06, 3.95, 1.6, fill=fill, line=accent, line_w=1.2, adj=0.07)
        txt(slide, cx + 0.24, 2.2, 3.45, 0.28, tag, size=13, color=accent, bold=True)
        txt(slide, cx + 0.24, 2.52, 3.45, 0.55, big, size=31, color=accent, bold=True)
        txt(slide, cx + 0.24, 3.13, 3.45, 0.3, sub, size=13.5, color=GRAY_DARK)

    rect(slide, 0.55, 3.96, 12.23, 1.58, fill=SOFT_ORANGE, line=ORANGE, line_w=1.3, adj=0.06)
    rect(slide, 0.55, 4.18, 0.08, 1.14, fill=ORANGE, adj=0.5)
    txt(slide, 0.86, 4.12, 8.0, 0.3, "真实案例｜学习第 23 关", size=13.5, color=ORANGE_DARK,
        bold=True)
    txt(slide, 0.86, 4.5, 11.55, 0.8,
        "5/5 通过  →  缺完成动作获胜证据  →  修订  →  仍缺证据  →  拒绝",
        size=20, color=NAVY, bold=True)

    rect(slide, 0.55, 5.8, 12.23, 0.64, fill=NAVY, line=None, adj=0.12)
    textbox(slide, 0.78, 5.8, 11.85, 0.64, [
        P(R("阶段结论  ", 12.5, RGBColor(0x7F, 0xD6, 0xCB), bold=True),
          R("门控能拦住证据不足的提案；是否提升新任务成功率，进入实验验证。", 16, WHITE, bold=True)),
    ], anchor=MSO_ANCHOR.MIDDLE)

    set_notes(slide, 6, "06 门控干预：五维都通过，为什么还会拒绝？", """
【建议用时】约 1 分钟

课程轮 C2 的 48 个学习任务形成 41 份有判定的首稿：12 份无需更新，2 份在 L0 被拒，剩下 27 份进入 L2 五维评审。这 27 份首稿全部达到 3/5；首轮 24 份接受、3 份被要求修订。3 份退修稿里，2 份修订后发布，1 份被拒绝。最终 26 份发布、1 份拒绝。

最有代表性的是学习第 23 关：初稿五个维度都通过，但它声称某个动作可以完成任务，却给不出对应的获胜记录，也就是缺少完成动作的获胜证据；程序要求修订，修订稿仍然没有补上证据，最后被拒绝。C2 的学习阶段记录 stages.jsonl 第 86、88 行是 l2.completion_checks 的 missing_evidence，可以核到这一步。第 15 关也因缺少完成证据退修，第 39 关则是 L1 发现反馈矛盾后退修、修复后接受；对应记录在第 140、142 行。

这张页也给出边界：26 份最终发布的稿件里，有 13 份至少一个维度不是 PASS。因为没有独立人工真值，我们不能把这 13 份直接算成误放，也不能说三维阈值一定最优，本轮没有对照不同阈值。结论是：门控确实改变了发布决策，但它能不能提高新任务成功率，必须看后面的配对实验。
""")


# ---------------------------------------------------------------------------
# 07 核心代码 ①：Skill 契约与检索注入
# ---------------------------------------------------------------------------

def code_panel(slide, x, y, w, h, title, lines, *, size=10.0, title_color=BLUE):
    rect(slide, x, y, w, h, fill=RGBColor(0xF7, 0xF9, 0xFB), line=LINE, line_w=1.0, adj=0.04)
    txt(slide, x + 0.18, y + 0.09, w - 0.36, 0.28, title, size=11.5, color=title_color, bold=True)
    paras = [P(R(line if line else " ", size, NAVY, font=CODE_FONT)) for line in lines]
    textbox(slide, x + 0.18, y + 0.42, w - 0.30, h - 0.50, paras)


def slide_code_contract():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 7,
        "核心代码 ①：Skill 是可校验、可版本化的 JSON 契约",
        "固定 Schema（frozen + extra=forbid）；快照带 SHA-256 摘要；注入文本只给原则，不给实例命令。",
        stage="阶段 2 / 4 · 系统设计",
    )

    code_panel(slide, 0.55, 2.02, 6.05, 3.62, "src/skillevo/skill.py — Skill / SkillSnapshot", [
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
    ], size=10.2)

    code_panel(slide, 6.78, 2.02, 6.0, 3.62, "src/skillevo/retrieval.py — 检索与注入渲染", [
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
    ], size=9.8, title_color=TEAL)

    rect(slide, 0.55, 5.80, 12.23, 0.84, fill=SOFT, line=None, adj=0.10)
    txt(slide, 0.78, 5.88, 11.8, 0.32,
        "① extra=\"forbid\"：模型编造的字段会被 Pydantic 直接拒绝　② 快照 digest 每次加载校验，父链可回溯",
        size=12.5, color=NAVY, bold=True)
    txt(slide, 0.78, 6.22, 11.8, 0.32,
        "③ 打分确定性：score 降序 → skill_id 升序 → version 升序　④ 注入内容只有 When / Do / Avoid 原则",
        size=12.5, color=NAVY, bold=True)

    set_notes(slide, 7, "07 核心代码 ①：Skill 契约与检索注入", """
【建议用时】约 50 秒

这一页给老师看两个最关键的数据结构。左边是 Skill 与 SkillSnapshot：Skill 是固定 Schema 的 Pydantic 模型，frozen 且 extra=forbid——模型生成的提案如果多了字段或格式不对，校验会直接拒绝；每条技能带 version 和 status，快照每次加载都校验 SHA-256 digest，并保留父链。右边是执行期的检索与注入渲染：命中的技能会被渲染成 When / Do / Avoid 三段原则文本，装进 InjectedContext 交给 Agent Loop；文本里不含任何具体实例命令，这类写法在 L0 校验里会被拒绝。
""")


# ---------------------------------------------------------------------------
# 08 核心代码 ②：门控决策表与原子提交
# ---------------------------------------------------------------------------

def slide_code_gate():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 8,
        "核心代码 ②：LLM 只提供证据，代码做裁决",
        "decide_gate 是纯函数；SkillUpdater 用 PREPARE / COMMIT 原子切换快照，可回滚、幂等。",
        stage="阶段 2 / 4 · 系统设计",
    )

    code_panel(slide, 0.55, 2.02, 6.6, 3.66, "src/skillevo/evolution_loop.py — decide_gate（确定性决策表）", [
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
    ], size=9.4)

    code_panel(slide, 7.32, 2.02, 5.46, 2.30, "L1 确定性核验：完成动作必须真的发生过", [
        "step = run.steps[evidence.step_index]",
        "if evidence.action not in step.admissible_actions:",
        "    issue = \"action_not_admissible\"",
        "elif evidence.action != step.action:",
        "    issue = \"action_not_executed\"",
        "elif not (step.won and run.result.success):",
        "    issue = \"no_win\"",
    ], size=9.6, title_color=ORANGE)

    code_panel(slide, 7.32, 4.40, 5.46, 1.28, "原子发布：PREPARE → COMMIT → RECOVER", [
        "prepared = self.prepare(proposal, gate_result)  # 写快照 + pending",
        "return self.commit(prepared)  # 锁内复核 base_digest → 切换 Active",
    ], size=9.2, title_color=TEAL)

    rect(slide, 0.55, 5.84, 12.23, 0.70, fill=SOFT, line=None, adj=0.10)
    txt(slide, 0.78, 5.90, 11.8, 0.30,
        "① 五维状态由独立 Reviewer LLM 给出；ACCEPT / REQUEST_REVISION / REJECT 由代码按表计算，模型无法用措辞改变结论",
        size=12, color=NAVY, bold=True)
    txt(slide, 0.78, 6.20, 11.8, 0.30,
        "② L1 事实与完成动作证据均为确定性核验　③ 一次修订额度 + update_id 幂等 + 快照父链可回滚",
        size=12, color=NAVY, bold=True)

    set_notes(slide, 8, "08 核心代码 ②：门控决策表与原子提交", """
【建议用时】约 1 分钟

这一页是门控的核心代码。左边 decide_gate 是纯函数：输入是 L0 结果、L1 检查列表、L2 五维状态，输出只有 ACCEPT / REQUEST_REVISION / REJECT / UNCHANGED。注意所有中止与修订条件都是代码算的，LLM 只负责给出维度状态，不能直接决定通过。右上角是 L1 对完成动作证据的确定性核验：引用的动作必须在合法动作表里、与执行记录逐字一致，并且真的触发了 won=true，否则记 action_not_admissible / action_not_executed / no_win 并要求修订。右下角是发布：prepare 写不可变快照和 pending_prepare，commit 在单写者锁内复核基线摘要后原子切换 Active，重复提交幂等，父链可回溯。
""")


# ---------------------------------------------------------------------------
# 09 实验设计
# ---------------------------------------------------------------------------

def slide_07():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 9,
        "实验设计：把「加了技能」和「加了门控」分开",
        "四组共用同一批 60 关；门控的增量只在 C1 与 C2 之间看。",
        stage="阶段 3 / 4 · 实验验证",
    )

    rows = [
        [[P(R("组别", 14, WHITE, bold=True))],
         [P(R("起点", 14, WHITE, bold=True))],
         [P(R("学习期", 14, WHITE, bold=True))],
         [P(R("正式评估", 14, WHITE, bold=True))]],
    ]
    body = [
        ("A  无 Skill", GRAY, "无技能", "无", "无注入", WHITE),
        ("B  静态 Skill", BLUE, "人工种子 5 条", "固定", "只读", SOFT_BLUE),
        ("C1  动态 · 仅 L0", ORANGE, "相同种子副本", "48 关，仅 L0", "冻结快照", SOFT_ORANGE),
        ("C2  动态 · 加门控", TEAL, "相同种子副本", "48 关，L0 + L1 + L2", "冻结快照", SOFT_TEAL),
    ]
    for label, col, start, learn, evalm, fill in body:
        rows.append([
            [P(R(label, 14.5, col, bold=True))],
            [P(R(start, 14, NAVY))],
            [P(R(learn, 14, NAVY))],
            [P(R(evalm, 14, NAVY))],
        ])
    cell_specs = []
    for ri, row in enumerate(rows):
        if ri == 0:
            cell_specs.append([(row[c], NAVY) for c in range(4)])
        else:
            fill = body[ri - 1][5]
            cell_specs.append([(row[c], fill) for c in range(4)])

    add_table(slide, 0.55, 2.08, 8.62, 3.75, 5, [2.35, 1.95, 2.15, 2.17],
              [0.55, 0.8, 0.8, 0.8, 0.8], cell_specs)

    rect(slide, 9.48, 2.08, 3.3, 3.75, fill=SOFT_TEAL, line=TEAL, line_w=1.4, adj=0.07)
    txt(slide, 9.76, 2.32, 2.8, 0.3, "共同评估集", size=13, color=TEAL, bold=True)
    txt(slide, 9.76, 2.7, 2.8, 0.5, "同一批 60 关", size=24, color=NAVY, bold=True)
    txt(slide, 9.76, 3.2, 2.8, 0.34, "六类任务 · 每类 10 关", size=15, color=NAVY, bold=True)
    line(slide, 9.76, 3.68, 12.5, 3.68, color=TEAL, w=0.9)
    txt(slide, 9.76, 3.9, 2.75, 0.32, "valid_seen 项目保留集", size=13, color=NAVY)
    txt(slide, 9.76, 4.38, 2.75, 0.32, "首次评估，按关配对", size=13, color=NAVY)
    txt(slide, 9.76, 4.86, 2.75, 0.32, "成功 = 环境 won=true", size=13, color=NAVY)
    txt(slide, 9.76, 5.38, 2.75, 0.28, "评估阶段冻结，不回流更新", size=11, color=GRAY_DARK)

    rect(slide, 0.55, 6.05, 12.23, 0.56, fill=SOFT, line=None, adj=0.12)
    txt(slide, 0.75, 6.05, 11.85, 0.56,
        "学习池 48 关（六类各 8 关）· 评估池 60 关（六类各 10 关）· 房间互斥 · 评估冻结快照",
        size=14.5, color=NAVY, bold=True, align=PP_ALIGN.CENTER)

    set_notes(slide, 9, "09 实验设计：把「加了技能」和「加了门控」分开", """
【建议用时】约 1 分钟

实验在同一批 60 个 ALFWorld valid_seen 项目保留关卡上评估，六类任务各 10 关；学习池是另外 48 关，六类各 8 关，学习池与评估池房间互斥，避免直接背下评估关。按真实来源报告，这是项目保留集，不能当作官方 valid_unseen 成绩。

四组设计是为了拆开两个因素：A 无 Skill 是基线；B 使用固定的人工种子 5 条，评估时只读；C1 和 C2 从相同种子副本出发，都在 48 关学习，但 C1 只做 L0 合法性，C2 做 L0+L1+L2 完整门控。这样 A 对 B 看技能库本身有没有帮助，C1 对 C2 看额外门控有没有增量。

统一配置是 deepseek-flash、温度 0、最多 20 次决策、课程轮动作提示 v2；成功只认环境首次判定 won=true，学习、首评、技术补跑分开记录。技术补跑固定原评估快照，每个技术失败最多一次，不混入首评总数。下面先看总体成功率。
""")


# ---------------------------------------------------------------------------
# 10 总体结果（整页图 01）
# ---------------------------------------------------------------------------

def slide_08():
    slide = prs.slides.add_slide(BLANK)
    add_full_figure(
        slide, "01-success.png", 10,
        "10 总体结果：静态 Skill 多完成 12 关，动态两组各 37 关",
        stage="阶段 3 / 4 · 实验验证",
        notes="""
【建议用时】约 45 秒

课程轮首次评估：A 无 Skill 成功 26/60，B 静态 Skill 38/60，C1 和 C2 都是 37/60。相对 A，固定技能多完成 12 关，配对差值约 +20 个百分点、p=0.0075；净增主要来自清洗、冷却和加热这三类，它们都要求先把物体变成指定状态，正好呼应开头那块肥皂。

两个动态组在课程轮都完成 37 关，和静态组的 38 关只差 1 关；两个动态组之间总分持平。总分持平不代表每关相同，下面先看一个可复核的改进样本，再比较效率与首评用量。
""",
    )


# ---------------------------------------------------------------------------
# 11 为什么质量门控没有提高成功率
# ---------------------------------------------------------------------------

def slide_gate_analysis():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 11,
        "为什么质量门控没有提高成功率？",
        "门控只改「库里的文字」，改不了「执行期的决策」；三轮净变化 0 / −3 / +1 关，全部落在噪声内。",
        stage="阶段 3 / 4 · 实验验证",
    )

    rect(slide, 0.55, 1.98, 12.23, 0.5, fill=SOFT_BLUE, line=BLUE, line_w=1.0, adj=0.14)
    txt(slide, 0.72, 1.98, 11.9, 0.5,
        "影响链：经验 → Generator 提案 → 【门控】 → 不可变快照 → 检索 Top-3（库仅 5 条）→ Agent 动作 → 环境结果",
        size=12.5, color=NAVY, bold=True, align=PP_ALIGN.CENTER)

    cards = [
        (0.55, 2.62, "① 阈值 3/5 太宽：几乎不拦", [
            "27 份进 L2 首稿全部达阈值（13 份 5/5、11 份 4/5、3 份 3/5）",
            "24 份直接接受，仅 3 份退修（2 过 1 拒）；26 份发布中 13 份仍有非 PASS",
            "→ C1 发布 27 次 vs C2 26 次：两库内容差异有限",
        ], TEAL, SOFT_TEAL),
        (6.78, 2.62, "② 库变 ≠ 行为变", [
            "执行期两动态组完全相同：同一 Agent Loop、动作提示 v2、Top-3 注入",
            "逐关 5 换 5，净 0 关；可复核的门控干预仅 3 份退修",
            "学习期成绩不能预测迁移：R1 学习 25→28，冻结评估 32→29",
        ], BLUE, SOFT_BLUE),
        (0.55, 4.24, "③ 失败在执行期，不在提案", [
            "扩样两轮 192 次首评 74 次失败：46 次（62.2%）未拿到首件目标",
            "其中 43 次没有出现合法拾取命令；拿到后未开灯 15 次",
            "→ 搜索、状态追踪与 20 步预算的问题，不是 Skill 文本不合规",
        ], ORANGE, SOFT_ORANGE),
        (6.78, 4.24, "④ 任务与模型的天花板", [
            "任务：6 类模板化任务；静态种子 5 条已 63.3%（B），动态两组 61.7%",
            "模型：单一 deepseek-flash、温度 0、20 步；无 Skill 43.3%，加 Skill +18.3pp",
            "统计：60 关按房间聚类 95% 区间 ≈ −10.3 ~ +10.3pp（1 关 = 1.67pp）",
        ], GRAY_DARK, SOFT),
    ]
    for cx, cy, title, lines, accent, fill in cards:
        rect(slide, cx, cy, 6.0, 1.5, fill=fill, line=accent, line_w=1.15, adj=0.06)
        rect(slide, cx + 0.14, cy + 0.18, 0.07, 1.14, fill=accent, adj=0.5)
        txt(slide, cx + 0.32, cy + 0.08, 5.55, 0.26, title, size=12.5, color=accent, bold=True)
        textbox(slide, cx + 0.32, cy + 0.38, 5.55, 1.05,
                [P(R(line, 10.5, NAVY)) for line in lines])

    rect(slide, 0.55, 5.86, 12.23, 0.5, fill=SOFT, line=None, adj=0.12)
    txt(slide, 0.72, 5.86, 11.9, 0.5,
        "代价：学习阶段多花 92.9 万 Reviewer Token（课程轮 +139.3 万；三轮总用量 +19.8% / +4.9% / +13.8%）；首评省 20.5 万 → 净增约 118.9 万。",
        size=11.5, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
    txt(slide, 0.55, 6.40, 12.23, 0.32,
        "结论：门控是「可审计的过滤器」（拦证据不足、改写出问题），不是「提分器」；要提分需更严阈值（牺牲发布量）或改执行期（检索 / 规划 / 步数）。",
        size=11.5, color=GRAY_DARK, align=PP_ALIGN.CENTER)

    set_notes(slide, 11, "11 为什么质量门控没有提高成功率", """
【建议用时】约 1 分 30 秒

那么为什么门控没有提高成功率？四层排查。

第一层，阈值 3/5 太宽，门控几乎不拦。课程轮 41 份首稿里只有 3 份被要求修订（2 过 1 拒）；27 份进入 L2 的首稿全部达到阈值——13 份 5 维、11 份 4 维、3 份 3 维；26 份发布稿里还有 13 份带非 PASS（泛化性 12、可执行性 3）照样发布。C1 发布 27 次、C2 26 次，两库内容差异有限。

第二层，库变了也不等于行为变了。两个动态组执行期完全相同：同一 Agent Loop、同一动作提示 v2、Top-3 注入；可复核的门控干预只有 3 份退修；课程轮逐关 5 换 5，净 0 关。学习期成绩也不能预测迁移：扩样 R1 学习时 C2 更好（25→28），冻结评估却是 32→29。

第三层，失败在执行期而不在提案。扩样两轮 192 次首评 74 次失败，其中 46 次（62.2%）没拿到第一件目标，43 次连合法拾取命令都没出现；拿到没开灯 15 次、没拿第二件 8 次、没加工 4 次、没交付 1 次。这些是搜索、状态追踪和 20 步预算的问题，靠改 Skill 文本解决不了。

第四层，任务和模型的天花板。任务是 6 类模板化任务，5 条人工种子（B 组）就有 63.3%，动态两组 61.7%；模型是单一 deepseek-flash、温度 0、最多 20 步；无 Skill 43.3%，加技能 +18.3 个百分点已是主要增益。统计上 60 关按 46 个房间聚类的 95% 区间约 ±10.3 个百分点，1 关 = 1.67pp，±1~3 关的差异本就在噪声内。

代价方面：门控让学习阶段多花 92.9 万 Reviewer Token，三轮总用量 +19.8% / +4.9% / +13.8%；首评省 20.5 万，全流程仍净增约 118.9 万。所以结论是：门控是一个可审计的过滤器，不是提分器。
""")


# ---------------------------------------------------------------------------
# 12 门控之外：生成、证据、模型能力
# ---------------------------------------------------------------------------

def slide_outside_gate():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 12,
        "门控之外：为什么整体质量没有提升？",
        "门控只决定「收不收」；写得好不好，取决于 Generator、证据供给与模型本身。",
        stage="阶段 3 / 4 · 实验验证",
    )

    cards = [
        (0.55, 2.06, "① 无门控动态也没赢静态（瓶颈不全在门控）", [
            "课程轮：B 静态 63.3%（38/60）> C1 仅 L0 61.7%（37/60）",
            "C1 学 48 关、发布 27 次 REVISE，最终仍是 5 条",
            "→ 约束在「生成质量」，不是「门控拦不拦」",
        ], GRAY_DARK, SOFT),
        (6.78, 2.06, "② 模型能力与「同模型自评」", [
            "单一 deepseek-flash、温度 0、20 步、不做微调；生成与评审同模型",
            "开发早期出过 87 处实例命令（如 'go to desk 1'），改提示词后归零",
            "未做跨模型对照：这一项只能定性，不能定量",
        ], BLUE, SOFT_BLUE),
        (0.55, 3.68, "③ 生成策略保守、粒度粗", [
            "每任务至多 1 份提案；策略明确「能 NO_CHANGE 就 NO_CHANGE」",
            "课程轮 C1 27 次 / C2 26 次发布全部是 REVISE，无 ADD / RETIRE，库恒为 5 条",
            "task_types 平均 1.0：一类一条，没有跨类型合并",
        ], ORANGE, SOFT_ORANGE),
        (6.78, 3.68, "④ 证据供给只够支撑一次经验", [
            "提案只看 1 条当前经验 + Top-5 历史；D2 泛化性 12/13 非 PASS 仍发布",
            "把同类多实例聚合后，D2 通过率 29% → 58%（开发轮对照）",
            "→ 抽象质量取决于证据数量与抽象指导，不只是门控",
        ], TEAL, SOFT_TEAL),
    ]
    for cx, cy, title, lines, accent, fill in cards:
        rect(slide, cx, cy, 6.0, 1.54, fill=fill, line=accent, line_w=1.15, adj=0.06)
        rect(slide, cx + 0.14, cy + 0.18, 0.07, 1.18, fill=accent, adj=0.5)
        txt(slide, cx + 0.32, cy + 0.08, 5.55, 0.26, title, size=12.5, color=accent, bold=True)
        textbox(slide, cx + 0.32, cy + 0.40, 5.55, 1.08,
                [P(R(line, 10.5, NAVY)) for line in lines])

    rect(slide, 0.55, 5.36, 12.23, 0.6, fill=SOFT, line=None, adj=0.12)
    txt(slide, 0.72, 5.36, 11.9, 0.6,
        "结论：门控的收益被「生成上限 + 证据不足 + 模型能力」封顶 —— 想提高质量，先改证据供给与执行期，而不是继续加门控层。",
        size=12.5, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
    txt(slide, 0.55, 6.06, 12.23, 0.32,
        "补充：④ 的提升来自开发轮的同类型多实例证据聚合；这属于「生成侧」，不改变门控的判定。",
        size=11.5, color=GRAY_DARK, align=PP_ALIGN.CENTER)

    set_notes(slide, 12, "12 门控之外：为什么整体质量没有提升？", """
【建议用时】约 1 分 20 秒

门控没有提高成功率，但不代表问题都在门控。四个门控之外的因素：

第一，无门控动态组同样没有赢过静态组：课程轮 B 静态 63.3%（38/60），C1 仅 L0 是 61.7%（37/60）。C1 也学习了 48 关、发布 27 次，最终仍是 5 条 Skill。所以瓶颈在「生成出来的东西有没有更好」，而不是门控拦不拦。

第二，模型能力与同模型自评。我们只用单一 deepseek-flash、温度 0、20 步，不做任何微调；生成和评审用的是同一个基础模型。开发早期模型写出过 87 处实例命令（如 go to desk 1），改提示词后降到 0——说明总结质量强依赖模型与 Prompt。我们没有做跨模型对照，所以这一项只能定性。

第三，生成策略保守、粒度粗：每任务最多一份提案，策略明确要求能 NO_CHANGE 就 NO_CHANGE；课程轮 C1 发布 27 次、C2 26 次，全部是 REVISE，没有 ADD 或 RETIRE，Skill 库始终是 5 条；task_types 平均 1.0，一类任务一条，没有跨类型合并。

第四，证据供给只够支撑一次经验：提案只能看到当前 1 条经验加 Top-5 历史；D2 泛化性有 12 次非 PASS 仍然发布；我们做过同类多实例聚合，D2 通过率从 29% 提到 58%。

所以结论是：门控的收益被生成上限、证据不足和模型能力封顶了；要提高，先改证据供给与执行期，而不是继续加门控层。
""")


# ---------------------------------------------------------------------------
# 13 附加轮实验
# ---------------------------------------------------------------------------

def slide_extra_rounds():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 13,
        "附加轮实验：换学习池、换轮次，结论还稳定吗？",
        "三轮门控对照 + 两轮试跑 + 两个变量专项：方向来回摆动，没有一轮稳定为正。",
        stage="阶段 3 / 4 · 实验验证",
    )

    head = [
        [P(R("轮次", 12, WHITE, bold=True))],
        [P(R("学 / 评", 12, WHITE, bold=True))],
        [P(R("C1", 12, WHITE, bold=True))],
        [P(R("C2", 12, WHITE, bold=True))],
        [P(R("C2−C1", 12, WHITE, bold=True))],
        [P(R("配对 双成/仅C1/仅C2/双败 · p", 12, WHITE, bold=True))],
    ]
    body = [
        ("课程轮", "48 / 60", "37", "37", "0", "32/5/5/18 · 1.000"),
        ("扩样 R1", "36 / 48", "32", "29", "−6.25pp", "28/4/1/15 · 0.375"),
        ("扩样 R2", "36 / 48", "28", "29", "+2.08pp", "24/4/5/15 · 1.000"),
        ("L1 修复试跑", "12 / 12", "7", "5", "−16.7pp", "未做配对检验"),
        ("完成证据试跑", "16 / 20", "11", "10", "−5.0pp", "未做配对检验"),
    ]
    rows = [head]
    for i, (a, b, c, d, e, f) in enumerate(body):
        fill = SOFT if i % 2 == 0 else WHITE
        rows.append([
            [P(R(a, 12, NAVY, bold=True))], [P(R(b, 12, NAVY))],
            [P(R(c, 12, ORANGE, bold=True))], [P(R(d, 12, TEAL, bold=True))],
            [P(R(e, 12, NAVY, bold=True))], [P(R(f, 11.5, NAVY))],
        ])
    cell_specs = [[(row[c], NAVY if ri == 0 else (SOFT if (ri - 1) % 2 == 0 else WHITE))
                   for c in range(6)] for ri, row in enumerate(rows)]
    add_table(slide, 0.55, 2.06, 7.9, 3.3, 6, [1.25, 0.95, 0.6, 0.6, 1.05, 3.45],
              [0.55, 0.55, 0.55, 0.55, 0.55, 0.55], cell_specs)

    rect(slide, 8.62, 2.06, 4.16, 3.3, fill=SOFT_TEAL, line=TEAL, line_w=1.2, adj=0.05)
    txt(slide, 8.8, 2.18, 3.8, 0.28, "Top-k 专项（同一种子库 · 60 关）", size=12.5,
        color=TEAL, bold=True)
    for i, (k, v) in enumerate((("K=1", "32/60"), ("K=3", "41/60"), ("K=5", "38/60"))):
        yy = 2.52 + i * 0.44
        txt(slide, 8.8, yy, 1.1, 0.36, k, size=15, color=NAVY, bold=True)
        txt(slide, 9.9, yy, 1.4, 0.36, v, size=15, color=NAVY, bold=True)
    txt(slide, 8.8, 3.86, 3.86, 0.62,
        "K=5 vs K=1：6 个不一致对全胜，任务级 p=0.03125；房间聚类 p=0.0625",
        size=10.8, color=NAVY)
    txt(slide, 8.8, 4.5, 3.86, 0.62,
        "K=3 与 K=5 仅差 3 关（p=0.375）；K=3 观察最高，但不能宣称普遍最优",
        size=10.8, color=NAVY)

    rect(slide, 0.55, 5.46, 12.23, 0.56, fill=SOFT, line=None, adj=0.12)
    txt(slide, 0.72, 5.46, 11.9, 0.56,
        "跨轮唯一稳定现象：C2 首评请求更短、Token 更少（R1/R2 首步输入 96/96 对更短，每关 −12.3% / −5.8%）；但课程轮相反（59/59 更长）",
        size=10.8, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
    txt(slide, 0.55, 6.08, 12.23, 0.56,
        "成本：三轮总用量 C2 比 C1 多 +19.8% / +4.9% / +13.8%（含 Reviewer）\n"
        "结论：换学习池、换轮次、换 K，差异方向不一致且都在噪声内，没有可复现的稳定提升",
        size=10.8, color=GRAY_DARK, align=PP_ALIGN.CENTER, line_spacing=1.15)

    set_notes(slide, 13, "13 附加轮实验：换学习池、换轮次，结论还稳定吗？", """
【建议用时】约 1 分 30 秒

除了课程轮，我们还做了附加轮实验。

上面是三轮门控对照：课程轮 48 学 60 评，C1 与 C2 都是 37/60，配对 32/5/5/18，p=1；扩样 R1 两组各学 36 关、评同一批 48 关，C1 32 比 C2 29，−6.25 个百分点，p=0.375；扩样 R2 两组成绩是 28 比 29，+2.08 个百分点，p=1。方向来回摆动。另外还有两轮早期试跑：L1 修复试跑 7 比 5（12 关），完成证据试跑 11 比 10（20 关）——都是 C2 略低，但样本很小。

右边是 Top-k 专项：同一个冻结的 5 条种子库、60 关，只改注入条数 K，K=1 是 32/60，K=3 是 41/60，K=5 是 38/60；K=5 对 K=1 的 6 个不一致对全部由 K=5 获胜，任务级 p=0.03125，但按房间做探索性检验是 0.0625，不能宣称对房间聚类稳健。

还有两个值得说的细节：第一，扩样 R1 和 R2 用的是同一批 48 关，C2 两轮都是 29 关，但只有 25 关两轮都赢，4 关只在 R1 赢、4 关只在 R2 赢——换一段学习历史，赢的关卡就变了。第二，跨轮比较稳定的现象是门控组首评的请求上下文更短、Token 更少：R1/R2 的首步输入 96/96 对更短，每关累计 Token −12.3%/−5.8%；但课程轮是反例，59/59 对更长，说明这取决于最终的库，不是门控必然。

成本上，三轮总用量 C2 比 C1 分别多 19.8%、4.9%、13.8%。
结论：换学习池、换轮次、换 K，差异方向不一致且都在噪声内，没有可复现的稳定提升。
""")


# ---------------------------------------------------------------------------
# 14 改进案例：课程轮第 8 关（原生精简页）
# ---------------------------------------------------------------------------

def slide_09():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 14,
        "改进案例：加门控组 9 步完成，仅 L0 组 20 步未完成",
        "课程轮第 8 关：cool some plate and put it in cabinet.",
        stage="阶段 3 / 4 · 实验验证",
    )

    # 左：C1 仅 L0，失败
    rect(slide, 0.55, 2.06, 4.25, 3.38, fill=SOFT_ORANGE, line=ORANGE, line_w=1.3, adj=0.06)
    txt(slide, 0.82, 2.22, 3.6, 0.34, "C1 · 仅 L0", size=16, color=ORANGE, bold=True)
    txt(slide, 0.82, 2.68, 3.7, 0.6, "20 步 · 未完成", size=27, color=ORANGE, bold=True)
    line(slide, 0.82, 3.45, 4.5, 3.45, color=ORANGE, w=0.9)
    txt(slide, 0.82, 3.68, 3.65, 1.25,
        "反复搜索台面与柜子\n未能完成「拿盘 → 冷却 → 交付」",
        size=15.5, color=NAVY, line_spacing=1.35)
    txt(slide, 0.82, 5.02, 3.6, 0.25, "终止原因：step_limit", size=12, color=GRAY_DARK,
        font=FONT)

    # 右：C2 加门控，成功
    rect(slide, 5.05, 2.06, 7.73, 3.38, fill=SOFT_TEAL, line=TEAL, line_w=1.3, adj=0.06)
    txt(slide, 5.32, 2.22, 4.0, 0.34, "C2 · 加门控", size=16, color=TEAL, bold=True)
    txt(slide, 5.32, 2.68, 4.0, 0.6, "9 步 · 成功", size=27, color=TEAL, bold=True)

    steps = [
        (5.32, "第 4 步", "从餐桌拿盘"),
        (7.72, "第 6 步", "用冰箱冷却"),
        (10.12, "第 9 步", "放入柜子 → won=true"),
    ]
    for i, (sx, tag, label) in enumerate(steps):
        rect(slide, sx, 3.68, 2.25, 1.1, fill=WHITE, line=TEAL, line_w=1.0, adj=0.12)
        txt(slide, sx + 0.12, 3.8, 2.0, 0.28, tag, size=12, color=TEAL, bold=True,
            align=PP_ALIGN.CENTER)
        txt(slide, sx + 0.12, 4.13, 2.0, 0.42, label, size=13.5, color=NAVY, bold=True,
            align=PP_ALIGN.CENTER)
        if i < 2:
            line(slide, sx + 2.27, 4.23, sx + 2.37, 4.23, color=GRAY, w=1.4, arrow=True)
    txt(slide, 5.32, 5.02, 7.15, 0.25,
        "原始动作：take plate 3 → cool plate 3 with fridge 1 → move plate 3 to cabinet 1",
        size=10.5, color=GRAY_DARK, font=CODE_FONT, align=PP_ALIGN.CENTER)

    rect(slide, 0.55, 5.78, 12.23, 0.68, fill=NAVY, line=None, adj=0.12)
    textbox(slide, 0.78, 5.78, 11.85, 0.68, [
        P(R("正向信号  ", 12.5, RGBColor(0x7F, 0xD6, 0xCB), bold=True),
          R("门控组冷却类多完成 2 关 · 另有 5 关仅门控组成功；单个案例用于说明改进如何发生。",
            15, WHITE, bold=True)),
    ], anchor=MSO_ANCHOR.MIDDLE)

    set_notes(slide, 14, "14 改进案例：加门控组 9 步完成，仅 L0 组 20 步未完成", """
【建议用时】约 1 分钟

看课程轮第 8 关，任务是把一个盘子冷却后放进柜子：cool some plate and put it in cabinet。

C1 只做 L0 合法性更新，评估时用了 20 步：它反复在台面和柜子之间搜索、开柜，始终没有拿到盘子，最后 step_limit 失败。

C2 加了证据质量门控，9 步就完成了：第 4 步 take plate 3 from diningtable 1，从餐桌拿起盘子；第 6 步 cool plate 3 with fridge 1，用冰箱冷却；第 9 步 move plate 3 to cabinet 1，放入柜子并得到 won=true。它把「拿到盘子、满足冷却条件、再交付」串成了一条完整路径。

这是逐关记录里可复核的真实改进样本。同类正向信号还包括：课程轮冷却类 C2 比 C1 多完成 2 关，另有 5 关只有 C2 成功。需要说明，单个案例只用于理解改进如何发生，不能替代总体统计；C1 也有 5 关单独成功，这些限制会在最后简要说明。
""")


# ---------------------------------------------------------------------------
# 15 效率：步数曲线（整页图 03）
# ---------------------------------------------------------------------------

def slide_10():
    slide = prs.slides.add_slide(BLANK)
    add_full_figure(
        slide, "03-steps.png", 15,
        "15 效率：课程轮共同成功关的平均决策步数更少",
        stage="阶段 3 / 4 · 实验验证",
        notes="""
【建议用时】约 45 秒

效率方面，课程轮平均决策步数 A 13.43、B 11.60、C1 12.22、C2 10.30，C2 比 C1 平均少约 1.92 步。要说明口径：失败得早也会让平均值更低，总少掉的 115 步里有 55 步来自双方都失败的关；只看共同成功的 32 关，C1 平均 8.63 步、C2 平均 7.75 步，门控组依然每关平均少约 0.88 步。

也就是说，在课程轮两组都是 37 关成功的前提下，门控组更早完成了一批任务。右图也能看到第 9 步时 C2 最多领先 7 关；到第 20 步两者重合。第 50 关是一个个例：两组前四步相同，C1 多次放入又取出杯子，第 19 步获胜；C2 直接加热，第 7 步获胜，两者都得 1 分。
""",
    )


# ---------------------------------------------------------------------------
# 16 首评更省（原生精简页）
# ---------------------------------------------------------------------------

def slide_11():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 16,
        "首评更省：门控组少用约 20.5 万 Token",
        "课程轮 C1 与 C2 均为 37/60；比较首评阶段的已知 Token 与共同成功关步数。",
        stage="阶段 3 / 4 · 实验验证",
    )

    rect(slide, 0.55, 2.1, 5.95, 2.65, fill=SOFT_TEAL, line=TEAL, line_w=1.2, adj=0.06)
    txt(slide, 0.84, 2.28, 5.3, 0.3, "课程轮首评已知 Token", size=14, color=TEAL, bold=True)
    txt(slide, 0.84, 2.72, 5.3, 0.75, "−20.5 万", size=37, color=TEAL, bold=True)
    txt(slide, 0.84, 3.62, 5.3, 0.36, "C1 185.4 万  →  C2 165.0 万（约 −11.0%）",
        size=16, color=NAVY, bold=True)
    txt(slide, 0.84, 4.08, 5.3, 0.3, "请求更少，累计首评用量更低", size=13, color=GRAY_DARK)

    rect(slide, 6.83, 2.1, 5.95, 2.65, fill=SOFT_BLUE, line=BLUE, line_w=1.2, adj=0.06)
    txt(slide, 7.12, 2.28, 5.3, 0.3, "共同成功 32 关的平均决策数", size=14, color=BLUE, bold=True)
    txt(slide, 7.12, 2.72, 5.3, 0.75, "−0.88 步", size=37, color=BLUE, bold=True)
    txt(slide, 7.12, 3.62, 5.3, 0.36, "C1 8.63 步  →  C2 7.75 步", size=16, color=NAVY,
        bold=True)
    txt(slide, 7.12, 4.08, 5.3, 0.3, "仅比较决策步数，不代表墙钟耗时", size=13, color=GRAY_DARK)

    rect(slide, 0.55, 5.1, 12.23, 0.58, fill=SOFT, line=None, adj=0.12)
    txt(slide, 0.75, 5.1, 11.85, 0.58,
        "两组各成功 37/60；C2 首评 Token 更少，32 个共同成功关平均少 0.88 步。",
        size=15.5, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
    txt(slide, 0.55, 5.92, 12.23, 0.32,
        "口径说明：仅首评阶段；学习阶段用量较高，见「不足与局限」。已知用量，缺失用量单列。",
        size=12.5, color=GRAY, align=PP_ALIGN.CENTER)

    set_notes(slide, 16, "16 首评更省：门控组少用约 20.5 万 Token", """
【建议用时】约 45 秒

在课程轮成功率持平、同为 37/60 的前提下，门控组首评更省。按已归档 API 账本，C1 首评已知 Token 合计约 185.4 万，C2 约 165.0 万，C2 少用约 20.5 万，约少 11.0%。输入从约 184.7 万降到 164.3 万，输出从 7,475 降到 6,401。C2 单次请求的输入其实更长，但请求次数更少，累计用量更低。

同时，在双方共同成功的 32 关里，C1 平均 8.63 步、C2 平均 7.75 步，C2 每关平均少约 0.88 步。两组各成功 37/60，不是同一批 37 关；首评累计 Token 更少，不能推断墙钟耗时更短。

需要说明口径：这里只列首评阶段；学习阶段因为有生成、修订和 Reviewer 调用，用量会更高，这一点放在最后的局限页简要说明。课程轮学习与首评各有一笔缺失用量，上述为已知用量。
""")


# ---------------------------------------------------------------------------
# 17 Top-k 专项（整页图 05）
# ---------------------------------------------------------------------------

def slide_12():
    slide = prs.slides.add_slide(BLANK)
    add_full_figure(
        slide, "05-topk.png", 17,
        "17 Top-k：K=3 观察最高，K=5 比 K=1 多成功 6 关",
        stage="阶段 3 / 4 · 实验验证",
        notes="""
【建议用时】约 1 分钟

第三个问题只看检索条数。在同一个冻结的 5 条 Skill 库上，使用官方 train 来源的 60 关任务池，动作提示 v1，只改变检索上限 K，分别评估 K=1、3、5。成功率分别是 32/60、41/60、38/60，K=3 是观察值最高的一档。

预先约定的主比较是 K=1 对 K=5：32 对 38，有 6 关结果不同，全部由 K=5 获胜，任务级双侧精确 McNemar p=0.03125。这 6 关来自 5 个房间；按房间成组翻转的探索性 p=0.0625，不宜宣称结果对房间聚类稳健。K=1 对 K=3 的任务级 p=0.0117；K=3 对 K=5 只差 3 关，任务级 p=0.375。实际注入条数分别是 1.00、3.00、3.67；同一快照命中不足会少注入，所以 K=5 和 K=3 在 20 关上的注入完全相同，另外 40 关也只多一条。这说明增加 K 能带来可观察的改善信号，但还定不出普遍最优 K；这个专项池与扩样池有交叉，结果单列报告。
""",
    )


# ---------------------------------------------------------------------------
# 18 优势与改进总结
# ---------------------------------------------------------------------------

def slide_13():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 18,
        "优势与改进：技能有效、门控可拦截、检索可调",
        "三条主张均有已归档实验数据支撑；适用边界与未证实部分集中在下一页。",
        stage="阶段 4 / 4 · 结论与边界",
    )

    cards = [
        (0.55, "技能收益", "固定 Skill 补齐前置动作", "净增 12 关",
         "B 38/60 vs A 26/60；清洗/冷却/加热净增 11 关", TEAL, SOFT_TEAL),
        (4.69, "质量门控", "拦截证据不足的提案", "3 份退修",
         "课程轮各赢 37 关；首评 −20.5 万 Token", ORANGE, SOFT_ORANGE),
        (8.83, "检索上限", "同一冻结库对比 K", "K=3 · 41/60",
         "K=5 对 K=1：38 vs 32（单轮观察）", BLUE, SOFT_BLUE),
    ]
    for cx, tag, lead, big, sub, accent, fill in cards:
        rect(slide, cx, 2.08, 3.95, 2.2, fill=fill, line=accent, line_w=1.2, adj=0.07)
        txt(slide, cx + 0.24, 2.24, 3.5, 0.28, tag, size=13, color=accent, bold=True)
        txt(slide, cx + 0.24, 2.56, 3.5, 0.58, lead, size=14, color=NAVY, bold=True,
            line_spacing=1.12)
        txt(slide, cx + 0.24, 3.16, 3.5, 0.55, big, size=25 if len(big) < 9 else 22,
            color=accent, bold=True)
        txt(slide, cx + 0.24, 3.76, 3.5, 0.38, sub, size=11.2, color=GRAY_DARK,
            line_spacing=1.1)

    rect(slide, 0.55, 4.78, 12.23, 1.2, fill=WHITE, line=LINE, line_w=1.0, adj=0.05)
    rect(slide, 0.55, 4.96, 0.08, 0.84, fill=TEAL, adj=0.5)
    textbox(slide, 0.86, 4.78, 11.65, 1.2, [
        P(R("可追溯、可审查、可复现：让每一次更新都能解释，也让每一点改进都能复核。",
            18, NAVY, bold=True), line_spacing=1.15),
    ], anchor=MSO_ANCHOR.MIDDLE)

    set_notes(slide, 18, "18 优势与改进：技能有效、门控可拦截、检索可调", """
【建议用时】约 1 分钟

把前面的结果收束为三条优势和改进。

第一，技能库有效。课程轮固定技能 B 成功 38/60，对比无技能 A 26/60，净增 12 关，配对差值约 +20 个百分点，p=0.0075；清洗、冷却和加热三类合计净增 11 关。并且动态学习不是摆设：两组各 48 个学习任务后都保留 5 条 Skill，但定位技能从种子 v1 演化到 C1 v9 和 C2 v12，版本内容确实发生了修订。

第二，质量门控可拦截、可解释。课程轮 C2 有 3 份首稿被退回修订，其中 2 份修订后发布、1 份因缺少完成动作证据被拒绝；在成功率同为 37/60 的情况下，共同成功关平均少 0.88 步，首评已知 Token 少约 20.5 万、约 −11.0%。系统还保留了从轨迹、经验、提案、门控到不可变快照的完整证据链，所有版本和评分都可回溯。

第三，检索可调。在同一冻结 Skill 库上，K=3 观察最高 41/60；主比较 K=5 对 K=1 为 38 对 32，6 个不一致对全部由 K=5 获胜。任务级 p=0.03125，按房间做探索性检验为 0.0625；这是当前任务池的观测差异，不代表稳健或普遍的增益。

当然，这些优势有边界：门控的总体成功率优势还不稳定，学习成本更高，部分结论受样本和配置限制，下面用一页简要说明。
""")


# ---------------------------------------------------------------------------
# 19 不足与局限（放在最后）
# ---------------------------------------------------------------------------

def slide_14():
    slide = prs.slides.add_slide(BLANK)
    header(
        slide, 19,
        "不足与局限",
        "结论只在当前样本与配置内成立；以下边界不改变已验证的优势，但决定它们能走多远。",
        stage="阶段 4 / 4 · 结论与边界",
    )

    rows = [
        ("总体增益", "门控组相对仅 L0 组：三轮净变 0、−3、+1 关；课程轮配对 32 / 5 / 5 / 18，p=1；"
                     "房间聚类区间 −10.3 至 +10.3 个百分点。打平不等于等效。", ORANGE),
        ("学习成本", "学习阶段多约 139.3 万 Token（Reviewer 92.9 万）；三轮总用量 +19.8%、+4.9%、+13.8%；"
                     "课程轮首评省 20.5 万，合计仍多约 118.9 万。", BLUE),
        ("适用边界", "单模型与单提示词配置；项目保留集与交叉任务池；无独立人工真值（13/26 非 PASS 不计为误放）；"
                     "Top-k 尚无普遍最优 K；存在学习路径差异，不做单一因果归因。", GRAY_DARK),
    ]
    for i, (tag, body, accent) in enumerate(rows):
        ry = 2.06 + i * 1.38
        rect(slide, 0.55, ry, 12.23, 1.18, fill=SOFT if i != 1 else WHITE, line=LINE,
             line_w=1.0, adj=0.07)
        rect(slide, 0.55, ry + 0.16, 0.08, 0.86, fill=accent, adj=0.5)
        txt(slide, 0.86, ry + 0.38, 1.85, 0.42, tag, size=15, color=accent, bold=True)
        txt(slide, 2.78, ry + 0.12, 9.75, 0.94, body, size=14.5, color=NAVY,
            line_spacing=1.25)

    txt(slide, 0.55, 6.36, 12.23, 0.34,
        "边界不等于否定：已验证的收益仍可复核；下一步需要更大独立样本、阈值对照与成本分摊评估。",
        size=13.5, color=GRAY_DARK, align=PP_ALIGN.CENTER)

    set_notes(slide, 19, "19 不足与局限", """
【建议用时】约 45 秒

最后简要说明三点不足和局限。

第一，总体增益尚未稳定。门控组相对仅 L0 组，课程轮、扩样 R1、R2 三轮的净变化分别是 0、−3、+1 关；课程轮逐关配对为共同成功 32、仅 C1 成功 5、仅 C2 成功 5、共同失败 18，p=1；C2−C1 的房间聚类 95% 区间约为 −10.3 到 +10.3 个百分点。因此不能宣称门控提升了总体成功率，也不能把打平说成严格等效。

第二，学习成本更高。课程轮学习阶段 C2 比 C1 多用约 139.3 万 Token，其中 Reviewer 约 92.9 万；扩样两轮合计后，三轮总已知用量分别增加约 19.8%、4.9%、13.8%。虽然首评阶段省了约 20.5 万，课程轮合计仍多约 118.9 万，是否划算取决于技能库的复用次数。

第三，适用边界较窄。结论来自单一模型与提示词配置、项目保留集和存在交叉的任务池；没有独立人工真值，26 份发布稿中 13 份非 PASS 不能直接算误放；Top-k 尚无普遍最优 K；学习路径差异也限制单一因果归因。后续需要更大且独立的样本、阈值对照，以及检索与规划的协同改进。
""")


# ---------------------------------------------------------------------------
# 20 结尾页
# ---------------------------------------------------------------------------

def slide_ending():
    slide = prs.slides.add_slide(BLANK)
    rect(slide, 0, 0, W, 0.08, fill=TEAL)
    rect(slide, 0.62, 0.42, 0.145, 0.145, fill=TEAL)
    txt(slide, 0.84, 0.34, 7.0, 0.34, "ALFWorld  /  Skill 自进化  /  结项答辩",
        size=12.5, color=TEAL, bold=True)
    txt(slide, 10.8, 0.34, 2.0, 0.34, f"SLIDE 20 / {MAIN_COUNT:02d}", size=11,
        color=GRAY, bold=True, align=PP_ALIGN.RIGHT)

    txt(slide, 0.9, 2.12, 11.53, 0.34, "Q & A", size=15, color=TEAL, bold=True,
        align=PP_ALIGN.CENTER)
    txt(slide, 0.9, 2.52, 11.53, 0.95, "谢谢聆听", size=46, color=NAVY, bold=True,
        align=PP_ALIGN.CENTER)
    rect(slide, 5.67, 3.72, 2.0, 0.06, fill=TEAL)
    txt(slide, 0.9, 4.02, 11.53, 0.55, "敬请各位老师批评指正", size=22,
        color=GRAY_DARK, align=PP_ALIGN.CENTER)
    rect(slide, 0.9, 5.62, 11.53, 0.66, fill=SOFT, line=LINE, line_w=0.9, adj=0.12)
    txt(slide, 1.12, 5.62, 11.1, 0.66,
        "Skill-Self-Evolution-for-LLM-Agents  ·  数据版本 9cb528b  ·  2 / 赵睿哲、蒋豪、李子珅",
        size=12.5, color=GRAY, align=PP_ALIGN.CENTER)

    set_notes(slide, 20, "20 结尾：谢谢聆听", """
【建议用时】约 15 秒

我的汇报到这里结束，谢谢各位老师，欢迎批评指正和提问。
""")


# 注：B1（常见追问速查）、B2（离线演示 A）、B3（离线演示 B）已由用户在 PPT 中删除，
# 不再由本脚本生成，请勿恢复。


# ---------------------------------------------------------------------------
# 备份页 B4：实现边界、依赖版本与团队分工
# ---------------------------------------------------------------------------

def backup_04():
    slide = prs.slides.add_slide(BLANK)
    header(slide, 19, "实现边界、依赖版本与团队分工",
           "",
           backup_label="BACKUP B4 / 05")

    # 左：边界
    rect(slide, 0.55, 2.06, 6.0, 1.55, fill=SOFT_BLUE, line=BLUE, line_w=1.2, adj=0.06)
    txt(slide, 0.78, 2.18, 5.5, 0.3, "上游提供", size=13.5, color=BLUE, bold=True)
    txt(slide, 0.78, 2.55, 5.52, 0.9,
        "ALFWorld / TextWorld：文本关卡、动作转换与状态反馈\nDeepSeek 模型服务：动作决策与生成 / 评审",
        size=12.5, color=NAVY, line_spacing=1.25)

    rect(slide, 0.55, 3.75, 6.0, 1.6, fill=SOFT_TEAL, line=TEAL, line_w=1.2, adj=0.06)
    txt(slide, 0.78, 3.87, 5.5, 0.3, "团队实现", size=13.5, color=TEAL, bold=True)
    txt(slide, 0.78, 4.24, 5.52, 0.95,
        "环境适配 · 模型客户端 · Agent Loop · 任务日志与 Reader\n"
        "Experience / Skill 库与检索 · 证据质量门控与版本更新\n评估调度与配对统计",
        size=12.2, color=NAVY, line_spacing=1.25)

    # 右：版本
    rect(slide, 6.78, 2.06, 6.0, 3.29, fill=WHITE, line=LINE, line_w=1.0, adj=0.05)
    txt(slide, 7.0, 2.18, 5.5, 0.3, "已验证依赖与版本", size=13.5, color=NAVY, bold=True)
    versions = [
        ("Python", "3.11.18"), ("ALFWorld", "0.4.2"), ("TextWorld", "1.7.0"),
        ("Fast Downward", "20.6.4"), ("Jericho", "3.3.1"), ("PyYAML", "6.0.3"),
        ("实验模型", "deepseek-flash"), ("归档数据", "9cb528b"),
    ]
    for i, (name, ver) in enumerate(versions):
        col = i % 2
        row = i // 2
        vx = 6.98 + col * 2.86
        vy = 2.62 + row * 0.62
        txt(slide, vx, vy, 1.38, 0.3, name, size=11.2, color=GRAY, bold=True)
        txt(slide, vx + 1.38, vy, 1.34, 0.3, ver, size=11.3, color=NAVY, bold=True,
            font=CODE_FONT if name not in ("实验模型", "归档数据") else FONT, align=PP_ALIGN.RIGHT)
    line(slide, 9.76, 2.58, 9.76, 5.18, color=LINE, w=0.9)

    # 下：阶段分工
    txt(slide, 0.55, 5.56, 12.2, 0.28,
        "仓库现有阶段分工记录 · TASK 006 统筹：赵睿哲",
        size=11.5, color=GRAY_DARK, bold=True)
    specs = [
        [[P(R("阶段", 11, WHITE, bold=True))],
         [P(R("主负责人 / 记录", 11, WHITE, bold=True))],
         [P(R("任务与状态", 11, WHITE, bold=True))]],
    ]
    roles = [
        ("S4 无 Skill Agent Loop", "赵睿哲", "TASK 002 · Done"),
        ("S5 Experience 与静态 Skill", "蒋豪", "TASK 003 · Done"),
        ("S6 动态 Skill 自进化", "李子珅", "TASK 004 · Done"),
        ("S7 实验与分析", "赵睿哲、蒋豪、李子珅", "TASK 005 · Done"),
        ("S8 报告与答辩材料", "蒋豪（制作）", "TASK 006 · In Progress"),
    ]
    # 为节省空间，采用左右两栏文字而非 6 行大表
    left_col = roles[:3]
    right_col = roles[3:]
    for col_i, rows in enumerate((left_col, right_col)):
        bx = 0.55 + col_i * 6.23
        for ri, (stage, owner, status) in enumerate(rows):
            yy = 5.92 + ri * 0.33
            txt(slide, bx, yy, 2.55, 0.28, stage, size=10.6, color=NAVY, bold=True)
            txt(slide, bx + 2.55, yy, 1.75, 0.28, owner, size=10.5, color=GRAY_DARK)
            txt(slide, bx + 4.3, yy, 1.68, 0.28, status, size=10.2,
                color=TEAL if "Done" in status else ORANGE, bold=True)
    footer(slide, "来源：docs/ENVIRONMENT.md  ·  docs/TASKS/README.md  ·  docs/PROJECT_REQUIREMENTS.md")

    set_notes(slide, 91, "B4 实现边界、依赖版本与团队分工", """
【用法】
被问到“哪些是团队做的”时使用：上游负责文本环境与模型；团队实现执行循环、证据与版本管理、分层审查、异常恢复和配对评估。
版本口径：Python 3.11.18、ALFWorld 0.4.2、TextWorld 1.7.0、Fast Downward 20.6.4、Jericho 3.3.1、PyYAML 6.0.3；实验模型 deepseek-flash。
分工：S4 赵睿哲，S5 蒋豪，S6 李子珅，S7 赵睿哲、蒋豪、李子珅；S8 的 TASK 006 由赵睿哲统筹，报告与答辩材料由蒋豪制作。组号 2，成员赵睿哲、蒋豪、李子珅。最终学号以团队确认名单为准。
""")


# ---------------------------------------------------------------------------
# 备份页 B5：主要参考文献
# ---------------------------------------------------------------------------

def backup_05():
    slide = prs.slides.add_slide(BLANK)
    header(slide, 20, "主要参考文献与开源引用",
           "详见 reports/s8/技术创新报告.md 末尾「参考文献」",
           backup_label="BACKUP B5 / 05")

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
        ("[8]", "《专创融合课程项目要求——大模型智能体自进化》；见 docs/PROJECT_REQUIREMENTS.md。"),
    ]
    for col_i, refs in enumerate((refs_left, refs_right)):
        bx = 0.55 + col_i * 6.23
        rect(slide, bx, 2.06, 6.0, 3.5, fill=SOFT if col_i == 0 else WHITE,
             line=LINE, line_w=1.0, adj=0.05)
        for i, (num, text) in enumerate(refs):
            yy = 2.24 + i * 0.82
            txt(slide, bx + 0.22, yy, 0.55, 0.3, num, size=12.5, color=TEAL, bold=True)
            txt(slide, bx + 0.75, yy, 5.05, 0.7, text, size=10.9, color=NAVY, line_spacing=1.12,
                anchor=MSO_ANCHOR.TOP)

    rect(slide, 0.55, 5.78, 12.23, 0.85, fill=SOFT_TEAL, line=TEAL, line_w=1.1, adj=0.08)
    txt(slide, 0.8, 5.86, 11.8, 0.28, "开源引用与创新点边界", size=12.5, color=TEAL, bold=True)
    txt(slide, 0.8, 6.16, 11.8, 0.4,
        "上游负责文本环境、关卡与模型服务；本项目的创新点集中在证据质量门控、版本化 Skill 快照与配对评估方法。",
        size=12.2, color=NAVY)
    footer(slide, "完整链接见 reports/s8/技术创新报告.md  ·  依赖版本见 docs/ENVIRONMENT.md")

    set_notes(slide, 92, "B5 主要参考文献与开源引用", """
【用法】
被问及引用或相关工作边界时展示。强调上游（ALFWorld、TextWorld、DeepSeek）负责文本环境和模型服务；
本项目的创新点是证据质量门控、版本化 Skill 快照与配对评估。
""")


# ---------------------------------------------------------------------------
# 组装、保存与讲稿导出
# ---------------------------------------------------------------------------

def build():
    global prs, BLANK
    prs = Presentation()
    prs.slide_width = Emu(12192000)
    prs.slide_height = Emu(6858000)
    BLANK = prs.slide_layouts[6]
    NOTES.clear()
    # 封面与问题提出
    slide_01()
    slide_02()
    # 系统设计
    slide_03()
    slide_04()
    slide_05()
    slide_06()
    slide_code_contract()
    slide_code_gate()
    # 实验验证
    slide_07()
    slide_08()
    slide_gate_analysis()
    slide_outside_gate()
    slide_extra_rounds()
    slide_09()
    slide_10()
    slide_11()
    slide_12()
    slide_13()
    # 结论、保留的备份页与结尾页（B1–B3 已由用户删除，不再生成）
    slide_14()
    backup_04()
    backup_05()
    slide_ending()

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
        "> 与 `reports/s8/slides/结项答辩PPT.pptx` 的演讲者备注同步；建议总时长约 14–16 分钟（不含问答）。",
        "",
        "## 汇报结构与时序建议",
        "",
        "| 阶段 | 页码 | 建议用时 | 讲述重点 |",
        "|---|---|---|---|",
        "| 封面与问题提出 | 01–02 | 约 1.5 分钟 | 用第 41 关引出“可迁移、可审查的经验” |",
        "| 系统设计 | 03–08 | 约 5.5 分钟 | 两条闭环、版本演化、三层证据门控、真实审查干预与两页核心代码 |",
        "| 实验验证 | 09–17 | 约 7.5 分钟 | 四组对照、门控为何影响有限、门控之外与附加轮实验、改进案例、效率与首评用量、Top-k |",
        "| 优势总结与局限 | 18–20 | 约 2 分钟 | 三条优势与改进、最后的不足与边界、收束 |",
        "",
        "当前 PPT 保留备份页 B4–B5；B1–B3 已由用户从 PPT 中删除。讲稿中的数字均来自仓库已归档的逐关轨迹、快照与账本。",
        "",
        "---",
        "",
    ]
    # 与当前 PPT 顺序一致：正文 01–14 → B4 → B5 → 结尾 15
    active_keys = [i for i in range(1, 20)] + [91, 92, 20]
    ordered = [(i, NOTES[i]) for i in active_keys]
    for key, (title, text) in ordered:
        lines.append(f"## {title}")
        lines.append("")
        lines.append(text)
        lines.append("")
    SCRIPT_PATH.write_text("\n".join(lines), encoding="utf-8")

    print(f"已生成：{PPTX_PATH.relative_to(ROOT)} ({len(prs.slides)} 页)")
    print(f"已生成：{SCRIPT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    build()
