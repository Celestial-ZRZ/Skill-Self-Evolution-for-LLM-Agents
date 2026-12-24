"""S6 会话级真实请求配额：先持久预留，再调用；不因超时或重启退还额度。"""

# 创新点 5（见 reports/s8/技术创新报告.md 第 4.6 节）：会话级真实调用预算保护。
# 先持久预留最坏情况额度再发起请求；失败、未知用量、超时与重启不自动退还或重置额度。

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal, Sequence

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from skillevo.contracts import ModelDescription, TokenUsage
from skillevo.evolution import PauseState, SessionCheckpoint
from skillevo.evolution_store import SessionStore, SessionStoreError
from skillevo.llm import Completion, ErrorCode, LLMClient, Message, ModelCallError

__all__ = ["APIRoleBudget", "SessionAPISettings", "SessionAPIBudget", "BudgetedClient"]

Role = Literal["action", "generator", "reviewer"]


class APIRoleBudget(BaseModel):
    """获批模型的单请求最坏用量与价格上界；没有默认价格。"""

    model_config = ConfigDict(frozen=True, extra="forbid")
    provider: Literal["deepseek"] = "deepseek"
    model_id: str = Field(min_length=1)
    input_token_reservation: int = Field(gt=0, strict=True)
    output_token_reservation: int = Field(gt=0, strict=True)
    input_price_per_million: Decimal = Field(ge=0, allow_inf_nan=False)
    output_price_per_million: Decimal = Field(ge=0, allow_inf_nan=False)

    @property
    def reserved_cost(self) -> Decimal:
        return (self.input_price_per_million * self.input_token_reservation
                + self.output_price_per_million * self.output_token_reservation) / Decimal(1_000_000)


class SessionAPISettings(BaseModel):
    """跨动作、生成和评审共享的请求/Token/费用上限，首次预留后配置冻结。"""

    model_config = ConfigDict(frozen=True, extra="forbid")
    max_requests: int = Field(gt=0, strict=True)
    max_tokens: int = Field(gt=0, strict=True)
    max_cost: Decimal = Field(gt=0, allow_inf_nan=False)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    action: APIRoleBudget | None = None
    generator: APIRoleBudget | None = None
    reviewer: APIRoleBudget | None = None


class _Reservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    request_id: str
    sequence: int = Field(ge=0, strict=True)
    settings_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    role: Role
    provider: str
    model_id: str
    input_tokens: int = Field(gt=0, strict=True)
    output_tokens: int = Field(gt=0, strict=True)
    reserved_cost: Decimal = Field(ge=0, allow_inf_nan=False)
    created_at: AwareDatetime


class _Usage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    request_id: str
    usage: TokenUsage | None = None
    error_code: str | None = None
    finished_at: AwareDatetime


