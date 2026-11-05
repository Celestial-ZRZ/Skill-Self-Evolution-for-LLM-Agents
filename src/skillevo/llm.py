"""Replaceable chat clients. Both consume the same system and user messages."""

import json
import os
from collections.abc import Iterable, Sequence
from enum import StrEnum
from typing import Literal, Protocol

import httpx
from pydantic import PositiveFloat, PositiveInt

from skillevo.contracts import GenerationParameters, ModelDescription, NonEmptyText, Record, TokenUsage


class Message(Record):
    role: Literal["system", "user"]
    content: NonEmptyText


class Completion(Record):
    content: str
    model_id: NonEmptyText
    finish_reason: Literal["stop", "length", "content_filter", "tool_calls", "insufficient_system_resource"]
    usage: TokenUsage | None = None


class ErrorCode(StrEnum):
    PAID_API_DISABLED = "paid_api_disabled"
    MISSING_KEY = "missing_api_key"
    TIMEOUT = "timeout"
    TRANSPORT = "transport_error"
    HTTP = "http_error"
    BAD_RESPONSE = "bad_response"
    MOCK_EXHAUSTED = "mock_exhausted"


class ModelCallError(Exception):
    """Only these public diagnostics may travel into a run log."""

    def __init__(self, code: ErrorCode, http_status: int | None = None):
        self.code = ErrorCode(code)
        self.http_status = http_status
        super().__init__(self.code.value)


class LLMClient(Protocol):
    @property
    def description(self) -> ModelDescription: ...
    def complete(self, messages: Sequence[Message]) -> Completion: ...


class MockClient:
    """Use the first admissible action, or consume explicit offline test responses."""

    def __init__(self, responses: Iterable[str] | None = None):
        self._responses = iter(responses) if responses is not None else None
        self.description = ModelDescription(
            provider="mock",
            model_id="mock-scripted-v1" if responses is not None else "mock-first-admissible-v1",
            parameters=GenerationParameters(),
        )

    def complete(self, messages: Sequence[Message]) -> Completion:
        if self._responses is None:
            actions = json.loads(messages[-1].content)["admissible_actions"]
            content = json.dumps({"action": actions[0]}, ensure_ascii=False)
        else:
            try:
                content = next(self._responses)
            except StopIteration:
                raise ModelCallError(ErrorCode.MOCK_EXHAUSTED) from None
        return Completion(content=content, model_id=self.description.model_id, finish_reason="stop")


class DeepSeekParameters(GenerationParameters):
    # The caller supplies the approved reasoning mode and output budget.
    thinking: Literal["enabled", "disabled"]
    max_tokens: PositiveInt
    timeout_seconds: PositiveFloat = 30.0


class DeepSeekClient:
    def __init__(
        self, model_id: str, parameters: DeepSeekParameters, *, allow_paid_api: bool = False,
        transport: httpx.MockTransport | None = None,
    ):
        origin = (os.environ.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com").rstrip("/")
        if origin not in {"https://api.deepseek.com", "https://api.deepseek.com/v1"}:
            raise ValueError("DEEPSEEK_BASE_URL must be the official HTTPS endpoint")
        self.description = ModelDescription(provider="deepseek", model_id=model_id, parameters=parameters)
        self._requests_enabled = allow_paid_api or isinstance(transport, httpx.MockTransport)
        self._http = httpx.Client(base_url=origin + "/", timeout=parameters.timeout_seconds,
                                  transport=transport, follow_redirects=False)

    def close(self) -> None:
        self._http.close()

    def complete(self, messages: Sequence[Message]) -> Completion:
        if not self._requests_enabled:
            raise ModelCallError(ErrorCode.PAID_API_DISABLED)
        key = os.environ.get("DEEPSEEK_API_KEY")
        if not key:
            raise ModelCallError(ErrorCode.MISSING_KEY)
        params = self.description.parameters
        body = {
            "model": self.description.model_id,
            "messages": [message.model_dump() for message in messages],
            "max_tokens": params.max_tokens,
            "thinking": {"type": params.thinking},
            "stream": False,
            "response_format": {"type": "json_object"},
        }
        if params.temperature is not None:
            body["temperature"] = params.temperature
        try:
            response = self._http.post("chat/completions", headers={"Authorization": f"Bearer {key}"}, json=body)
            response.raise_for_status()
        except httpx.TimeoutException:
            raise ModelCallError(ErrorCode.TIMEOUT) from None
        except httpx.HTTPStatusError as exc:
            raise ModelCallError(ErrorCode.HTTP, exc.response.status_code) from None
        except httpx.RequestError:
            raise ModelCallError(ErrorCode.TRANSPORT) from None

        try:
            payload = response.json()
            choice = payload["choices"][0]
            counts = payload.get("usage")
            usage = None if counts is None else TokenUsage(
                input_tokens=counts.get("prompt_tokens"), output_tokens=counts.get("completion_tokens"),
            )
            content = choice["message"]["content"]
            return Completion(
                content="" if content is None else content, model_id=payload["model"],
                finish_reason=choice["finish_reason"], usage=usage,
            )
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise ModelCallError(ErrorCode.BAD_RESPONSE) from None
