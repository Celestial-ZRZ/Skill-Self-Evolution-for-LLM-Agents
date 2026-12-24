"""静态 Skill 模式的服务入口：读配置、加载冻结快照、检索注入并记录运行。

公开面见 ``docs/modules/static_skill.md``。本模块不构造环境、不实现 Agent 循环。
"""

# 创新点 6（见 reports/s8/技术创新报告.md 第 4.6 节）：静态模式加载冻结快照、检索并注入只读上下文。
# 评价期间快照不更新；零命中时仍记录注入模式，避免与无 Skill 组混淆。

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from skillevo.agent import AgentLoop
from skillevo.contracts import TaskRun, TaskSpec
from skillevo.retrieval import KeywordRetriever, RetrievalConfig, render_context
from skillevo.runlog import run_logged_task
from skillevo.skill import SkillSnapshot
from skillevo.skill_store import load_snapshot

__all__ = ["StaticSkillSettings", "load_settings", "main", "run_static_task"]

_DEFAULT_CONFIG = Path("configs/s5-static.yaml")


class StaticSkillSettings(BaseModel):
    """静态模式配置；路径相对当前工作目录（仓库根目录）。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    experiment_id: str = Field(default="s5-static", min_length=1)
    snapshot_dir: Path
    output_dir: Path = Field(default=Path("logs/s5/static"))
    max_steps: int = Field(default=20, ge=1)
    retrieval: RetrievalConfig = RetrievalConfig()


def load_settings(path: Path = _DEFAULT_CONFIG) -> StaticSkillSettings:
    """读取 YAML 配置并校验字段。"""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    try:
        payload = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ValueError(f"YAML 解析失败：{path}") from error
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise ValueError(f"配置顶层必须是映射：{path}")
    try:
        return StaticSkillSettings.model_validate(payload)
    except ValidationError as error:
        raise ValueError(f"配置字段非法：{error.error_count()} 处") from error


def run_static_task(
    loop: AgentLoop,
    task: TaskSpec,
    snapshot: SkillSnapshot,
    output_dir: Path,
    *,
    retriever: KeywordRetriever | None = None,
    config: RetrievalConfig | None = None,
    log: bool = True,
) -> TaskRun:
    """检索当前快照、注入上下文并执行一次任务，返回 ``TaskRun``。

    ``log=False`` 仅用于不需要落盘的冒烟测试；正式运行保持默认的日志记录。
    """
    if snapshot.skill_count == 0:
        raise ValueError("快照为空，静态模式无意义")
    active_config = config or (retriever.config if retriever is not None else RetrievalConfig())
    active_retriever = retriever or KeywordRetriever(active_config)

    before = snapshot.digest
    hits = active_retriever.retrieve(task, snapshot)
    context = render_context(hits, snapshot, active_config)
    if log:
        run = run_logged_task(loop, task, Path(output_dir), context=context)
    else:
        run = loop.run_task(task, context)
    if snapshot.digest != before:
        raise RuntimeError("快照在运行期间被修改，静态模式要求只读")
    return run


def main(argv: list[str] | None = None) -> int:
    """CLI：``--check`` 输出快照信息，``--preview TEXT`` 输出检索预览。"""
    parser = argparse.ArgumentParser(prog="python -m skillevo.static_skill", description="静态 Skill 快照自检与检索预览")
    parser.add_argument("--config", type=Path, default=_DEFAULT_CONFIG)
    parser.add_argument("--check", action="store_true", help="加载快照并输出摘要")
    parser.add_argument("--preview", metavar="TASK_TEXT", help="对给定任务文本预览检索结果")
    parser.add_argument("--task-type", default=None, help="预览时使用的任务类型")
    args = parser.parse_args(argv)

    try:
        settings = load_settings(args.config)
        snapshot = load_snapshot(settings.snapshot_dir)
    except (FileNotFoundError, ValueError, RuntimeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2

    payload: dict[str, object] = {
        "snapshot_id": snapshot.snapshot_id,
        "digest": snapshot.digest,
        "skill_count": snapshot.skill_count,
        "skills": [f"{skill.skill_id}@v{skill.version}" for skill in snapshot.skills],
        "top_k": settings.retrieval.top_k,
    }

    if args.preview is not None:
        task = TaskSpec(
            task_id="preview",
            task_text=args.preview,
            environment="preview",
            dataset_split="train",
            task_type=args.task_type,
        )
        retriever = KeywordRetriever(settings.retrieval)
        hits = retriever.retrieve(task, snapshot)
        context = render_context(hits, snapshot, settings.retrieval)
        payload["preview"] = {
            "task_text": args.preview,
            "task_type": args.task_type,
            "hits": [
                {"skill_id": hit.skill.skill_id, "version": hit.skill.version, "score": hit.score, "terms": list(hit.matched_terms)}
                for hit in hits
            ],
            "context_skill_ids": list(context.skill_ids),
            "context": context.content,
        }

    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
