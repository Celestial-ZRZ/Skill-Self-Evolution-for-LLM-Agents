#!/usr/bin/env python3
"""离线核验 S8 结项答辩 PPT 与答辩讲稿（国际学术风格 · 精简版 26 页，代码为图片）。"""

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
CODEFIG = S8 / "figures" / "code"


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
        self.assertEqual(len(self.slides), 26)
        self.assertAlmostEqual(self.prs.slide_width / self.prs.slide_height, 16 / 9, places=2)
        self.assertEqual(self.prs.slide_width, Emu(12192000))
        self.assertEqual(self.prs.slide_height, Emu(6858000))

    def test_every_slide_has_speaker_notes(self):
        for idx, note in enumerate(self.notes, 1):
            self.assertGreaterEqual(len(note.strip()), 15, f"slide {idx} notes too short")

    def test_page_numbers_and_title_style(self):
        for i, text in enumerate(self.texts, start=1):
            if i in (1, 26):                      # 封面与致谢不显示页码
                continue
            self.assertIn(f"{i:02d} / 26", text, f"slide {i} missing page number")

    def test_toc_has_four_chapters(self):
        toc = self.texts[1]
        for token in ("汇报目录", "01", "02", "03", "04",
                      "研究背景与科学问题", "系统设计与方法", "实验设计与结果", "讨论与结论"):
            self.assertIn(token, toc)
        self.assertIn("参考文献与附录", toc)       # 附录弱化为脚注，不占正式章节权重
        self.assertIn("P.23 – 25", toc)

    def test_slide_figures_and_tables(self):
        expected = {12: [CODEFIG / "01-skill-contract.png"],
                    15: [FIG / "success.png"],
                    17: [FIG / "steps.png"],
                    18: [FIG / "topk.png"]}
        for page, paths in expected.items():
            slide = self.slides[page - 1]
            pics = [s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]
            self.assertEqual(len(pics), len(paths), f"slide {page} picture count")
            for pic, path in zip(pics, paths):
                self.assertEqual(pic.image.blob, path.read_bytes(), f"slide {page} {path.name}")
                self.assertTrue(0 < pic.left < self.prs.slide_width)
                self.assertTrue(0 < pic.top < self.prs.slide_height)
                self.assertLessEqual(pic.left + pic.width, self.prs.slide_width)
                self.assertLessEqual(pic.top + pic.height, self.prs.slide_height)
        # P13：三张代码图（decide_gate / L1 / 原子发布）
        p13 = [s for s in self.slides[12].shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]
        self.assertEqual([p.image.blob for p in p13],
                         [(CODEFIG / n).read_bytes() for n in
                          ("02-decide-gate.png", "03-l1-evidence.png", "04-atomic-publish.png")])
        tables = [i + 1 for i, s in enumerate(self.slides)
                  if any(getattr(sh, "has_table", False) and sh.has_table for sh in s.shapes)]
        self.assertEqual(tables, [4, 14])          # 研究现状对比表、实验设计表

    def test_code_images_and_no_text_code_blocks(self):
        def has_font(slide, name):
            for sh in slide.shapes:
                if sh.has_text_frame:
                    for p in sh.text_frame.paragraphs:
                        for r in p.runs:
                            if r.font.name == name:
                                return True
            return False

        # 代码正文已改为图片：文本里只剩 P9 注入示例与 P24 版本号的等宽字体
        code_pages = [i + 1 for i, s in enumerate(self.slides) if has_font(s, "Consolas")]
        self.assertEqual(code_pages, [9, 24])
        # 第 11 页是三个实现模块；第 12/13 页为代码图片
        for token in ("模块一", "模块二", "模块三"):
            self.assertIn(token, self.texts[10])
        self.assertIn("核心代码 ①：Skill 契约与快照管理", self.texts[11])
        self.assertIn("代码 1", self.texts[11])
        self.assertIn("核心代码 ②：确定性裁决、事实核验与原子发布", self.texts[12])
        for token in ("代码 2", "代码 3", "代码 4", "decide_gate"):
            self.assertIn(token, self.texts[12])
        for gone in ("class Skill(BaseModel)", "def decide_gate", "action_not_admissible",
                     "PREPARE → COMMIT", "sha256(canonical_json)"):
            self.assertNotIn(gone, self.texts[11] + self.texts[12])
        # 附录不再有代码页
        self.assertNotIn("附录：核心代码节选", "\n".join(self.texts))

    def test_required_copy_and_numbers(self):
        # 01 封面（保留用户手动修订：汇报人蒋豪、第 2 组）
        cover = self.texts[0]
        for token in ("经验怎样成为可靠的技能？", "汇报人：蒋豪", "【第2组】",
                      "成员：【赵睿哲、蒋豪、李子珅】", "2026 年 12 月"):
            self.assertIn(token, cover)
        self.assertNotIn("Skill-Self-Evolution", cover)
        # 03 研究背景
        for token in ("任务轨迹", "经验条目", "写入前校验", "技能库"):
            self.assertIn(token, self.texts[2])
        # 04 研究现状
        for token in ("ReAct", "Reflexion", "ExpeL", "Voyager", "本工作",
                      "L0 / L1 / L2 三层证据门控", "不可变快照 + 原子发布", "未设置"):
            self.assertIn(token, self.texts[3])
        self.assertNotIn("\n无\n", self.texts[3])
        # 05 现有研究存在的问题（三个关键词）
        for token in ("经验可信性", "更新可控性", "版本可追溯性",
                      "核心需求：建立受控、可审计的 Skill 更新机制。"):
            self.assertIn(token, self.texts[4])
        self.assertNotIn("把个例写成通用规则", self.texts[4])
        # 06 核心科学问题
        for token in ("核心科学问题", "Q1", "Q2", "Q3", "经验可信吗？", "增益可测吗？"):
            self.assertIn(token, self.texts[5])
        # 07 目标与内容
        for token in ("研究目标", "研究内容", "执行闭环", "质量门控", "配对评估"):
            self.assertIn(token, self.texts[6])
        # 08 技术路线
        for token in ("单关执行", "跨关学习", "评估（只读）", "冻结快照"):
            self.assertIn(token, self.texts[7])
        # 09 版本化与注入示例
        for token in ("种子 v1", "v9", "v12", "InjectedContext", "When"):
            self.assertIn(token, self.texts[8])
        self.assertNotIn("SHA-256", self.texts[8])   # 细节在讲稿备注
        # 10 三层门控
        for token in ("L0", "L1", "L2", "3/5", "无必过维度失败", "接受", "退回修订一次", "保留当前库"):
            self.assertIn(token, self.texts[9])
        # 11 三个实现模块
        for token in ("关键实现：从经验提案到可信发布", "Skill 契约与快照管理",
                      "确定性门控裁决", "原子发布", "LLM 负责提出与评审"):
            self.assertIn(token, self.texts[10])
        # 14 实验设计
        for token in ("60 关", "C1", "C2", "冻结快照", "McNemar", "48 关"):
            self.assertIn(token, self.texts[13])
        # 15 结果一：口径修正为 +20.0pp（38/60 vs 26/60）
        for token in ("+20.0pp", "p=0.0075", "37 = 37", "p=1.000",
                      "配对 32 / 5 / 5 / 18",
                      "结论：外部技能库有效，但门控尚未带来稳定的总体成功率提升。"):
            self.assertIn(token, self.texts[14])
        self.assertNotIn("+18.3pp", self.texts[14])
        self.assertNotIn("第 8 关", self.texts[14])
        # 16 结果二（标题口径改为"改变审查与发布决策"）
        self.assertIn("结果二：证据门控改变提案的审查与发布决策", self.texts[15])
        for token in ("27 份", "3 份", "2 份修订后发布 · 1 份拒绝", "13 / 26"):
            self.assertIn(token, self.texts[15])
        self.assertNotIn("第 23 关", self.texts[15])
        self.assertNotIn("拦下", self.texts[15])
        # 17 结果三
        for token in ("12.22 → 10.30", "8.63 → 7.75", "185.4 → 165.0 万", "−20.5 万"):
            self.assertIn(token, self.texts[16])
        self.assertNotIn("第 9 步", self.texts[16])
        # 18 结果四
        for token in ("Top-k", "K=3", "0.03125", "train 来源", "与扩样池存在交叉",
                      "专项评估采用独立检索设置，结果尚不能确定普遍最优 K。"):
            self.assertIn(token, self.texts[17])
        self.assertNotIn("0.0625", self.texts[17])
        # 19 综合讨论（三个讨论 + 底部结论；阈值表述谨慎）
        for token in ("讨论一", "讨论二", "讨论三", "证据质量", "行为转化", "系统瓶颈",
                      "现有阈值仍存在优化空间，部分发布稿件未获得全部维度 PASS。",
                      "门控解决的是经验能否可信写入的问题"):
            self.assertIn(token, self.texts[18])
        self.assertNotIn("偏宽松", self.texts[18])
        self.assertNotIn("62.2%", self.texts[18])
        # 20 研究创新与主要贡献（三项）
        self.assertIn("研究创新与主要贡献", self.texts[19])
        for token in ("创新一", "创新二", "创新三", "三层证据质量门控",
                      "确定性裁决与可信发布", "分离技能增益与门控作用"):
            self.assertIn(token, self.texts[19])
        # 21 主要研究结论（三条）
        for token in ("结论一", "结论二", "结论三", "外部 Skill 库能够提升任务表现",
                      "20.0 个百分点", "27 份提案进入 L2", "0、−3、+1 关",
                      "让智能体不仅能够积累经验，更能够判断经验是否值得被记住。"):
            self.assertIn(token, self.texts[20])
        self.assertNotIn("18.3 个百分点", self.texts[20])
        # 22 不足与未来展望（左右两栏）
        for token in ("研究局限", "未来工作", "139.3 万", "单一模型", "联合优化检索策略与执行规划"):
            self.assertIn(token, self.texts[21])
        self.assertNotIn("−10.3 至 +10.3", self.texts[21])
        # 23 参考文献
        for token in ("参考文献", "[1]", "ALFWorld", "Voyager"):
            self.assertIn(token, self.texts[22])
        # 24 附录（保留用户手动修订：去掉归档数据、统筹）
        for token in ("实现边界、依赖版本与团队分工", "TASK 006 · In Progress",
                      "赵睿哲、蒋豪、李子珅", "仓库现有阶段分工记录 · 统筹：赵睿哲",
                      "蒋豪（制作）"):
            self.assertIn(token, self.texts[23])
        self.assertNotIn("归档数据", self.texts[23])
        self.assertNotIn("9cb528b", self.texts[23])
        # 25 附录：扩样实验与补充统计（备用）
        for token in ("附录：扩样实验与补充统计", "扩样两轮", "74 次", "62.2%",
                      "29% → 58%", "23/3/15/19", "−10.3 至 +10.3", "0.0625",
                      "139.3 万", "take plate 3 from diningtable 1", "missing_evidence"):
            self.assertIn(token, self.texts[24])
        # 26 致谢（保留用户手动修订：去掉数据版本与仓库名）
        for token in ("谢谢聆听", "敬请各位老师批评指正", "2 / 赵睿哲、蒋豪、李子珅"):
            self.assertIn(token, self.texts[25])
        self.assertNotIn("数据版本 9cb528b", self.texts[25])
        self.assertNotIn("Skill-Self-Evolution", self.texts[25])
        # 已删除的旧页面
        for gone in ("优势与改进", "常见追问速查", "离线演示 A", "离线演示 B"):
            self.assertNotIn(gone, "\n".join(self.texts))

    def test_notes_hold_the_details_moved_from_slides(self):
        # P9 讲稿：When/Do 注入与 L0 校验的准确表述
        self.assertIn("不直接写入具体实例命令", self.notes[8])
        self.assertIn("SHA-256", self.notes[8])
        # P15 讲稿：口径解释（20.0pp 与配对四格），第 8 关案例简化
        self.assertIn("20.0 个百分点", self.notes[14])
        self.assertIn("共同成功 23", self.notes[14])
        self.assertIn("第 8 关", self.notes[14])
        self.assertIn("9 步", self.notes[14])
        self.assertNotIn("take plate 3 from diningtable 1", self.notes[14])
        self.assertIn("18.3 个百分点", self.notes[14])
        # P16 讲稿：保留第 23 关案例，日志行号移入附录
        self.assertIn("第 23 关", self.notes[15])
        self.assertNotIn("第 86、88 行", self.notes[15])
        self.assertNotIn("missing_evidence", self.notes[15])
        # P17 讲稿：共同成功 32 关的口径与墙钟耗时
        self.assertIn("115 步", self.notes[16])
        self.assertIn("墙钟耗时", self.notes[16])
        self.assertIn("第 9 步", self.notes[16])
        # P18 讲稿：Top-k 主比较与房间级检验
        for term in ("任务级", "0.03125", "房间", "0.0625"):
            self.assertIn(term, self.notes[17])
        # P19 讲稿：阈值表述谨慎、扩样数据不再展开
        self.assertIn("优化空间", self.notes[18])
        self.assertIn("不能直接", self.notes[18])
        self.assertIn("错误发布", self.notes[18])
        self.assertNotIn("62.2%", self.notes[18])
        self.assertNotIn("29%", self.notes[18])
        # P22 讲稿：成本细节
        for term in ("92.9 万", "118.9 万", "复用次数"):
            self.assertIn(term, self.notes[21])
        # P25 附录讲稿：扩样数据、第 8/23 关追溯信息
        for term in ("take plate 3 from diningtable 1", "missing_evidence",
                     "第 86、88 行", "62.2%", "29%", "0.0625"):
            self.assertIn(term, self.notes[24])
        # P12/P13 代码页讲稿
        self.assertIn("extra=forbid", self.notes[11])
        self.assertIn("decide_gate", self.notes[12])
        self.assertNotIn("同分下更快更省", self.all_text)

    def test_timing_is_consistent(self):
        # 逐页备注用时合计应为 13 分钟（780 秒），与讲稿表一致
        seconds = 0
        for note in self.notes:
            m = re.search(r"【建议用时】约 (\d+) 秒", note)
            if m:
                seconds += int(m.group(1))
            else:
                self.assertIn("【备用页，不计入讲解时间】", note)
        self.assertEqual(seconds, 780)
        md = NOTES.read_text(encoding="utf-8")
        self.assertIn("正式讲解约 13 分钟", md)
        self.assertIn("12–14 分钟", md)
        self.assertIn("共 26 页", md)
        self.assertEqual(len(re.findall(r"【备用页，不计入讲解时间】", md)), 3)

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
        # 当前 26 页逐页章节 + 1 个结构时序说明
        self.assertEqual(len(headings), 27)
        self.assertIn("## 汇报结构与时序建议", text)
        self.assertIn("## 12 核心代码 ①：Skill 契约与快照管理", text)
        self.assertIn("## 13 核心代码 ②：确定性裁决、事实核验与原子发布", text)
        self.assertIn("## 19 综合讨论：门控有效性与作用边界", text)
        self.assertIn("## 24 附录：实现边界、依赖版本与团队分工", text)
        self.assertIn("## 25 附录：扩样实验与补充统计", text)
        self.assertIn("## 26 致谢", text)
        self.assertIn("## 23 参考文献", text)
        self.assertNotIn("附录：核心代码节选", text)
        self.assertNotIn("优势与改进", text)
        self.assertNotIn("附加轮实验", text)
        self.assertNotIn("B1 常见追问速查", text)
        self.assertNotIn("B2 离线演示 A", text)
        self.assertNotIn("B3 离线演示 B", text)
        self.assertLess(text.index("## 22 不足与未来展望"), text.index("## 23 参考文献"))
        self.assertLess(text.index("## 23 参考文献"), text.index("## 24 附录"))
        self.assertLess(text.index("## 24 附录"), text.index("## 25 附录"))
        self.assertLess(text.index("## 25 附录"), text.index("## 26 致谢"))

    def test_metadata(self):
        cp = self.prs.core_properties
        self.assertIn("经验怎样成为可靠的技能", cp.title)
        self.assertEqual(cp.author, "Skill Self-Evolution Project Team")
        self.assertIn("9cb528b", cp.comments)


if __name__ == "__main__":
    unittest.main()