class SessionAPIBudget:
    """所有真实客户端共享同一个会话账本；Mock 不消费真实配额。"""

    def __init__(self, store: SessionStore, settings: SessionAPISettings | None):
        self.store = store
        self.settings = settings

    def _fail(self, code: str, message: str) -> None:
        # 调用者持有 session_lock；日志只包含确定性的诊断，不包含密钥/请求正文。
        checkpoint = self.store.checkpoint()
        now = datetime.now(timezone.utc)
        self.store.write_checkpoint(SessionCheckpoint.model_validate({
            **checkpoint.model_dump(),
            "pause": PauseState(code=code, message=message, paused_at=now), "updated_at": now,
        }))
        raise ModelCallError(ErrorCode.PAID_API_DISABLED)

    def _profile(self, role: Role, description: ModelDescription) -> APIRoleBudget:
        profile = getattr(self.settings, role, None)
        if profile is None:
            self._fail("CONFIG_ERROR", f"真实 {role} 调用缺少会话预算或角色价格上界")
        if (description.provider, description.model_id) != (profile.provider, profile.model_id):
            self._fail("CONFIG_ERROR", f"{role} 模型与获批预算配置不一致")
        maximum = description.parameters.max_tokens
        if maximum is None or maximum > profile.output_token_reservation:
            self._fail("CONFIG_ERROR", f"{role} 输出上限未配置或超过单请求预留")
        return profile

    def validate_client(self, role: Role, description: ModelDescription) -> None:
        with self.store.session_lock():
            self._profile(role, description)
            self._records()

    def _digest(self) -> str:
        payload = json.dumps(self.settings.model_dump(mode="json"), sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()

    def _records(self) -> tuple[_Reservation, ...]:
        try:
            rows = self.store.read_records("api_budget.jsonl", _Reservation)
        except (SessionStoreError, OSError, ValueError):
            self._fail("STATE_UNVERIFIABLE", "真实 API 预算账本损坏")
        digest = self._digest()
        if any(row.sequence != index or row.settings_digest != digest for index, row in enumerate(rows)):
            self._fail("CONFIG_ERROR", "真实 API 预算账本与配置/序号不一致，禁止重置额度")
        if len({row.request_id for row in rows}) != len(rows):
            self._fail("STATE_UNVERIFIABLE", "真实 API 账本存在重复请求 ID")
        for row in rows:
            profile = getattr(self.settings, row.role)
            if profile is None or (
                (row.provider, row.model_id, row.input_tokens, row.output_tokens, row.reserved_cost)
                != (profile.provider, profile.model_id, profile.input_token_reservation,
                    profile.output_token_reservation, profile.reserved_cost)
            ):
                self._fail("STATE_UNVERIFIABLE", "真实 API 账本的预留值与获批配置不一致")
        checkpoint = self.store.checkpoint()
        if not checkpoint.api_request_count <= len(rows) <= checkpoint.api_request_count + 1:
            self._fail("STATE_UNVERIFIABLE", "真实 API 账本与检查点计数不一致")
        if len(rows) != checkpoint.api_request_count:
            # 账本先落盘、检查点未写入的唯一窗口；整笔保留，不重用额度。
            self.store.write_checkpoint(SessionCheckpoint.model_validate({
                **checkpoint.model_dump(), 'api_request_count': len(rows),
                'updated_at': datetime.now(timezone.utc),
            }))
        return rows

    def reserve(self, role: Role, description: ModelDescription, messages: Sequence[Message]) -> _Reservation:
        with self.store.session_lock():
            if self.store.checkpoint().pause is not None:
                raise ModelCallError(ErrorCode.PAID_API_DISABLED)
            profile = self._profile(role, description)
            rows = self._records()
            # UTF-8 字节数加保守消息封装余量，拒绝超出预留的本地输入。
            # 真实启用前仍须把 reservation 配成该模型的已确认输入上界。
            input_bound = len(json.dumps([m.model_dump() for m in messages], ensure_ascii=False).encode())
            input_bound += 4096 + 128 * len(messages)
            if input_bound > profile.input_token_reservation:
                self._fail("BUDGET_EXHAUSTED", f"{role} 输入超过单请求 Token 预留")
            tokens = sum(row.input_tokens + row.output_tokens for row in rows)
            costs = sum((row.reserved_cost for row in rows), Decimal(0))
            if (len(rows) + 1 > self.settings.max_requests
                    or tokens + profile.input_token_reservation + profile.output_token_reservation > self.settings.max_tokens
                    or costs + profile.reserved_cost > self.settings.max_cost):
                self._fail("BUDGET_EXHAUSTED", "会话真实 API 请求/Token/费用预留额度不足")
            reservation = _Reservation(
                request_id=f"api:{uuid.uuid4()}", sequence=len(rows), settings_digest=self._digest(),
                role=role, provider=description.provider, model_id=description.model_id,
                input_tokens=profile.input_token_reservation,
                output_tokens=profile.output_token_reservation, reserved_cost=profile.reserved_cost,
                created_at=datetime.now(timezone.utc),
            )
            self.store.append_record("api_budget.jsonl", reservation)
            checkpoint = self.store.checkpoint()
            self.store.write_checkpoint(SessionCheckpoint.model_validate({
                **checkpoint.model_dump(), 'api_request_count': len(rows) + 1,
                'updated_at': datetime.now(timezone.utc),
            }))
            return reservation

    def finish(self, reservation: _Reservation, completion: Completion | None, error_code: str | None) -> None:
        with self.store.session_lock():
            usage = completion.usage if completion is not None else None
            self.store.append_record("api_usage.jsonl", _Usage(
                request_id=reservation.request_id, usage=usage, error_code=error_code,
                finished_at=datetime.now(timezone.utc),
            ))
            if usage is not None and (
                (usage.input_tokens is not None and usage.input_tokens > reservation.input_tokens)
                or (usage.output_tokens is not None and usage.output_tokens > reservation.output_tokens)
            ):
                self._fail("STATE_UNVERIFIABLE", "供应商报告用量超过获批预留上界，停止后续请求")


class BudgetedClient:
    """LLMClient 装饰器；提供方异常也保留完整预留，未知用量不当作零。"""

    def __init__(self, inner: LLMClient, budget: SessionAPIBudget, *, role: Role):
        self.inner = inner
        self.budget = budget
        self.role = role

    @property
    def description(self) -> ModelDescription:
        return self.inner.description

    def validate(self) -> None:
        self.budget.validate_client(self.role, self.description)

    def complete(self, messages: Sequence[Message]) -> Completion:
        reservation = self.budget.reserve(self.role, self.description, messages)
        try:
            completion = self.inner.complete(messages)
        except ModelCallError as error:
            self.budget.finish(reservation, None, error.code.value)
            raise
        except Exception:
            self.budget.finish(reservation, None, "client_error")
            raise
        self.budget.finish(reservation, completion, None)
        return completion
