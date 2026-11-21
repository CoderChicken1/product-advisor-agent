"""Cac retriever dem so sanh trong eval.

Ban cai dat that nam o src/app/retrieval/. File nay chi boc lai de eval
goi, de khong co hai duong code khac nhau giua eval va runtime.
"""

from pathlib import Path

from app.catalog import InMemoryCatalog
from app.retrieval.chunking import Chunk
from app.retrieval.lexical import BM25NoBigram, BM25Retriever, Doc, tokenize
from app.retrieval.manual_search import ManualIndex

__all__ = ["BM25Retriever", "BM25NoBigram", "Doc", "tokenize", "build"]

_ROOT = Path(__file__).resolve().parent.parent


def _brands() -> list[str]:
    cat = InMemoryCatalog.from_csv(_ROOT / "data" / "raw" / "products.csv")
    return cat.brands()


class ScopedBM25:
    """BM25 + thu hep theo nganh hang/thuong hieu doan tu cau hoi."""

    name = "bm25+scope"

    def __init__(self, chunks: list[Chunk]) -> None:
        self._index = ManualIndex(chunks, brands=_brands())

    def search(self, query: str, k: int = 10) -> list[str]:
        return [h.chunk_id for h in self._index.search(query, k=k, auto_scope=True)]


def build(name: str, chunks: list[Chunk]):
    docs = [Doc(c.chunk_id, c.text) for c in chunks]
    if name == "bm25":
        return BM25Retriever(docs)
    if name == "bm25-unigram":
        return BM25NoBigram(docs)
    if name == "bm25+scope":
        return ScopedBM25(chunks)
    raise KeyError(name)


NAMES = ["bm25-unigram", "bm25", "bm25+scope"]
