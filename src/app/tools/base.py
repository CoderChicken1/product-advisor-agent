"""Hop dong cua tool.

Tool o day KHONG phu thuoc framework agent. Ly do:

- Framework doi (LangGraph hom nay, cai khac ngay mai) nhung logic
  nghiep vu thi khong. Buoc tool vao framework la khoa chat vao no.
- Test duoc tool ma khong can dung LLM hay dung graph.
- Tang boc cho LangGraph chi la mot ham mong, viet sau.

Hop dong: ham nhan tham so da duoc kiem tra, tra ve dict
JSON-serializable, va NEM `ToolError` kem thong diep ma MODEL DOC DUOC
va sua duoc o lan goi sau. Day la diem hay bi bo qua: thong bao loi
cua tool la mot phan cua prompt, khong phai log cho lap trinh vien.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


class ToolError(Exception):
    """Loi model co the tu sua.

    Thong diep phai noi ro SAI O DAU va GIA TRI NAO HOP LE, vi no se
    duoc dua nguoc vao hoi thoai cho model doc:

        sai : "invalid category"
        dung: "category 'tulanh' khong hop le; nhan mot trong:
               dien-thoai, laptop, tivi, tu-lanh, may-giat, may-lanh"
    """


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]   # JSON Schema
    fn: Callable[..., dict]

    def call(self, **kwargs) -> dict:
        return self.fn(**kwargs)

    def as_openai_schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def require_enum(value: Any, allowed: list[str], field: str) -> str:
    if value not in allowed:
        raise ToolError(
            f"{field} {value!r} không hợp lệ; nhận một trong: {', '.join(allowed)}"
        )
    return value


def require_int(value: Any, field: str, *, minimum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ToolError(f"{field} phải là số, nhận được {type(value).__name__}")
    value = int(value)
    if minimum is not None and value < minimum:
        raise ToolError(f"{field} phải lớn hơn hoặc bằng {minimum}, nhận được {value}")
    return value
