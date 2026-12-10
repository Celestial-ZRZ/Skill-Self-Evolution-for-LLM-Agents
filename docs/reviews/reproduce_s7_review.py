"""Read-only, Mock-only diagnostic probes for the S7 review at b236935.

Run in the offline project container from the repository root. These probes
describe observed behavior; they are not acceptance tests or real experiments.
Only temporary Mock logs are written. No actual experiment output is modified.
Historical reproduction: check out 5b4e218. For repaired behavior run
tests.test_s7_repairs and the subsequent S7 runtime regression tests instead.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from scripts import run_s7_experiment as runner
from skillevo.api_budget import BudgetedClient
from skillevo.dynamic_skill import HistoryHit, HistoryRetrievalConfig
from skillevo.evolution_loop import (
    ProposalContext,
    _reserve_same_type_hits,
    build_proposal_messages,
    decide_gate,
)
from skillevo.experiment import load_s7_settings
from skillevo.runlog import read_task_runs
from skillevo.taskpool import PoolEntry, TaskPool
from tests.s5_helpers import RecordingClient, TerminalEnvironment
from tests.s6_helpers import make_experience, make_history_entry, make_skill, make_snapshot, make_task
from tests.test_s6_gate import make_dim, make_evidence, make_l0, make_l2, make_proposal


def probe_gate() -> dict:
    snapshot = make_snapshot([make_skill()])
    run, experience = make_evidence(snapshot)
    proposal = make_proposal(snapshot, run, experience)
    partial = make_dim("PARTIAL", issues=("Insufficient generalization evidence",), repairable=True)
    review = make_l2(d2=partial, d3=partial)
    common = dict(l0=make_l0(), proposal=proposal, l1=(), l2=review)
    results = {
        "naive": decide_gate("naive", **common),
        "gated_threshold_3": decide_gate("quality_gated", **common, l2_pass_threshold=3),
        "gated_threshold_5": decide_gate("quality_gated", **common, l2_pass_threshold=5),
        "gated_threshold_3_block_d2": decide_gate(
            "quality_gated", **common, l2_pass_threshold=3, blocking_dimensions=("d2",),
        ),
    }
    assert results == {
        "naive": "ACCEPT", "gated_threshold_3": "ACCEPT",
        "gated_threshold_5": "REQUEST_REVISION", "gated_threshold_3_block_d2": "REQUEST_REVISION",
    }
    return results


def probe_history() -> dict:
    def entry(index: int, task_type: str):
        return make_history_entry(
            task_sequence=index, task_instance_id=f"history-{index}",
            run_id=uuid.UUID(int=index + 1, version=4), task_type=task_type,
        )

    entries = tuple(entry(i, "look_at_obj_in_light") for i in range(3))
    hits = tuple(HistoryHit(entry=e, score=score) for e, score in zip(entries, (9.0, 5.0, 1.0)))
    current = make_experience(task_id="current")
    same_type = entry(3, current.task_type)
    selected = _reserve_same_type_hits(
        hits, (*entries, same_type), task_type=current.task_type, session_id="s6-test",
        current=current, current_task_text="Put a clean mug in the cabinet.",
        current_injected_skills=(), max_task_sequence=3,
        config=HistoryRetrievalConfig(limit=3), limit=3,
    )
    retained = [hit.score for hit in selected if hit.entry.task_instance_id != same_type.task_instance_id]
    assert retained == [1.0, 5.0], retained
    return {"original_scores": [9, 5, 1], "retained_original_scores": retained,
            "dropped_score": 9, "expected_retained_scores": [9, 5]}


def probe_prompt_label() -> dict:
    snapshot = make_snapshot([make_skill()])
    run, experience = make_evidence(snapshot)
    context = ProposalContext(
        session_id="s6-test", current_run=run, current_experience=experience, snapshot=snapshot,
    )
    old = build_proposal_messages(context, prompt_version="s6-proposal-json-v1")
    new = build_proposal_messages(context, prompt_version="s6-proposal-json-v9")
    assert old[0].content == new[0].content
    assert json.loads(old[1].content)["prompt_version"] != json.loads(new[1].content)["prompt_version"]
    return {"v1_and_v9_system_text_equal": True,
            "system_sha256": hashlib.sha256(new[0].content.encode()).hexdigest()}


def probe_runner() -> dict:
    settings = load_s7_settings(ROOT / "configs/s7-full.yaml")
    task = make_task(task_id="audit-test", dataset_split="test", seed=0)
    pool = TaskPool(entries=(PoolEntry(task=task, trial_dir=Path("unused-test")),))
    client = RecordingClient()
    with patch.object(runner, "PooledAlfworldEnvironment", return_value=TerminalEnvironment()):
        env, loop = runner._build_loop(settings, pool, client)
        unwrapped = loop.client is client and not isinstance(loop.client, BudgetedClient)
        env.close()
    assert unwrapped

    with tempfile.TemporaryDirectory(prefix="s7-review-") as directory:
        tmp = Path(directory)
        train = TaskPool(entries=(PoolEntry(
            task=make_task(task_id="audit-train", dataset_split="train"),
            trial_dir=Path("unused-train"),
        ),))
        (tmp / "train.json").write_text(train.model_dump_json(), encoding="utf-8")
        (tmp / "test.json").write_text(pool.model_dump_json(), encoding="utf-8")
        config = {
            "experiment_id": "s7-review-mock", "environment_config": "configs/alfworld-pool.yaml",
            "train_pool": str(tmp / "train.json"), "test_pool": str(tmp / "test.json"),
            "seed_snapshot_dir": str(ROOT / "skills/seed-v1"), "output_dir": str(tmp / "logs"),
            "seed": 123, "max_steps": 2,
        }
        (tmp / "config.yaml").write_text(json.dumps(config), encoding="utf-8")
        requested_revision = "1234567"
        args = ["--config", str(tmp / "config.yaml"), "--code-revision", requested_revision]
        with patch.object(runner, "PooledAlfworldEnvironment", side_effect=lambda *_: TerminalEnvironment()), \
                patch.object(runner, "build_client", side_effect=lambda *_, **__: RecordingClient()), \
                patch("builtins.print"):
            assert runner.main([*args, "--groups", "A"]) == 0
            first = json.loads((tmp / "logs/summary.json").read_text())
            assert runner.main([*args, "--groups", "B"]) == 0
            second = json.loads((tmp / "logs/summary.json").read_text())
        recorded = tuple(read_task_runs(tmp / "logs/A"))[0]
        assert recorded.code_revision is None
        assert recorded.task.seed == 0
        assert set(first["groups"]) == {"A"} and set(second["groups"]) == {"B"}
        return {
            "evaluation_uses_unwrapped_client": unwrapped,
            "requested_code_revision": requested_revision, "logged_code_revision": recorded.code_revision,
            "configured_seed": 123, "logged_seed": recorded.task.seed,
            "logged_environment_version": recorded.environment_version,
            "summary_groups_after_A": list(first["groups"]),
            "summary_groups_after_B": list(second["groups"]),
            "A_raw_log_preserved": True,
        }


def main() -> None:
    result = {
        "scope": "Synthetic/Mock probes only; no real experiment results or LLM requests",
        "gate": probe_gate(), "history": probe_history(),
        "prompt_version": probe_prompt_label(), "runner": probe_runner(),
        "report_arithmetic": {
            "D2_pass_27_partial_16_percent": 100 * 27 / (27 + 16),
            "claimed_fraction_27_over_35_percent": 100 * 27 / 35,
        },
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
