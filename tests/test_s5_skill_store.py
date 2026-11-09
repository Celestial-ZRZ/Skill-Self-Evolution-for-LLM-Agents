"""S5 Skill 结构、快照冻结与完整性校验测试。"""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from skillevo.skill import DuplicateSkillError, Skill, build_snapshot
from skillevo.skill_store import SnapshotMismatchError, load_snapshot, save_snapshot

T0 = datetime(2026, 11, 9, tzinfo=datetime.now().astimezone().tzinfo)


def make_skill(skill_id: str = "alpha", *, version: int = 1, **overrides) -> Skill:
    fields = dict(
        skill_id=skill_id,
        skill_name=f"Skill {skill_id}",
        description="Do the thing.",
        applicable_conditions=("The task needs the thing.",),
        procedure=("Do it.",),
        keywords=("thing",),
        task_types=("pick_and_place_simple",),
        version=version,
    )
    fields.update(overrides)
    return Skill(**fields)


class SkillModelTests(unittest.TestCase):
    def test_minimal_skill_defaults(self):
        skill = make_skill()
        self.assertEqual(skill.status, "active")
        self.assertEqual(skill.schema_version, "1.0")
        self.assertEqual(skill.pitfalls, ())
        self.assertEqual(skill.source_experience_ids, ())

    def test_invalid_skill_id_is_rejected(self):
        for bad in ("Alpha", "-alpha", "alpha space", ""):
            with self.subTest(skill_id=bad), self.assertRaises(ValidationError):
                make_skill(bad)

    def test_empty_procedure_is_rejected(self):
        with self.assertRaises(ValidationError):
            make_skill(procedure=())

    def test_version_must_be_positive(self):
        for version in (0, True, 1.0, "1"):
            with self.subTest(version=version), self.assertRaises(ValidationError):
                make_skill(version=version)

    def test_unknown_schema_is_rejected(self):
        with self.assertRaises(ValidationError):
            make_skill(schema_version="9.9")

    def test_status_must_be_known(self):
        with self.assertRaises(ValidationError):
            make_skill(status="enabled")

    def test_skill_is_frozen(self):
        with self.assertRaises(ValidationError):
            make_skill().version = 2


class SnapshotTests(unittest.TestCase):
    def test_snapshot_sorts_and_is_order_independent(self):
        alpha, beta = make_skill("alpha"), make_skill("beta")
        first = build_snapshot([beta, alpha], snapshot_id="s", source="unit", created_at=T0)
        second = build_snapshot([alpha, beta], snapshot_id="s", source="unit", created_at=T0)

        self.assertEqual(first.skill_ids, ("alpha", "beta"))
        self.assertEqual(first.digest, second.digest)
        self.assertEqual(first.skill_count, 2)

    def test_digest_changes_with_content(self):
        base = build_snapshot([make_skill("alpha")], snapshot_id="s", source="unit", created_at=T0)
        changed = build_snapshot(
            [make_skill("alpha", procedure=("Do it differently.",))],
            snapshot_id="s",
            source="unit",
            created_at=T0,
        )
        self.assertNotEqual(base.digest, changed.digest)

    def test_duplicate_skill_id_is_rejected(self):
        with self.assertRaises(DuplicateSkillError):
            build_snapshot(
                [make_skill("alpha"), make_skill("alpha", version=2)],
                snapshot_id="s",
                source="unit",
                created_at=T0,
            )

    def test_empty_snapshot_is_rejected(self):
        with self.assertRaises(ValueError):
            build_snapshot([], snapshot_id="s", source="unit", created_at=T0)

    def test_snapshot_id_and_source_are_required(self):
        with self.assertRaises(ValueError):
            build_snapshot([make_skill()], snapshot_id=" ", source="unit", created_at=T0)
        with self.assertRaises(ValueError):
            build_snapshot([make_skill()], snapshot_id="s", source="", created_at=T0)

    def test_snapshot_is_frozen(self):
        snapshot = build_snapshot([make_skill()], snapshot_id="s", source="unit", created_at=T0)
        with self.assertRaises(ValidationError):
            snapshot.snapshot_id = "other"


class SkillStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.snapshot = build_snapshot(
            [make_skill("beta"), make_skill("alpha")], snapshot_id="seed-v1", source="unit", created_at=T0
        )

    def tearDown(self):
        self._tmp.cleanup()

    def test_roundtrip_preserves_digest(self):
        directory = save_snapshot(self.snapshot, self.root / "seed-v1")
        loaded = load_snapshot(directory)
        self.assertEqual(loaded.digest, self.snapshot.digest)
        self.assertEqual(loaded.skill_ids, ("alpha", "beta"))
        self.assertEqual(loaded.snapshot_id, "seed-v1")

    def test_manifest_records_versions(self):
        directory = save_snapshot(self.snapshot, self.root / "seed-v1")
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["digest"], self.snapshot.digest)
        self.assertEqual(manifest["skill_count"], 2)
        self.assertEqual([item["skill_id"] for item in manifest["skills"]], ["alpha", "beta"])

    def test_existing_directory_is_protected(self):
        save_snapshot(self.snapshot, self.root / "seed-v1")
        with self.assertRaises(SnapshotMismatchError):
            save_snapshot(self.snapshot, self.root / "seed-v1")

    def test_overwrite_rebuilds_directory(self):
        directory = save_snapshot(self.snapshot, self.root / "seed-v1")
        save_snapshot(self.snapshot, directory, overwrite=True)
        self.assertEqual(load_snapshot(directory).digest, self.snapshot.digest)

    def test_tampered_skills_are_rejected(self):
        directory = save_snapshot(self.snapshot, self.root / "seed-v1")
        path = directory / "skills.jsonl"
        rows = path.read_text(encoding="utf-8").splitlines()
        rows[0] = rows[0].replace("Do it.", "Something else.")
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        with self.assertRaises(SnapshotMismatchError):
            load_snapshot(directory)

    def test_tampered_manifest_digest_is_rejected(self):
        directory = save_snapshot(self.snapshot, self.root / "seed-v1")
        manifest_path = directory / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["digest"] = "0" * 64
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(SnapshotMismatchError):
            load_snapshot(directory)

    def test_manifest_requires_exact_version_set(self):
        directory = save_snapshot(self.snapshot, self.root / "seed-v1")
        path = directory / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        alpha, beta = manifest["skills"]
        invalid = [None, [], [alpha], [alpha, alpha], [alpha, beta, beta],
                   [dict(alpha, version=999), beta], [dict(alpha, skill_id="other"), beta],
                   [dict(alpha, version=True), beta], [dict(alpha, version="1"), beta],
                   [{"skill_id": "alpha"}, beta]]
        for versions in invalid:
            with self.subTest(versions=versions):
                path.write_text(json.dumps({**manifest, "skills": versions}), encoding="utf-8")
                with self.assertRaises(SnapshotMismatchError):
                    load_snapshot(directory)
        path.write_text(json.dumps({**manifest, "skills": [beta, alpha]}), encoding="utf-8")
        self.assertEqual(load_snapshot(directory).digest, self.snapshot.digest)

    def test_skill_record_requires_supported_schema_even_with_matching_digest(self):
        directory = save_snapshot(self.snapshot, self.root / "seed-v1")
        path = directory / "skills.jsonl"
        manifest_path = directory / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for version in (None, "9.9"):
            with self.subTest(version=version):
                rows = [skill.model_dump(mode="json") for skill in self.snapshot.skills]
                if version is None:
                    del rows[0]["schema_version"]
                else:
                    rows[0]["schema_version"] = version
                path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
                # 模拟旧加载器补默认值后的有效摘要，避免只因 digest 变化而通过测试。
                normalized = [{"schema_version": "1.0", **row} for row in rows]
                payload = json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                manifest["digest"] = hashlib.sha256(payload.encode("utf-8")).hexdigest()
                manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
                with self.assertRaisesRegex(SnapshotMismatchError, "schema_version"):
                    load_snapshot(directory)

    def test_missing_files_are_reported(self):
        with self.assertRaises(SnapshotMismatchError):
            load_snapshot(self.root / "absent")

    def test_corrupt_manifest_is_reported(self):
        directory = self.root / "seed-v1"
        directory.mkdir()
        (directory / "manifest.json").write_text("{bad json", encoding="utf-8")
        (directory / "skills.jsonl").write_text("", encoding="utf-8")
        with self.assertRaises((SnapshotMismatchError, RuntimeError)):
            load_snapshot(directory)

    def test_empty_skills_file_is_rejected(self):
        directory = self.root / "seed-v1"
        directory.mkdir()
        manifest = json.loads(json.dumps({"schema_version": "1.0"}))
        (directory / "manifest.json").write_text(
            json.dumps(
                {
                    **manifest,
                    "snapshot_id": "s",
                    "source": "unit",
                    "created_at": T0.isoformat(),
                    "skill_count": 0,
                    "digest": "0" * 64,
                    "skills": [],
                }
            ),
            encoding="utf-8",
        )
        (directory / "skills.jsonl").write_text("", encoding="utf-8")
        with self.assertRaises(SnapshotMismatchError):
            load_snapshot(directory)


if __name__ == "__main__":
    unittest.main()
