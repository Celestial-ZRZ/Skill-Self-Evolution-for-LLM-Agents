"""S6 动态 Skill 视图：只注入 Active、构造运行溯源并检索历史 Experience。

公开面见 ``docs/modules/dynamic_skill.md``。本模块只依赖纯数据与检索公开面；
不构造环境、不读写会话目录、不调用模型。
"""

# 创新点 1、6（见 reports/s8/技术创新报告.md 第 4.6 节）：
# - 创新点 1：构造 RunProvenance 并关联执行时技能快照，历史检索只读取已持久化记录。
# - 创新点 6：动态执行只注入快照中的 Active 技能并渲染冻结上下文，不暴露未发布候选。

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Iterable

from pydantic import BaseModel, ConfigDict, Field

from skillevo.contracts import InjectedContext, TaskRun, TaskSpec
from skillevo.evolution import HistoryEntry, InjectedSkill, RunProvenance
from skillevo.experience import Experience
from skillevo.retrieval import KeywordRetriever, RetrievalConfig, render_context, tokenize
from skillevo.skill import SkillSnapshot

__all__ = [
    "EMPTY_VIEW_DIGEST",
    "HistoryHit",
    "HistoryRetrievalConfig",
    "build_dynamic_context",
    "build_history_entry",
    "build_run_provenance",
    "dynamic_view_id",
    "select_history",
]

_DYNAMIC_SOURCE = "dynamic-skill-view:"
EMPTY_VIEW_DIGEST = hashlib.sha256(b"[]").hexdigest()


def dynamic_view_id(session_id: str) -> str:
    """空库会话使用的合成视图 ID；不是可加载的 S5 快照。"""
    if not isinstance(session_id, str) or not session_id.strip():
        raise ValueError("session_id 不能为空")
    return f"s6-empty:{session_id}"


def build_dynamic_context(
    task: TaskSpec,
    snapshot: SkillSnapshot | None,
    *,
    session_id: str,
    config: RetrievalConfig | None = None,
) -> InjectedContext:
    """构造只含 Active Skill 的动态上下文；空库/零 active 使用 fallback。

    ``snapshot=None`` 表示空库会话，使用合成视图 ID 与空内容摘要，不构造
    非法空 ``SkillSnapshot``。非空快照仍按 S5 的完整内容校验渲染，再改写为
    ``mode="dynamic_skill"``。
    """
    if not isinstance(task, TaskSpec):
        raise TypeError(f"task 必须是 TaskSpec，实际为 {type(task).__name__}")
    if snapshot is not None and not isinstance(snapshot, SkillSnapshot):
        raise TypeError(f"snapshot 必须是 SkillSnapshot 或 None，实际为 {type(snapshot).__name__}")
    if not isinstance(session_id, str) or not session_id.strip():
        raise ValueError("session_id 不能为空")
    active_config = config or RetrievalConfig()
    if not isinstance(active_config, RetrievalConfig):
        raise TypeError(f"config 必须是 RetrievalConfig，实际为 {type(active_config).__name__}")

    if snapshot is None:
        view_id = dynamic_view_id(session_id)
        return InjectedContext(
            content=active_config.fallback_text + "\n",
            source=f"{_DYNAMIC_SOURCE}{view_id}",
            skill_snapshot_id=view_id,
            skill_ids=(),
            mode="dynamic_skill",
        )

    # 先全量检索，再按 active 过滤，避免 inactive Skill 占用原 top_k。
    full_config = active_config.model_copy(update={"top_k": snapshot.skill_count})
    hits = KeywordRetriever(full_config).retrieve(task, snapshot)
    active_hits = tuple(hit for hit in hits if hit.skill.status == "active")[: active_config.top_k]
    context = render_context(active_hits, snapshot, active_config)
    return context.model_copy(
        update={
            "mode": "dynamic_skill",
            "source": f"{_DYNAMIC_SOURCE}{snapshot.snapshot_id}",
        }
    )


def _injected_skills(
    snapshot: SkillSnapshot | None, skill_ids: Iterable[str],
) -> tuple[InjectedSkill, ...]:
    ids = tuple(skill_ids)
    if any(not isinstance(skill_id, str) or not skill_id for skill_id in ids):
        raise ValueError("注入的 skill_id 必须是非空字符串")
    if len(ids) != len(set(ids)):
        raise ValueError("注入的 skill_id 不能重复")
    if snapshot is None:
        if ids:
            raise ValueError("空库会话不能注入任何 Skill")
        return ()

    members = {skill.skill_id: skill for skill in snapshot.skills}
    selected: list[InjectedSkill] = []
    for skill_id in ids:
        skill = members.get(skill_id)
        if skill is None:
            raise ValueError(f"注入的 Skill 不在当前快照中：{skill_id}")
        if skill.status != "active":
            raise ValueError(f"只能注入 active Skill：{skill_id}（{skill.status}）")
        selected.append(InjectedSkill(skill_id=skill.skill_id, version=skill.version))
    return tuple(sorted(selected, key=lambda item: item.skill_id))


def _validate_experience_matches_run(run: TaskRun, experience: Experience) -> None:
    checks = (
        (experience.run_id, str(run.run_id), "run_id"),
        (experience.task_id, run.task.task_id, "task_id"),
        (experience.dataset_split, run.task.dataset_split, "dataset_split"),
        (experience.task_type, run.task.task_type, "task_type"),
        (experience.success, run.result.success, "success"),
        (experience.termination_reason, run.result.termination_reason, "termination_reason"),
        (experience.step_count, run.result.step_count, "step_count"),
        (experience.source_run_schema_version, run.schema_version, "source_run_schema_version"),
    )
    for actual, expected, field in checks:
        if actual != expected:
            raise ValueError(f"Experience 与 TaskRun 的 {field} 不一致")


def build_run_provenance(
    *,
    session_id: str,
    run: TaskRun,
    experience: Experience,
    snapshot: SkillSnapshot | None,
    context: InjectedContext,
    created_at: datetime | None = None,
) -> RunProvenance:
    """校验运行、经验、上下文和快照后构造侧车溯源记录。"""
    if not isinstance(run, TaskRun):
        raise TypeError(f"run 必须是 TaskRun，实际为 {type(run).__name__}")
    if not isinstance(experience, Experience):
        raise TypeError(f"experience 必须是 Experience，实际为 {type(experience).__name__}")
    if snapshot is not None and not isinstance(snapshot, SkillSnapshot):
        raise TypeError(f"snapshot 必须是 SkillSnapshot 或 None，实际为 {type(snapshot).__name__}")
    if not isinstance(context, InjectedContext):
        raise TypeError(f"context 必须是 InjectedContext，实际为 {type(context).__name__}")
    if not isinstance(session_id, str) or not session_id.strip():
        raise ValueError("session_id 不能为空")
    if run.execution.mode != "dynamic_skill":
        raise ValueError("学习任务必须以 dynamic_skill 模式运行")
    if context.mode != "dynamic_skill":
        raise ValueError("注入上下文必须是 dynamic_skill 模式")
    if run.task.dataset_split != "train":
        raise ValueError("学习任务只允许 train 拆分")
    if context.skill_snapshot_id != run.execution.skill_snapshot_id:
        raise ValueError("上下文的 skill_snapshot_id 与 TaskRun 不一致")
    if context.source != run.execution.context_source:
        raise ValueError("上下文的 source 与 TaskRun 不一致")
    if tuple(context.skill_ids) != tuple(run.execution.injected_skill_ids):
        raise ValueError("上下文的 skill_ids 与 TaskRun 不一致")
    _validate_experience_matches_run(run, experience)

    if snapshot is None:
        expected_id = dynamic_view_id(session_id)
        expected_digest = EMPTY_VIEW_DIGEST
    else:
        if run.execution.skill_snapshot_id != snapshot.snapshot_id:
            raise ValueError("TaskRun 的 skill_snapshot_id 与当前快照不一致")
        expected_id = snapshot.snapshot_id
        expected_digest = snapshot.digest
    if context.skill_snapshot_id != expected_id:
        raise ValueError("上下文不属于当前 Active 视图")
    if context.source != f"{_DYNAMIC_SOURCE}{expected_id}":
        raise ValueError("上下文 source 不是标准动态视图")
    injected = _injected_skills(snapshot, context.skill_ids)

    return RunProvenance(
        session_id=session_id,
        experience_id=experience.experience_id,
        run_id=str(run.run_id),
        task_instance_id=run.task.task_id,
        dataset_split="train",
        base_snapshot_id=expected_id,
        base_snapshot_digest=expected_digest,
        injected_skills=injected,
        context_source=context.source,
        created_at=created_at or datetime.now(timezone.utc),
    )


