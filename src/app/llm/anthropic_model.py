"""Lop boc goi Anthropic API, hien thuc giao dien ChatModel.

Ba tang chiu loi, xep tu trong ra ngoai:

  1. RETRY TUNG MODEL  - backoff theo cap so nhan, CHI voi loi tam
     thoi (rate limit, timeout, 5xx, dut ket noi). Loi 400 do schema
     sai thi retry bao nhieu lan cung hong - nem ngay.
  2. CIRCULAR FALLBACK - het luot retry cua model chinh thi chuyen
     sang model du phong ke tiep.
  3. NGAN SACH THOI GIAN TONG - bao ca hai tang tren. Khong co no
     thi 3 model x 3 lan retry x 60s = toi 9 phut cho mot cau hoi,
     trong khi nguoi dung da bo di tu lau.

Mot chi tiet de bo sot: tang 1 chi bat dung cac kieu loi cua Anthropic,
nhung provider khac (hoac mot bug trong chinh lop boc nay) co the nem
kieu khac. Neu khong bat rong o tang 2 thi vong fallback chet luon
thay vi thu model tiep theo.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any

from anthropic import (
    Anthropic,
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    OverloadedError,
    RateLimitError,
)

from app.agent.protocols import Completion, Message, ToolCall, Usage

# Loi tam thoi - thu lai co co hoi thanh cong.
RETRYABLE = (RateLimitError, APITimeoutError, APIConnectionError,
             InternalServerError, OverloadedError)


class LLMUnavailable(RuntimeError):
    """Het ca model du phong lan ngan sach thoi gian."""


# ------------------------------------------------------------------ #
# Chuyen doi dinh dang
#
# Anthropic dung content block, khong dung truong `tool_calls` phang
# nhu OpenAI. Ket qua tool di trong message vai `user`, khong phai
# vai `tool`. Gui sai dinh dang thi API tra 400 - va day la loi retry
# khong cuu duoc, nen phai dung ngay tu dau.
# ------------------------------------------------------------------ #

def to_anthropic_tools(schemas: list[dict]) -> list[dict]:
    """Doi schema kieu OpenAI sang kieu Anthropic (`input_schema`)."""
    out = []
    for s in schemas:
        fn = s["function"] if "function" in s else s
        out.append({
            "name": fn["name"],
            "description": fn.get("description", ""),
            "input_schema": fn.get("parameters", {"type": "object", "properties": {}}),
        })
    return out


def to_anthropic_messages(messages: list[Message]) -> tuple[str, list[dict]]:
    """Tra ve (system, messages). Gop cac message `tool` lien tiep.

    Anthropic yeu cau moi tool_result nam trong message vai `user`, va
    nhieu ket qua cua CUNG mot luot phai gop vao MOT message. Tach ra
    thanh nhieu message user lien tiep se bi tu choi.
    """
    system_parts: list[str] = []
    out: list[dict] = []

    for msg in messages:
        if msg.role == "system":
            system_parts.append(msg.content)
            continue

        if msg.role == "tool":
            block = {
                "type": "tool_result",
                "tool_use_id": msg.tool_call_id or "",
                "content": msg.content,
            }
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list) \
                    and out[-1]["content"] and out[-1]["content"][0].get("type") == "tool_result":
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
            continue

        if msg.role == "assistant" and msg.tool_calls:
            blocks: list[dict] = []
            if msg.content:
                blocks.append({"type": "text", "text": msg.content})
            for call in msg.tool_calls:
                blocks.append({"type": "tool_use", "id": call.id,
                               "name": call.name, "input": call.arguments})
            out.append({"role": "assistant", "content": blocks})
            continue

        if msg.content:
            out.append({"role": msg.role, "content": msg.content})

    return "\n".join(system_parts), out


def from_anthropic_response(response: Any) -> Message:
    text_parts: list[str] = []
    calls: list[ToolCall] = []
    for block in response.content:
        kind = getattr(block, "type", None)
        if kind == "text":
            text_parts.append(block.text)
        elif kind == "tool_use":
            calls.append(ToolCall(block.id, block.name, dict(block.input or {})))
    return Message("assistant", "".join(text_parts), tuple(calls))


# ------------------------------------------------------------------ #
# Model
# ------------------------------------------------------------------ #

@dataclass
class AnthropicChatModel:
    """ChatModel goi Anthropic, co retry + fallback + ngan sach thoi gian."""

    model: str = "claude-sonnet-5-5"
    fallback_models: list[str] = field(default_factory=list)
    api_key: str | None = None
    base_url: str | None = None
    max_tokens: int = 2048
    temperature: float | None = None   # dat 0.0 khi do eval cho on dinh
    max_retries: int = 3
    request_timeout: float = 30.0
    total_timeout: float = 90.0
    backoff_base: float = 0.5
    client: Any = None
    sleep: Any = time.sleep        # cho test thay bang ham khong ngu

    def __post_init__(self) -> None:
        if self.client is None:
            key = self.api_key or os.environ.get("LLM_API_KEY") or \
                os.environ.get("ANTHROPIC_API_KEY")
            if not key:
                raise LLMUnavailable(
                    "thiếu API key: đặt LLM_API_KEY trong .env hoặc biến môi trường"
                )
            kwargs: dict[str, Any] = {"api_key": key, "max_retries": 0}
            if self.base_url:
                kwargs["base_url"] = self.base_url
            # max_retries=0: tu lo retry de kiem soat backoff va ngan
            # sach thoi gian; de SDK tu retry nua la retry hai lan long
            # nhau, cho ra do tre gap boi va rat kho suy luan.
            self.client = Anthropic(**kwargs)

    @property
    def _chain(self) -> list[str]:
        seen, chain = set(), []
        for name in [self.model, *self.fallback_models]:
            if name and name not in seen:
                seen.add(name)
                chain.append(name)
        return chain

    def complete(self, messages: list[Message],
                 tools: list[dict] | None = None) -> Completion:
        system, payload = to_anthropic_messages(messages)
        kwargs: dict[str, Any] = {
            "max_tokens": self.max_tokens,
            "messages": payload,
            "timeout": self.request_timeout,
        }
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        if system:
            kwargs["system"] = system
        if tools:
            kwargs["tools"] = to_anthropic_tools(tools)

        deadline = time.monotonic() + self.total_timeout
        attempts = 0
        last_error: Exception | None = None

        for model_name in self._chain:
            for attempt in range(self.max_retries):
                if time.monotonic() >= deadline:
                    raise LLMUnavailable(
                        f"hết ngân sách {self.total_timeout}s sau {attempts} lần gọi; "
                        f"lỗi cuối: {type(last_error).__name__ if last_error else 'không có'}"
                    ) from last_error
                attempts += 1
                try:
                    response = self.client.messages.create(model=model_name, **kwargs)
                except RETRYABLE as exc:
                    last_error = exc
                    if attempt < self.max_retries - 1:
                        self.sleep(min(self.backoff_base * (2 ** attempt), 8.0))
                    continue
                except Exception as exc:
                    # Khong phai loi tam thoi (schema sai, key hong,
                    # model khong ton tai). Retry vo ich -> sang model
                    # ke tiep luon. Bat RONG o day la co y: provider
                    # khac nem kieu khac, neu khong bat thi vong
                    # fallback chet thay vi thu model tiep theo.
                    last_error = exc
                    break

                usage = Usage(
                    input_tokens=getattr(response.usage, "input_tokens", 0),
                    output_tokens=getattr(response.usage, "output_tokens", 0),
                    calls=1,
                )
                return Completion(
                    message=from_anthropic_response(response),
                    usage=usage, model=model_name,
                    stop_reason=getattr(response, "stop_reason", "") or "",
                )

        raise LLMUnavailable(
            f"tất cả model đều thất bại sau {attempts} lần gọi "
            f"({', '.join(self._chain)}); lỗi cuối: {last_error}"
        ) from last_error
