"""S6 T6.2：历史 Experience 的确定性检索、去重与边界。"""

from __future__ import annotations

import unittest
import uuid
from datetime import datetime, timezone

from pydantic import ValidationError

from skillevo.dynamic_skill import HistoryRetrievalConfig, select_history
from skillevo.evolution import HistoryEntry
from tests.s6_helpers import make_experience, make_history_entry, make_injected


def _uuid(number: int) -> uuid.UUID:
    return uuid.UUID(int=number)


class HistorySelectionTests(unittest.TestCase):
    def setUp(self):
        self.current = make_experience(task_id="current-task", task_type="clean")
        self.current_skills = (make_injected("skill-a", 1),)
        self.text = "clean mug cabinet"

    def _select(self, entries, *, config=None, max_sequence=10):
        return select_history(
            session_id="s6-test",
            current=self.current,
            current_task_text=self.text,
            current_injected_skills=self.current_skills,
            entries=entries,
            max_task_sequence=max_sequence,
            config=config,
        )

    def test_ranks_skill_then_task_type_then_text(self):
        entries = (
            make_history_entry(
                task_sequence=0, task_instance_id="skill-task", run_id=_uuid(1),
                task_type="other", task_text="xyz",
                injected_skills=(make_injected("skill-a", 1),),
            ),
            make_history_entry(
                task_sequence=1, task_instance_id="type-task", run_id=_uuid(2),
                task_type="clean", task_text="xyz",
            ),
            make_history_entry(
                task_sequence=2, task_instance_id="text-task", run_id=_uuid(3),
                task_type="other", task_text="clean mug",
            ),
            make_history_entry(
                task_sequence=3, task_instance_id="irrelevant-task", run_id=_uuid(4),
                task_type="other", task_text="xyz",
            ),
        )
        hits = self._select(entries)
        self.assertEqual([hit.entry.task_instance_id for hit in hits], [
            "skill-task", "type-task", "text-task",
        ])
        self.assertEqual([hit.score for hit in hits], [3.0, 2.0, 2.0])
        self.assertEqual(hits[0].matched_skill_ids, ("skill-a",))
        self.assertTrue(hits[1].matched_task_type)
        self.assertEqual(hits[2].matched_terms, ("clean", "mug"))

    def test_limit_and_no_irrelevant_fill(self):
        entries = tuple(
            make_history_entry(
                task_sequence=index, task_instance_id=f"relevant-{index}",
                run_id=_uuid(100 + index), task_type="clean", task_text="xyz",
            )
            for index in range(6)
        ) + (
            make_history_entry(
                task_sequence=6, task_instance_id="irrelevant", run_id=_uuid(200),
                task_type="other", task_text="xyz",
            ),
        )
        hits = self._select(entries)
        self.assertEqual(len(hits), 5)
        self.assertNotIn("irrelevant", {hit.entry.task_instance_id for hit in hits})

        few = self._select(entries[:2])
        self.assertEqual(len(few), 2)

    def test_dedup_by_task_instance_chooses_best(self):
        entries = (
            make_history_entry(
                task_sequence=0, task_instance_id="same-task", run_id=_uuid(300),
                task_type="clean", task_text="xyz",
            ),
            make_history_entry(
                task_sequence=1, task_instance_id="same-task", run_id=_uuid(301),
                task_type="clean", task_text="xyz",
                injected_skills=(make_injected("skill-a", 1),),
            ),
            make_history_entry(
                task_sequence=2, task_instance_id="same-task", run_id=_uuid(302),
                task_type="clean", task_text="xyz",
                injected_skills=(make_injected("skill-a", 1),),
            ),
        )
        hits = self._select(entries)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].entry.task_sequence, 1)
        self.assertEqual(hits[0].score, 5.0)

    def test_future_current_instance_and_cross_session_are_excluded(self):
        entries = (
            make_history_entry(
                task_sequence=0, task_instance_id="past", run_id=_uuid(400),
                task_type="clean", task_text="xyz",
            ),
            make_history_entry(
                task_sequence=9, task_instance_id="future", run_id=_uuid(401),
                task_type="clean", task_text="xyz",
            ),
            make_history_entry(
                task_sequence=1, task_instance_id="current-task", run_id=_uuid(402),
                task_type="clean", task_text="xyz",
            ),
        )
        hits = self._select(entries, max_sequence=3)
        self.assertEqual([hit.entry.task_instance_id for hit in hits], ["past"])

        self.assertEqual(self._select(entries, max_sequence=-1), ())
        with self.assertRaisesRegex(ValueError, "当前会话"):
            self._select((
                make_history_entry(
                    session_id="other", task_sequence=0, task_instance_id="other",
                    run_id=_uuid(403), task_type="clean", task_text="xyz",
                ),
            ))

    def test_created_at_does_not_determine_order(self):
        newer = datetime(2026, 11, 18, tzinfo=timezone.utc)
        older = datetime(2026, 11, 9, tzinfo=timezone.utc)
        entries = (
            make_history_entry(
                task_sequence=0, task_instance_id="first", run_id=_uuid(500),
                task_type="clean", task_text="xyz", committed_at=newer,
            ),
            make_history_entry(
                task_sequence=1, task_instance_id="second", run_id=_uuid(501),
                task_type="clean", task_text="xyz", committed_at=older,
            ),
        )
        hits = self._select(entries)
        self.assertEqual([hit.entry.task_instance_id for hit in hits], ["first", "second"])

    def test_min_score_filters_weak_matches(self):
        entries = (
            make_history_entry(
                task_sequence=0, task_instance_id="skill", run_id=_uuid(600),
                task_type="other", task_text="xyz",
                injected_skills=(make_injected("skill-a", 1),),
            ),
            make_history_entry(
                task_sequence=1, task_instance_id="type", run_id=_uuid(601),
                task_type="clean", task_text="xyz",
            ),
        )
        hits = self._select(entries, config=HistoryRetrievalConfig(min_score=2.0))
        self.assertEqual([hit.entry.task_instance_id for hit in hits], ["skill"])

    def test_limit_zero_and_invalid_config(self):
        entries = (
            make_history_entry(task_sequence=0, task_instance_id="a", run_id=_uuid(700), task_type="clean"),
        )
        self.assertEqual(self._select(entries, config=HistoryRetrievalConfig(limit=0)), ())
        with self.assertRaises(ValidationError):
            HistoryRetrievalConfig(limit=6)

    def test_history_entry_rejects_test_split(self):
        payload = make_history_entry().model_dump()
        payload["dataset_split"] = "test"
        with self.assertRaises(ValidationError):
            HistoryEntry.model_validate(payload)

    def test_current_experience_must_be_train(self):
        invalid = self.current.model_copy(update={"dataset_split": "test"})
        with self.assertRaisesRegex(ValueError, "train"):
            select_history(
                session_id="s6-test", current=invalid, current_task_text=self.text,
                current_injected_skills=self.current_skills, entries=(), max_task_sequence=10,
            )


if __name__ == "__main__":
    unittest.main()
