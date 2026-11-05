import json
import os
import unittest
from unittest.mock import patch

import httpx
from pydantic import ValidationError

from skillevo.llm import DeepSeekClient, DeepSeekParameters, ErrorCode, Message, MockClient, ModelCallError


MESSAGES = (
    Message(role="system", content="Return one JSON action."),
    Message(role="user", content='{"admissible_actions":["look","go to desk 1"]}'),
)


class LLMClientTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"DEEPSEEK_API_KEY": "offline-test-value"}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def client(self, handler):
        client = DeepSeekClient("configured-test-id", DeepSeekParameters(
            thinking="disabled", max_tokens=80, temperature=0.0, timeout_seconds=2.5,
        ), transport=httpx.MockTransport(handler))
        self.addCleanup(client.close)
        return client

    def test_mock_needs_no_key_or_walkthrough(self):
        del os.environ["DEEPSEEK_API_KEY"]
        answer = MockClient().complete(MESSAGES)
        self.assertEqual(json.loads(answer.content), {"action": "look"})
        self.assertIsNone(answer.usage)
        scripted = MockClient(["bad JSON"])
        self.assertEqual(scripted.complete(MESSAGES).content, "bad JSON")
        with self.assertRaises(ModelCallError) as error:
            scripted.complete(MESSAGES)
        self.assertEqual(error.exception.code, ErrorCode.MOCK_EXHAUSTED)

    def test_request_and_visible_response_only(self):
        def handle(request):
            self.assertEqual(str(request.url), "https://api.deepseek.com/chat/completions")
            self.assertEqual(request.headers["Authorization"], "Bearer offline-test-value")
            body = json.loads(request.content)
            self.assertEqual(body["model"], "configured-test-id")
            self.assertEqual(body["thinking"], {"type": "disabled"})
            self.assertEqual(body["messages"], [m.model_dump() for m in MESSAGES])
            self.assertEqual(body["max_tokens"], 80)
            self.assertEqual(body["temperature"], 0.0)
            self.assertEqual(request.extensions["timeout"]["read"], 2.5)
            return httpx.Response(200, json={
                "model": "served-test-id", "choices": [{"finish_reason": "stop", "message": {
                    "content": '{"action":"look"}', "reasoning_content": "private-test-reasoning",
                }}], "usage": {"prompt_tokens": 60, "completion_tokens": 8},
            })

        client = self.client(handle)
        result = client.complete(MESSAGES)
        self.assertEqual(result.model_id, "served-test-id")
        self.assertEqual(result.usage.model_dump(), {"input_tokens": 60, "output_tokens": 8})
        self.assertNotIn("private-test-reasoning", result.model_dump_json())
        self.assertNotIn("offline-test-value", client.description.model_dump_json())

    def test_http_error_is_sanitized(self):
        client = self.client(lambda req: httpx.Response(429, text="sensitive-test-body"))
        with self.assertRaises(ModelCallError) as error:
            client.complete(MESSAGES)
        self.assertEqual((error.exception.code, error.exception.http_status), (ErrorCode.HTTP, 429))
        self.assertNotIn("sensitive-test-body", str(error.exception))

    def test_timeout_and_transport_no_retry(self):
        for exc, code in [(httpx.ReadTimeout, ErrorCode.TIMEOUT), (httpx.ConnectError, ErrorCode.TRANSPORT)]:
            requests = []
            def fail(req):
                requests.append(req)
                raise exc("connection diagnostic")
            with self.subTest(code=code):
                with self.assertRaises(ModelCallError) as error:
                    self.client(fail).complete(MESSAGES)
                self.assertEqual(error.exception.code, code)
                self.assertEqual(len(requests), 1)

    def test_missing_key_makes_no_request(self):
        del os.environ["DEEPSEEK_API_KEY"]
        with self.assertRaises(ModelCallError) as error:
            self.client(lambda req: self.fail("unexpected request")).complete(MESSAGES)
        self.assertEqual(error.exception.code, ErrorCode.MISSING_KEY)

    def test_real_transport_needs_opt_in_even_with_configured_key(self):
        with patch("httpx.Client.post") as post:
            client = DeepSeekClient("unit-id", DeepSeekParameters(thinking="disabled", max_tokens=20))
            self.addCleanup(client.close)
            with self.assertRaises(ModelCallError) as error:
                client.complete(MESSAGES)
        self.assertEqual(error.exception.code, ErrorCode.PAID_API_DISABLED)
        post.assert_not_called()

    def test_malformed_response_and_configuration(self):
        with self.assertRaises(ModelCallError) as error:
            self.client(lambda req: httpx.Response(200, json={"choices": []})).complete(MESSAGES)
        self.assertEqual(error.exception.code, ErrorCode.BAD_RESPONSE)
        with self.assertRaises(ValidationError):
            DeepSeekParameters(thinking="disabled", max_tokens=0)
        with patch.dict(os.environ, {"DEEPSEEK_BASE_URL": "https://other.invalid"}):
            with self.assertRaises(ValueError):
                self.client(lambda req: self.fail("unexpected request"))
