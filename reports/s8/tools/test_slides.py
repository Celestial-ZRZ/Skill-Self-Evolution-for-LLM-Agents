#!/usr/bin/env python3
"""离线核验 S8 结项答辩 PPT 与答辩讲稿（国际学术汇报风格 · 23 页）。"""

from __future__ import annotations

import os
import re
import unittest
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Emu

ROOT = Path(__file__).resolve().parents[3]
S8 = ROOT / "reports" / "s8"
SLIDES_DIR = Path(os.environ.get("S8_SLIDES_DIR", str(S8 / "slides")))
PPTX = SLIDES_DIR / "结项答辩PPT.pptx"
NOTES = SLIDES_DIR / "答辩讲稿.md"
FIG = S8 / "figures" / "slide"


def slide_text(slide):
    parts = []
    for shape in slide.shapes:
        if shape.has_text_frame:
            parts.append(shape.text_frame.text)
        if getattr(shape, "has_table", False) and shape.has_table:
            for row in shape.table.rows:
                for cell in row.cells:
                    parts.append(cell.text)
    return "\n".join(parts)


def notes_text(slide):
    try:
        return slide.notes_slide.notes_text_frame.text
    except Exception:
        return ""


class S8SlidesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prs = Presentation(str(PPTX))
        cls.slides = list(cls.prs.slides)
        cls.texts = [slide_text(s) for s in cls.slides]
        cls.notes = [notes_text(s) for s in cls.slides]
        cls.all_text = "\n".join(cls.texts + cls.notes)

    def test_slide_count_and_widescreen(self):
        self.assertEqual(len(self.slides), 23)
        self.assertAlmostEqual(self.prs.slide_width / self.prs.slide_height, 16 / 9, places=2)
        self.assertEqual(self.prs.slide_width, Emu(12192000))
        self.assertEqual(self.prs.slide_height, Emu(6858000))

    def test_every_slide_has_speaker_notes(self):
        for idx, note in enumerate(self.notes, 1):
            self.assertGreaterEqual(len(note.strip()), 18, f"slide {idx} notes too short")

    def test_toc_and_section_tags(self):
        toc = self.texts[1]
        for token in ("汇报目录", "01", "02", "03", "04", "05",
                      "研究背景与科学问题", "系统设计与方法", "实验设计与结果",
                      "讨论、创新与结论", "参考文献与附录"):
            self.assertIn(token, toc)
        tags = ["研究背景与问题", "系统设计与方法", "实验设计与结果",
                "讨论、创新与结论", "参考文献与附录"]
        for tag in tags:
            self.assertTrue(any(tag in t for t in self.texts), tag)

    def test_slide_figures_match_sources(self):
        expected = {13: "success.png", 15: "steps.png", 16: "topk.png"}
        for page, filename in expected.items():
            slide = self.slides[page - 1]
            pics = [s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]
            self.assertEqual(len(pics), 1, f"slide {page} should embed exactly one figure")
            pic = pics[0]
            self.assertEqual(pic.image.blob, (FIG / filename).read_bytes())
            self.assertTrue(0 < pic.left < self.prs.slide_width)
            self.assertTrue(0 < pic.top < self.prs.slide_height)
            self.assertLessEqual(pic.left + pic.width, self.prs.slide_width)
            self.assertLessEqual(pic.top + pic.height, self.prs.slide_height)

    def test_layout_variety(self):
        # 版式不重复：表格、图片、代码字体、流程图分布在不同页
        tables = [i + 1 for i, s in enumerate(self.slides)
                  if any(getattr(sh, "has_table", False) and sh.has_table for sh in s.shapes)]
        pics = [i + 1 for i, s in enumerate(self.slides)
                if any(sh.shape_type == MSO_SHAPE_TYPE.PICTURE for sh in s.shapes)]
        self.assertEqual(tables, [4, 12])          # 研究现状对比表、实验设计表
        self.assertEqual(pics, [13, 15, 16])       # 三张结果图
        # 代码字体出现在实现页与注入示例页
        for page in (9, 11):
            fonts = set()
            for sh in self.slides[page - 1].shapes:
                if sh.has_text_frame:
                    for p in sh.text_frame.paragraphs:
                        for r in p.runs:
                            if r.font.name:
                                fonts.add(r.font.name)
            self.assertIn("Consolas", fonts, f"slide {page}")

    def test_required_copy_and_numbers(self):
        # 封面
        self.assertIn("经验怎样成为可靠的技能？", self.texts[0])
        self.assertIn("组号：【2】", self.texts[0])
        self.assertIn("成员：【赵睿哲、蒋豪、李子珅】", self.texts[0])
        # 03 研究背景
        for token in ("任务轨迹", "经验条目", "写入前校验", "技能库"):
            self.assertIn(token, self.texts[2])
        # 04 研究现状
        for token in ("ReAct", "Reflexion", "ExpeL", "Voyager", "本工作",
                      "L0 / L1 / L2 三层证据门控", "不可变快照 + 原子发布"):
            self.assertIn(token, self.texts[3])
        # 05 现有研究存在的问题
        for token in ("经验未必可信", "更新缺少把关", "更新难以回溯"):
            self.assertIn(token, self.texts[4])
        # 06 核心科学问题
        for token in ("核心科学问题", "Q1", "Q2", "Q3", "经验可信吗？", "增益可测吗？"):
            self.assertIn(token, self.texts[5])
        # 07 目标与内容
        for token in ("研究目标", "研究内容", "执行闭环", "质量门控", "配对评估"):
            self.assertIn(token, self.texts[6])
        # 08 总体技术路线
        for token in ("单关执行", "跨关学习", "评估（只读）", "冻结快照", "审查"):
            self.assertIn(token, self.texts[7])
        # 09 版本化与检索注入
        for token in ("种子 v1", "v9", "v12", "InjectedContext", "When"):
            self.assertIn(token, self.texts[8])
        # 10 三层门控
        for token in ("L0", "L1", "L2", "3/5", "接受", "退回修订一次", "保留当前库"):
            self.assertIn(token, self.texts[9])
        # 11 关键实现（代码）
        for token in ("frozen=True", "extra=\"forbid\"", "digest", "decide_gate",
                      "REQUEST_REVISION", "no_win", "prepare", "commit"):
            self.assertIn(token, self.texts[10])
        # 12 实验设计
        for token in ("60 关", "C1", "C2", "冻结快照", "McNemar", "48 关"):
            self.assertIn(token, self.texts[11])
        # 13 结果一
        for token in ("+18.3pp", "37 = 37", "p=0.0075", "净增 12 关",
                      "配对 32 / 5 / 5 / 18", "第 8 关"):
            self.assertIn(token, self.texts[12])
        # 14 结果二（门控干预）
        for token in ("27 份", "3 份", "13 / 26", "第 23 关", "5/5 通过"):
            self.assertIn(token, self.texts[13])
        # 15 结果三（效率与首评成本）
        for token in ("−1.92 步", "−0.88 步", "−20.5 万", "185.4 万 → 165.0 万", "第 9 步"):
            self.assertIn(token, self.texts[14])
        # 16 结果四（Top-k）
        for token in ("Top-k", "K=3", "0.03125", "0.0625"):
            self.assertIn(token, self.texts[15])
        # 17 综合讨论（作用边界）
        for token in ("质量门控的作用边界与改进空间".replace("质量", ""), "62.2%", "±10.3pp",
                      "deepseek-flash", "63.3%", "29% → 58%"):
            self.assertIn(token, self.texts[16])
        # 18 研究创新点
        for token in ("研究创新点", "三层证据质量门控", "确定性裁决", "不可变快照", "配对对照"):
            self.assertIn(token, self.texts[17])
        # 19 主要研究结论
        for token in ("主要研究结论", "+18.3 个百分点", "0、−3、+1 关", "41/60"):
            self.assertIn(token, self.texts[18])
        # 20 不足与未来展望
        for token in ("不足与未来展望", "0、−3、+1 关", "139.3 万", "−10.3 至 +10.3",
                      "打平不等于等效", "未来工作"):
            self.assertIn(token, self.texts[19])
        # 21 参考文献
        for token in ("参考文献", "[1]", "ALFWorld", "Voyager"):
            self.assertIn(token, self.texts[20])
        # 22 附录（用户手动修订内容保留）
        for token in ("实现边界、依赖版本与团队分工", "TASK 006 · In Progress",
                      "赵睿哲、蒋豪、李子珅", "仓库现有阶段分工记录",
                      "TASK 006 统筹：赵睿哲", "蒋豪（制作）"):
            self.assertIn(token, self.texts[21])
        # 23 致谢
        for token in ("谢谢聆听", "2 / 赵睿哲、蒋豪、李子珅", "9cb528b"):
            self.assertIn(token, self.texts[22])
        # 已删除的旧页面与旧占位
        for gone in ("优势与改进", "常见追问速查", "离线演示 A", "离线演示 B"):
            self.assertNotIn(gone, "\n".join(self.texts))

    def test_notes_caveats_and_evidence(self):
        # 第 13 页讲稿：第 8 关逐关示例与原始命令
        self.assertIn("take plate 3 from diningtable 1", self.notes[12])
        self.assertIn("第 8 关", self.notes[12])
        # 第 14 页讲稿：第 23 关 missing_evidence 行号
        self.assertIn("missing_evidence", self.notes[13])
        self.assertIn("第 86、88 行", self.notes[13])
        # 第 15 页讲稿：墙钟耗时的口径
        self.assertIn("墙钟耗时", self.notes[14])
        # 第 16 页讲稿：Top-k 任务级 / 房间级
        for term in ("任务级", "0.03125", "房间", "0.0625"):
            self.assertIn(term, self.notes[15])
        # 第 20 页讲稿：局限的区间口径
        self.assertIn("−10.3 到 +10.3", self.notes[19])
        self.assertNotIn("同分下更快更省", self.all_text)

    def test_no_source_codes_or_stage_chips(self):
        for code in ("s7-course-r1", "s7-gate-expansion", "s7-topk-v1"):
            self.assertNotIn(code, self.all_text)
        for chip in ("阶段 1 / 4", "阶段 2 / 4", "阶段 3 / 4", "阶段 4 / 4"):
            self.assertNotIn(chip, self.all_text)
        self.assertNotIn("SLIDE 01 /", self.all_text)

    def test_no_personal_absolute_paths(self):
        pattern = re.compile(r"(?:[A-Za-z]:\\|/Users/|/home/|C:/Users)")
        self.assertIsNone(pattern.search(self.all_text))

    def test_notes_markdown_matches_slides(self):
        self.assertTrue(NOTES.exists())
        text = NOTES.read_text(encoding="utf-8")
        headings = re.findall(r"^## ", text, flags=re.M)
        # 当前 23 页逐页章节 + 1 个结构时序说明
        self.assertEqual(len(headings), 24)
        self.assertIn("## 汇报结构与时序建议", text)
        self.assertIn("## 17 综合讨论：门控的作用边界与改进空间", text)
        self.assertIn("## 23 致谢", text)
        self.assertIn("## 22 附录：实现边界、依赖版本与团队分工", text)
        self.assertNotIn("优势与改进", text)
        self.assertNotIn("附加轮实验", text)
        self.assertNotIn("B1 常见追问速查", text)
        self.assertNotIn("B2 离线演示 A", text)
        self.assertNotIn("B3 离线演示 B", text)
        self.assertIn("12–14 分钟", text)
        self.assertIn("净增 12 关", text)
        # 页面顺序：正文 → 附录 → 致谢
        self.assertLess(text.index("## 20 不足与未来展望"), text.index("## 22 附录"))
        self.assertLess(text.index("## 22 附录"), text.index("## 23 致谢"))

    def test_metadata(self):
        cp = self.prs.core_properties
        self.assertIn("经验怎样成为可靠的技能", cp.title)
        self.assertEqual(cp.author, "Skill Self-Evolution Project Team")
        self.assertIn("9cb528b", cp.comments)


if __name__ == "__main__":
    unittest.main()
