"""SkillSnapshot 的磁盘冻结与完整性校验。

公开面见 ``docs/modules/skill_store.md``。写入只用于构建快照；实验运行期只读。
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from skillevo.skill import SKILL_SCHEMA_VERSION, Skill, SkillSnapshot, build_snapshot

__all__ = [
    "SkillStoreError",
    "SnapshotMismatchError",
    "load_snapshot",
    "save_snapshot",
]

_MANIFEST = "manifest.json"
_SKILLS = "skills.jsonl"


class SkillStoreError(RuntimeError):
    """Skill 存储层异常基类。"""


class SnapshotMismatchError(SkillStoreError):
    """清单与技能文件不一致，或快照摘要校验失败。"""


def save_snapshot(snapshot: SkillSnapshot, directory: Path, *, overwrite: bool = False) -> Path:
    """把快照写成一个目录（manifest.json + skills.jsonl）。"""
    if not isinstance(snapshot, SkillSnapshot):
        raise TypeError(f"snapshot 必须是 SkillSnapshot，实际为 {type(snapshot).__name__}")
    directory = Path(directory)
    if directory.exists() and any(directory.iterdir()) and not overwrite:
        raise SnapshotMismatchError(f"快照目录已存在且非空：{directory}（如需重建请显式 overwrite）")

    manifest = {
        "schema_version": SKILL_SCHEMA_VERSION,
        "snapshot_id": snapshot.snapshot_id,
        "source": snapshot.source,
        "created_at": snapshot.created_at.isoformat(),
        "skill_count": snapshot.skill_count,
        "digest": snapshot.digest,
        "skills": [
            {"skill_id": skill.skill_id, "version": skill.version}
            for skill in sorted(snapshot.skills, key=lambda item: item.skill_id)
        ],
    }

    temporary: Path | None = None
    try:
        directory.parent.mkdir(parents=True, exist_ok=True)
        temporary = Path(tempfile.mkdtemp(prefix=f".{directory.name}.", dir=directory.parent))
        (temporary / _MANIFEST).write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
        with (temporary / _SKILLS).open("w", encoding="utf-8", newline="\n") as handle:
            for skill in sorted(snapshot.skills, key=lambda item: item.skill_id):
                handle.write(skill.model_dump_json())
                handle.write("\n")
        if directory.exists():
            shutil.rmtree(directory)
        os.replace(temporary, directory)
    except OSError as error:
        raise SkillStoreError(f"保存快照失败：{directory}") from error
    finally:
        if temporary is not None and temporary.exists():
            shutil.rmtree(temporary, ignore_errors=True)
    return directory


def load_snapshot(directory: Path) -> SkillSnapshot:
    """读取快照目录并校验版本、数量与摘要。"""
    directory = Path(directory)
    manifest_path = directory / _MANIFEST
    skills_path = directory / _SKILLS
    for required in (manifest_path, skills_path):
        if not required.exists():
            raise SnapshotMismatchError(f"缺少快照文件：{required}")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SkillStoreError(f"无法读取清单：{manifest_path}") from error
    if not isinstance(manifest, dict):
        raise SnapshotMismatchError(f"清单必须是 JSON 对象：{manifest_path}")
    if manifest.get("schema_version") != SKILL_SCHEMA_VERSION:
        raise SnapshotMismatchError(
            f"清单 schema_version 应为 {SKILL_SCHEMA_VERSION}，实际为 {manifest.get('schema_version')!r}"
        )

    skills: list[Skill] = []
    try:
        with skills_path.open("r", encoding="utf-8") as handle:
            for line_number, raw in enumerate(handle, start=1):
                if not raw.strip():
                    continue
                try:
                    payload = json.loads(raw)
                    if not isinstance(payload, dict) or payload.get("schema_version") != SKILL_SCHEMA_VERSION:
                        raise SnapshotMismatchError(f"技能 schema_version 缺失或不支持：{skills_path}:{line_number}")
                    skill = Skill.model_validate(payload)
                except (json.JSONDecodeError, ValidationError) as error:
                    raise SnapshotMismatchError(f"技能记录损坏：{skills_path}:{line_number}") from error
                skills.append(skill)
    except OSError as error:
        raise SkillStoreError(f"无法读取技能文件：{skills_path}") from error

    created_at = _parse_time(manifest.get("created_at"), manifest_path)
    try:
        snapshot = build_snapshot(
            skills,
            snapshot_id=manifest.get("snapshot_id"),
            source=manifest.get("source"),
            created_at=created_at,
        )
    except (TypeError, ValueError) as error:
        raise SnapshotMismatchError(f"清单字段非法：{error}") from error

    if type(manifest.get("skill_count")) is not int or manifest["skill_count"] != snapshot.skill_count:
        raise SnapshotMismatchError(
            f"技能数量与清单不符：清单 {manifest.get('skill_count')}，实际 {snapshot.skill_count}"
        )
    versions = manifest.get("skills")
    if not isinstance(versions, list) or any(
        not isinstance(item, dict)
        or set(item) != {"skill_id", "version"}
        or not isinstance(item["skill_id"], str)
        or type(item["version"]) is not int
        or item["version"] < 1
        for item in versions
    ):
        raise SnapshotMismatchError("清单 skills 必须是包含 skill_id 和正整数 version 的版本列表")
    actual_versions = [(item["skill_id"], item["version"]) for item in versions]
    expected_versions = {(skill.skill_id, skill.version) for skill in snapshot.skills}
    if len(actual_versions) != len(expected_versions) or set(actual_versions) != expected_versions:
        raise SnapshotMismatchError("清单版本集合与 skills.jsonl 不符（重复、缺项或版本不一致）")
    if manifest.get("digest") != snapshot.digest:
        raise SnapshotMismatchError("快照摘要不符：skills.jsonl 可能被修改，拒绝加载")
    return snapshot


def _parse_time(value: object, path: Path) -> datetime:
    if not isinstance(value, str):
        raise SnapshotMismatchError(f"清单缺少 created_at：{path}")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise SnapshotMismatchError(f"created_at 格式非法：{value!r}") from error
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed
