"""S5 Experience 契约与 JSONL 存储测试。"""

from __future__ import annotations

import json
import tempfile
import unittest
import uuid
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from skillevo.experience import EXPERIENCE_SCHEMA_VERSION, Experience, build_experience
from skillevo.experience_store import (
    CorruptExperienceError,
    DuplicateExperienceError,
    ExperienceStore,
    ExperienceStoreError,
    read_experiences,
    write_experiences,
)
from tests.s5_helpers import T0, make_run, step


class BuildExperienceTests(unittest.TestCase):
    def test_success_run_is_traceable(self):
        run = make_run(steps=(step(0, "take mug", done=True, won=True),))
        experience = build_experience(run, created_at=T0)

        self.assertEqual(experience.experience_id, f"exp:{run.run_id}")
        self.assertEqual(experience.run_id, str(run.run_id))
        self.assertEqual(experience.task_id, run.task.task_id)
        self.assertEqual(experience.dataset_split, "train")
        self.assertTrue(experience.success)
        self.assertEqual(experience.step_count, 1)
        self.assertEqual(experience.source_run_schema_version, "1.0")
        self.assertEqual(experience.schema_version, EXPERIENCE_SCHEMA_VERSION)
        self.assertEqual(experience.analysis_source, "rule_derived")
        self.assertEqual(experience.verification_status, "unverified")
        self.assertIn("成功", experience.summary)
        self.assertTrue(any("take mug" in lesson for lesson in experience.lessons))

    def test_derivation_is_deterministic(self):
        run = make_run(steps=(step(0, "look", done=True, won=True),))
        first = build_experience(run, created_at=T0)
        second = build_experience(run, created_at=T0)
        self.assertEqual(first, second)

    def test_step_limit_failure_records_lesson(self):
        run = make_run(
            success=False,
            termination_reason="step_limit",
            steps=tuple(step(index, "look") for index in range(5)),
        )
        experience = build_experience(run, created_at=T0)
        self.assertFalse(experience.success)
        self.assertIn("step_limit", experience.summary)
        self.assertTrue(any("步数上限" in lesson for lesson in experience.lessons))

    def test_model_error_is_not_treated_as_policy_failure(self):
        run = make_run(success=False, termination_reason="model_error")
        lessons = " ".join(build_experience(run, created_at=T0).lessons)
        self.assertIn("不应作为技能质量的负证据", lessons)

    def test_invalid_action_lesson(self):
        run = make_run(success=False, termination_reason="invalid_action")
        lessons = " ".join(build_experience(run, created_at=T0).lessons)
        self.assertIn("合法动作", lessons)

    def test_naive_datetime_is_rejected(self):
        run = make_run()
        with self.assertRaises(ValidationError):
            build_experience(run, created_at=datetime(2026, 11, 9))

    def test_wrong_type_is_rejected(self):
        with self.assertRaises(TypeError):
            build_experience({"run_id": "x"})

    def test_experience_is_frozen(self):
        experience = build_experience(make_run(), created_at=T0)
        with self.assertRaises(ValidationError):
            experience.success = False


class ExperienceStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_append_and_read_roundtrip(self):
        store = ExperienceStore(self.root / "experiences")
        experience = build_experience(make_run(), created_at=T0)
        store.append(experience)

        loaded = store.read_all()
        self.assertEqual(loaded, (experience,))
        self.assertTrue(store.contains(f"exp:{experience.run_id}"))
        self.assertEqual(store.get(f"exp:{experience.run_id}"), experience)
        self.assertIsNone(store.get("exp:missing"))
        self.assertEqual(loaded[0].model_dump(mode="json")["schema_version"], EXPERIENCE_SCHEMA_VERSION)

    def test_duplicate_append_is_rejected(self):
        store = ExperienceStore(self.root)
        experience = build_experience(make_run(), created_at=T0)
        store.append(experience)
        with self.assertRaises(DuplicateExperienceError):
            store.append(experience)

    def test_empty_store_reads_empty(self):
        self.assertEqual(ExperienceStore(self.root / "absent").read_all(), ())

    def test_append_after_missing_final_newline_preserves_records(self):
        store = ExperienceStore(self.root)
        first = build_experience(make_run(), created_at=T0)
        second = build_experience(make_run(run_id=uuid.uuid4()), created_at=T0)
        for suffix in ("", "\n", "\r\n", "\n  \n"):
            with self.subTest(suffix=suffix):
                store.path.write_text(first.model_dump_json() + suffix, encoding="utf-8")
                store.append(second)
                self.assertEqual(store.read_all(), (first, second))
                self.assertTrue(store.path.read_bytes().endswith(b"\n"))

    def test_append_to_existing_empty_file(self):
        store = ExperienceStore(self.root)
        store.path.touch()
        experience = build_experience(make_run(), created_at=T0)
        store.append(experience)
        self.assertEqual(store.read_all(), (experience,))

    def test_append_refuses_corrupt_tail_without_changing_file(self):
        store = ExperienceStore(self.root)
        first = build_experience(make_run(), created_at=T0)
        store.path.write_text(first.model_dump_json() + '\n{"broken":', encoding="utf-8")
        before = store.path.read_bytes()
        with self.assertRaises(CorruptExperienceError):
            store.append(build_experience(make_run(run_id=uuid.uuid4()), created_at=T0))
        self.assertEqual(store.path.read_bytes(), before)

    def test_failed_append_preserves_original_and_removes_temporary_file(self):
        store = ExperienceStore(self.root)
        first = build_experience(make_run(), created_at=T0)
        store.append(first)
        before = store.path.read_bytes()
        for operation in ("fsync", "replace"):
            with self.subTest(operation=operation):
                with patch(f"skillevo.experience_store.os.{operation}", side_effect=OSError("disk failure")):
                    with self.assertRaises(ExperienceStoreError):
                        store.append(build_experience(make_run(run_id=uuid.uuid4()), created_at=T0))
                self.assertEqual(store.path.read_bytes(), before)
                self.assertEqual(list(self.root.iterdir()), [store.path])

    def test_corrupt_line_reports_location(self):
        path = self.root / "experiences.jsonl"
        path.write_text('{"schema_version": "1.0"}\n', encoding="utf-8")
        with self.assertRaises(CorruptExperienceError) as caught:
            read_experiences(path)
        self.assertEqual(caught.exception.line_number, 1)
        self.assertEqual(caught.exception.path, path)

    def test_bad_json_reports_location(self):
        path = self.root / "experiences.jsonl"
        path.write_text("not-json\n", encoding="utf-8")
        with self.assertRaises(CorruptExperienceError) as caught:
            read_experiences(path)
        self.assertIn("JSON", str(caught.exception))
        self.assertEqual(caught.exception.line_number, 1)

    def test_unknown_version_is_rejected(self):
        path = self.root / "experiences.jsonl"
        payload = build_experience(make_run(), created_at=T0).model_dump(mode="json")
        payload["schema_version"] = "9.9"
        path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
        with self.assertRaises(CorruptExperienceError):
            read_experiences(path)

    def test_write_experiences_is_atomic_and_deduplicated(self):
        path = self.root / "batch" / "experiences.jsonl"
        experience = build_experience(make_run(), created_at=T0)
        write_experiences(path, [experience])
        self.assertEqual(read_experiences(path), (experience,))
        with self.assertRaises(DuplicateExperienceError):
            write_experiences(path, [experience, experience])
        self.assertEqual(read_experiences(path), (experience,), "失败写入不应破坏原文件")

    def test_missing_file_raises(self):
        with self.assertRaises(FileNotFoundError):
            read_experiences(self.root / "absent.jsonl")


if __name__ == "__main__":
    unittest.main()
