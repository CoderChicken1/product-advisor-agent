"""Model gia lap cho test va demo.

Khong phai do choi: thieu no thi moi test cua vong lap agent deu phai
goi API that - cham, ton tien, va ket qua doi giua cac lan chay nen
test thanh chap chon. Hanh vi can kiem tra (goi lai y nguyen, het so
buoc, loi tool duoc dua nguoc) rat kho dung model that de tai hien.
"""

from __future__ import annotations

from typing import Any

from app.agent.protocols import Completion, Message, ToolCall, Usage


class ScriptedChatModel:
    """Tra ve lan luot cac phan hoi da soan san.

        model = ScriptedChatModel([
            tool_call("search_manual", {"query": "lỗi E5"}),
            say("Mã E5 nghĩa là quá dòng máy nén."),
        ])

    Het kich ban ma van bi goi tiep -> nem loi, vi do la dau hieu vong
    lap chay nhieu buoc hon du dinh; im lang nuot di se giau mat bug.
    """

    def __init__(self, script: list[Message], model_name: str = "scripted") -> None:
        self._script = list(script)
        self._index = 0
        self.model_name = model_name
        self.seen: list[list[Message]] = []

    def complete(self, messages: list[Message],
                 tools: list[dict] | None = None) -> Completion:
        self.seen.append(list(messages))
        if self._index >= len(self._script):
            raise AssertionError(
                f"model được gọi {self._index + 1} lần nhưng kịch bản chỉ có "
                f"{len(self._script)} phản hồi"
            )
        message = self._script[self._index]
        self._index += 1
        return Completion(message=message, model=self.model_name,
                          usage=Usage(input_tokens=10, output_tokens=5, calls=1))

    @property
    def calls(self) -> int:
        return self._index


class EchoToolModel:
    """Luon goi mot tool voi tham so co dinh, roi tra loi co dinh.

    Dung de kiem tra vong lap xu ly loi lap lai va chan so buoc.
    """

    def __init__(self, tool: str, arguments: dict[str, Any],
                 final: str = "xong") -> None:
        self.tool, self.arguments, self.final = tool, arguments, final
        self.calls = 0

    def complete(self, messages, tools=None) -> Completion:
        self.calls += 1
        return Completion(
            message=Message("assistant", tool_calls=(
                ToolCall(f"c{self.calls}", self.tool, self.arguments),)),
            model="echo", usage=Usage(calls=1))


def say(text: str) -> Message:
    return Message("assistant", text)


def tool_call(name: str, arguments: dict[str, Any], call_id: str = "") -> Message:
    return Message("assistant", tool_calls=(
        ToolCall(call_id or f"call_{name}", name, arguments),))
