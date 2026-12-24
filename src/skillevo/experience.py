"""S5 Experience 契约：把 S4 的原始执行事实派生成可追溯的分析记录。

公开面见 ``docs/modules/experience.md``；只依赖 pydantic 与 ``skillevo.contracts``。
"""

# 创新点 1（见 reports/s8/技术创新报告.md 第 4.6 节）：分层执行事实与经验证据链。
# build_experience 仅由规则从 TaskRun 派生摘要与经验，标注 rule_derived / unverified，
# 不复制完整轨迹，分析性结论与已验证环境事实分开。

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from skillevo.contracts import DatasetSplit, TaskRun, TerminationReason

__all__ = [
    "EXPERIENCE_SCHEMA_VERSION",
    "AnalysisSource",
    "Experience",
    "VerificationStatus",
    "build_experience",
]

EXPERIENCE_SCHEMA_VERSION = "1.0"

AnalysisSource = Literal["environment_fact", "rule_derived", "model_inference"]
VerificationStatus = Literal["environment_confirmed", "unverified", "validated"]

_NON_TASK_FAILURES = frozenset({"model_error", "environment_error", "interrupted"})


class Experience(BaseModel):
    """一次任务执行的可追溯分析记录，不复制原始动作轨迹。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = EXPERIENCE_SCHEMA_VERSION
    experience_id: str = Field(min_length=1, pattern=r"^exp:.+$")
    run_id: str = Field(min_length=1)
    task_id: str = Field(min_length=1)
    dataset_split: DatasetSplit
    task_type: str | None = None
    success: bool
    termination_reason: TerminationReason
    step_count: int = Field(ge=0)
    summary: str = Field(min_length=1)
    lessons: tuple[str, ...] = ()
    analysis_source: AnalysisSource = "rule_derived"
    verification_status: VerificationStatus = "unverified"
    source_run_schema_version: str = Field(min_length=1)
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def _require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
            raise ValueError("created_at 必须是带时区的时间")
        return value


def build_experience(run: TaskRun, *, created_at: datetime | None = None) -> Experience:
    """由 ``TaskRun`` 确定性派生 ``Experience``；不调用模型、不读磁盘。"""
    if not isinstance(run, TaskRun):
        raise TypeError(f"run 必须是 TaskRun，实际为 {type(run).__name__}")
    if not run.run_id:
        raise ValueError("TaskRun.run_id 不能为空")

    run_id = str(run.run_id)
    return Experience(
        experience_id=f"exp:{run_id}",
        run_id=run_id,
        task_id=run.task.task_id,
        dataset_split=run.task.dataset_split,
        task_type=run.task.task_type,
        success=run.result.success,
        termination_reason=run.result.termination_reason,
        step_count=run.result.step_count,
        summary=_summarize(run),
        lessons=_derive_lessons(run),
        analysis_source="rule_derived",
        verification_status="unverified",
        source_run_schema_version=run.schema_version,
        created_at=created_at or datetime.now(timezone.utc),
    )


def _summarize(run: TaskRun) -> str:
    if run.result.success:
        return f"任务在 {run.result.step_count} 步内成功完成。"
    return f"任务在 {run.result.step_count} 步后终止，原因：{run.result.termination_reason}。"


def _derive_lessons(run: TaskRun) -> tuple[str, ...]:
    lessons: list[str] = []
    reason = run.result.termination_reason

    if run.result.success:
        lessons.append(f"成功轨迹共 {run.result.step_count} 步；同类任务的步数预算不应低于该值。")
        first_action = next((step.action for step in run.steps if step.action), None)
        if first_action is not None:
            lessons.append(f"首个有效动作为「{first_action}」，可作为同类任务的起始探测动作。")
        return tuple(lessons)

    if reason in ("invalid_action", "invalid_output"):
        lessons.append("决策前先核对动作是否在当前合法动作列表中；格式或合法性错误会立即终止本次尝试。")
    elif reason == "step_limit":
        lessons.append("达到步数上限：先定位目标再操作，避免在无关容器间反复移动。")
    elif reason in _NON_TASK_FAILURES:
        lessons.append(f"本次属于 {reason}，不是任务策略本身的失败，不应作为技能质量的负证据。")

    lessons.append(f"终止原因 {reason}；同类任务应优先排查该失败类别。")
    return tuple(lessons)