def build_history_entry(
    *,
    session_id: str,
    task_sequence: int,
    run: TaskRun,
    experience: Experience,
    provenance: RunProvenance,
    committed_at: datetime | None = None,
) -> HistoryEntry:
    """把已校验的运行与溯源记录转换为会话历史索引条目。"""
    if not isinstance(run, TaskRun):
        raise TypeError(f"run 必须是 TaskRun，实际为 {type(run).__name__}")
    if not isinstance(experience, Experience):
        raise TypeError(f"experience 必须是 Experience，实际为 {type(experience).__name__}")
    if not isinstance(provenance, RunProvenance):
        raise TypeError(f"provenance 必须是 RunProvenance，实际为 {type(provenance).__name__}")
    if type(task_sequence) is not int or task_sequence < 0:
        raise ValueError("task_sequence 必须是 >= 0 的整数")
    if run.task.dataset_split != "train":
        raise ValueError("历史索引只允许 train 拆分")
    _validate_experience_matches_run(run, experience)
    if provenance.session_id != session_id:
        raise ValueError("provenance 不属于当前会话")
    if provenance.experience_id != experience.experience_id:
        raise ValueError("provenance 的 experience_id 不一致")
    if provenance.run_id != str(run.run_id):
        raise ValueError("provenance 的 run_id 不一致")
    if provenance.task_instance_id != run.task.task_id:
        raise ValueError("provenance 的 task_instance_id 不一致")
    if provenance.base_snapshot_id != run.execution.skill_snapshot_id:
        raise ValueError("provenance 的 base_snapshot_id 与 TaskRun 不一致")
    if provenance.context_source != run.execution.context_source:
        raise ValueError("provenance 的 context_source 与 TaskRun 不一致")
    provenance_ids = tuple(sorted(item.skill_id for item in provenance.injected_skills))
    run_ids = tuple(sorted(run.execution.injected_skill_ids))
    if provenance_ids != run_ids:
        raise ValueError("provenance 的注入 Skill 集合与 TaskRun 不一致")

    return HistoryEntry(
        session_id=session_id,
        task_sequence=task_sequence,
        task_instance_id=run.task.task_id,
        run_id=str(run.run_id),
        experience_id=experience.experience_id,
        task_text=run.task.task_text,
        task_type=run.task.task_type,
        dataset_split="train",
        success=run.result.success,
        termination_reason=run.result.termination_reason,
        step_count=run.result.step_count,
        base_snapshot_id=provenance.base_snapshot_id,
        base_snapshot_digest=provenance.base_snapshot_digest,
        injected_skills=provenance.injected_skills,
        committed_at=committed_at or datetime.now(timezone.utc),
    )


class HistoryHit(BaseModel):
    """一条历史检索结果，保留分数与命中来源以便审计。"""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    entry: HistoryEntry
    score: float = Field(ge=0.0)
    matched_task_type: bool = False
    matched_skill_ids: tuple[str, ...] = ()
    matched_terms: tuple[str, ...] = ()


class HistoryRetrievalConfig(BaseModel):
    """历史 Experience 的确定性检索参数；Naive 与 Gated 共用。"""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    limit: int = Field(default=5, ge=0, le=5)
    skill_overlap_weight: float = Field(default=3.0, ge=0.0)
    task_type_weight: float = Field(default=2.0, ge=0.0)
    text_overlap_weight: float = Field(default=1.0, ge=0.0)
    min_score: float = Field(default=0.0, ge=0.0)


