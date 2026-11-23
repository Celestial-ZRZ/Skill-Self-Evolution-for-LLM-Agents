"""S6 可选真实 API 门控校准工具的离线测试；不调用真实 API。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import yaml

from skillevo.contracts import GenerationParameters, ModelDescription
from skillevo.evolution_loop import run_l1, validate_l0
from skillevo.gate_calibration import (
    CalibrationSettings,
    build_case_input,
    load_calibration_settings,
    run_calibration,
)
from skillevo.llm import Completion

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_CONFIG = REPO_ROOT / "configs" / "s6-gate-calibration.example.yaml"


def all_pass_l2() -> str:
    dimension = {
        "status": "PASS", "issues": [], "sources": ["calibration"],
        "repairable": False, "suggestion": None,
    }
    return json.dumps({
        "d1": dimension, "d2": dimension, "d3": dimension, "d4": dimension, "d5": dimension,
    })


class ScriptedReviewer:
    description = ModelDescription(
        provider="test", model_id="test-reviewer", parameters=GenerationParameters(),
    )

    def __init__(self):
        self.calls = 0

    def complete(self, messages):
        self.calls += 1
        return Completion(content=all_pass_l2(), model_id="test-reviewer", finish_reason="stop")


class DummyGenerator:
    description = ModelDescription(
        provider="test", model_id="test-generator", parameters=GenerationParameters(),
    )

    def complete(self, messages):
        raise AssertionError("固定案例不应调用 Generator")


class SettingsTests(unittest.TestCase):
    def test_example_config_loads(self):
        settings = load_calibration_settings(EXAMPLE_CONFIG)
        self.assertEqual(settings.cases, ("G01", "G02", "G03", "G04", "G07"))
        self.assertEqual(settings.generator.model_id, "deepseek-flash")
        self.assertEqual(settings.reviewer.prompt_version, "s6-review-v1")
        self.assertEqual(settings.budget.max_requests, 12)
        self.assertEqual(settings.budget.max_requests_per_case, 4)
        self.assertEqual(settings.output_dir, Path("logs/s6-gate-calibration"))

    def test_unknown_field_is_rejected(self):
        payload = yaml.safe_load(EXAMPLE_CONFIG.read_text(encoding="utf-8"))
        payload["typo_key"] = 1
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text(yaml.safe_dump(payload), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_calibration_settings(path)

    def test_unknown_case_is_rejected(self):
        payload = yaml.safe_load(EXAMPLE_CONFIG.read_text(encoding="utf-8"))
        payload["cases"] = ["G99"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad-case.yaml"
            path.write_text(yaml.safe_dump(payload), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_calibration_settings(path)


class FixtureTests(unittest.TestCase):
    def test_g01_l1_contradicts_success_claim(self):
        case = build_case_input("G01", session_id="s6-gate-calibration")
        self.assertIsNotNone(case.proposal)
        checks = run_l1(
            case.proposal, snapshot=case.snapshot,
            experiences=case.experiences, runs=case.runs,
        )
        self.assertEqual([check.status for check in checks], ["CONTRADICTED"])

    def test_g04_l0_blocks_single_instance(self):
        case = build_case_input("G04", session_id="s6-gate-calibration")
        result = validate_l0(
            case.proposal, session_id="s6-gate-calibration",
            current_experience_id=case.experiences[0].experience_id,
            snapshot=case.snapshot, experiences=case.experiences, runs=case.runs,
        )
        self.assertFalse(result.passed)
        self.assertIn("RETIRE_SOURCE_COUNT", {issue.code for issue in result.issues})


class DryRunTests(unittest.TestCase):
    def _settings(self, tmp: str, *, cases=None) -> CalibrationSettings:
        settings = load_calibration_settings(EXAMPLE_CONFIG)
        updates = {"output_dir": Path(tmp)}
        if cases is not None:
            updates["cases"] = cases
        return settings.model_copy(update=updates)

    def test_default_pilot_matches_allowed_decisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run_calibration(self._settings(tmp), dry_run=True)
            self.assertTrue(report.dry_run)
            self.assertEqual(report.requests, 4)
            self.assertEqual(report.matched, 5)
            self.assertEqual(report.mismatched, 0)
            self.assertEqual(report.technical_errors, 0)
            by_id = {result.case_id: result for result in report.results}
            self.assertEqual(by_id["G01"].decision, "REQUEST_REVISION")
            self.assertEqual(by_id["G01"].l1[0].status, "CONTRADICTED")
            self.assertEqual(by_id["G02"].decision, "REQUEST_REVISION")
            self.assertEqual(by_id["G03"].decision, "REJECT")
            self.assertEqual(by_id["G04"].decision, "REJECT")
            self.assertEqual(by_id["G04"].requests, 0)
            self.assertIsNone(by_id["G04"].l1)
            self.assertIsNone(by_id["G04"].l2)
            self.assertEqual(by_id["G07"].decision, "ACCEPT")
            self.assertTrue((report.output_dir / "summary.md").exists())
            self.assertTrue((report.output_dir / "run.json").exists())

    def test_g06_no_change_skips_reviewer(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run_calibration(self._settings(tmp, cases=("G06",)), dry_run=True)
            self.assertEqual(report.requests, 1)
            result = report.results[0]
            self.assertEqual(result.generator_operation, "NO_CHANGE")
            self.assertEqual(result.decision, "UNCHANGED")
            self.assertIsNone(result.l1)
            self.assertIsNone(result.l2)
            self.assertTrue(result.matched)

    def test_g05_all_pass_accepts(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run_calibration(self._settings(tmp, cases=("G05",)), dry_run=True)
            self.assertEqual(report.results[0].decision, "ACCEPT")
            self.assertTrue(report.results[0].matched)

    def test_outputs_do_not_contain_api_key_material(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run_calibration(self._settings(tmp), dry_run=True)
            for name in ("run.json", "results.jsonl", "raw.jsonl", "summary.md"):
                text = (report.output_dir / name).read_text(encoding="utf-8")
                self.assertNotIn("DEEPSEEK_API_KEY", text)
                self.assertNotIn("Authorization", text)


class BudgetTests(unittest.TestCase):
    def test_request_cap_stops_before_second_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = load_calibration_settings(EXAMPLE_CONFIG)
            settings = settings.model_copy(update={
                "cases": ("G01", "G07"),
                "output_dir": Path(tmp),
                "budget": settings.budget.model_copy(update={"max_requests": 1}),
            })
            reviewer = ScriptedReviewer()
            report = run_calibration(
                settings,
                generator_client=DummyGenerator(),
                reviewer_client=reviewer,
            )
            self.assertEqual(report.requests, 1)
            self.assertEqual(reviewer.calls, 1)
            self.assertEqual(report.stopped_reason, "budget_exceeded")
            self.assertEqual(len(report.results), 2)
            self.assertEqual(report.results[1].technical_error, "budget_exceeded")
            self.assertIsNone(report.results[1].decision)


if __name__ == "__main__":
    unittest.main()
