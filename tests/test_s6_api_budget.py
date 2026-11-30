"""会话真实调用配额回归；所有 inner client 都是本地 Fake，禁网执行。"""

import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from skillevo.api_budget import APIRoleBudget, SessionAPISettings, SessionAPIBudget, BudgetedClient
from skillevo.contracts import GenerationParameters, TokenUsage
from skillevo.evolution_store import SessionStore
from skillevo.llm import Completion, ErrorCode, Message, ModelCallError
from tests.s5_helpers import T0
from tests.s6_helpers import REPO_ROOT
from tests.test_s6_budget import (
    AllPassReviewer, PayloadAwareGenerator, SequencedActionClient,
    add_payload, make_session, make_settings, make_store, tasks,
)


def fake_paid(client):
    client.description = client.description.model_copy(update={
        'provider': 'deepseek', 'parameters': GenerationParameters(max_tokens=1024),
    })
    return client


def role_budget(model_id):
    return APIRoleBudget(model_id=model_id, input_token_reservation=65536,
                         output_token_reservation=1024,
                         input_price_per_million=Decimal('2'), output_price_per_million=Decimal('8'))


def settings_budget(**changes):
    return SessionAPISettings(**{
        'max_requests': 20, 'max_tokens': 20 * 66560, 'max_cost': Decimal('10'), 'currency': 'CNY',
        'action': role_budget('mock-action'),
        'generator': role_budget('mock-generator-v1'), 'reviewer': role_budget('mock-reviewer-v1'),
        **changes,
    })


class APIBudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self.tmpdir.name)
        self.store = make_store(self.tmp)

    def tearDown(self):
        self.tmpdir.cleanup()

    def settings(self, api_budget=None, **changes):
        return make_settings(self.tmp).model_copy(update={
            'allow_paid_api': True, 'global_api_budget': api_budget, **changes,
        })

    def rows(self, filename='api_budget.jsonl'):
        path = self.store.session_dir / filename
        return [] if not path.exists() else [json.loads(line) for line in path.read_text().splitlines()]

    def test_real_client_without_global_budget_rejected_before_action(self):
        generator = fake_paid(PayloadAwareGenerator([add_payload]))
        session = make_session(self.store, generator, tasks_list=tasks(1), settings=self.settings())
        with patch('skillevo.evolution_loop.run_logged_task', side_effect=AssertionError('action ran')):
            result = session.run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(self.store.checkpoint().pause.code, 'CONFIG_ERROR')
        self.assertEqual(generator.calls, [])

    def test_request_cap_shared_across_all_roles(self):
        action = fake_paid(SequencedActionClient())
        generator = fake_paid(PayloadAwareGenerator([add_payload]))
        reviewer = fake_paid(AllPassReviewer())
        session = make_session(self.store, generator, tasks_list=tasks(2), action_client=action,
                               settings=self.settings(settings_budget(max_requests=2), gate_mode='quality_gated'),
                               reviewer=reviewer)
        result = session.run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(self.store.checkpoint().pause.code, 'BUDGET_EXHAUSTED')
        self.assertEqual(len(result.outcomes), 1)
        self.assertEqual(action.calls, 1)
        self.assertEqual(len(generator.calls), 1)
        self.assertEqual(reviewer.calls, [])
        self.assertEqual([row['role'] for row in self.rows()], ['action', 'generator'])

    def test_token_cap_stops_before_request(self):
        generator = fake_paid(PayloadAwareGenerator([add_payload]))
        result = make_session(self.store, generator, tasks_list=tasks(1),
                              settings=self.settings(settings_budget(max_tokens=66559))).run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(generator.calls, [])
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.store.checkpoint().pause.code, 'BUDGET_EXHAUSTED')

    def test_cost_cap_stops_before_request(self):
        generator = fake_paid(PayloadAwareGenerator([add_payload]))
        cost = settings_budget().generator.reserved_cost
        result = make_session(self.store, generator, tasks_list=tasks(1),
                              settings=self.settings(settings_budget(max_cost=cost - Decimal('0.000001')))).run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(generator.calls, [])
        self.assertEqual(self.rows(), [])

    def test_timeout_keeps_reservation_and_stops_retry(self):
        generator = fake_paid(PayloadAwareGenerator([ModelCallError(ErrorCode.TIMEOUT), add_payload]))
        result = make_session(self.store, generator, tasks_list=tasks(1),
                              settings=self.settings(settings_budget(max_requests=1))).run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(len(generator.calls), 1)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.rows('api_usage.jsonl')[0]['error_code'], 'timeout')

    def test_restart_and_manual_resume_cannot_reset_global_budget(self):
        settings = self.settings(settings_budget(max_requests=1))
        result = make_session(self.store, fake_paid(PayloadAwareGenerator([add_payload])),
                              tasks_list=tasks(2), settings=settings).run(created_at=T0)
        self.assertTrue(result.paused)
        reopened = SessionStore.open(self.tmp / 'sessions', 's1', snapshot_base=REPO_ROOT)
        generator = fake_paid(PayloadAwareGenerator([add_payload]))
        restarted = make_session(reopened, generator, tasks_list=tasks(3), settings=settings)
        restarted.resume('人工确认，继续下一任务但不重置全局预算')
        result = restarted.run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(generator.calls, [])
        self.assertEqual(len(self.rows()), 1)

    def test_changed_budget_is_rejected_before_action(self):
        settings = self.settings(settings_budget())
        make_session(self.store, fake_paid(PayloadAwareGenerator([add_payload])),
                     tasks_list=tasks(1), settings=settings).run(created_at=T0)
        generator = fake_paid(PayloadAwareGenerator([add_payload]))
        session = make_session(self.store, generator, tasks_list=tasks(2),
                               settings=self.settings(settings_budget(max_requests=21)))
        with patch('skillevo.evolution_loop.run_logged_task', side_effect=AssertionError('action ran')):
            result = session.run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(generator.calls, [])
        self.assertEqual(self.store.checkpoint().pause.code, 'CONFIG_ERROR')

    def test_crash_after_reservation_does_not_reuse_quota(self):
        inner = fake_paid(PayloadAwareGenerator([add_payload]))
        budget = SessionAPIBudget(self.store, settings_budget(max_requests=1))
        wrapper = BudgetedClient(inner, budget, role='generator')
        with patch.object(inner, 'complete', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                wrapper.complete([Message(role='user', content='test')])
        wrapper = BudgetedClient(inner, SessionAPIBudget(self.store, settings_budget(max_requests=1)), role='generator')
        with self.assertRaises(ModelCallError):
            wrapper.complete([Message(role='user', content='test')])
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(inner.calls, [])

    def test_missing_usage_remains_fully_reserved(self):
        generator = fake_paid(PayloadAwareGenerator([add_payload]))
        result = make_session(self.store, generator, tasks_list=tasks(1),
                              settings=self.settings(settings_budget())).run(created_at=T0)
        self.assertFalse(result.paused, result.pause_reason)
        self.assertIsNone(self.rows('api_usage.jsonl')[0]['usage'])
        row = self.rows()[0]
        self.assertEqual(row['input_tokens'] + row['output_tokens'], 66560)
        self.assertEqual(Decimal(row['reserved_cost']), settings_budget().generator.reserved_cost)

    def test_reported_usage_over_bound_pauses(self):
        inner = fake_paid(PayloadAwareGenerator([]))
        wrapper = BudgetedClient(inner, SessionAPIBudget(self.store, settings_budget()), role='generator')
        with patch.object(inner, 'complete', return_value=Completion(
            content='{}', model_id=inner.description.model_id, finish_reason='stop',
            usage=TokenUsage(input_tokens=1, output_tokens=1025),
        )):
            with self.assertRaises(ModelCallError):
                wrapper.complete([Message(role='user', content='test')])
        self.assertEqual(self.store.checkpoint().pause.code, 'STATE_UNVERIFIABLE')
        self.assertEqual(len(self.rows()), 1)

    def test_input_guard_blocks_oversized_request(self):
        inner = fake_paid(PayloadAwareGenerator([]))
        wrapper = BudgetedClient(inner, SessionAPIBudget(self.store, settings_budget()), role='generator')
        with self.assertRaises(ModelCallError):
            wrapper.complete([Message(role='user', content='x' * 65536)])
        self.assertEqual(inner.calls, [])
        self.assertEqual(self.rows(), [])

    def test_output_limit_must_fit_role_reservation(self):
        inner = fake_paid(PayloadAwareGenerator([]))
        inner.description = inner.description.model_copy(update={'parameters': GenerationParameters(max_tokens=2048)})
        result = make_session(self.store, inner, tasks_list=tasks(1),
                              settings=self.settings(settings_budget())).run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(inner.calls, [])
        self.assertEqual(self.store.checkpoint().pause.code, 'CONFIG_ERROR')

    def test_tampered_ledger_cannot_reduce_reserved_cost(self):
        settings = self.settings(settings_budget())
        make_session(self.store, fake_paid(PayloadAwareGenerator([add_payload])),
                     tasks_list=tasks(1), settings=settings).run(created_at=T0)
        row = self.rows()[0]
        row['reserved_cost'] = '0'
        (self.store.session_dir / 'api_budget.jsonl').write_text(json.dumps(row) + '\n')
        generator = fake_paid(PayloadAwareGenerator([add_payload]))
        result = make_session(self.store, generator, tasks_list=tasks(2), settings=settings).run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(self.store.checkpoint().pause.code, 'STATE_UNVERIFIABLE')
        self.assertEqual(generator.calls, [])

    def test_deleted_ledger_cannot_reset_budget(self):
        settings = self.settings(settings_budget())
        make_session(self.store, fake_paid(PayloadAwareGenerator([add_payload])),
                     tasks_list=tasks(1), settings=settings).run(created_at=T0)
        (self.store.session_dir / 'api_budget.jsonl').unlink()
        generator = fake_paid(PayloadAwareGenerator([add_payload]))
        result = make_session(self.store, generator, tasks_list=tasks(2), settings=settings).run(created_at=T0)
        self.assertTrue(result.paused)
        self.assertEqual(self.store.checkpoint().pause.code, 'STATE_UNVERIFIABLE')
        self.assertEqual(generator.calls, [])

    def test_reservation_before_checkpoint_crash_preserves_quota(self):
        inner = fake_paid(PayloadAwareGenerator([]))
        wrapper = BudgetedClient(inner, SessionAPIBudget(self.store, settings_budget(max_requests=1)), role='generator')
        with patch.object(self.store, 'write_checkpoint', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                wrapper.complete([Message(role='user', content='test')])
        with self.assertRaises(ModelCallError):
            wrapper.complete([Message(role='user', content='test')])
        self.assertEqual(self.store.checkpoint().api_request_count, 1)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(inner.calls, [])


if __name__ == '__main__':
    unittest.main()
