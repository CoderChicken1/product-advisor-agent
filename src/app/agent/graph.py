"""Graph LangGraph cho agent tu van.

Quyet dinh kien truc - se bi hoi trong phong van, nen ghi ro o day:

1. GRAPH CHI DIEU PHOI, KHONG GIU NGU NGHIA GOI TOOL. Node `tools` goi
   `execute_call` dung bang ham ma vong lap thuan Python goi. Neu de
   hai noi tu xu ly loi tool theo kieu rieng, eval do mot duong con
   production chay duong kia.

2. DUNG Command(goto=...) THAY VI add_conditional_edges. Node tu quyet
   dinh di dau va cap nhat state trong cung mot gia tri tra ve, nen
   khong phai doc lai state o ham dieu kien rieng. It cho de lech hon.

3. MODEL VAO QUA GIAO DIEN RIENG (app.agent.protocols.ChatModel), KHONG
   phai Runnable cua LangChain. Nho vay test chay bang model kich ban
   san, khong can API key, va doi nha cung cap chi sua mot lop boc.
   Danh doi: khong dung duoc san cac tien ich cua LangChain.

4. CHECKPOINTER LA BAT BUOC. Mac dinh InMemorySaver cho dev; khi co
   Postgres thi doi sang AsyncPostgresSaver. Khong co checkpointer thi
   hoi thoai nhieu luot khong giu duoc trang thai - fail han con hon
   im lang quen lich su.

Graph chi co HAI node. Do la co y: graph phuc tap khong lam agent
thong minh hon, chi lam no kho suy luan hon.

    START -> chat -> (tools -> chat)* -> END
"""

from __future__ import annotations

import json
import operator
from dataclasses import dataclass, field
from typing import Annotated, Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command
from typing_extensions import TypedDict

from app.agent.loop import FALLBACK_ANSWER, call_key, collect_citations, execute_call
from app.agent.protocols import ChatModel, Message, ToolCall
from app.agent.prompts import SYSTEM_PROMPT
from app.tools.base import ToolSpec

MAX_STEPS = 6


def make_serde() -> JsonPlusSerializer:
    """Serializer cho phep doc lai kieu rieng cua minh tu checkpoint.

    Mac dinh LangGraph chi canh bao khi gap kieu la trong checkpoint,
    nhung ban sau se CHAN HAN. Khai bao truoc thi hoi thoai nhieu luot
    khong bi hong khi nang phien ban - va khai bao ro con an toan hon
    mo cua cho moi kieu Python.
    """
    return JsonPlusSerializer(allowed_msgpack_modules=[Message, ToolCall])


def make_checkpointer():
    """Checkpointer mac dinh cho dev. Doi sang AsyncPostgresSaver khi
    co Postgres - cung serializer, chi khac cho luu."""
    return InMemorySaver(serde=make_serde())


class GraphState(TypedDict, total=False):
    messages: Annotated[list[Message], operator.add]
    citations: Annotated[list[str], operator.add]
    tools_called: Annotated[list[str], operator.add]
    seen_calls: Annotated[list[str], operator.add]
    steps: int
    repeat_strikes: int
    answer: str
    stopped_because: str


@dataclass
class AgentGraph:
    model: ChatModel
    tools: dict[str, ToolSpec]
    system_prompt: str = SYSTEM_PROMPT
    max_steps: int = MAX_STEPS
    checkpointer: Any = field(default=None)

    def __post_init__(self) -> None:
        self._schemas = [t.as_openai_schema() for t in self.tools.values()]
        self._compiled = self._build()

    # ---------------- node ----------------

    def _chat(self, state: GraphState) -> Command:
        steps = state.get("steps", 0) + 1
        if steps > self.max_steps:
            return Command(goto=END, update={
                "steps": steps, "answer": FALLBACK_ANSWER,
                "stopped_because": "max_steps",
            })

        completion = self.model.complete(list(state["messages"]), self._schemas)
        message = completion.message

        if not message.tool_calls:
            return Command(goto=END, update={
                "messages": [message], "steps": steps,
                "answer": message.content, "stopped_because": "done",
            })

        seen = set(state.get("seen_calls", []))
        if any(call_key(c) in seen for c in message.tool_calls):
            strikes = state.get("repeat_strikes", 0) + 1
            if strikes >= 2:
                # Model ket that su: goi lai dung thu vua chay, hai lan.
                return Command(goto=END, update={
                    "messages": [message], "steps": steps,
                    "repeat_strikes": strikes, "answer": FALLBACK_ANSWER,
                    "stopped_because": "repeated_call",
                })
            nudge = Message(
                "tool", tool_call_id=message.tool_calls[0].id,
                name=message.tool_calls[0].name,
                content=json.dumps({
                    "loi": "lời gọi này đã thực hiện và cho cùng kết quả. "
                           "Hãy trả lời khách bằng thông tin đang có, hoặc "
                           "nói rõ là chưa tra được."
                }, ensure_ascii=False),
            )
            return Command(goto="chat", update={
                "messages": [message, nudge], "steps": steps,
                "repeat_strikes": strikes,
            })

        return Command(goto="tools", update={"messages": [message], "steps": steps})

    def _tools(self, state: GraphState) -> Command:
        last = state["messages"][-1]
        new_messages: list[Message] = []
        citations: list[str] = []
        names: list[str] = []
        keys: list[str] = []

        for call in last.tool_calls:
            payload, ok, _ = execute_call(call, self.tools)
            if ok:
                collect_citations(payload, citations)
            names.append(call.name)
            keys.append(call_key(call))
            new_messages.append(Message(
                "tool", json.dumps(payload, ensure_ascii=False),
                tool_call_id=call.id, name=call.name))

        return Command(goto="chat", update={
            "messages": new_messages, "citations": citations,
            "tools_called": names, "seen_calls": keys,
        })

    # ---------------- dung graph ----------------

    def _build(self):
        builder = StateGraph(GraphState)
        builder.add_node("chat", self._chat, destinations=("tools", END))
        builder.add_node("tools", self._tools, destinations=("chat",))
        builder.add_edge(START, "chat")
        # Khong co checkpointer thi hoi thoai nhieu luot mat trang thai.
        # Dung het han con hon im lang quen lich su.
        return builder.compile(checkpointer=self.checkpointer or make_checkpointer(),
                               name="product-advisor")

    # ---------------- chay ----------------

    def invoke(self, question: str, thread_id: str = "default",
               history: list[Message] | None = None) -> GraphState:
        messages = [Message("system", self.system_prompt)]
        messages.extend(history or [])
        messages.append(Message("user", question))
        return self._compiled.invoke(
            {"messages": messages, "steps": 0, "repeat_strikes": 0},
            config={"configurable": {"thread_id": thread_id}},
        )

    def diagram(self) -> str:
        """So do graph. Uu tien ASCII, lui ve Mermaid khi thieu grandalf.

        `draw_ascii` can goi `grandalf`; khong co thi no nem ImportError.
        Mot tien ich ve so do khong duoc lam hong ung dung, nen bat lai
        va dung `draw_mermaid` - khong can phu thuoc nao them.
        """
        graph = self._compiled.get_graph()
        try:
            return graph.draw_ascii()
        except ImportError:
            return graph.draw_mermaid()