def _hit_key(hit: HistoryHit) -> tuple[float, int, str]:
    return (-hit.score, hit.entry.task_sequence, hit.entry.experience_id)


# 本项目创新点 05｜当前经验与历史相关经验联合检索
# 历史候选限于同一会话中截止序号以内的训练记录，排除当前实例。
# 用注入过的 Skill、任务类型和任务词项计算相关度，按实例去重后取前 K 条。
def select_history(
    *,
    session_id: str,
    current: Experience,
    current_task_text: str,
    current_injected_skills: Iterable[InjectedSkill] = (),
    entries: Iterable[HistoryEntry],
    max_task_sequence: int,
    config: HistoryRetrievalConfig | None = None,
) -> tuple[HistoryHit, ...]:
    """从已提交历史中选择最多 5 条相关经验。

    过滤顺序：本会话 → 序号不晚于 ``max_task_sequence`` → 排除当前实例 →
    至少一个相关信号。每个 ``task_instance_id`` 只保留最相关的一条；排序为
    分数降序、任务序号升序、Experience ID 升序。
    """
    if not isinstance(session_id, str) or not session_id.strip():
        raise ValueError("session_id 不能为空")
    if not isinstance(current, Experience):
        raise TypeError(f"current 必须是 Experience，实际为 {type(current).__name__}")
    if current.dataset_split != "train":
        raise ValueError("当前任务只允许 train 拆分")
    if not isinstance(current_task_text, str) or not current_task_text.strip():
        raise ValueError("current_task_text 不能为空")
    if type(max_task_sequence) is not int or max_task_sequence < -1:
        raise ValueError("max_task_sequence 必须是 >= -1 的整数")
    active_config = config or HistoryRetrievalConfig()
    if not isinstance(active_config, HistoryRetrievalConfig):
        raise TypeError(f"config 必须是 HistoryRetrievalConfig，实际为 {type(active_config).__name__}")

    supplied = tuple(current_injected_skills)
    if any(not isinstance(item, InjectedSkill) for item in supplied):
        raise TypeError("current_injected_skills 只能包含 InjectedSkill")
    current_ids = tuple(item.skill_id for item in supplied)
    if len(current_ids) != len(set(current_ids)):
        raise ValueError("current_injected_skills 不能重复")
    skill_ids = set(current_ids)
    terms = set(tokenize(current_task_text))

    seen_sequences: set[int] = set()
    candidates: list[HistoryHit] = []
    for entry in entries:
        if not isinstance(entry, HistoryEntry):
            raise TypeError(f"entries 只能包含 HistoryEntry，实际为 {type(entry).__name__}")
        if entry.session_id != session_id:
            raise ValueError("历史记录不属于当前会话")
        if entry.task_sequence in seen_sequences:
            raise ValueError(f"历史 task_sequence 重复：{entry.task_sequence}")
        seen_sequences.add(entry.task_sequence)
        if entry.task_sequence > max_task_sequence:
            continue
        if entry.dataset_split != "train":
            continue
        if entry.task_instance_id == current.task_id:
            continue

        entry_skill_ids = {item.skill_id for item in entry.injected_skills}
        matched_skill_ids = tuple(sorted(skill_ids & entry_skill_ids))
        matched_terms = tuple(sorted(terms & set(tokenize(entry.task_text))))
        matched_task_type = bool(current.task_type and entry.task_type == current.task_type)
        score = (
            len(matched_skill_ids) * active_config.skill_overlap_weight
            + (active_config.task_type_weight if matched_task_type else 0.0)
            + len(matched_terms) * active_config.text_overlap_weight
        )
        if score <= active_config.min_score:
            continue
        candidates.append(HistoryHit(
            entry=entry, score=score, matched_task_type=matched_task_type,
            matched_skill_ids=matched_skill_ids, matched_terms=matched_terms,
        ))

    best: dict[str, HistoryHit] = {}
    for hit in candidates:
        existing = best.get(hit.entry.task_instance_id)
        if existing is None or _hit_key(hit) < _hit_key(existing):
            best[hit.entry.task_instance_id] = hit
    selected = sorted(best.values(), key=_hit_key)[: active_config.limit]
    return tuple(selected)
