"""Chunk tai lieu huong dan.

Chien luoc chunk KHONG dong nhat - chia theo cau truc tai lieu:

- Moi dong trong bang ma loi la MOT chunk rieng. Mot ma loi la mot su
  kien doc lap; gop ca bang vao mot chunk thi truy van "loi E5" se keo
  ve ca 4 ma loi, lam loang context va ha precision.
- Moi dong lich bao duong cung vay.
- Doan van thuong gop theo section (##).

Moi chunk mang theo tieu de tai lieu + heading section lam tien to, vi
embedding cua mot dong bang don le ("| E5 | Qua dong may nen | ...")
gan nhu khong mang ngu canh gi.

Day la production code, eval dung lai chinh ham nay - khong duoc co hai
duong chunk khac nhau giua eval va runtime.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Chunk:
    chunk_id: str
    doc_slug: str
    doc_title: str
    heading: str
    content: str
    kind: str  # section | error_row | maint_row
    metadata: dict = field(default_factory=dict)

    @property
    def text(self) -> str:
        """Van ban dem di embed: co tien to ngu canh."""
        return f"{self.doc_title} — {self.heading}\n{self.content}"


_HEADING = re.compile(r"^##\s+(.*)$")
_TABLE_ROW = re.compile(r"^\|(.+)\|$")


def _cells(line: str) -> list[str]:
    return [c.strip().strip("`") for c in line.strip().strip("|").split("|")]


def _is_separator(line: str) -> bool:
    return bool(re.fullmatch(r"\|[\s|:-]+\|", line.strip()))


def parse_manual(path: Path) -> list[Chunk]:
    """Doc mot file manual .md -> danh sach chunk."""
    lines = path.read_text(encoding="utf-8").splitlines()
    slug = path.stem

    doc_title = next((ln[2:].strip() for ln in lines if ln.startswith("# ")), slug)

    chunks: list[Chunk] = []
    heading = "Mở đầu"
    section_idx = 0
    buffer: list[str] = []
    table_header: list[str] | None = None

    def flush_section() -> None:
        nonlocal buffer
        body = "\n".join(buffer).strip()
        if body:
            chunks.append(Chunk(
                chunk_id=f"{slug}#s{section_idx}",
                doc_slug=slug, doc_title=doc_title, heading=heading,
                content=body, kind="section",
            ))
        buffer = []

    for line in lines:
        if line.startswith("# "):
            continue
        m = _HEADING.match(line)
        if m:
            flush_section()
            table_header = None
            section_idx += 1
            heading = m.group(1).strip()
            continue

        if _TABLE_ROW.match(line):
            if _is_separator(line):
                continue
            cells = _cells(line)
            if table_header is None:
                table_header = cells
                continue
            # Dong du lieu cua bang -> chunk rieng
            is_error = "lỗi" in table_header[0].lower()
            kind = "error_row" if is_error else "maint_row"
            key = cells[0]
            content = " · ".join(
                f"{h}: {c}" for h, c in zip(table_header, cells) if c
            )
            chunks.append(Chunk(
                chunk_id=f"{slug}#{'err' if is_error else 'mnt'}-{_slug_key(key)}",
                doc_slug=slug, doc_title=doc_title, heading=heading,
                content=content, kind=kind,
                metadata={"key": key} | ({"error_code": key} if is_error else {}),
            ))
            continue

        table_header = None
        buffer.append(line)

    flush_section()
    return chunks


def _slug_key(key: str) -> str:
    """Bo dau tieng Viet.

    NFD khong phan ra duoc 'đ' (U+0111) vi day la mot CHU CAI rieng,
    khong phai 'd' + dau. Phai map tay, neu khong 'sạc đầy' ra 'sac-ay'.
    """
    import unicodedata
    key = key.replace("đ", "d").replace("Đ", "D")
    norm = unicodedata.normalize("NFD", key)
    ascii_key = "".join(c for c in norm if unicodedata.category(c) != "Mn")
    out = re.sub(r"[^A-Za-z0-9]+", "-", ascii_key).strip("-").lower()
    return out or "x"


def load_all_chunks(manuals_dir: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(manuals_dir.glob("*.md")):
        chunks.extend(parse_manual(path))
    return chunks
