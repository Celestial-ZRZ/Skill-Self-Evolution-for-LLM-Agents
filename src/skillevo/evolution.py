"""S6 演化契约：会话元数据、Active 指针、检查点与运行溯源。

公开面见 ``docs/modules/evolution.md``。只依赖 pydantic 与 S4/S5 的纯数据契约；
不做持久化、不调用模型、不读取环境。
"""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from skillevo.contracts import TerminationReason

__all__ = [
    "EVOLUTION_SCHEMA_VERSION",
    "ActivePointer",
    "HistoryEntry",
    "InjectedSkill",
    "RunProvenance",
    "SessionCheckpoint",
    "SessionMetadata",
]

EVOLUTION_SCHEMA_VERSION = "1.0"

_SESSION_ID = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
_DIGEST = r"^[0-9a-f]{64}$"


class InjectedSkill(BaseModel):
    """一次运行实际注入的 Skill 标识与版本。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    skill_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    version: int = Field(ge=1, strict=True)


class RunProvenance(BaseModel):
    """一次学习任务运行的侧车溯源记录，不改 S4 ``TaskRun`` / S5 ``Experience``。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    session_id: str = Field(pattern=_SESSION_ID)
    experience_id: str = Field(min_length=1, pattern=r"^exp:.+$")
    run_id: str = Field(min_length=1)
    task_instance_id: str = Field(min_length=1)
    dataset_split: Literal["train"]
    base_snapshot_id: str = Field(min_length=1)
    base_snapshot_digest: str = Field(pattern=_DIGEST)
    injected_skills: tuple[InjectedSkill, ...] = ()
    context_source: str = Field(min_length=1)
    created_at: AwareDatetime

    @model_validator(mode="after")
    def _unique_injected_skills(self) -> "RunProvenance":
        ids = [item.skill_id for item in self.injected_skills]
        if len(ids) != len(set(ids)):
            raise ValueError("injected_skills 不能包含重复的 skill_id")
        return self


class SessionMetadata(BaseModel):
    """会话创建时的库来源；种子内容保持只读并可被多个会话共享。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    session_id: str = Field(pattern=_SESSION_ID)
    library_mode: Literal["seed", "empty"]
    origin: Literal["human_seed", "empty"]
    seed_snapshot_id: str | None = None
    seed_snapshot_digest: str | None = Field(default=None, pattern=_DIGEST)
    seed_snapshot_dir: str | None = None
    created_at: AwareDatetime

    @model_validator(mode="after")
    def _consistent_origin(self) -> "SessionMetadata":
        seed_fields = (self.seed_snapshot_id, self.seed_snapshot_digest, self.seed_snapshot_dir)
        if self.library_mode == "seed":
            if self.origin != "human_seed":
                raise ValueError("种子会话的 origin 必须是 human_seed")
            if any(value is None for value in seed_fields):
                raise ValueError("种子会话必须记录 seed_snapshot_id/digest/dir")
        else:
            if self.origin != "empty":
                raise ValueError("空库会话的 origin 必须是 empty")
            if any(value is not None for value in seed_fields):
                raise ValueError("空库会话不能记录种子快照字段")
        return self


class ActivePointer(BaseModel):
    """每个会话独立的当前 Active 快照引用；空库时三个快照字段均为空。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    session_id: str = Field(pattern=_SESSION_ID)
    snapshot_id: str | None = None
    snapshot_digest: str | None = Field(default=None, pattern=_DIGEST)
    snapshot_dir: str | None = None
    update_id: str | None = None
    parent_snapshot_id: str | None = None
    parent_snapshot_digest: str | None = Field(default=None, pattern=_DIGEST)
    committed_at: AwareDatetime

    @model_validator(mode="after")
    def _consistent_pointer(self) -> "ActivePointer":
        snapshot_fields = (self.snapshot_id, self.snapshot_digest, self.snapshot_dir)
        if any(value is None for value in snapshot_fields) and any(value is not None for value in snapshot_fields):
            raise ValueError("snapshot_id/digest/dir 必须同时为空或同时存在")
        parent_fields = (self.parent_snapshot_id, self.parent_snapshot_digest)
        if any(value is None for value in parent_fields) and any(value is not None for value in parent_fields):
            raise ValueError("parent_snapshot_id/digest 必须同时为空或同时存在")
        if self.snapshot_id is None and self.parent_snapshot_id is not None:
            raise ValueError("没有当前快照时不能记录父快照")
        if self.snapshot_id is not None and self.parent_snapshot_id == self.snapshot_id:
            raise ValueError("父快照不能与当前快照相同")
        return self


class SessionCheckpoint(BaseModel):
    """会话级演化检查点；任务序号单调递增，历史顺序不依赖墙钟时间。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    session_id: str = Field(pattern=_SESSION_ID)
    active_snapshot_id: str | None = None
    active_snapshot_digest: str | None = Field(default=None, pattern=_DIGEST)
    active_update_id: str | None = None
    next_task_sequence: int = Field(default=0, ge=0, strict=True)
    last_processed_task_sequence: int = Field(default=-1, ge=-1, strict=True)
    processed_task_instance_ids: tuple[str, ...] = ()
    updated_at: AwareDatetime

    @field_validator("processed_task_instance_ids")
    @classmethod
    def _canonical_instances(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(not item for item in value):
            raise ValueError("processed_task_instance_ids 不能包含空值")
        if len(value) != len(set(value)):
            raise ValueError("processed_task_instance_ids 不能重复")
        return tuple(sorted(value))

    @model_validator(mode="after")
    def _consistent_checkpoint(self) -> "SessionCheckpoint":
        if (self.active_snapshot_id is None) != (self.active_snapshot_digest is None):
            raise ValueError("active_snapshot_id/digest 必须同时为空或同时存在")
        if self.next_task_sequence <= self.last_processed_task_sequence:
            raise ValueError("next_task_sequence 必须大于 last_processed_task_sequence")
        return self


class HistoryEntry(BaseModel):
    """会话历史索引的一条已提交任务；检索只读这些记录，不扫描原始日志。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = EVOLUTION_SCHEMA_VERSION
    session_id: str = Field(pattern=_SESSION_ID)
    task_sequence: int = Field(ge=0, strict=True)
    task_instance_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    experience_id: str = Field(min_length=1, pattern=r"^exp:.+$")
    task_text: str = Field(min_length=1)
    task_type: str | None = None
    dataset_split: Literal["train"]
    success: bool
    termination_reason: TerminationReason
    step_count: int = Field(ge=0, strict=True)
    base_snapshot_id: str = Field(min_length=1)
    base_snapshot_digest: str = Field(pattern=_DIGEST)
    injected_skills: tuple[InjectedSkill, ...] = ()
    committed_at: AwareDatetime

    @model_validator(mode="after")
    def _consistent_entry(self) -> "HistoryEntry":
        if self.success != (self.termination_reason == "success"):
            raise ValueError("success 必须与 termination_reason=success 一致")
        ids = [item.skill_id for item in self.injected_skills]
        if len(ids) != len(set(ids)):
            raise ValueError("injected_skills 不能包含重复的 skill_id")
        return self
