"""Offline regression for one-to-one retries, frozen snapshots and raw evidence."""

import io
import json
import unittest
import uuid
from contextlib import redirect_stdout
from datetime import timedelta
from unittest.mock import patch

from scripts import rerun_failed, run_s7_experiment
from scripts.reconcile_s7 import audit
from skillevo.experiment import build_client
from skillevo.experiment_retry import finalize_retry, prepare_retry, reconcile
from skillevo.agent import GUIDED_PROMPT_VERSION
from skillevo.experiment_runtime import read_json
from skillevo.llm import ErrorCode, ModelCallError
from skillevo.runlog import read_task_runs
from tests import test_s7_runtime as fixtures
from tests.s5_helpers import RecordingClient, TerminalEnvironment, make_run
from tests.test_s6_api_budget import fake_paid, role_budget, settings_budget


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.original = make_run(success=False, termination_reason="model_error")
        self.retry = make_run(run_id=uuid.uuid4())

    def test_replaces_once_and_keeps_denominator(self):
        other = make_run(run_id=uuid.uuid4(), task_id="other")
        effective, report = reconcile((self.original, other), (self.retry,))
        self.assertEqual(effective, (self.retry, other))
        self.assertEqual(report["summary"]["n"], 2)
        self.assertEqual(report["summary"]["success"], 2)
        self.assertEqual(report["all_attempts_usage"]["attempts"], 3)
        self.assertEqual(report["mapping"][0]["original_run_id"], str(self.original.run_id))

    def test_failed_retry_is_retained_not_best_selected(self):
        retry = make_run(run_id=uuid.uuid4(), success=False, termination_reason="model_error")
        effective, report = reconcile((self.original,), (retry,))
        self.assertEqual(effective, (retry,))
        self.assertEqual(report["summary"]["success"], 0)
        self.assertEqual(report["all_attempts_usage"]["unknown_usage_runs"], 2)

    def test_duplicate_original_or_retry_rejected(self):
        for source, retries in (((self.original, self.original), ()),
                                ((self.original,), (self.retry, self.retry))):
            with self.assertRaises(ValueError):
                reconcile(source, retries)

    def test_business_failure_or_success_cannot_be_replaced(self):
        for reason in ("invalid_action", "invalid_output"):
            run = make_run(success=False, termination_reason=reason)
            with self.assertRaisesRegex(ValueError, "technical"):
                reconcile((run,), (self.retry,))
        with self.assertRaises(ValueError):
            reconcile((make_run(),), (self.retry,))

    def test_changed_seed_or_task_refused(self):
        for changes in ({"seed": 10}, {"task_text": "A different goal"}):
            changed = self.retry.model_copy(update={"task": self.retry.task.model_copy(update=changes)})
            with self.assertRaises(ValueError):
                reconcile((self.original,), (changed,))

    def test_changed_execution_model_code_or_environment_refused(self):
        changes = ({"execution": self.retry.execution.model_copy(update={"max_steps": 8})},
                   {"model": self.retry.model.model_copy(update={"model_id": "other"})},
                   {"code_revision": "abcdef0"}, {"environment_version": "other"},
                   {"experiment_id": "another-experiment"})
        for change in changes:
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                reconcile((self.original,), (self.retry.model_copy(update=change),))

    def test_reused_id_or_earlier_retry_refused(self):
        for changes in ({"run_id": self.original.run_id},
                        {"started_at": self.original.started_at - timedelta(seconds=1)}):
            with self.assertRaises(ValueError):
                reconcile((self.original,), (self.retry.model_copy(update=changes),))

    def test_unexpected_retry_refused(self):
        with self.assertRaisesRegex(ValueError, "no original"):
            reconcile((self.original,), (make_run(run_id=uuid.uuid4(), task_id="unexpected"),))


class FailingClient(RecordingClient):
    def complete(self, messages):
        self.calls.append(messages)
        raise ModelCallError(ErrorCode.TIMEOUT)


