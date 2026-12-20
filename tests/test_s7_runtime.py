"""Regression coverage for S7 identity, separated invocations and shared budgets.

Every provider is a local Fake, including clients labelled deepseek.
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import run_s7_experiment, run_s7_topk
from skillevo.agent import GUIDED_PROMPT_VERSION, AgentLoop
from skillevo.evolution_loop import CONSISTENT_REVIEWER_PROMPT_VERSION
from skillevo.api_budget import BudgetedClient
from skillevo.experiment import (
    MockProposalClient, ModelSettings, S7Settings, learn_dynamic, run_no_skill, to_s6_settings,
)
from skillevo.experiment_runtime import (
    ExperimentRuntime, check_paid_authorization, code_revision, experiment_lock,
    identity, read_json, seeded_pool,
)
from skillevo.evolution_store import SessionStore
from skillevo.llm import Message, ModelCallError
from skillevo.runlog import read_task_runs
from skillevo.skill_store import load_snapshot
from skillevo.taskpool import PoolEntry, TaskPool
from tests.s5_helpers import RecordingClient, TerminalEnvironment, make_task
from tests.test_s6_api_budget import fake_paid, role_budget, settings_budget


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.train_path, self.test_path = self.root / "train.json", self.root / "test.json"
        for split, path in (("train", self.train_path), ("test", self.test_path)):
            pool = TaskPool(entries=(PoolEntry(task=make_task(task_id=f"{split}-1", dataset_split=split),
                                              trial_dir=Path("fixtures/trial")),))
            path.write_text(pool.model_dump_json(), encoding="utf-8")
        self.env_config = self.root / "environment.yaml"
        self.env_config.write_text("test: fixture\n", encoding="utf-8")
        self.settings = S7Settings(
            experiment_id="s7-fixture", environment_config=self.env_config,
            train_pool=self.train_path, test_pool=self.test_path, output_dir=self.root / "experiment",
            session_root=self.root / "sessions", snapshot_root=self.root / "snapshots", seed=123,
            generator_model=ModelSettings(provider="mock_proposal"),
            reviewer_model=ModelSettings(provider="mock_reviewer"),
        )
        self.config = self.root / "config.json"
        self.config.write_text(self.settings.model_dump_json(), encoding="utf-8")

    def manifest(self, settings=None):
        settings = settings or self.settings
        return identity(settings, seeded_pool(settings.train_pool, settings.seed),
                        seeded_pool(settings.test_pool, settings.seed), "abcdef0")

    def runtime(self, settings=None):
        settings = settings or self.settings
        return ExperimentRuntime(settings, self.manifest(settings))

    def run_cli(self, groups):
        with patch.object(run_s7_experiment, "PooledAlfworldEnvironment", side_effect=lambda *a: TerminalEnvironment()), redirect_stdout(io.StringIO()):
            return run_s7_experiment.main(["--config", str(self.config), "--groups", groups,
                                           "--code-revision", "abcdef0"])

    def test_separate_group_invocations_keep_a_and_b(self):
        self.run_cli("A")
        source = next((self.settings.output_dir / "A").glob("*/run.jsonl"))
        original = source.read_bytes()
        self.run_cli("B")
        report = read_json(self.settings.output_dir / "summary.json")
        self.assertEqual(set(report["groups"]), {"A", "B"})
        self.assertEqual(source.read_bytes(), original)
        for group in ("A", "B"):
            run, = read_task_runs(self.settings.output_dir / group)
            self.assertEqual(run.code_revision, "abcdef0")
            self.assertEqual(run.task.seed, 123)
            self.assertIn("python=", run.environment_version)

    def test_duplicate_group_refused_before_more_calls(self):
        self.run_cli("A")
        with self.assertRaises(SystemExit), patch.object(run_s7_experiment, "_build_loop", side_effect=AssertionError):
            self.run_cli("A")

    def test_learning_metadata_and_seed_match_evaluation(self):
        self.run_cli("C1")
        learning, = read_task_runs(self.settings.output_dir / "C1" / "learn")
        evaluation, = read_task_runs(self.settings.output_dir / "C1")
        self.assertEqual(learning.code_revision, evaluation.code_revision)
        self.assertEqual(learning.environment_version, evaluation.environment_version)
        self.assertEqual((learning.task.seed, evaluation.task.seed), (123, 123))
        self.assertEqual(learning.task.dataset_split, "train")

    def test_seed_override_preserves_manifest_and_order(self):
        original = self.test_path.read_bytes()
        pool = seeded_pool(self.test_path, 456)
        self.assertEqual(pool.tasks()[0].seed, 456)
        self.assertEqual(pool.tasks()[0].task_id, "test-1")
        self.assertEqual(self.test_path.read_bytes(), original)

    def test_guidance_and_reviewer_versions_reach_learning_and_frozen_evaluation(self):
        settings = self.settings.model_copy(update={
            "action_prompt_version": GUIDED_PROMPT_VERSION,
            "reviewer_prompt_version": CONSISTENT_REVIEWER_PROMPT_VERSION,
            "l2_pass_threshold": 3,
        })
        self.config.write_text(settings.model_dump_json(), encoding="utf-8")
        self.run_cli("C1,C2")
        manifest = read_json(settings.output_dir / "experiment.json")
        prompts = manifest["prompts"]
        self.assertEqual(prompts["reviewer"]["version"], CONSISTENT_REVIEWER_PROMPT_VERSION)
        self.assertEqual(prompts["action"]["version"], GUIDED_PROMPT_VERSION)
        self.assertNotEqual(prompts["action"]["sha256"], prompts["action"]["guided_sha256"])
        self.assertEqual(manifest["settings"]["l2_pass_threshold"], 3)
        self.assertEqual(manifest["settings"]["blocking_dimensions"], [])
        for group in ("C1", "C2"):
            for phase in ("learn", ""):
                run, = read_task_runs(settings.output_dir / group / phase)
                self.assertEqual(run.model.prompt_version, GUIDED_PROMPT_VERSION)
        with self.assertRaisesRegex(ValueError, "identity changed"):
            self.runtime()

    def test_config_or_code_drift_refused(self):
        self.runtime()
        for field, value in (("code_revision", "abcdef1"), ("source_digest", "changed"), ("pools", {})):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "identity changed"):
                ExperimentRuntime(self.settings, {**self.manifest(), field: value})
        with self.assertRaises(ValueError):
            self.runtime(self.settings.model_copy(update={"seed": 999}))

    def test_legacy_output_cannot_create_new_budget(self):
        self.settings.output_dir.mkdir()
        (self.settings.output_dir / "summary.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "legacy"):
            self.runtime()
        self.assertFalse((self.settings.output_dir / "_runtime").exists())

    def test_missing_budget_state_is_not_recreated(self):
        runtime = self.runtime()
        (runtime.api_budget.store.session_dir / "checkpoint.json").unlink()
        with self.assertRaises((OSError, RuntimeError, ValueError)):
            self.runtime()

    def test_snapshot_copy_is_independent_of_current_active(self):
        runtime = self.runtime()
        directory = runtime.start_group("B")
        snapshot = load_snapshot(self.settings.seed_snapshot_dir)
        runtime.freeze(directory, seeded_pool(self.test_path, 123).tasks(), snapshot, mode="static_skill")
        self.assertEqual(runtime.frozen_snapshot(directory).digest, snapshot.digest)
        manifest = directory / "snapshot" / "manifest.json"
        manifest.write_text(manifest.read_text().replace(snapshot.digest, "0" * 64))
        with self.assertRaises(RuntimeError):
            runtime.frozen_snapshot(directory)

    def test_lock_prevents_parallel_writer(self):
        with experiment_lock(self.settings.output_dir):
            with self.assertRaisesRegex(ValueError, "Another process"):
                with experiment_lock(self.settings.output_dir):
                    self.fail("second writer entered")

    def test_revision_requires_valid_hash(self):
        with self.assertRaises(ValueError):
            code_revision("latest")
        with patch("skillevo.experiment_runtime.subprocess.check_output", side_effect=FileNotFoundError):
            with self.assertRaisesRegex(ValueError, "--code-revision"):
                code_revision(None)

    def test_shared_budget_survives_reopen_and_counts_all_roles(self):
        budget = settings_budget(max_requests=3, action=role_budget("mock"),
                                 generator=role_budget("mock"), reviewer=role_budget("mock"))
        settings = self.settings.model_copy(update={"allow_paid_api": True, "global_api_budget": budget})
        runtime = self.runtime(settings)
        inner = fake_paid(RecordingClient())
        for role in ("action", "generator", "reviewer"):
            runtime.wrap(inner, role).complete((Message(role="user", content="test"),))
        reopened = self.runtime(settings)
        with self.assertRaises(ModelCallError):
            reopened.wrap(inner).complete((Message(role="user", content="test"),))
        self.assertEqual(len(inner.calls), 3)
        self.assertEqual(reopened.api_budget.store.checkpoint().api_request_count, 3)
        with self.assertRaises(ValueError):
            reopened.start_group("A")

    def test_learning_and_evaluation_share_budget(self):
        budget = settings_budget(max_requests=2, action=role_budget("mock"),
                                 generator=role_budget("mock-proposal-v1"))
        settings = self.settings.model_copy(update={"allow_paid_api": True, "global_api_budget": budget,
                                                    "library_mode": "empty"})
        runtime = self.runtime(settings)
        store = SessionStore.create(self.root / "learn", "s7-test", library_mode="empty")
        action, generator = fake_paid(RecordingClient()), fake_paid(MockProposalClient())
        outcome = learn_dynamic(store, TerminalEnvironment(), action, generator,
                                seeded_pool(self.train_path, 123).tasks(),
                                to_s6_settings(settings, gate_mode="naive", session_id="s7-test"),
                                api_budget=runtime.api_budget, **runtime.loop_metadata)
        self.assertFalse(outcome.paused, outcome.pause_reason)
        loop = AgentLoop(TerminalEnvironment(), runtime.wrap(action), max_steps=2)
        runs = run_no_skill(loop, seeded_pool(self.test_path, 123).tasks(), self.root / "eval")
        self.assertEqual(runs[0].result.termination_reason, "model_error")
        self.assertEqual(len(action.calls), 1)
        self.assertEqual(runtime.api_budget.store.checkpoint().api_request_count, 2)

    def test_missing_budget_rejects_fake_paid_client_before_call(self):
        runtime = self.runtime(self.settings.model_copy(update={"allow_paid_api": True}))
        inner = fake_paid(RecordingClient())
        with self.assertRaises(ModelCallError):
            runtime.wrap(inner)
        self.assertEqual(inner.calls, [])

    def test_paid_config_requires_both_authorizations(self):
        from skillevo.llm import DeepSeekParameters
        model = ModelSettings(provider="deepseek", model_id="test", parameters=DeepSeekParameters(
            temperature=0, thinking="disabled", max_tokens=10, timeout_seconds=10))
        settings = self.settings.model_copy(update={"action_model": model})
        with self.assertRaisesRegex(ValueError, "authorization"):
            check_paid_authorization(settings, True)

    def test_topk_keeps_previous_k_and_parent_budget(self):
        self.run_cli("A")
        output = self.root / "topk"
        for k in (1, 3):
            with patch.object(run_s7_topk, "PooledAlfworldEnvironment", side_effect=lambda *a: TerminalEnvironment()), redirect_stdout(io.StringIO()):
                run_s7_topk.main(["--config", str(self.config), "--snapshot", "skills/seed-v1",
                                 "--ks", str(k), "--out", str(output), "--code-revision", "abcdef0"])
        self.assertEqual(set(read_json(output / "summary.json")["runs"]), {"k1", "k3"})
        run, = read_task_runs(output / "k3")
        self.assertEqual(run.task.seed, 123)
        self.assertEqual(run.code_revision, "abcdef0")
        self.assertFalse((output / "_runtime").exists())
        self.assertEqual(set(read_json(self.settings.output_dir / "summary.json")["groups"]), {"A"})

    def test_topk_cannot_reset_budget_used_by_baseline(self):
        budget = settings_budget(max_requests=2, action=role_budget("mock"))
        self.settings = self.settings.model_copy(update={"allow_paid_api": True, "global_api_budget": budget})
        self.config.write_text(self.settings.model_dump_json(), encoding="utf-8")
        action = fake_paid(RecordingClient())
        from skillevo.experiment import build_client as make_client
        def factory(model, **kwargs):
            return action if model.provider == "mock" else make_client(model, **kwargs)
        with patch.object(run_s7_experiment, "build_client", side_effect=factory):
            self.run_cli("A")
        with patch.object(run_s7_topk, "build_client", return_value=action), patch.object(
            run_s7_topk, "PooledAlfworldEnvironment", side_effect=lambda *a: TerminalEnvironment()
        ), redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            run_s7_topk.main(["--config", str(self.config), "--snapshot", "skills/seed-v1",
                             "--ks", "1,3", "--out", str(self.root / "topk"),
                             "--code-revision", "abcdef0"])
        self.assertEqual(len(action.calls), 2)
        self.assertEqual(self.runtime().api_budget.store.checkpoint().api_request_count, 2)


if __name__ == "__main__":
    unittest.main()
