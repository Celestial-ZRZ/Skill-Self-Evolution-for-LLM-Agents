"""S6 会话存储：独立 Active 指针、检查点、历史索引与溯源侧车。

公开面见 ``docs/modules/evolution_store.md``。运行期假定单写者；跨进程互斥与
PREPARE/COMMIT/RECOVER 由 T6.5/T6.7 继续实现。
"""

# 创新点 3、4、5（见 reports/s8/技术创新报告.md 第 4.6 节）：
# - 创新点 3：按被引用运行的快照 ID 还原当时的技能版本，供 L1 核验。
# - 创新点 4：会话快照、Active 指针、历史索引、单写者锁、阶段记录与恢复所需状态。
# - 创新点 5：预算/暂停状态的持久化，使跨调用、跨重启的额度与熔断计数不丢失。

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator, Literal, TypeVar

from pydantic import BaseModel, ValidationError

from skillevo.evolution import (
    ActivePointer,
    EvolutionRecord,
    HistoryEntry,
    RunProvenance,
    SessionCheckpoint,
    SessionMetadata,
    SnapshotMeta,
)
from skillevo.skill import SkillSnapshot
from skillevo.skill_store import SkillStoreError, load_snapshot, save_snapshot

__all__ = ["SessionStore", "SessionStoreError"]

_SESSION_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_SESSION_FILE = "session.json"
_ACTIVE_FILE = "active.json"
_CHECKPOINT_FILE = "checkpoint.json"
_HISTORY_FILE = "history.jsonl"
_PROVENANCE_FILE = "provenance.jsonl"
_UPDATES_FILE = "updates.jsonl"
_SNAPSHOTS_DIR = "snapshots"
_SESSION_SNAPSHOT_PREFIX = "session:"
_META_FILE = "s6_meta.json"

Model = TypeVar("Model", bound=BaseModel)


class SessionStoreError(RuntimeError):
    """会话目录缺失、文件损坏或与检查点不一致。"""


def _validated_session_id(session_id: str) -> str:
    if not isinstance(session_id, str) or not _SESSION_ID.fullmatch(session_id):
        raise ValueError("session_id 必须匹配 [A-Za-z0-9][A-Za-z0-9._-]{0,63}")
    return session_id


def _fsync_dir(path: Path) -> None:
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        if os.name == 'nt':
            return
        raise
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", newline="\n", dir=path.parent,
            prefix=f".{path.name}.", delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        _fsync_dir(path.parent)
    except OSError as error:
        raise SessionStoreError(f"写入失败：{path}") from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _write_json(path: Path, model: BaseModel) -> None:
    payload = json.dumps(model.model_dump(mode="json"), ensure_ascii=False, indent=2, sort_keys=True)
    _write_text(path, payload + "\n")


def _write_jsonl(path: Path, records: Iterable[BaseModel]) -> None:
    _write_text(path, "".join(record.model_dump_json() + "\n" for record in records))