class RetryCLITests(unittest.TestCase):
    setUp = fixtures.RuntimeTests.setUp
    manifest = fixtures.RuntimeTests.manifest
    runtime = fixtures.RuntimeTests.runtime
    run_cli = fixtures.RuntimeTests.run_cli

    def original_failure(self, group="A", client=None):
        client = client or FailingClient()
        def factory(model, **kwargs):
            return client if model.provider == "mock" else build_client(model, **kwargs)
        with patch.object(run_s7_experiment, "build_client", side_effect=factory):
            self.run_cli(group)
        return client

    def retry_cli(self, group="A", client=None, finalize=False, output=None):
        args = ["--config", str(self.config), "--group", group, "--code-revision", "abcdef0"]
        args += ["--finalize-only"] if finalize else ["--out", str(output or self.settings.output_dir / f"{group}-retry")]
        with patch.object(rerun_failed, "build_client", return_value=client or RecordingClient()), patch.object(
            rerun_failed, "PooledAlfworldEnvironment", side_effect=lambda *a: TerminalEnvironment()
        ), redirect_stdout(io.StringIO()):
            return rerun_failed.main(args)

    def test_cli_reconciles_without_mutating_originals_and_retains_other_groups(self):
        self.original_failure()
        self.run_cli("B")
        source = next((self.settings.output_dir / "A").glob("*/run.jsonl"))
        original = source.read_bytes()
        self.retry_cli()
        report = read_json(self.settings.output_dir / "summary.json")
        self.assertEqual(set(report["groups"]), {"A", "B"})
        self.assertEqual(report["groups"]["A"]["summary"]["success"], 1)
        self.assertEqual(report["groups"]["A"]["original_summary"]["success"], 0)
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual(report["groups"]["A"]["retry"]["all_attempts_usage"]["attempts"], 2)

    def test_second_retry_to_another_directory_refused_before_call(self):
        self.original_failure()
        self.retry_cli(client=FailingClient())
        client = RecordingClient()
        with self.assertRaises(SystemExit):
            self.retry_cli(client=client, output=self.settings.output_dir / "retry-again")
        self.assertEqual(client.calls, [])

    def test_retry_preserves_guided_version(self):
        settings = self.settings.model_copy(update={"action_prompt_version": GUIDED_PROMPT_VERSION})
        self.config.write_text(settings.model_dump_json(), encoding="utf-8")
        self.original_failure()
        self.retry_cli()
        retry, = read_task_runs(settings.output_dir / "A-retry")
        self.assertEqual(retry.model.prompt_version, GUIDED_PROMPT_VERSION)

    def test_retry_uses_original_snapshot_even_if_active_file_changes(self):
        # First call trains, second (evaluation) times out.
        class TrainThenFail(RecordingClient):
            def complete(self, messages):
                if self.calls:
                    raise ModelCallError(ErrorCode.TIMEOUT)
                return super().complete(messages)
        self.original_failure("C2", TrainThenFail())
        source, = read_task_runs(self.settings.output_dir / "C2")
        self.assertEqual(source.result.termination_reason, "model_error")
        (self.settings.session_root / "s7-c2" / "active.json").write_text("{}", encoding="utf-8")
        self.retry_cli("C2")
        retry, = read_task_runs(self.settings.output_dir / "C2-retry")
        self.assertEqual(retry.execution, source.execution)

    def test_frozen_snapshot_tampering_refused_before_call(self):
        self.original_failure("B")
        manifest = self.settings.output_dir / "B" / "snapshot" / "manifest.json"
        manifest.write_text("{}", encoding="utf-8")
        client = RecordingClient()
        with self.assertRaises(SystemExit):
            self.retry_cli("B", client=client)
        self.assertEqual(client.calls, [])

    def test_modified_original_log_refused_before_call(self):
        self.original_failure()
        source = next((self.settings.output_dir / "A").glob("*/run.jsonl"))
        record = json.loads(source.read_text())
        record["task"]["task_text"] = "Changed task"
        source.write_text(json.dumps(record) + "\n")
        client = RecordingClient()
        with self.assertRaises(SystemExit):
            self.retry_cli(client=client)
        self.assertEqual(client.calls, [])

    def test_modified_frozen_contract_refused_before_call(self):
        self.original_failure()
        path = self.settings.output_dir / "A" / "evaluation.json"
        contract = read_json(path)
        contract["retrieval"]["fallback_text"] = "Changed injection"
        path.write_text(json.dumps(contract))
        client = RecordingClient()
        with self.assertRaises(SystemExit):
            self.retry_cli(client=client)
        self.assertEqual(client.calls, [])

    def test_retry_output_cannot_take_another_group_directory(self):
        self.original_failure()
        client = RecordingClient()
        with self.assertRaises(SystemExit):
            self.retry_cli(client=client, output=self.settings.output_dir / "B")
        self.assertEqual(client.calls, [])

    def test_interrupted_batch_cannot_blindly_retry(self):
        self.original_failure()
        runtime = self.runtime()
        prepare_retry(runtime, "A", self.settings.output_dir / "A-retry", RecordingClient.description)
        with self.assertRaises(SystemExit):
            self.retry_cli()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            finalize_retry(runtime, "A")

    def test_finalization_is_idempotent_and_never_constructs_client(self):
        self.original_failure()
        self.retry_cli()
        path = self.settings.output_dir / "A" / "retry-result.json"
        before = path.read_bytes()
        with patch.object(rerun_failed, "build_client", side_effect=AssertionError("client constructed")), redirect_stdout(io.StringIO()):
            rerun_failed.main(["--config", str(self.config), "--group", "A", "--code-revision", "abcdef0",
                               "--finalize-only"])
        self.assertEqual(path.read_bytes(), before)

    def test_retry_shares_original_budget(self):
        self.settings = self.settings.model_copy(update={
            "allow_paid_api": True, "global_api_budget": settings_budget(max_requests=1, action=role_budget("mock")),
        })
        self.config.write_text(self.settings.model_dump_json(), encoding="utf-8")
        self.original_failure(client=fake_paid(FailingClient()))
        action = fake_paid(RecordingClient())
        with self.assertRaises(SystemExit):
            self.retry_cli(client=action)
        self.assertEqual(action.calls, [])
        self.assertEqual(self.runtime().api_budget.store.checkpoint().api_request_count, 1)

    def test_legacy_directory_refused_before_client(self):
        self.settings.output_dir.mkdir()
        (self.settings.output_dir / "summary.json").write_text("{}")
        with self.assertRaises(SystemExit), patch.object(rerun_failed, "build_client", side_effect=AssertionError):
            rerun_failed.main(["--config", str(self.config), "--group", "A", "--code-revision", "abcdef0"])

    def test_offline_audit_matches_raw_reconciliation(self):
        self.original_failure()
        self.retry_cli()
        report = audit(self.settings.output_dir / "A", self.settings.output_dir / "A-retry")
        self.assertEqual(report["summary"]["n"], 1)
        self.assertEqual(report["summary"]["success"], 1)
        self.assertEqual(len(report["raw_files_sha256"]), 2)


if __name__ == "__main__":
    unittest.main()
