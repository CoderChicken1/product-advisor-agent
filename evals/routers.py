"""Cac router de do do chinh xac chon cong cu.

Nguyen tac: router LLM phai di DUNG DUONG MA AGENT THAT DI - cung
SYSTEM_PROMPT, cung schema tool, mot lan goi model, roi xem no goi
tool nao. Neu thay bang mot prompt phan loai rieng ("hay chon mot
trong bon nhan sau") thi con so do duoc khong noi gi ve agent that:
no do mot he thong khong ton tai.

He qua cua lua chon do: khi cau hoi thieu thong tin, prompt that bao
model HOI LAI thay vi goi tool. Luc do model khong goi tool nao va bi
tinh la "none". Day la mot nhap nhang CO THAT trong phep do, khong
phai bug - xem `no_tool_text` trong bao cao de doc lai tung ca.

Cache: moi cau tra loi duoc luu ra dia theo khoa (model, prompt
version, schema tool, cau hoi). Chay lai khong ton them tien, va hai
lan chay cung cho ra cung ket qua de doi chieu.
"""

from __future__ import annotations

import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from typing import Any

from app.agent.prompts import PROMPT_VERSION, SYSTEM_PROMPT
from app.agent.protocols import Message
from app.agent.routing import RuleBasedRouter
from app.core.dotenv import load_env

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "evals" / ".cache" / "router"

__all__ = ["RuleBasedRouter", "LLMRouter", "build_routers"]


def _fingerprint(*parts: str) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p.encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()[:16]


class LLMRouter:
    """Goi model MOT lan voi dung prompt va tool cua agent.

    Nhan ve ten tool model chon, hoac 'none' khi no khong goi tool nao.
    KHONG chay tool - phep do nay chi quan tam buoc chon, va khong chay
    tool thi moi cau ton dung mot lan goi.
    """

    def __init__(self, model: Any, tools: dict, *, name: str = "llm",
                 cache: bool = True, max_workers: int = 4) -> None:
        self.model = model
        self.name = name
        self.max_workers = max_workers
        self._schemas = [t.as_openai_schema() for t in tools.values()]
        self._tool_names = set(tools)
        self._lock = Lock()
        self.usage = {"input_tokens": 0, "output_tokens": 0, "calls": 0, "cached": 0}
        self.no_tool_text: dict[str, str] = {}
        self.extra_calls: dict[str, list[str]] = {}

        model_id = getattr(model, "model", type(model).__name__)
        self._cache_dir: Path | None = None
        if cache:
            schema_blob = json.dumps(self._schemas, ensure_ascii=False, sort_keys=True)
            key = _fingerprint(str(model_id), PROMPT_VERSION, SYSTEM_PROMPT, schema_blob)
            self._cache_dir = CACHE_DIR / key
            self._cache_dir.mkdir(parents=True, exist_ok=True)

    # ---------------- cache ----------------

    def _cached(self, question: str) -> dict | None:
        if self._cache_dir is None:
            return None
        path = self._cache_dir / f"{_fingerprint(question)}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None   # cache hong thi goi lai, khong lam hong ca lan chay

    def _store(self, question: str, record: dict) -> None:
        if self._cache_dir is None:
            return
        path = self._cache_dir / f"{_fingerprint(question)}.json"
        path.write_text(json.dumps({"question": question, **record},
                                   ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------------- goi model ----------------

    def _ask(self, question: str) -> dict:
        """Tra ve ban ghi cho mot cau. Dem token CHI cho lan goi that.

        Cong ca token cua ban cache vao nua thi con so chi phi se phong
        len moi lan chay lai - dung thu dang le cache phai tiet kiem.
        """
        hit = self._cached(question)
        if hit is not None:
            with self._lock:
                self.usage["cached"] += 1
            return hit

        completion = self.model.complete(
            [Message("system", SYSTEM_PROMPT), Message("user", question)],
            self._schemas,
        )
        message = completion.message
        record = {
            "tools": [c.name for c in message.tool_calls],
            "text": message.content,
            "model": completion.model,
            "input_tokens": completion.usage.input_tokens,
            "output_tokens": completion.usage.output_tokens,
        }
        with self._lock:
            self.usage["input_tokens"] += record["input_tokens"]
            self.usage["output_tokens"] += record["output_tokens"]
            self.usage["calls"] += 1
            self._store(question, record)
        return record

    def _label(self, question: str, record: dict) -> str:
        names = record.get("tools") or []
        if not names:
            # Khong goi tool: co the la tu choi dung (cau ngoai pham vi),
            # cung co the la hoi lai cho ro. Giu lai cau chu de doc lai.
            self.no_tool_text[question] = (record.get("text") or "").strip()
            return "none"
        if len(names) > 1:
            self.extra_calls[question] = names
        return names[0]

    def predict(self, question: str) -> str:
        return self._label(question, self._ask(question))

    def predict_many(self, questions: list[str]) -> list[str]:
        """Goi song song - 82 cau tuan tu thi cho rat lau.

        Giu so luong worker thap: muc tieu la do chon tool, khong phai
        do xem API chiu duoc bao nhieu lan goi mot luc.
        """
        if self.max_workers <= 1:
            records = [self._ask(q) for q in questions]
        else:
            with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
                records = list(pool.map(self._ask, questions))
        return [self._label(q, r) for q, r in zip(questions, records)]


def build_routers(names: list[str], tools: dict) -> dict:
    """Dung cac router duoc yeu cau.

    Router LLM chi duoc khoi tao khi thuc su duoc goi ten, nen chay
    `make routing` khong can API key van hoat dong nhu cu.
    """
    out: dict = {}
    for name in names:
        if name == "rule-based":
            out[name] = RuleBasedRouter()
            continue
        if name == "llm":
            from app.llm.anthropic_model import AnthropicChatModel, LLMUnavailable
            load_env(ROOT / ".env")
            try:
                model = AnthropicChatModel(
                    model=os.environ.get("LLM_MODEL", "claude-sonnet-5-5"),
                    fallback_models=[m.strip() for m in
                                     os.environ.get("LLM_FALLBACK_MODELS", "").split(",")
                                     if m.strip()],
                    base_url=os.environ.get("LLM_BASE_URL") or None,
                    temperature=0.0,
                )
            except LLMUnavailable as exc:
                raise SystemExit(
                    f"✗ {exc}\n"
                    f"  Thêm LLM_API_KEY vào {ROOT / '.env'} rồi chạy lại.\n"
                    f"  Chỉ chạy bộ luật: make routing"
                ) from exc
            out[name] = LLMRouter(model, tools, name=f"llm:{model.model}")
            continue
        raise SystemExit(f"✗ không biết router {name!r}; có: rule-based, llm")
    return out
