"""S5 Skill 契约：技能结构、生命周期字段与不可变快照。

公开面见 ``docs/modules/skill.md``。只依赖 pydantic；不做持久化与检索。
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Iterable, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

__all__ = [
    "SKILL_SCHEMA_VERSION",
    "DuplicateSkillError",
    "Skill",
    "SkillSnapshot",
    "SkillStatus",
    "build_snapshot",
]

SKILL_SCHEMA_VERSION = "1.0"

SkillStatus = Literal["candidate", "probation", "active", "retired"]


class DuplicateSkillError(ValueError):
    """同一个快照内出现重复的 ``skill_id``。"""


class Skill(BaseModel):
    """可复用的操作策略；描述原则，不绑定具体关卡的对象编号。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = SKILL_SCHEMA_VERSION
    skill_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    skill_name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    applicable_conditions: tuple[str, ...] = Field(min_length=1)
    procedure: tuple[str, ...] = Field(min_length=1)
    pitfalls: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    task_types: tuple[str, ...] = ()
    source_experience_ids: tuple[str, ...] = ()
    version: int = Field(ge=1, strict=True)
    status: SkillStatus = "active"


class SkillSnapshot(BaseModel):
    """冻结的技能版本集合；创建后不可修改。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = SKILL_SCHEMA_VERSION
    snapshot_id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    created_at: datetime
    skills: tuple[Skill, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_skill_ids(self) -> "SkillSnapshot":
        ids = [skill.skill_id for skill in self.skills]
        if len(ids) != len(set(ids)):
            duplicates = sorted({skill_id for skill_id in ids if ids.count(skill_id) > 1})
            raise ValueError(f"快照内 skill_id 重复：{', '.join(duplicates)}")
        return self

    @property
    def skill_ids(self) -> tuple[str, ...]:
        """按 ID 升序的技能标识，便于写入 ``TaskRun.execution.injected_skill_ids``。"""
        return tuple(sorted(skill.skill_id for skill in self.skills))

    @property
    def skill_count(self) -> int:
        return len(self.skills)

    @property
    def digest(self) -> str:
        """内容摘要：与输入顺序无关，用于校验快照未被篡改。"""
        payload = [
            skill.model_dump(mode="json")
            for skill in sorted(self.skills, key=lambda item: (item.skill_id, item.version))
        ]
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_snapshot(
    skills: Iterable[Skill],
    *,
    snapshot_id: str,
    source: str,
    created_at: datetime | None = None,
) -> SkillSnapshot:
    """由技能集合构建冻结快照，按 ``skill_id`` 排序并拒绝重复 ID。"""
    if not isinstance(snapshot_id, str) or not snapshot_id.strip():
        raise ValueError("snapshot_id 不能为空")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source 不能为空")

    items = tuple(skills)
    if not items:
        raise ValueError("快照至少需要一个 Skill")

    seen: set[str] = set()
    duplicates: set[str] = set()
    for skill in items:
        if not isinstance(skill, Skill):
            raise TypeError(f"skills 只能包含 Skill，实际为 {type(skill).__name__}")
        if skill.skill_id in seen:
            duplicates.add(skill.skill_id)
        seen.add(skill.skill_id)
    if duplicates:
        raise DuplicateSkillError(f"快照内 skill_id 重复：{', '.join(sorted(duplicates))}")

    return SkillSnapshot(
        snapshot_id=snapshot_id,
        source=source,
        created_at=created_at or datetime.now(timezone.utc),
        skills=tuple(sorted(items, key=lambda item: item.skill_id)),
    )
