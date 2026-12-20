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

# S6 模块独立依赖表；不把 S6 service 需要的 llm/environment 放宽到 S5 表。
S6_ALLOWED = {
    "api_budget": {"contracts", "evolution", "evolution_store", "llm"},
    "evolution": {"contracts", "skill"},
    "evolution_store": {"contracts", "evolution", "skill", "skill_store"},
    "dynamic_skill": {"contracts", "evolution", "experience", "retrieval", "skill"},
    "evolution_loop": {
        "agent", "api_budget", "contracts", "dynamic_skill", "environment", "evolution",
        "evolution_store", "experience", "experience_store", "llm", "retrieval", "runlog", "skill",
    },
}

# 可选真实 API 校准工具；service 级，不进入 S5/S6 公共模块契约。
TOOL_ALLOWED = {
    "gate_calibration": {
        "contracts", "evolution", "evolution_loop", "experience", "llm", "skill",
    },
}

# S7 实验模块依赖表。
S7_ALLOWED = {
    "taskpool": {"contracts"},
    "execution_guidance": {"contracts", "environment"},
}

# S4 既有实现模块；不在 S5/S6 依赖表中，但必须被显式分类。
S4_MODULES = {"agent", "alfworld_env", "baseline", "contracts", "environment", "llm", "runlog"}

# S7 运行时/编排模块：像 baseline 一样合法接触 alfworld_env / llm / runlog，
# 不入 docs/modules 契约体系，但必须被显式分类。
S7_RUNTIME_MODULES = {"alfworld_pool", "experiment", "experiment_runtime", "experiment_retry"}

# S5 之外、S5 不允许触碰的实现模块。
FORBIDDEN = {"alfworld_env", "baseline", "environment", "llm", "runlog_internal"}

# S6 service 可以合法调用 llm/environment 协议；仍不得在导入期依赖具体环境实现。
FORBIDDEN_BY_MODULE = {
    "execution_guidance": {"alfworld_env", "alfworld_pool", "baseline", "runlog_internal"},
    "api_budget": {"alfworld_env", "baseline", "environment", "runlog_internal"},
    "evolution_loop": {"alfworld_env", "baseline", "runlog_internal"},
    "gate_calibration": {"alfworld_env", "baseline", "runlog_internal"},
}

ALL_TABLES = {**ALLOWED, **S6_ALLOWED, **TOOL_ALLOWED, **S7_ALLOWED}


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
    def test_every_module_is_classified(self):
        modules = {path.stem for path in SRC.glob("*.py") if path.name != "__init__.py"}
        self.assertEqual(modules - S4_MODULES - S7_RUNTIME_MODULES - set(ALL_TABLES), set())

    def test_no_unauthorized_imports(self):
        for module, allowed in ALL_TABLES.items():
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
        for module in ("experience", "skill", "evolution"):
            imported, _, _ = imports_of(SRC / f"{module}.py")
            with self.subTest(module=module):
                self.assertEqual(
                    imported & {
                        "experience_store", "skill_store", "retrieval", "static_skill", "evidence",
                        "evolution_store", "dynamic_skill", "evolution_loop",
                    },
                    set(),
                )

    def test_no_private_symbols_cross_modules(self):
        for module in ALL_TABLES:
            _, private, _ = imports_of(SRC / f"{module}.py")
            with self.subTest(module=module):
                self.assertEqual(private, set(), f"{module}.py 导入了私有名字 {sorted(private)}")

    def test_new_modules_do_not_import_environment_implementations(self):
        for module in ALL_TABLES:
            imported, _, _ = imports_of(SRC / f"{module}.py")
            forbidden = FORBIDDEN_BY_MODULE.get(module, FORBIDDEN)
            with self.subTest(module=module):
                self.assertEqual(imported & forbidden, set())

    def test_gate_analysis_has_no_live_runtime_dependency(self):
        for name in ("analyze_s7_course.py", "analyze_s7_history.py", "analyze_s7_expansion.py"):
            with self.subTest(script=name):
                path = SRC.parents[1] / "scripts" / name
                tree = ast.parse(path.read_text(encoding="utf-8"))
                modules = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
                modules.update(alias.name for node in ast.walk(tree) if isinstance(node, ast.Import)
                               for alias in node.names)
                self.assertEqual(modules - {"__future__", "argparse", "collections", "datetime", "decimal",
                                            "hashlib", "json", "math", "pathlib", "random", "re", "statistics"}, set())

    def test_expansion_preparation_only_reaches_public_environment_facade(self):
        path = SRC.parents[1] / "scripts" / "prepare_s7_expansion.py"
        imports, private, _ = imports_of(path)
        self.assertEqual(imports, {"alfworld_pool"})
        self.assertEqual(private, set())
        tree = ast.parse(path.read_text(encoding="utf-8"))
        modules = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        modules.update(alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names)
        self.assertEqual(modules - {"__future__", "argparse", "collections", "csv", "hashlib", "io", "json",
                                    "pathlib", "yaml", "skillevo.alfworld_pool"}, set())

    def test_alfworld_is_only_a_lazy_runtime_dependency(self):
        """任何新模块都不应在导入期依赖 alfworld/ALFWorld 适配器。"""
        for module in ALL_TABLES:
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
