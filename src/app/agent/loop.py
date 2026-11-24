"""Vong lap agent: goi model -> chay tool -> dua ket qua lai -> lap.

Viet thuan Python, khong phu thuoc framework. LangGraph se la lop boc
mong quanh ham nay (`adapters.py`), khong phai thay the no. Nho vay:
test duoc toan bo hanh vi bang model gia lap, va doi framework khong
dong vao logic.

Nhung thu vong lap nay chiu trach nhiem - deu la nhung cho agent that
hay chet:

- CHAN SO BUOC. Model goi tool hong roi goi lai y nguyen la vong lap
  vo han, dot tien that. Het buoc thi dung va noi that voi khach.
- LOI TOOL DUA NGUOC CHO MODEL, khong nem ra ngoai. Thong bao loi cua
  tool viet cho model doc va tu sua.
- CHAN GOI LAI Y NGUYEN. Neu model goi lai dung ten tool voi dung tham
  so vua hong, no dang ket - dung lai thay vi quay vong.
- GHI LAI DAU VET tung buoc de debug va de tinh chi phi.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from app.agent.protocols import ChatModel, Completion, Message, ToolCall, Usage
from app.agent.prompts import SYSTEM_PROMPT
from app.tools.base import ToolError, ToolSpec

MAX_STEPS = 6

# Cau tra loi khi vong lap dung giua chung. Noi that la chua tra cuu
# duoc, khong co gang che lap bang mot cau nghe nhu cau tra loi.
FALLBACK_ANSWER = (
    "Xin lỗi, tôi chưa tra cứu xong thông tin này. Anh/chị vui lòng "
    "liên hệ tổng đài để được hỗ trợ trực tiếp."
)


@dataclass
class Step:
    index: int
    kind: str                  # model | tool
    name: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    ok: bool = True
    error: str = ""
    duration_ms: int = 0


@dataclass
class AgentResult:
    answer: str
    messages: list[Message]
    steps: list[Step]
    usage: Usage
    tools_called: list[str]
    citations: list[str]
    stopped_because: str       # done | max_steps | repeated_call

    def as_dict(self) -> dict:
        return {
            "answer": self.answer,
            "tools_called": self.tools_called,
            "citations": self.citations,
            "stopped_because": self.stopped_because,
            "steps": [s.__dict__ for s in self.steps],
            "usage": self.usage.__dict__,
        }


def execute_call(call: ToolCall, tools: dict[str, ToolSpec]) -> tuple[dict, bool, str]:
    """Chay mot loi goi tool. KHONG BAO GIO nem loi ra ngoai.

    Moi loi deu tro thanh payload {"loi": ...} de dua nguoc vao hoi
    thoai cho model doc va tu sua. Day la ham duy nhat biet ngu nghia
    goi tool - ca vong lap thuan Python lan graph LangGraph deu goi
    no, nen hai duong khong the lech nhau.
    """
    spec = tools.get(call.name)
    if spec is None:
        msg = f"không có công cụ tên {call.name!r}; hiện có: {', '.join(tools)}"
        return {"loi": msg}, False, msg
    try:
        return spec.call(**call.arguments), True, ""
    except ToolError as exc:
        # Loi model tu sua duoc.
        return {"loi": str(exc)}, False, str(exc)
    except TypeError as exc:
        return {"loi": f"tham số không đúng: {exc}"}, False, str(exc)


def call_key(call: ToolCall) -> str:
    """Khoa dinh danh mot loi goi, de phat hien goi lai y nguyen."""
    return call.name + "|" + json.dumps(call.arguments, sort_keys=True, ensure_ascii=False)


def collect_citations(payload: Any, out: list[str]) -> None:
    _collect_citations(payload, out)


def _call_key(call: ToolCall) -> str:
    return call.name + "|" + json.dumps(call.arguments, sort_keys=True, ensure_ascii=False)


def _collect_citations(payload: Any, out: list[str]) -> None:
    """Nhat chunk_id tu ket qua tool de doi chieu voi cau tra loi sau."""
    if isinstance(payload, dict):
        for k, v in payload.items():
            if k == "chunk_id" and isinstance(v, str):
                out.append(v)
            else:
                _collect_citations(v, out)
    elif isinstance(payload, list):
        for item in payload:
            _collect_citations(item, out)


def run_agent(question: str, model: ChatModel, tools: dict[str, ToolSpec], *,
              history: list[Message] | None = None,
              max_steps: int = MAX_STEPS,
              system_prompt: str = SYSTEM_PROMPT) -> AgentResult:
    messages: list[Message] = [Message("system", system_prompt)]
    messages.extend(history or [])
    messages.append(Message("user", question))

    schemas = [t.as_openai_schema() for t in tools.values()]
    steps: list[Step] = []
    usage = Usage()
    tools_called: list[str] = []
    citations: list[str] = []
    seen_calls: set[str] = set()
    repeat_strikes = 0

    for index in range(1, max_steps + 1):
        started = time.monotonic()
        completion: Completion = model.complete(messages, schemas)
        usage.add(completion.usage)
        steps.append(Step(index, "model", name=completion.model,
                          duration_ms=int((time.monotonic() - started) * 1000)))
        messages.append(completion.message)

        calls = completion.message.tool_calls
        if not calls:
            return AgentResult(completion.message.content, messages, steps, usage,
                               tools_called, citations, "done")

        repeated = [c for c in calls if _call_key(c) in seen_calls]
        if repeated:
            # Model dang ket: goi lai dung loi goi vua chay. Chay lai
            # chi ton tien ma khong doi ket qua.
            #
            # Lan dau: nhac no tra loi bang thong tin dang co - doi khi
            # model chi can mot cu hich. Lan thu hai: no that su ket,
            # dung lai thay vi quay vong den het so buoc.
            repeat_strikes += 1
            if repeat_strikes >= 2:
                return AgentResult(FALLBACK_ANSWER, messages, steps, usage,
                                   tools_called, citations, "repeated_call")
            messages.append(Message(
                "tool", tool_call_id=repeated[0].id, name=repeated[0].name,
                content=json.dumps({
                    "loi": "lời gọi này đã thực hiện và cho cùng kết quả. "
                           "Hãy trả lời khách bằng thông tin đang có, hoặc "
                           "nói rõ là chưa tra được."
                }, ensure_ascii=False),
            ))
            continue

        for call in calls:
            seen_calls.add(_call_key(call))
            tools_called.append(call.name)
            started = time.monotonic()
            payload, ok, err = execute_call(call, tools)
            if ok:
                _collect_citations(payload, citations)
            steps.append(Step(index, "tool", call.name, call.arguments, ok, err,
                              int((time.monotonic() - started) * 1000)))
            messages.append(Message("tool", json.dumps(payload, ensure_ascii=False),
                                    tool_call_id=call.id, name=call.name))

    # Het buoc ma van chua co cau tra loi.
    return AgentResult(FALLBACK_ANSWER, messages, steps, usage,
                       tools_called, citations, "max_steps")
