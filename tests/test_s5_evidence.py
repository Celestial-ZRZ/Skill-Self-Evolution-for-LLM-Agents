"""S5 证据包汇总与导出测试（宿主机可跑，不依赖 ALFWorld）。"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import uuid
import unittest
from pathlib import Path
from unittest.mock import patch

from skillevo.contracts import Execution
from skillevo.evidence import build_summary, export_evidence, main
from skillevo.experience import build_experience
from skillevo.skill import build_snapshot
from skillevo.skill_store import save_snapshot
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

    def test_duplicate_run_ids_are_rejected_even_if_content_differs(self):
        run = make_run()
        for duplicate in (run, make_run(task_id="another-task")):
            with self.subTest(task_id=duplicate.task.task_id), self.assertRaisesRegex(ValueError, "run_id 重复"):
                build_summary([run, duplicate])

    def test_orphan_test_experience_cannot_be_hidden_in_train_summary(self):
        experience = build_experience(make_run(run_id=uuid.uuid4(), dataset_split="test"))
        with self.assertRaisesRegex(ValueError, "缺少来源 TaskRun"):
            build_summary([make_run()], experiences=[experience])

    def test_experience_facts_must_match_source_run(self):
        run = make_run()
        experience = build_experience(run)
        changes = {"task_id": "other-task", "dataset_split": "test", "task_type": None,
                   "success": False, "termination_reason": "step_limit", "step_count": 99,
                   "source_run_schema_version": "9.9"}
        for field, value in changes.items():
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                build_summary([run], experiences=[experience.model_copy(update={field: value})])

    def test_experience_type_schema_and_unique_id_are_checked(self):
        run = make_run()
        experience = build_experience(run)
        with self.assertRaises(TypeError):
            build_summary([run], experiences=[{}])
        with self.assertRaisesRegex(ValueError, "experience_id 重复"):
            build_summary([run], experiences=[experience, experience])
        with self.assertRaisesRegex(ValueError, "schema_version"):
            build_summary([run], experiences=[experience.model_copy(update={"schema_version": "9.9"})])

    def test_linked_test_experience_is_reported_as_test(self):
        run = make_run(dataset_split="test")
        experience = build_experience(run)
        summary = build_summary([run], experiences=[experience])
        self.assertEqual(summary.splits, ("test",))
        self.assertTrue(summary.uses_test_split)
        self.assertEqual(summary.experience_count, 1)

    def test_supplied_snapshot_must_cover_injected_runs(self):
        snapshot = build_snapshot([make_skill("alpha")], snapshot_id="unit", source="unit")
        for snapshot_id, ids in (("other", ("alpha",)), ("unit", ("missing",)), ("unit", ("alpha", "alpha"))):
            run = make_run().model_copy(update={"execution": Execution(
                mode="static_skill", max_steps=5, context_source="unit",
                skill_snapshot_id=snapshot_id, injected_skill_ids=ids,
            )})
            with self.subTest(snapshot_id=snapshot_id, ids=ids), self.assertRaises(ValueError):
                build_summary([run], snapshot=snapshot)
        with self.assertRaises(TypeError):
            build_summary([make_run()], snapshot={})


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

    def test_nonempty_output_is_preserved_when_optional_inputs_disappear(self):
        export_evidence(self.output, self.runs, experiences=[self.experience], snapshot=self.snapshot)
        before = {p.relative_to(self.output): p.read_bytes() for p in self.output.rglob("*") if p.is_file()}
        with self.assertRaises(FileExistsError):
            export_evidence(self.output, [])
        after = {p.relative_to(self.output): p.read_bytes() for p in self.output.rglob("*") if p.is_file()}
        self.assertEqual(after, before)
        export_evidence(self.output.parent / "new-batch", [])
        self.assertFalse((self.output.parent / "new-batch" / "experiences.jsonl").exists())

    def test_empty_output_directory_is_supported(self):
        self.output.mkdir()
        export_evidence(self.output, self.runs)
        self.assertTrue((self.output / "summary.json").is_file())

    def test_failed_write_does_not_publish_partial_bundle(self):
        write_text = Path.write_text

        def fail_midway(path, *args, **kwargs):
            if path.name == "cases.json":
                raise OSError("simulated disk failure")
            return write_text(path, *args, **kwargs)

        with patch.object(Path, "write_text", autospec=True, side_effect=fail_midway):
            with self.assertRaises(OSError):
                export_evidence(self.output, self.runs, experiences=[self.experience])
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.output.parent.iterdir()), [])

    def test_failed_publish_cleans_temporary_directory(self):
        with patch.object(Path, "rename", side_effect=OSError("cannot publish")):
            with self.assertRaises(OSError):
                export_evidence(self.output, self.runs)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.output.parent.iterdir()), [])

    def test_concurrent_nonempty_destination_is_not_overwritten(self):
        rename = Path.rename

        def competing_publish(source, destination):
            destination.mkdir()
            (destination / "other-batch.txt").write_text("preserve this", encoding="utf-8")
            return rename(source, destination)

        with patch.object(Path, "rename", autospec=True, side_effect=competing_publish):
            with self.assertRaises(OSError):
                export_evidence(self.output, self.runs)
        self.assertEqual((self.output / "other-batch.txt").read_text(encoding="utf-8"), "preserve this")
        self.assertFalse((self.output / "summary.json").exists())
        self.assertEqual(list(self.output.parent.iterdir()), [self.output])

    def test_invalid_inputs_leave_no_output(self):
        with self.assertRaises(TypeError):
            export_evidence(self.output, [{}])
        with self.assertRaises(ValueError):
            export_evidence(self.output, [], experiences=[self.experience])
        self.assertFalse(self.output.exists())

    def test_cli_rejects_overlapping_logs_and_explicit_missing_inputs(self):
        log = self.output.parent / "run.jsonl"
        log.write_text(self.runs[0].model_dump_json() + "\n", encoding="utf-8")
        experiences = self.output.parent / "experiences.jsonl"
        experiences.write_text("", encoding="utf-8")
        snapshot = save_snapshot(self.snapshot, self.output.parent / "snapshot")
        base = ["--logs", str(log), "--experiences", str(experiences),
                "--snapshot", str(snapshot), "--output", str(self.output)]
        for extra in (["--logs", str(log)], ["--experiences", str(log.parent / "missing.jsonl")],
                      ["--snapshot", str(log.parent / "missing-snapshot")]):
            with self.subTest(extra=extra), contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(main(base + extra), 2)
                self.assertIn("error", json.loads(errors.getvalue()))
                self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
