"""依赖方向测试：core ← infra ← domains ← service，禁止反向依赖与私有穿透。"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "skillevo"

# 每个模块允许依赖的 skillevo 模块（自身除外）；未列出的依赖视为越界。
ALLOWED = {
    "experience": {"contracts"},
    "skill": set(),
    "experience_store": {"contracts", "experience"},
    "skill_store": {"contracts", "skill"},
    "retrieval": {"contracts", "skill"},
    "static_skill": {"agent", "contracts", "retrieval", "runlog", "skill", "skill_store"},
    "evidence": {"contracts", "experience", "experience_store", "runlog", "skill", "skill_store"},
}

# S5 之外、S5 不允许触碰的实现模块。
FORBIDDEN = {"alfworld_env", "baseline", "environment", "llm", "runlog_internal"}


def imports_of(path: Path) -> tuple[set[str], set[str], list[ast.stmt]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    module_level: set[str] = set()
    private: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("skillevo."):
                    parts = alias.name.split(".")
                    module_level.add(parts[1])
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                continue
            if node.module and node.module.startswith("skillevo."):
                parts = node.module.split(".")
                module_level.add(parts[1])
            for alias in node.names:
                if alias.name.startswith("_"):
                    private.add(alias.name)
    return module_level, private, tree.body


class DependencyDirectionTests(unittest.TestCase):
    def test_no_unauthorized_imports(self):
        for module, allowed in ALLOWED.items():
            path = SRC / f"{module}.py"
            imported, _, _ = imports_of(path)
            imported.discard(module)
            with self.subTest(module=module):
                self.assertEqual(
                    imported - allowed,
                    set(),
                    f"{module}.py 依赖了未授权模块：{sorted(imported - allowed)}",
                )

    def test_core_does_not_import_infra_or_upper_layers(self):
        for module in ("experience", "skill"):
            imported, _, _ = imports_of(SRC / f"{module}.py")
            with self.subTest(module=module):
                self.assertEqual(
                    imported & {"experience_store", "skill_store", "retrieval", "static_skill", "evidence"},
                    set(),
                )

    def test_no_private_symbols_cross_modules(self):
        for module in ALLOWED:
            _, private, _ = imports_of(SRC / f"{module}.py")
            with self.subTest(module=module):
                self.assertEqual(private, set(), f"{module}.py 导入了私有名字 {sorted(private)}")

    def test_new_modules_do_not_import_environment_implementations(self):
        for module in ALLOWED:
            imported, _, _ = imports_of(SRC / f"{module}.py")
            with self.subTest(module=module):
                self.assertEqual(imported & FORBIDDEN, set())

    def test_alfworld_is_only_a_lazy_runtime_dependency(self):
        """任何新模块都不应在导入期依赖 alfworld/ALFWorld 适配器。"""
        for module in ALLOWED:
            path = SRC / f"{module}.py"
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            top_level = {
                alias.name.split(".")[0]
                for node in tree.body
                if isinstance(node, ast.Import)
                for alias in node.names
            } | {
                (node.module or "").split(".")[0]
                for node in tree.body
                if isinstance(node, ast.ImportFrom) and not node.level
            }
            with self.subTest(module=module):
                self.assertNotIn("alfworld", top_level, f"{module}.py 在导入期依赖 alfworld")


if __name__ == "__main__":
    unittest.main()
