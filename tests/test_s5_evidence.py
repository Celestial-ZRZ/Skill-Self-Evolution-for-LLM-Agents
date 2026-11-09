"""S5 证据包汇总与导出测试（宿主机可跑，不依赖 ALFWorld）。"""

from __future__ import annotations

import json
import tempfile
import uuid
import unittest
from pathlib import Path

from skillevo.evidence import build_summary, export_evidence
from skillevo.experience import build_experience
from skillevo.skill import build_snapshot
from tests.s5_helpers import T0, make_run, step
from tests.test_s5_skill_store import make_skill


def run_uuid(char: str) -> uuid.UUID:
    """生成合法的 UUID4；char 仅用于让调用点可读。"""
    del char
    return uuid.uuid4()


def failed_run(run_id: uuid.UUID, *, split: str = "train"):
    return make_run(
        run_id=run_id,
        success=False,
        termination_reason="step_limit",
        steps=tuple(step(index, "look") for index in range(5)),
        dataset_split=split,
    )


class SummaryTests(unittest.TestCase):
    def test_counts_and_ordering(self):
        runs = [failed_run(run_uuid("b")), make_run()]
        summary = build_summary(runs, generated_at=T0)

        self.assertEqual(summary.total_runs, 2)
        self.assertEqual(summary.successes, 1)
        self.assertEqual(summary.failures, 1)
        self.assertEqual(summary.by_mode, {"no_skill": 2})
        self.assertEqual(summary.by_termination, {"step_limit": 1, "success": 1})
        self.assertEqual(summary.run_ids, tuple(sorted(summary.run_ids)))
        self.assertEqual(summary.splits, ("train",))
        self.assertFalse(summary.uses_test_split)
        self.assertEqual(summary.snapshot_id, None)
        self.assertEqual(summary.experience_count, 0)

    def test_test_split_is_flagged(self):
        summary = build_summary([failed_run(run_uuid("c"), split="test")], generated_at=T0)
        self.assertTrue(summary.uses_test_split)
        self.assertEqual(summary.splits, ("test",))

    def test_counts_experiences_and_snapshot(self):
        run = make_run()
        experience = build_experience(run, created_at=T0)
        snapshot = build_snapshot([make_skill("alpha")], snapshot_id="seed-unit", source="unit", created_at=T0)
        summary = build_summary([run], experiences=[experience], snapshot=snapshot, generated_at=T0)

        self.assertEqual(summary.experience_count, 1)
        self.assertEqual(summary.snapshot_id, "seed-unit")
        self.assertEqual(summary.snapshot_digest, snapshot.digest)

    def test_rejects_non_runs(self):
        with self.assertRaises(TypeError):
            build_summary([{"run_id": "x"}], generated_at=T0)


class ExportTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.output = Path(self._tmp.name) / "evidence"
        self.runs = [failed_run(run_uuid("b")), make_run()]
        self.experience = build_experience(self.runs[1], created_at=T0)
        self.snapshot = build_snapshot([make_skill("alpha")], snapshot_id="seed-unit", source="unit", created_at=T0)

    def tearDown(self):
        self._tmp.cleanup()

    def test_writes_all_files(self):
        export_evidence(
            self.output,
            self.runs,
            experiences=[self.experience],
            snapshot=self.snapshot,
            generated_at=T0,
        )
        for name in ("summary.json", "runs.jsonl", "cases.json", "experiences.jsonl", "README.md"):
            self.assertTrue((self.output / name).exists(), f"缺少 {name}")
        self.assertTrue((self.output / "snapshot" / "manifest.json").exists())

        summary = json.loads((self.output / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["total_runs"], 2)
        self.assertEqual(summary["successes"], 1)
        self.assertEqual(summary["snapshot_id"], "seed-unit")

        cases = json.loads((self.output / "cases.json").read_text(encoding="utf-8"))
        self.assertTrue(cases["success"]["success"])
        self.assertFalse(cases["failure"]["success"])
        self.assertIn("actions", cases["success"])

        lines = (self.output / "runs.jsonl").read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[0])["schema_version"], "1.0")

    def test_output_is_deterministic_and_order_independent(self):
        export_evidence(self.output / "a", self.runs, generated_at=T0)
        export_evidence(self.output / "b", list(reversed(self.runs)), generated_at=T0)
        self.assertEqual(
            (self.output / "a" / "summary.json").read_text(encoding="utf-8"),
            (self.output / "b" / "summary.json").read_text(encoding="utf-8"),
        )
        self.assertEqual(
            (self.output / "a" / "runs.jsonl").read_text(encoding="utf-8"),
            (self.output / "b" / "runs.jsonl").read_text(encoding="utf-8"),
        )

    def test_optional_files_are_skipped(self):
        export_evidence(self.output, self.runs, generated_at=T0)
        self.assertFalse((self.output / "experiences.jsonl").exists())
        self.assertFalse((self.output / "snapshot" / "manifest.json").exists())

    def test_readme_states_limitations(self):
        export_evidence(self.output, self.runs, generated_at=T0)
        text = (self.output / "README.md").read_text(encoding="utf-8")
        for phrase in ("Mock", "oracle", "uses_test_split", "人工整理"):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
