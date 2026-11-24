#!/usr/bin/env python3
"""Chay thu agent tu dong lenh.

    .venv/bin/python scripts/chat.py "máy lạnh Daikin báo E5 là gì?"
    .venv/bin/python scripts/chat.py            # che do hoi thoai
    .venv/bin/python scripts/chat.py --fake "..."   # khong can API key

Che do --fake dung model kich ban san: kiem tra duoc toan bo duong di
(tool, citation, graph) ma khong ton mot dong nao. Huu ich khi muon
chac loi khong nam o phia minh truoc khi do loi cho API.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from app.agent.graph import AgentGraph  # noqa: E402
from app.agent.protocols import Message  # noqa: E402
from app.agent.stub import ScriptedChatModel, say, tool_call  # noqa: E402
from app.tools import default_toolset  # noqa: E402

DATA = ROOT / "data" / "raw"


def load_env(path: Path) -> None:
    """Doc .env don gian - khong them phu thuoc chi de lam viec nay."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


def build_model(fake: bool):
    if fake:
        return ScriptedChatModel([
            tool_call("search_manual", {"query": "máy lạnh Daikin lỗi E5",
                                        "category": "may-lanh", "brand": "Daikin"}),
            say("Mã E5 trên máy lạnh Daikin là lỗi quá dòng máy nén. "
                "Anh/chị kiểm tra điện áp nguồn, phải nằm trong khoảng "
                "198V - 242V. (nguồn: may-lanh-daikin#err-e5)"),
        ])
    from app.llm.anthropic_model import AnthropicChatModel, LLMUnavailable
    try:
        return AnthropicChatModel(
            model=os.environ.get("LLM_MODEL", "claude-sonnet-5-5"),
            fallback_models=[m.strip() for m in
                             os.environ.get("LLM_FALLBACK_MODELS", "").split(",")
                             if m.strip()],
            base_url=os.environ.get("LLM_BASE_URL") or None,
            max_retries=int(os.environ.get("LLM_MAX_RETRIES", 3)),
            total_timeout=float(os.environ.get("LLM_TOTAL_TIMEOUT", 90)),
        )
    except LLMUnavailable as exc:
        raise SystemExit(
            f"✗ {exc}\n"
            f"  Thêm LLM_API_KEY vào {ROOT / '.env'}, hoặc chạy với --fake "
            f"để thử đường đi mà không cần key."
        )


def show(out: dict) -> None:
    print(f"\n  {out['answer']}\n")
    if out.get("tools_called"):
        print(f"  công cụ đã dùng : {', '.join(out['tools_called'])}")
    if out.get("citations"):
        print(f"  nguồn           : {', '.join(dict.fromkeys(out['citations']))}")
    print(f"  số bước / dừng  : {out.get('steps')} / {out.get('stopped_because')}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="*", help="câu hỏi; bỏ trống để vào chế độ hội thoại")
    ap.add_argument("--fake", action="store_true", help="dùng model giả lập, không cần API key")
    ap.add_argument("--thread", default="cli", help="thread_id để giữ lịch sử")
    args = ap.parse_args()

    load_env(ROOT / ".env")
    if not (DATA / "products.csv").exists():
        raise SystemExit("✗ Chưa có dữ liệu. Chạy: make data")

    tools = default_toolset(DATA)
    graph = AgentGraph(model=build_model(args.fake), tools=tools)

    if args.question:
        show(graph.invoke(" ".join(args.question), thread_id=args.thread))
        return

    print("Gõ câu hỏi, Ctrl-D để thoát.\n")
    history: list[Message] = []
    while True:
        try:
            question = input("bạn> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not question:
            continue
        out = graph.invoke(question, thread_id=args.thread, history=history)
        show(out)


if __name__ == "__main__":
    main()
