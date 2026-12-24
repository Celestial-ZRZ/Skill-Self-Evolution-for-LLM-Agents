"""确定性关键词检索与静态上下文渲染。

公开面见 ``docs/modules/retrieval.md``。无网络、无随机数、无 Embedding 依赖。
"""

# 创新点 6（见 reports/s8/技术创新报告.md 第 4.6 节）：确定性关键词检索与上下文渲染。
# 权重打分、稳定 tie-break、K 上限且命中不足不补齐；渲染前核对快照完整内容与重复命中。

from __future__ import annotations

import re
from typing import Sequence

from pydantic import BaseModel, ConfigDict, Field

from skillevo.contracts import InjectedContext, TaskSpec
from skillevo.skill import Skill, SkillSnapshot

__all__ = [
    "KeywordRetriever",
    "RetrievalConfig",
    "RetrievalHit",
    "render_context",
    "tokenize",
]

_TOKEN = re.compile(r"[a-z0-9]+")

_STOPWORDS = frozenset(
    """
    a an and are as at be by for from has have in into is it its of on or that the
    their them then there these this to was were will with you your
    """.split()
)

DEFAULT_FALLBACK_TEXT = "No skill matched this task. Plan from the current observation."


class RetrievalConfig(BaseModel):
    """检索参数；所有默认值都可被配置文件覆盖。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    top_k: int = Field(default=3, ge=1)
    min_score: float = Field(default=0.0, ge=0.0)
    name_weight: float = Field(default=2.0, ge=0.0)
    keyword_weight: float = Field(default=2.0, ge=0.0)
    condition_weight: float = Field(default=1.5, ge=0.0)
    description_weight: float = Field(default=1.0, ge=0.0)
    task_type_bonus: float = Field(default=3.0, ge=0.0)
    fallback_text: str = Field(default=DEFAULT_FALLBACK_TEXT, min_length=1)


class RetrievalHit(BaseModel):
    """一条检索结果，保留命中词以便审计。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    skill: Skill
    score: float
    matched_terms: tuple[str, ...] = ()


def tokenize(text: str) -> tuple[str, ...]:
    """英文任务文本切词：小写、仅保留字母数字、去停用词与单字符。"""
    return tuple(
        token for token in _TOKEN.findall(text.lower()) if len(token) > 1 and token not in _STOPWORDS
    )


def _hits(tokens: set[str], text: str) -> set[str]:
    return tokens & set(tokenize(text))


class KeywordRetriever:
    """按任务文本关键词打分，输出稳定排序的 Top-k。"""

    def __init__(self, config: RetrievalConfig = RetrievalConfig()) -> None:
        if not isinstance(config, RetrievalConfig):
            raise TypeError(f"config 必须是 RetrievalConfig，实际为 {type(config).__name__}")
        self.config = config

    def retrieve(self, task: TaskSpec, snapshot: SkillSnapshot) -> tuple[RetrievalHit, ...]:
        if not isinstance(task, TaskSpec):
            raise TypeError(f"task 必须是 TaskSpec，实际为 {type(task).__name__}")
        if not isinstance(snapshot, SkillSnapshot):
            raise TypeError(f"snapshot 必须是 SkillSnapshot，实际为 {type(snapshot).__name__}")

        tokens = set(tokenize(task.task_text))
        hits: list[RetrievalHit] = []
        for skill in snapshot.skills:
            score = 0.0
            matched: set[str] = set()

            name_hits = _hits(tokens, skill.skill_name)
            score += self.config.name_weight * len(name_hits)
            matched |= name_hits

            keyword_hits = _hits(tokens, " ".join(skill.keywords))
            score += self.config.keyword_weight * len(keyword_hits)
            matched |= keyword_hits

            condition_hits = _hits(tokens, " ".join(skill.applicable_conditions))
            score += self.config.condition_weight * len(condition_hits)
            matched |= condition_hits

            description_hits = _hits(tokens, skill.description)
            score += self.config.description_weight * len(description_hits)
            matched |= description_hits

            if task.task_type and task.task_type in skill.task_types:
                score += self.config.task_type_bonus

            if score < self.config.min_score or score <= 0.0:
                continue
            hits.append(RetrievalHit(skill=skill, score=score, matched_terms=tuple(sorted(matched))))

        hits.sort(key=lambda hit: (-hit.score, hit.skill.skill_id, hit.skill.version))
        return tuple(hits[: self.config.top_k])


def render_context(
    hits: Sequence[RetrievalHit],
    snapshot: SkillSnapshot,
    config: RetrievalConfig = RetrievalConfig(),
) -> InjectedContext:
    """把命中渲染为 S4 ``InjectedContext``；零命中时注入固定兜底说明。"""
    if not snapshot.snapshot_id:
        raise ValueError("snapshot_id 不能为空")
    if not isinstance(config, RetrievalConfig):
        raise TypeError(f"config 必须是 RetrievalConfig，实际为 {type(config).__name__}")

    hits = tuple(hits)
    members = {skill.skill_id: skill for skill in snapshot.skills}
    seen: set[str] = set()
    for hit in hits:
        skill_id = hit.skill.skill_id
        if hit.skill != members.get(skill_id):
            raise ValueError(f"命中技能的版本或内容与快照不符：{skill_id}")
        if skill_id in seen:
            raise ValueError(f"命中技能重复：{skill_id}")
        seen.add(skill_id)

    if hits:
        lines = [f"Retrieved skills (snapshot {snapshot.snapshot_id}):"]
        for index, hit in enumerate(hits, start=1):
            skill = hit.skill
            lines.append(f"{index}. {skill.skill_id}@v{skill.version} — {skill.skill_name}")
            lines.append(f"   When: {'; '.join(skill.applicable_conditions)}")
            lines.append(f"   Do: {'; '.join(skill.procedure)}")
            if skill.pitfalls:
                lines.append(f"   Avoid: {'; '.join(skill.pitfalls)}")
        content = "\n".join(lines) + "\n"
    else:
        content = config.fallback_text + "\n"

    return InjectedContext(
        content=content,
        source=f"skill-snapshot:{snapshot.snapshot_id}",
        skill_snapshot_id=snapshot.snapshot_id,
        skill_ids=tuple(hit.skill.skill_id for hit in hits),
        matched_task_types=tuple(sorted({
            task_type for hit in hits if hit.skill.status == "active" for task_type in hit.skill.task_types
        })),
        mode="static_skill",
    )
