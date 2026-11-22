"""Giao dien model va thong diep.

Dinh nghia rieng thay vi dung thang kieu cua LangChain, vi ba ly do:

1. Vong lap agent test duoc bang model gia lap, khong can API key va
   khong ton tien moi lan chay test.
2. Doi nha cung cap (Anthropic / OpenAI / model noi bo) chi phai viet
   mot lop boc, khong phai sua logic.
3. Buoc chat vao framework thi sau nay go rat dat.

Lop boc sang LangChain / LangGraph nam o `app/agent/adapters.py`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Message:
    role: str                       # system | user | assistant | tool
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    name: str | None = None

    def as_dict(self) -> dict:
        d: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.tool_calls:
            d["tool_calls"] = [
                {"id": t.id, "name": t.name, "arguments": t.arguments}
                for t in self.tool_calls
            ]
        if self.tool_call_id:
            d["tool_call_id"] = self.tool_call_id
        if self.name:
            d["name"] = self.name
        return d


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0

    def add(self, other: "Usage") -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.calls += other.calls


@dataclass
class Completion:
    message: Message
    usage: Usage = field(default_factory=Usage)
    model: str = ""
    stop_reason: str = ""


class ChatModel(Protocol):
    """Mot lan goi model. Khong co trang thai - lich su truyen vao day du.

    Ban cai dat phai tu lo retry va chuyen model du phong ben trong;
    vong lap agent khong biet den chuyen do.
    """

    def complete(self, messages: list[Message],
                 tools: list[dict] | None = None) -> Completion: ...
