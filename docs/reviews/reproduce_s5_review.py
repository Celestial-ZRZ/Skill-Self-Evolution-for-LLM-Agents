"""运行 S5 审查 R1–R8 的正式回归断言；从仓库根目录在项目容器内运行。

仅使用临时合成数据和 Mock，不调用 API、不改原始日志/快照。
任一场景失败或跳过则返回非零；通过不代表负责人已验收 S5。
最初的缺陷观测脚本保留在 Git 提交 d1e0e1d 中。
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

# 直接执行文档脚本时，也能加载仓库测试和 src 包。
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

REGRESSIONS = {
    "R1": "tests.test_s5_evidence.SummaryTests.test_orphan_test_experience_cannot_be_hidden_in_train_summary",
    "R2": "tests.test_s5_evidence.ExportTests.test_nonempty_output_is_preserved_when_optional_inputs_disappear",
    "R3": "tests.test_s5_experience.ExperienceStoreTests.test_append_after_missing_final_newline_preserves_records",
    "R4": "tests.test_s5_cli.StaticSkillCLITests.test_s5_budget_and_experiment_override_legacy_task_config",
    "R5": "tests.test_s5_retrieval.RenderContextTests.test_same_id_with_different_version_or_content_is_rejected",
    "R6": "tests.test_s5_skill_store.SkillStoreTests.test_manifest_requires_exact_version_set",
    "R7": "tests.test_s5_evidence.SummaryTests.test_duplicate_run_ids_are_rejected_even_if_content_differs",
    "R8": "tests.test_s5_cli.StaticSkillCLITests.test_model_environment_and_cleanup_errors_return_nonzero_with_logs",
}


def main() -> int:
    results = {}
    for finding, test_name in REGRESSIONS.items():
        suite = unittest.defaultTestLoader.loadTestsFromName(test_name)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        results[finding] = {
            "test": test_name,
            "passed": result.wasSuccessful() and result.testsRun == 1 and not result.skipped,
            "tests_run": result.testsRun,
            "failures": len(result.failures),
            "errors": len(result.errors),
            "skipped": len(result.skipped),
        }
    report = json.dumps(results, ensure_ascii=False, indent=2) + "\n"
    destination = ROOT / "artifacts/s5-review/fixed-probes.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(report, encoding="utf-8")
    print(report, end="")
    return 0 if all(item["passed"] for item in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
