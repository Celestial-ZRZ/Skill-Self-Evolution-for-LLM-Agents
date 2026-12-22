"""模块公开面契约测试：``__all__`` 与 ``docs/modules/*.md`` 接口表双向一致。"""

from __future__ import annotations

import ast
import importlib
import re
import unittest
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs" / "modules"
INDEX = DOCS / "README.md"

ROW = re.compile(r"^\|\s*`(?P<module>[a-z0-9_.]+)`\s*\|\s*\[(?P<doc>[^\]]+)\]")
SECTION = re.compile(r"^##\s+\d+\.\s*(职责|数据结构|接口|最小可运行示例)\s*$", re.MULTILINE)
TABLE_ROW = re.compile(r"^\|\s*`(?P<name>[^`]+)`\s*\|", re.MULTILINE)
S8_TOOLS = frozenset({"collect", "charts", "paper_figures", "build_slides"})
S8_PREFIX = "reports.s8.tools."


def s8_source(name):
    path = DOCS.parents[1].joinpath("reports", "s8", "tools", name + ".py")
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def public_names(module_name):
    if not module_name.startswith(S8_PREFIX):
        return getattr(importlib.import_module(module_name), "__all__", None)
    # 论文/PPT 依赖是可选项，基础回归不要求安装制图依赖。
    source = s8_source(module_name.removeprefix(S8_PREFIX))
    declarations = [node.value for node in source.body if isinstance(node, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets)]
    if len(declarations) != 1:
        return None
    return ast.literal_eval(declarations[0])


def module_docs() -> dict[str, Path]:
    mapping: dict[str, Path] = {}
    for line in INDEX.read_text(encoding="utf-8").splitlines():
        match = ROW.match(line)
        if match:
            mapping[match.group("module")] = DOCS / match.group("doc")
    return mapping


class ModuleContractTests(unittest.TestCase):
    def test_index_lists_every_new_module(self):
        self.assertEqual(
            set(module_docs()),
            {
                "skillevo.experience",
                "skillevo.skill",
                "skillevo.experience_store",
                "skillevo.skill_store",
                "skillevo.retrieval",
                "skillevo.static_skill",
                "skillevo.evidence",
                "skillevo.evolution",
                "skillevo.evolution_store",
                "skillevo.dynamic_skill",
                "skillevo.evolution_loop",
                "skillevo.api_budget",
                "scripts.analyze_s7_topk",
                "skillevo.taskpool",
                "scripts.analyze_s7_course",
                "scripts.analyze_s7_history",
                "scripts.analyze_s7_expansion",
                "scripts.prepare_s7_expansion",
            } | {S8_PREFIX + name for name in S8_TOOLS},
        )

    def test_every_module_document_has_four_sections(self):
        for module, path in module_docs().items():
            with self.subTest(module=module):
                self.assertTrue(path.exists(), f"缺少文档 {path}")
                sections = SECTION.findall(path.read_text(encoding="utf-8"))
                self.assertEqual(
                    set(sections),
                    {"职责", "数据结构", "接口", "最小可运行示例"},
                    f"{path.name} 四段不完整",
                )

    def test_dunder_all_matches_interface_table(self):
        for module_name, path in module_docs().items():
            with self.subTest(module=module_name):
                exported = public_names(module_name)
                self.assertIsNotNone(exported, f"{module_name} 未声明 __all__")
                self.assertEqual(len(exported), len(set(exported)), f"{module_name} 的 __all__ 有重复")

                text = path.read_text(encoding="utf-8")
                section = text.split("## 3. 接口", 1)
                self.assertEqual(len(section), 2, f"{path.name} 缺少接口段")
                table = section[1].split("## 4.", 1)[0]
                documented = set()
                for name in TABLE_ROW.findall(table):
                    documented.add(name.split(".", 1)[0] if "." in name else name)

                self.assertEqual(
                    documented,
                    set(exported),
                    f"{module_name}: 文档接口表与 __all__ 不一致；"
                    f"仅在文档={sorted(documented - set(exported))}，仅在 __all__={sorted(set(exported) - documented)}",
                )

    def test_s8_tools_only_import_public_downstream_names(self):
        allowed = {"charts": {"collect"}, "paper_figures": {"collect"},
                   "collect": set(), "build_slides": set()}
        for name in S8_TOOLS:
            for node in ast.walk(s8_source(name)):
                if isinstance(node, ast.ImportFrom) and node.module in S8_TOOLS:
                    self.assertIn(node.module, allowed[name], f"{name} → {node.module}")
                    self.assertLessEqual({alias.name for alias in node.names},
                                         set(public_names(S8_PREFIX + node.module)))
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotIn(alias.name.removeprefix(S8_PREFIX), S8_TOOLS,
                                         f"{name} 必须显式导入下层公开名字")
                elif isinstance(node, ast.ImportFrom) and (node.level or (node.module or "").startswith(S8_PREFIX)):
                    self.fail(f"{name} 不得绕过已声明的下层导入边界")

    def test_no_private_names_exported(self):
        for module_name in module_docs():
            private = [name for name in public_names(module_name) if name.startswith("_")]
            self.assertEqual(private, [], f"{module_name} 暴露了私有名字 {private}")


if __name__ == "__main__":
    unittest.main()
