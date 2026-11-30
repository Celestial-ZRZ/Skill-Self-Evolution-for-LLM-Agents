"""S6 测试共用构造器：只用 Mock/假环境，不依赖 ALFWorld 或真实模型。"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime
from pathlib import Path

from skillevo.contracts import (
    Execution,
    GenerationParameters,
    InjectedContext,
    RunModel,
    RunResult,
    TaskRun,
    TaskSpec,
)
from skillevo.evolution import HistoryEntry, InjectedSkill
from skillevo.experience import Experience
from skillevo.skill import Skill, SkillSnapshot, build_snapshot
from tests.s5_helpers import T0, step

REPO_ROOT = Path(__file__).resolve().parents[1]
SEED_SNAPSHOT = REPO_ROOT / "skills" / "seed-v1"
DEFAULT_RUN_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")
UNIT_DIGEST = hashlib.sha256(b"unit").hexdigest()


def make_task(**overrides) -> TaskSpec:
    fields = dict(
        task_id="alfworld:train/sample/1",
        task_text="Put a clean mug in the cabinet.",
        environment="alfworld-text",
        dataset_split="train",
        seed=0,
        task_type="pick_clean_then_place_in_recep",
    )
    fields.update(overrides)
    return TaskSpec(**fields)


def make_skill(
    skill_id: str = "alpha",
    *,
    status: str = "active",
    version: int = 1,
    name: str | None = None,
    description: str | None = None,
    keywords: tuple[str, ...] = (),
    conditions: tuple[str, ...] = ("Use when the task matches.",),
    procedure: tuple[str, ...] = ("Do the matching action.",),
    task_types: tuple[str, ...] = (),
) -> Skill:
    return Skill(
        skill_id=skill_id,
        skill_name=name or f"Skill {skill_id}",
        description=description or f"Guidance for {skill_id}.",
        applicable_conditions=conditions,
        procedure=procedure,
        keywords=keywords,
        task_types=task_types,
        version=version,
        status=status,
    )


def make_snapshot(
    skills: tuple[Skill, ...] | list[Skill],
    *,
    snapshot_id: str = "unit-snapshot",
    source: str = "unit-test",
    created_at: datetime = T0,
) -> SkillSnapshot:
    return build_snapshot(skills, snapshot_id=snapshot_id, source=source, created_at=created_at)


def make_injected(skill_id: str = "alpha", version: int = 1) -> InjectedSkill:
    return InjectedSkill(skill_id=skill_id, version=version)


def make_dynamic_run(
    context: InjectedContext,
    *,
    task: TaskSpec | None = None,
    run_id: uuid.UUID | None = None,
    success: bool = True,
    termination_reason: str | None = None,
    steps: tuple | None = None,
    experiment_id: str = "s6-test",
) -> TaskRun:
    task = task or make_task()
    if steps is None:
        steps = (
            (step(0, "look", done=True, won=True),)
            if success
            else (step(0, "look", done=True, won=False),)
        )
    if termination_reason is None:
        termination_reason = "success" if success else "environment_failure"
    return TaskRun(
        schema_version="1.0",
        run_id=run_id or DEFAULT_RUN_ID,
        experiment_id=experiment_id,
        task=task,
        model=RunModel(
            provider="mock",
            model_id="mock",
            requested_model_id="mock",
            prompt_version="s4-actions-json-v1",
            parameters=GenerationParameters(),
        ),
        execution=Execution(
            mode=context.mode,
            max_steps=5,
            context_source=context.source,
            skill_snapshot_id=context.skill_snapshot_id,
            injected_skill_ids=context.skill_ids,
        ),
        started_at=T0,
        finished_at=T0,
        initial_observation="You see a counter.",
        initial_done=False,
        initial_won=False,
        initial_truncated=False,
        result=RunResult(
            success=success,
            termination_reason=termination_reason,
            step_count=len(steps),
            error=None,
        ),
        steps=steps,
    )


def make_experience(
    *,
    run_id: uuid.UUID = DEFAULT_RUN_ID,
    task_id: str = "alfworld:train/sample/1",
    task_type: str | None = "pick_clean_then_place_in_recep",
    success: bool = True,
    termination_reason: str = "success",
    step_count: int = 1,
    created_at: datetime = T0,
) -> Experience:
    return Experience(
        experience_id=f"exp:{run_id}",
        run_id=str(run_id),
        task_id=task_id,
        dataset_split="train",
        task_type=task_type,
        success=success,
        termination_reason=termination_reason,
        step_count=step_count,
        summary="unit summary",
        lessons=(),
        analysis_source="rule_derived",
        verification_status="unverified",
        source_run_schema_version="1.0",
        created_at=created_at,
    )


def make_history_entry(
    *,
    session_id: str = "s6-test",
    task_sequence: int = 0,
    task_instance_id: str = "alfworld:train/sample/1",
    run_id: uuid.UUID = DEFAULT_RUN_ID,
    experience_id: str | None = None,
    task_text: str = "Put a clean mug in the cabinet.",
    task_type: str | None = "pick_clean_then_place_in_recep",
    success: bool = True,
    termination_reason: str | None = None,
    step_count: int = 1,
    base_snapshot_id: str = "unit-snapshot",
    base_snapshot_digest: str = UNIT_DIGEST,
    injected_skills: tuple[InjectedSkill, ...] = (),
    committed_at: datetime = T0,
) -> HistoryEntry:
    if termination_reason is None:
        termination_reason = "success" if success else "environment_failure"
    return HistoryEntry(
        session_id=session_id,
        task_sequence=task_sequence,
        task_instance_id=task_instance_id,
        run_id=str(run_id),
        experience_id=experience_id or f"exp:{run_id}",
        task_text=task_text,
        task_type=task_type,
        dataset_split="train",
        success=success,
        termination_reason=termination_reason,
        step_count=step_count,
        base_snapshot_id=base_snapshot_id,
        base_snapshot_digest=base_snapshot_digest,
        injected_skills=injected_skills,
        committed_at=committed_at,
    )
