#!/usr/bin/env python3
"""离线核验 S8 结项答辩 PPT 与答辩讲稿。"""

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
TEMPLATE = S8 / "assets" / "nju-template.pptx"

# 正文 18 页（普通内容版式）的小节名，按出现顺序
CONTENT_SECTIONS = [
    "研究问题", "系统设计", "系统设计", "系统设计", "系统设计",
    "核心代码", "核心代码", "实验验证", "实验结果", "结果分析",
    "案例分析", "执行效率", "Token 成本", "检索实验", "总结",
    "局限", "附录", "附录",
]
CONTENT_INDEXES = [3, 5, 6, 7, 8, 9, 10, 12, 13, 14, 15, 16, 17, 18, 20, 21, 22, 23]
DIVIDER_INDEXES = [2, 4, 11, 19]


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


def placeholder_map(slide):
    out = {}
    for ph in slide.placeholders:
        out[ph.placeholder_format.idx] = ph.text_frame.text.strip()
    return out


def header_placeholders(slide):
    """普通内容版式的两个页眉占位符：页码与小节名。"""
    hp = placeholder_map(slide)
    return {"num": hp.get(12, ""), "section": hp.get(13, "")}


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
        self.assertEqual(len(self.slides), 25)
        self.assertAlmostEqual(self.prs.slide_width / self.prs.slide_height, 16 / 9, places=2)
        self.assertEqual(self.prs.slide_width, Emu(12192000))
        self.assertEqual(self.prs.slide_height, Emu(6858000))

    def test_uses_nju_template_layouts(self):
        self.assertTrue(TEMPLATE.exists())
        names = [s.slide_layout.name for s in self.slides]
        self.assertEqual(names[0], "封面")
        self.assertEqual(names[1], "目录")
        self.assertEqual(names[-1], "结束页")
        for idx in DIVIDER_INDEXES:
            self.assertEqual(names[idx], "1_节标题", f"slide {idx + 1}")
        for idx in CONTENT_INDEXES:
            self.assertEqual(names[idx], "普通内容", f"slide {idx + 1}")

    def test_toc_and_section_dividers(self):
        for token in ("01", "02", "03", "04", "问题提出", "系统设计", "实验验证", "结论与边界"):
            self.assertIn(token, self.texts[1])
        expected = [
            ("01", "问题提出", "PROBLEM STATEMENT"),
            ("02", "系统设计", "SYSTEM DESIGN"),
            ("03", "实验验证", "EXPERIMENTS"),
            ("04", "结论与边界", "CONCLUSION"),
        ]
        for idx, (num, title, en) in zip(DIVIDER_INDEXES, expected):
            with self.subTest(slide=idx + 1):
                ph = placeholder_map(self.slides[idx])
                self.assertEqual(ph.get(10), num)
                self.assertEqual(ph.get(11), title)
                self.assertEqual(ph.get(12), en)

    def test_section_header_numbering(self):
        for num, (idx, section) in enumerate(zip(CONTENT_INDEXES, CONTENT_SECTIONS), start=1):
            with self.subTest(slide=idx + 1):
                hp = header_placeholders(self.slides[idx])
                self.assertEqual(hp["num"], str(num))
                self.assertEqual(hp["section"], section)

    def test_every_slide_has_speaker_notes(self):
        for idx, note in enumerate(self.notes, 1):
            self.assertGreaterEqual(len(note.strip()), 18, f"slide {idx} notes too short")

    def test_slide_figures_match_sources(self):
        expected = {
            14: "success.png",
            17: "steps.png",
            19: "topk.png",
        }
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
        # 版本不要千篇一律：不同页应使用不同元素组合
        def pics(i):
            return [s for s in self.slides[i].shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]

        def tables(i):
            return [s for s in self.slides[i].shapes if getattr(s, "has_table", False) and s.has_table]

        self.assertEqual(sum(1 for i in range(len(self.slides)) if pics(i)), 3)
        self.assertEqual(len(tables(12)), 1)             # 13 实验设计：表格页
        self.assertEqual(len(pics(13)), 1)               # 14 总体结果：左图 + 右解读栏
        self.assertIn("63.3%", self.texts[13])
        self.assertNotIn("Table", "".join(str(s.shape_type) for s in self.slides[13].shapes))
        self.assertEqual(len(tables(13)), 0)
        self.assertIn("Top-k", self.texts[18])           # 19 图 + 底部结论条
        self.assertIn("0.03125", self.texts[18])
        self.assertGreaterEqual(len(self.slides[13].shapes), 8)
        for idx in (9, 10):                               # 两页核心代码：代码字体
            fonts = set()
            for sh in self.slides[idx].shapes:
                if sh.has_text_frame:
                    for p in sh.text_frame.paragraphs:
                        for r in p.runs:
                            if r.font.name:
                                fonts.add(r.font.name)
            self.assertIn("Consolas", fonts)

    def test_required_copy_and_team_info(self):
        # 封面（用户已补组号与成员）
        self.assertIn("经验怎样成为可靠的技能？", self.texts[0])
        self.assertIn("组号：【2】", self.texts[0])
        self.assertIn("成员：【赵睿哲、蒋豪、李子珅】", self.texts[0])
        # 问题提出（04 页）压缩为一页
        self.assertIn("put a clean soapbar in toilet.", self.texts[3])
        self.assertIn("move soapbar 1 to toilet 1", self.texts[3])
        self.assertIn("won = false", self.texts[3])
        self.assertIn("won = true", self.texts[3])
        # 系统设计
        self.assertIn("单关执行", self.texts[5])
        self.assertIn("跨关学习", self.texts[5])
        self.assertIn("测试只读", self.texts[5])
        self.assertIn("v9", self.texts[6])
        self.assertIn("v12", self.texts[6])
        for layer in ("L0", "L1", "L2", "3/5"):
            self.assertIn(layer, self.texts[7])
        for token in ("27 份", "3 份", "13 / 26", "第 23 关"):
            self.assertIn(token, self.texts[8])
        # 核心代码两页（10 契约与检索、11 决策表与原子提交）
        for token in ("核心代码 ①", "forbid", "digest", "render_context", "When"):
            self.assertIn(token, self.texts[9])
        for token in ("核心代码 ②", "decide_gate", "REQUEST_REVISION", "no_win",
                      "prepare", "commit"):
            self.assertIn(token, self.texts[10])
        # 实验验证
        for token in ("60 关", "C1", "C2", "冻结快照"):
            self.assertIn(token, self.texts[12])
        for token in ("63.3%", "37 = 37", "p=0.0075"):
            self.assertIn(token, self.texts[13])
        # 质量门控的作用边界与改进空间（15 页）
        for token in ("质量门控的作用边界与改进空间", "62.2%", "±10.3pp", "deepseek-flash",
                      "63.3%", "29% → 58%"):
            self.assertIn(token, self.texts[14])
        # 案例 / 效率 / 首评 / Top-k
        for token in ("第 8 关", "9 步", "20 步", "冷却", "第 9 步"):
            self.assertIn(token, self.texts[15])
        self.assertIn("1.92 步", self.texts[16])
        for token in ("20.5 万", "0.88", "185.4", "165.0"):
            self.assertIn(token, self.texts[17])
        # 优势总结、局限与结尾
        for token in ("净增 12 关", "3 份退修", "K=3 · 41/60"):
            self.assertIn(token, self.texts[20])
        for token in ("不足与局限", "0、−3、+1 关", "139.3 万", "−10.3 至 +10.3", "打平不等于等效"):
            self.assertIn(token, self.texts[21])
        self.assertNotIn("不足与局限（简要）", self.texts[21])
        # 页序：正文 01–22 → B4 → B5 → 结尾页
        self.assertIn("实现边界、依赖版本与团队分工", self.texts[22])
        self.assertIn("主要参考文献与开源引用", self.texts[23])
        self.assertIn("谢谢聆听", self.texts[24])
        self.assertIn("2 / 赵睿哲、蒋豪、李子珅", self.texts[24])
        self.assertIn("9cb528b", self.texts[24])
        # 保留的备份页与讲稿
        self.assertIn("TASK 006 · In Progress", self.texts[22])
        self.assertIn("赵睿哲、蒋豪、李子珅", self.texts[22])
        self.assertIn("仓库现有阶段分工记录", self.texts[22])
        self.assertNotIn("仓库现有阶段分工记录（组号：【待确认】", self.texts[22])
        self.assertNotIn("上游能力与团队实现分离", self.texts[22])
        self.assertNotIn("最终名单待团队确认", self.texts[22])
        self.assertNotIn("学号与最终分工待确认", self.texts[22])
        self.assertNotIn("常见追问速查", self.all_text)
        self.assertNotIn("离线演示 A", self.all_text)
        self.assertNotIn("离线演示 B", self.all_text)
        self.assertIn("missing_evidence", self.notes[8])
        self.assertIn("第 86、88 行", self.notes[8])
        self.assertIn("take plate 3 from diningtable 1", self.notes[15])
        self.assertIn("−10.3 到 +10.3", self.notes[21])

    def test_review_caveats_and_roles(self):
        self.assertIn("各成功 37/60", self.texts[17])
        self.assertIn("32 个共同成功关", self.texts[17])
        self.assertIn("不代表墙钟耗时", self.texts[17])
        self.assertNotIn("同分下更快更省", self.all_text)
        for idx in (18, 20):
            for term in ("任务级", "0.03125", "房间", "0.0625"):
                self.assertIn(term, self.notes[idx])
        self.assertIn("TASK 006 统筹：赵睿哲", self.texts[22])
        self.assertIn("蒋豪（制作）", self.texts[22])

    def test_no_source_codes_or_stage_chips(self):
        # 去来源化：页面正文不再出现归档代号与阶段角标小字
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
        # 当前 25 页逐页章节 + 1 个结构时序说明
        self.assertEqual(len(headings), 26)
        self.assertIn("## 汇报结构与时序建议", text)
        self.assertIn("## 15 质量门控的作用边界与改进空间", text)
        self.assertNotIn("附加轮实验", text)
        self.assertIn("## 25 结尾：谢谢聆听", text)
        self.assertIn("## B4 实现边界、依赖版本与团队分工", text)
        self.assertIn("## B5 主要参考文献与开源引用", text)
        self.assertNotIn("B1 常见追问速查", text)
        self.assertNotIn("B2 离线演示 A", text)
        self.assertNotIn("B3 离线演示 B", text)
        self.assertIn("12–14 分钟", text)
        # 页面顺序：正文 → B4 → B5 → 结尾
        self.assertLess(text.index("## 22 不足与局限"), text.index("## B4 "))
        self.assertLess(text.index("## B4 "), text.index("## B5 "))
        self.assertLess(text.index("## B5 "), text.index("## 25 结尾"))

    def test_metadata(self):
        cp = self.prs.core_properties
        self.assertIn("经验怎样成为可靠的技能", cp.title)
        self.assertEqual(cp.author, "Skill Self-Evolution Project Team")
        self.assertIn("9cb528b", cp.comments)


if __name__ == "__main__":
    unittest.main()
