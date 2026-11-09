"""S5 确定性检索与上下文渲染测试。"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from skillevo.contracts import TaskSpec
from skillevo.retrieval import (
    DEFAULT_FALLBACK_TEXT,
    KeywordRetriever,
    RetrievalConfig,
    RetrievalHit,
    render_context,
    tokenize,
)
from skillevo.skill import Skill, build_snapshot

T0 = datetime(2026, 11, 9, tzinfo=timezone.utc)


def skill(skill_id: str, *, name: str = "Clean and place an object", keywords=("clean", "place"), types=()) -> Skill:
    return Skill(
        skill_id=skill_id,
        skill_name=name,
        description="Clean the object, then place it at the destination.",
        applicable_conditions=("The task needs a clean object at a destination.",),
        procedure=("Clean it.", "Place it."),
        keywords=keywords,
        task_types=types,
        version=1,
    )


def task(text: str = "Put a clean mug in the cabinet.", task_type: str | None = None) -> TaskSpec:
    return TaskSpec(
        task_id="unit/task",
        task_text=text,
        environment="unit",
        dataset_split="train",
        task_type=task_type,
    )


class TokenizeTests(unittest.TestCase):
    def test_lowercases_and_drops_stopwords(self):
        self.assertEqual(tokenize("Put a clean MUG in the cabinet."), ("put", "clean", "mug", "cabinet"))

    def test_handles_empty_text(self):
        self.assertEqual(tokenize(""), ())
        self.assertEqual(tokenize("a an the"), ())


class RetrieveTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = build_snapshot(
            [skill("beta"), skill("alpha")],
            snapshot_id="seed-unit",
            source="unit",
            created_at=T0,
        )

    def test_returns_hits_sorted_and_capped(self):
        retriever = KeywordRetriever(RetrievalConfig(top_k=1))
        hits = retriever.retrieve(task(), self.snapshot)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].skill.skill_id, "alpha", "同分时按 skill_id 升序")

    def test_is_deterministic(self):
        retriever = KeywordRetriever(RetrievalConfig(top_k=2))
        self.assertEqual(retriever.retrieve(task(), self.snapshot), retriever.retrieve(task(), self.snapshot))

    def test_task_type_bonus_ranks_specific_skill_first(self):
        snapshot = build_snapshot(
            [
                skill("generic"),
                Skill(
                    skill_id="clean-specific",
                    skill_name="Clean first",
                    description="Apply the required state change.",
                    applicable_conditions=("The task requires cleaning.",),
                    procedure=("Clean it.",),
                    keywords=("clean",),
                    task_types=("pick_clean_then_place_in_recep",),
                    version=1,
                ),
            ],
            snapshot_id="s",
            source="unit",
            created_at=T0,
        )
        hits = KeywordRetriever().retrieve(task(task_type="pick_clean_then_place_in_recep"), snapshot)
        self.assertEqual(hits[0].skill.skill_id, "clean-specific")

    def test_min_score_filters(self):
        retriever = KeywordRetriever(RetrievalConfig(min_score=99.0))
        self.assertEqual(retriever.retrieve(task(), self.snapshot), ())

    def test_no_match_returns_empty(self):
        retriever = KeywordRetriever()
        self.assertEqual(retriever.retrieve(task("xyzzy plugh"), self.snapshot), ())

    def test_rejects_wrong_types(self):
        with self.assertRaises(TypeError):
            KeywordRetriever().retrieve("not-a-task", self.snapshot)
        with self.assertRaises(TypeError):
            KeywordRetriever().retrieve(task(), "not-a-snapshot")


class RenderContextTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = build_snapshot(
            [skill("alpha")], snapshot_id="seed-unit", source="unit", created_at=T0
        )

    def test_renders_skill_block_and_metadata(self):
        hits = KeywordRetriever().retrieve(task(), self.snapshot)
        context = render_context(hits, self.snapshot)
        self.assertEqual(context.mode, "static_skill")
        self.assertEqual(context.skill_snapshot_id, "seed-unit")
        self.assertEqual(context.source, "skill-snapshot:seed-unit")
        self.assertEqual(context.skill_ids, ("alpha",))
        self.assertIn("alpha@v1", context.content)
        self.assertIn("When:", context.content)
        self.assertIn("Do:", context.content)

    def test_render_is_byte_identical_across_calls(self):
        hits = KeywordRetriever().retrieve(task(), self.snapshot)
        self.assertEqual(render_context(hits, self.snapshot).content, render_context(hits, self.snapshot).content)

    def test_fallback_when_no_hits(self):
        context = render_context((), self.snapshot, RetrievalConfig())
        self.assertEqual(context.skill_ids, ())
        self.assertEqual(context.content, DEFAULT_FALLBACK_TEXT + "\n")
        self.assertEqual(context.mode, "static_skill")

    def test_hit_outside_snapshot_is_rejected(self):
        other = build_snapshot([skill("other")], snapshot_id="other", source="unit", created_at=T0)
        hits = KeywordRetriever().retrieve(task(), other)
        with self.assertRaises(ValueError):
            render_context(hits, self.snapshot)

    def test_same_id_with_different_version_or_content_is_rejected(self):
        original = self.snapshot.skills[0]
        for change in ({"version": 2}, {"procedure": ("Do something absent from this snapshot.",)}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                hit = RetrievalHit(skill=original.model_copy(update=change), score=1)
                render_context((hit,), self.snapshot)

    def test_duplicate_hits_are_rejected(self):
        hits = KeywordRetriever().retrieve(task(), self.snapshot)
        with self.assertRaises(ValueError):
            render_context(hits + hits, self.snapshot)

    def test_equal_skill_loaded_as_another_object_is_accepted(self):
        copied = Skill.model_validate_json(self.snapshot.skills[0].model_dump_json())
        context = render_context((RetrievalHit(skill=copied, score=1),), self.snapshot)
        self.assertEqual(context.skill_ids, ("alpha",))


if __name__ == "__main__":
    unittest.main()