def _read_json(path: Path, model: type[Model]) -> Model:
    if not path.is_file():
        raise SessionStoreError(f"缺少会话文件：{path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SessionStoreError(f"无法读取会话文件：{path}") from error
    if not isinstance(payload, dict):
        raise SessionStoreError(f"会话文件必须是 JSON 对象：{path}")
    try:
        return model.model_validate(payload)
    except ValidationError as error:
        raise SessionStoreError(f"会话文件字段非法：{path}（{error.error_count()} 处）") from error


def _read_jsonl(path: Path, model: type[Model]) -> tuple[Model, ...]:
    if not path.is_file():
        raise SessionStoreError(f"缺少会话文件：{path}")
    records: list[Model] = []
    try:
        with path.open("r", encoding="utf-8") as handle:
            for number, raw in enumerate(handle, start=1):
                if not raw.strip():
                    continue
                try:
                    payload = json.loads(raw)
                    if not isinstance(payload, dict):
                        raise ValueError("record is not an object")
                    records.append(model.model_validate_json(raw))
                except (json.JSONDecodeError, ValidationError, ValueError) as error:
                    raise SessionStoreError(f"会话记录损坏：{path}:{number}") from error
    except OSError as error:
        raise SessionStoreError(f"无法读取会话文件：{path}") from error
    return tuple(records)


class SessionStore:
    """绑定一个会话目录；创建时固定库来源，之后只读写本会话文件。"""

    def __init__(self, root: Path, session_id: str, *, snapshot_base: Path | None = None) -> None:
        self.root = Path(root)
        self.session_id = _validated_session_id(session_id)
        self.snapshot_base = Path(snapshot_base) if snapshot_base is not None else Path.cwd()
        self.session_dir = self.root / self.session_id

    @classmethod
    def create(
        cls,
        root: Path,
        session_id: str,
        *,
        library_mode: Literal["seed", "empty"],
        seed_snapshot_dir: Path | None = None,
        snapshot_base: Path | None = None,
    ) -> "SessionStore":
        """创建独立会话；种子内容只读共享，空库不构造假 SkillSnapshot。"""
        store = cls(root, session_id, snapshot_base=snapshot_base)
        if store.session_dir.exists():
            unexpected = [
                item for item in store.session_dir.iterdir()
                if item.name != _SNAPSHOTS_DIR or (item.is_dir() and any(item.iterdir()))
            ]
            if unexpected:
                raise SessionStoreError(f"会话目录已存在且非空：{store.session_dir}")
        store.session_dir.mkdir(parents=True, exist_ok=True)
        snapshots_dir = store.session_dir / _SNAPSHOTS_DIR
        snapshots_dir.mkdir(exist_ok=True)

        now = datetime.now(timezone.utc)
        if library_mode == "seed":
            if seed_snapshot_dir is None:
                raise ValueError("种子会话必须提供 seed_snapshot_dir")
            seed_path = Path(seed_snapshot_dir)
            resolved_seed = seed_path if seed_path.is_absolute() else store.snapshot_base / seed_path
            snapshot = load_snapshot(resolved_seed)
            seed_dir = seed_path.as_posix()
            metadata = SessionMetadata(
                session_id=store.session_id, library_mode="seed", origin="human_seed",
                seed_snapshot_id=snapshot.snapshot_id, seed_snapshot_digest=snapshot.digest,
                seed_snapshot_dir=seed_dir, created_at=now,
            )
            active = ActivePointer(
                session_id=store.session_id, snapshot_id=snapshot.snapshot_id,
                snapshot_digest=snapshot.digest, snapshot_dir=seed_dir, committed_at=now,
            )
            checkpoint = SessionCheckpoint(
                session_id=store.session_id, active_snapshot_id=snapshot.snapshot_id,
                active_snapshot_digest=snapshot.digest, updated_at=now,
            )
        elif library_mode == "empty":
            if seed_snapshot_dir is not None:
                raise ValueError("空库会话不能提供 seed_snapshot_dir")
            metadata = SessionMetadata(
                session_id=store.session_id, library_mode="empty", origin="empty", created_at=now,
            )
            active = ActivePointer(session_id=store.session_id, committed_at=now)
            checkpoint = SessionCheckpoint(session_id=store.session_id, updated_at=now)
        else:
            raise ValueError("library_mode 必须是 seed 或 empty")

        _write_text(store._history_path, "")
        _write_text(store._provenance_path, "")
        _write_text(store._updates_path, "")
        _write_json(store._session_path, metadata)
        _write_json(store._active_path, active)
        _write_json(store._checkpoint_path, checkpoint)
        return store

    @classmethod
    def open(cls, root: Path, session_id: str, *, snapshot_base: Path | None = None) -> "SessionStore":
        """打开并交叉校验会话文件、Active 快照和检查点。"""
        store = cls(root, session_id, snapshot_base=snapshot_base)
        if not store.session_dir.is_dir():
            raise FileNotFoundError(f"会话目录不存在：{store.session_dir}")
        metadata = store.metadata()
        active = store.active()
        checkpoint = store.checkpoint()
        if metadata.session_id != store.session_id:
            raise SessionStoreError("session.json 的 session_id 与目录不一致")
        mismatch = (active.snapshot_id, active.snapshot_digest, active.update_id) != (
            checkpoint.active_snapshot_id, checkpoint.active_snapshot_digest, checkpoint.active_update_id,
        )
        pending = checkpoint.pending_prepare
        recoverable_commit = (
            pending is not None
            and active.update_id == pending.update_id
            and active.snapshot_id == pending.snapshot_id
            and active.snapshot_digest == pending.snapshot_digest
        )
        if mismatch and not recoverable_commit:
            raise SessionStoreError("active.json 与 checkpoint.json 不一致")
        if active.snapshot_id is not None:
            store._verify_active(active)
        history = store.read_history()
        try:
            store._validate_history(checkpoint, history)
        except SessionStoreError:
            # history 已原子替换但 checkpoint 尚未推进的崩溃窗口；只能由同一
            # 未完成任务的 EVIDENCE 在 LearningSession 中重新核验并补齐。
            pending = checkpoint.task_budget
            if not (pending is not None and history
                    and history[-1].task_sequence == pending.task_sequence == checkpoint.next_task_sequence
                    and history[-1].task_instance_id == pending.task_instance_id
                    and checkpoint.last_processed_task_sequence == pending.task_sequence - 1):
                raise
        store.read_provenance()
        store.read_updates()
        return store

    @property
    def _session_path(self) -> Path:
        return self.session_dir / _SESSION_FILE

    @property
    def _active_path(self) -> Path:
        return self.session_dir / _ACTIVE_FILE

    @property
    def _checkpoint_path(self) -> Path:
        return self.session_dir / _CHECKPOINT_FILE

    @property
    def _history_path(self) -> Path:
        return self.session_dir / _HISTORY_FILE

    @property
    def _provenance_path(self) -> Path:
        return self.session_dir / _PROVENANCE_FILE

    @property
    def _updates_path(self) -> Path:
        return self.session_dir / _UPDATES_FILE

    @property
    def snapshots_dir(self) -> Path:
        return self.session_dir / _SNAPSHOTS_DIR

    def _require_session(self, session_id: str) -> None:
        if session_id != self.session_id:
            raise SessionStoreError(f"记录属于会话 {session_id}，不是 {self.session_id}")

    def _snapshot_path(self, value: str) -> Path:
        if value.startswith(_SESSION_SNAPSHOT_PREFIX):
            return self.session_dir / value[len(_SESSION_SNAPSHOT_PREFIX):]
        path = Path(value)
        return path if path.is_absolute() else self.snapshot_base / path

    def snapshot_pointer(self, snapshot_id: str) -> str:
        return f"{_SESSION_SNAPSHOT_PREFIX}{_SNAPSHOTS_DIR}/{snapshot_id}"

    def _verify_active(self, active: ActivePointer) -> None:
        snapshot_dir = self._snapshot_path(active.snapshot_dir)
        try:
            snapshot = load_snapshot(snapshot_dir)
        except (OSError, RuntimeError) as error:
            raise SessionStoreError(f"无法校验 Active 快照：{active.snapshot_dir}") from error
        if snapshot.snapshot_id != active.snapshot_id or snapshot.digest != active.snapshot_digest:
            raise SessionStoreError("Active 快照内容与指针不一致")
        meta_path = snapshot_dir / _META_FILE
        if active.update_id is not None and not meta_path.is_file():
            raise SessionStoreError("S6 Active 快照缺少提交侧车")
        if meta_path.exists():
            meta = _read_json(meta_path, SnapshotMeta)
            if meta.snapshot_id != active.snapshot_id or meta.update_id != active.update_id:
                raise SessionStoreError("Active 快照侧车与指针不一致")
            if (
                meta.parent_snapshot_id != active.parent_snapshot_id
                or meta.parent_snapshot_digest != active.parent_snapshot_digest
            ):
                raise SessionStoreError("Active 快照父链与指针不一致")

    def metadata(self) -> SessionMetadata:
        value = _read_json(self._session_path, SessionMetadata)
        self._require_session(value.session_id)
        return value

    def active(self) -> ActivePointer:
        value = _read_json(self._active_path, ActivePointer)
        self._require_session(value.session_id)
        return value

    def checkpoint(self) -> SessionCheckpoint:
        value = _read_json(self._checkpoint_path, SessionCheckpoint)
        self._require_session(value.session_id)
        return value

    def load_active_snapshot(self) -> SkillSnapshot | None:
        """加载并校验当前 Active 快照；空库返回 ``None``。"""
        active = self.active()
        if active.snapshot_id is None:
            return None
        self._verify_active(active)
        return load_snapshot(self._snapshot_path(active.snapshot_dir))

    # 创新点 3｜沿运行记录中的快照 ID 回查种子库或会话快照。
    # 这样即使某条 Skill 已被修订或退役，也能按当时的版本核验证据。
    def load_run_snapshot(self, snapshot_id: str) -> SkillSnapshot:
        """恢复已完成运行所冻结的视图，不把最新 Active 当成原运行快照。"""
        metadata = self.metadata()
        try:
            if snapshot_id == metadata.seed_snapshot_id:
                snapshot = load_snapshot(self._snapshot_path(metadata.seed_snapshot_dir))
                if snapshot.snapshot_id != snapshot_id or snapshot.digest != metadata.seed_snapshot_digest:
                    raise SessionStoreError("运行所用种子快照已改变")
                return snapshot
            snapshot = self.load_session_snapshot(snapshot_id)
        except (OSError, UnicodeError, SkillStoreError) as error:
            raise SessionStoreError(f"运行冻结快照无法读取或校验：{snapshot_id}") from error
        if snapshot.snapshot_id != snapshot_id:
            raise SessionStoreError("运行所用快照的 ID 与请求不一致")
        return snapshot

    def read_history(self, *, max_task_sequence: int | None = None) -> tuple[HistoryEntry, ...]:
        """读取严格递增的历史索引；可截断到已提交的最大任务序号。"""
        entries = _read_jsonl(self._history_path, HistoryEntry)
        previous = -1
        for entry in entries:
            self._require_session(entry.session_id)
            if entry.task_sequence <= previous:
                raise SessionStoreError("history 的 task_sequence 必须严格递增")
            previous = entry.task_sequence
        if max_task_sequence is not None:
            if type(max_task_sequence) is not int or max_task_sequence < -1:
                raise ValueError("max_task_sequence 必须是 >= -1 的整数")
            entries = tuple(item for item in entries if item.task_sequence <= max_task_sequence)
        return entries

    def read_provenance(self) -> tuple[RunProvenance, ...]:
        records = _read_jsonl(self._provenance_path, RunProvenance)
        experiences: set[str] = set()
        runs: set[str] = set()
        for record in records:
            self._require_session(record.session_id)
            if record.experience_id in experiences:
                raise SessionStoreError(f"provenance 的 experience_id 重复：{record.experience_id}")
            if record.run_id in runs:
                raise SessionStoreError(f"provenance 的 run_id 重复：{record.run_id}")
            experiences.add(record.experience_id)
            runs.add(record.run_id)
        return records

    def append_history(self, entry: HistoryEntry) -> SessionCheckpoint:
        """追加一条已提交历史并推进检查点；序号必须恰好接续。"""
        if not isinstance(entry, HistoryEntry):
            raise TypeError(f"entry 必须是 HistoryEntry，实际为 {type(entry).__name__}")
        self._require_session(entry.session_id)
        checkpoint = self.checkpoint()
        entries = self.read_history()
        prior = next((item for item in entries if item.task_sequence == entry.task_sequence), None)
        if prior is not None:
            if prior != entry:
                raise SessionStoreError("相同历史序号的内容不一致")
            if entry.task_sequence <= checkpoint.last_processed_task_sequence:
                self._validate_history(checkpoint, entries)
                return checkpoint
        if entry.task_sequence != checkpoint.next_task_sequence:
            raise SessionStoreError(
                f"task_sequence 必须为 {checkpoint.next_task_sequence}，实际为 {entry.task_sequence}"
            )
        if prior is None and any(item.experience_id == entry.experience_id for item in entries):
            raise SessionStoreError(f"experience_id 已存在：{entry.experience_id}")
        if prior is None and any(item.run_id == entry.run_id for item in entries):
            raise SessionStoreError(f"run_id 已存在：{entry.run_id}")
        updated = SessionCheckpoint.model_validate({
            **checkpoint.model_dump(),
            "last_processed_task_sequence": entry.task_sequence,
            "next_task_sequence": entry.task_sequence + 1,
            "processed_task_instance_ids": tuple(sorted(
                set(checkpoint.processed_task_instance_ids) | {entry.task_instance_id}
            )),
            "updated_at": datetime.now(timezone.utc),
        })
        if prior is None:
            _write_jsonl(self._history_path, (*entries, entry))
        _write_json(self._checkpoint_path, updated)
        return updated

    def write_provenance(self, provenance: RunProvenance) -> Path:
        """追加一条运行溯源记录；同一 experience/run 不得重复。"""
        if not isinstance(provenance, RunProvenance):
            raise TypeError(f"provenance 必须是 RunProvenance，实际为 {type(provenance).__name__}")
        self._require_session(provenance.session_id)
        records = self.read_provenance()
        if any(item.experience_id == provenance.experience_id for item in records):
            raise SessionStoreError(f"experience_id 已存在：{provenance.experience_id}")
        if any(item.run_id == provenance.run_id for item in records):
            raise SessionStoreError(f"run_id 已存在：{provenance.run_id}")
        _write_jsonl(self._provenance_path, (*records, provenance))
        return self._provenance_path

    @contextmanager
    def session_lock(self) -> Iterator[None]:
        """非阻塞跨进程互斥；运行环境须提供 POSIX fcntl。"""
        try:
            import fcntl
        except ImportError as error:  # pragma: no cover - Windows host
            raise SessionStoreError("会话写入需要 POSIX fcntl（请在 WSL/Linux 运行）") from error
        lock_path = self.session_dir / ".session.lock"
        with lock_path.open("ab") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise SessionStoreError("会话已被其他写者锁定") from None
            yield

    @contextmanager
    def learning_lock(self) -> Iterator[None]:
        """串行化整个学习执行，避免两个运行器交错写预算、历史和阶段记录。"""
        import fcntl
        with (self.session_dir / ".learning.lock").open("ab") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise SessionStoreError("会话已有学习运行器") from None
            yield

    def write_checkpoint(self, checkpoint: SessionCheckpoint) -> None:
        if not isinstance(checkpoint, SessionCheckpoint):
            raise TypeError(f"checkpoint 必须是 SessionCheckpoint，实际为 {type(checkpoint).__name__}")
        self._require_session(checkpoint.session_id)
        _write_json(self._checkpoint_path, checkpoint)

    def read_updates(self) -> tuple[EvolutionRecord, ...]:
        if not self._updates_path.exists():
            return ()
        records = _read_jsonl(self._updates_path, EvolutionRecord)
        event_ids: set[str] = set()
        for record in records:
            if record.event_id in event_ids:
                raise SessionStoreError(f"updates 的 event_id 重复：{record.event_id}")
            event_ids.add(record.event_id)
        return records

    def append_update(self, record: EvolutionRecord) -> Path:
        if not isinstance(record, EvolutionRecord):
            raise TypeError(f"record 必须是 EvolutionRecord，实际为 {type(record).__name__}")
        records = self.read_updates()
        if any(item.event_id == record.event_id for item in records):
            raise SessionStoreError(f"event_id 已存在：{record.event_id}")
        _write_jsonl(self._updates_path, (*records, record))
        return self._updates_path

    def read_records(self, filename: str, model: type[Model]) -> tuple[Model, ...]:
        """读取会话目录下的通用 JSONL（outcomes/stages 等）。"""
        if not re.fullmatch(r"[A-Za-z0-9._-]+", filename):
            raise ValueError("filename 只能是安全的文件名")
        if filename in {
            _SESSION_FILE, _ACTIVE_FILE, _CHECKPOINT_FILE, _HISTORY_FILE,
            _PROVENANCE_FILE, _UPDATES_FILE,
        }:
            raise ValueError("不能通过通用接口读取结构化会话文件")
        path = self.session_dir / filename
        if not path.exists():
            return ()
        return _read_jsonl(path, model)

    def append_record(self, filename: str, record: BaseModel) -> Path:
        if not isinstance(record, BaseModel):
            raise TypeError(f"record 必须是 BaseModel，实际为 {type(record).__name__}")
        records = self.read_records(filename, type(record))
        path = self.session_dir / filename
        _write_jsonl(path, (*records, record))
        return path

    def stage_snapshot(self, snapshot: SkillSnapshot, meta: SnapshotMeta) -> Path:
        """在不可见的暂存目录写出完整快照与侧车，返回暂存路径。"""
        if not isinstance(snapshot, SkillSnapshot):
            raise TypeError(f"snapshot 必须是 SkillSnapshot，实际为 {type(snapshot).__name__}")
        if not isinstance(meta, SnapshotMeta):
            raise TypeError(f"meta 必须是 SnapshotMeta，实际为 {type(meta).__name__}")
        if meta.snapshot_id != snapshot.snapshot_id:
            raise ValueError("meta.snapshot_id 与 snapshot 不一致")
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".preparing-", dir=self.snapshots_dir))
        try:
            staging.rmdir()
            save_snapshot(snapshot, staging)
            # S5 save_snapshot 保持兼容；S6 在发布 Active 前补齐持久性屏障。
            for filename in ('manifest.json', 'skills.jsonl'):
                with (staging / filename).open('rb') as handle:
                    os.fsync(handle.fileno())
            _write_json(staging / _META_FILE, meta)
            _fsync_dir(staging)
            _fsync_dir(self.snapshots_dir)
            return staging
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            raise

    def publish_snapshot(
        self, staging: Path, snapshot_id: str, *, expected_update_id: str, expected_digest: str,
    ) -> Path:
        """把完整暂存目录原子发布为不可变快照；同 update_id 内容可幂等复用。"""
        final = self.snapshots_dir / snapshot_id
        if final.exists():
            meta = _read_json(final / _META_FILE, SnapshotMeta)
            try:
                existing = load_snapshot(final)
            except (OSError, RuntimeError) as error:
                raise SessionStoreError(f"已存在快照无法校验：{final}") from error
            if meta.update_id != expected_update_id or existing.digest != expected_digest:
                raise SessionStoreError("快照目录已存在且内容不一致")
            shutil.rmtree(staging, ignore_errors=True)
            return final
        try:
            os.replace(staging, final)
            _fsync_dir(self.snapshots_dir)
        except OSError as error:
            shutil.rmtree(staging, ignore_errors=True)
            raise SessionStoreError(f"发布快照失败：{final}") from error
        return final

    def read_snapshot_meta(self, snapshot_id: str) -> SnapshotMeta:
        return _read_json(self.snapshots_dir / snapshot_id / _META_FILE, SnapshotMeta)

    def load_session_snapshot(self, snapshot_id: str) -> SkillSnapshot:
        snapshot = load_snapshot(self.snapshots_dir / snapshot_id)
        meta = self.read_snapshot_meta(snapshot_id)
        if meta.snapshot_id != snapshot.snapshot_id:
            raise SessionStoreError("快照侧车与 manifest 的 snapshot_id 不一致")
        return snapshot

    # 创新点 4｜以 active.json 的原子替换作为新快照的可见时刻。
    # 检查点随后单独写入。两次写入之间若中断，恢复时可按更新标识判定进度。
    def commit_active(self, active: ActivePointer, checkpoint: SessionCheckpoint) -> None:
        """逻辑提交点：先原子写 active，再写 checkpoint；失败可由 RECOVER 判定。"""
        if not isinstance(active, ActivePointer) or not isinstance(checkpoint, SessionCheckpoint):
            raise TypeError("active/checkpoint 类型不符")
        self._require_session(active.session_id)
        self._require_session(checkpoint.session_id)
        if (active.snapshot_id, active.snapshot_digest, active.update_id) != (
            checkpoint.active_snapshot_id, checkpoint.active_snapshot_digest, checkpoint.active_update_id,
        ):
            raise SessionStoreError("active 与 checkpoint 的 Active 字段不一致")
        if active.snapshot_id is not None:
            self._verify_active(active)
        _write_json(self._active_path, active)
        _write_json(self._checkpoint_path, checkpoint)
        _fsync_dir(self.session_dir)

    @staticmethod
    def _validate_history(checkpoint: SessionCheckpoint, entries: tuple[HistoryEntry, ...]) -> None:
        maximum = entries[-1].task_sequence if entries else -1
        if checkpoint.last_processed_task_sequence != maximum:
            raise SessionStoreError("checkpoint 与 history 的最大任务序号不一致")
        if checkpoint.next_task_sequence != maximum + 1:
            raise SessionStoreError("checkpoint 的 next_task_sequence 与 history 不一致")
        instances = tuple(sorted({entry.task_instance_id for entry in entries}))
        if checkpoint.processed_task_instance_ids != instances:
            raise SessionStoreError("checkpoint 的任务实例集合与 history 不一致")
