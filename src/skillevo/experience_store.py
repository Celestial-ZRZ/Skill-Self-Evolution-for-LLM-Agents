"""Experience 的 JSONL 持久化：追加去重、整批写入与损坏行诊断。

公开面见 ``docs/modules/experience_store.md``。
"""

# 创新点 1（见 reports/s8/技术创新报告.md 第 4.6 节）：分层执行事实与经验证据链。
# 经验以 JSONL 原子追加并去重，保留来源关联与损坏行诊断，供来源追踪和复算。

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Iterable

from pydantic import ValidationError

from skillevo.experience import EXPERIENCE_SCHEMA_VERSION, Experience

__all__ = [
    "CorruptExperienceError",
    "DuplicateExperienceError",
    "ExperienceStore",
    "ExperienceStoreError",
    "read_experiences",
    "write_experiences",
]

_FILE_NAME = "experiences.jsonl"


class ExperienceStoreError(RuntimeError):
    """Experience 存储层异常基类。"""


class DuplicateExperienceError(ExperienceStoreError):
    """``experience_id`` 已存在。"""


class CorruptExperienceError(ExperienceStoreError):
    """记录无法解析、版本不符或缺少必需字段。"""

    def __init__(self, message: str, *, path: Path, line_number: int | None = None) -> None:
        super().__init__(f"{message}（{path}" + (f":{line_number}）" if line_number else "）"))
        self.path = Path(path)
        self.line_number = line_number


def read_experiences(path: Path) -> tuple[Experience, ...]:
    """读取 JSONL 文件并逐行校验；文件不存在时抛 ``FileNotFoundError``。"""
    path = Path(path)
    experiences: list[Experience] = []
    seen: set[str] = set()
    with path.open("r", encoding="utf-8") as handle:
        for line_number, raw in enumerate(handle, start=1):
            if not raw.strip():
                continue
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError as error:
                raise CorruptExperienceError(f"JSON 解析失败：{error.msg}", path=path, line_number=line_number) from error
            if not isinstance(payload, dict):
                raise CorruptExperienceError("记录必须是 JSON 对象", path=path, line_number=line_number)
            version = payload.get("schema_version")
            if version != EXPERIENCE_SCHEMA_VERSION:
                raise CorruptExperienceError(
                    f"schema_version 应为 {EXPERIENCE_SCHEMA_VERSION}，实际为 {version!r}",
                    path=path,
                    line_number=line_number,
                )
            try:
                experience = Experience.model_validate(payload)
            except ValidationError as error:
                raise CorruptExperienceError(f"字段校验失败：{error.error_count()} 处", path=path, line_number=line_number) from error
            if experience.experience_id in seen:
                raise CorruptExperienceError("experience_id 重复", path=path, line_number=line_number)
            seen.add(experience.experience_id)
            experiences.append(experience)
    return tuple(experiences)


def write_experiences(path: Path, experiences: Iterable[Experience]) -> Path:
    """原子写入整个文件（先写临时文件再替换），用于夹具与整批导入。"""
    path = Path(path)
    items = tuple(experiences)
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, Experience):
            raise TypeError(f"experiences 只能包含 Experience，实际为 {type(item).__name__}")
        if item.experience_id in seen:
            raise DuplicateExperienceError(f"experience_id 重复：{item.experience_id}")
        seen.add(item.experience_id)

    temporary: Path | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", newline="\n", dir=path.parent, prefix=f".{path.name}.", delete=False
        ) as handle:
            temporary = Path(handle.name)
            for item in items:
                handle.write(item.model_dump_json())
                handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except OSError as error:
        raise ExperienceStoreError(f"写入失败：{path}") from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return path


class ExperienceStore:
    """绑定一个存储根目录；同一文件假定只有一个写进程。"""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    @property
    def path(self) -> Path:
        return self.root / _FILE_NAME

    def read_all(self) -> tuple[Experience, ...]:
        if not self.path.exists():
            return ()
        return read_experiences(self.path)

    def contains(self, experience_id: str) -> bool:
        return any(item.experience_id == experience_id for item in self.read_all())

    def get(self, experience_id: str) -> Experience | None:
        for item in self.read_all():
            if item.experience_id == experience_id:
                return item
        return None

    def append(self, experience: Experience) -> Path:
        if not isinstance(experience, Experience):
            raise TypeError(f"experience 必须是 Experience，实际为 {type(experience).__name__}")
        items = self.read_all()
        if any(item.experience_id == experience.experience_id for item in items):
            raise DuplicateExperienceError(f"experience_id 已存在：{experience.experience_id}")
        # 重写已验证的记录，兼容缺少末尾换行的导入文件，并保留失败前的文件。
        return write_experiences(self.path, (*items, experience))
