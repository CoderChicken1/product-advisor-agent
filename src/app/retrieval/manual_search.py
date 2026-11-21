"""Tim trong tai lieu huong dan, co buoc thu hep truoc khi xep hang.

Van de do duoc tu baseline: BM25 lay dung MA LOI nhung sai TAI LIEU.
Vi du can `may-lanh-panasonic#err-p4` thi lay `may-lanh-casper#err-p4`.
Kho co 45 tai lieu gan giong nhau nen diem BM25 cua chung sat nhau.

Cach xu ly o day KHONG phai doi model, ma la thu hep khong gian tim
kiem truoc: doan nganh hang va thuong hieu tu chinh cau hoi bang tu
khoa (khong goi LLM), loc tai lieu con lai roi moi xep hang.

Re gan nhu bang khong, va go dung nhom loi lon nhat cua baseline.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.catalog import detect_brand, detect_category
from app.retrieval.chunking import Chunk, load_all_chunks
from app.retrieval.lexical import BM25Retriever, Doc


@dataclass
class Hit:
    chunk_id: str
    score_rank: int
    doc_title: str
    heading: str
    content: str

    def as_citation(self) -> dict:
        return {
            "chunk_id": self.chunk_id, "tai_lieu": self.doc_title,
            "muc": self.heading, "noi_dung": self.content,
        }


class ManualIndex:
    """Chi muc tai lieu huong dan.

    Hien xep hang bang BM25. Khi co Postgres + embedding, lop nay la
    cho duy nhat phai doi: tool va agent goi qua `search()` nen khong
    biet ben duoi dung gi.
    """

    def __init__(self, chunks: list[Chunk], brands: list[str] | None = None) -> None:
        self.chunks = chunks
        self.by_id = {c.chunk_id: c for c in chunks}
        self._bm25 = BM25Retriever([Doc(c.chunk_id, c.text) for c in chunks])
        self._sub: dict[tuple[str | None, str | None], BM25Retriever] = {}
        self.brands = brands or sorted({
            c.doc_slug.split("-")[-1] for c in chunks
        })

    @classmethod
    def from_dir(cls, manuals_dir: Path, brands: list[str] | None = None) -> ManualIndex:
        return cls(load_all_chunks(manuals_dir), brands)

    def _scoped(self, category: str | None, brand: str | None) -> BM25Retriever:
        """BM25 rieng cho tap tai lieu da loc.

        Phai tinh lai IDF tren tap con: IDF cua toan kho lam tu "E5"
        trong nhu hiem, nhung trong 8 tai lieu may lanh thi no co o
        hau het - trong so phai phan anh dieu do.
        """
        key = (category, brand)
        if key not in self._sub:
            subset = [c for c in self.chunks if self._keep(c, category, brand)]
            if not subset:
                subset = self.chunks
            self._sub[key] = BM25Retriever([Doc(c.chunk_id, c.text) for c in subset])
        return self._sub[key]

    @staticmethod
    def _keep(chunk: Chunk, category: str | None, brand: str | None) -> bool:
        slug = chunk.doc_slug
        if category and not slug.startswith(category + "-"):
            return False
        if brand:
            brand_slug = brand.lower().replace(" ", "-")
            if not slug.endswith("-" + brand_slug):
                return False
        return True

    def resolve_scope(self, query: str, category: str | None, brand: str | None,
                      auto_scope: bool = True) -> tuple[str | None, str | None]:
        """Pham vi THUC SU duoc dung.

        Tach rieng khoi `search` de ben goi bao cao lai dung pham vi.
        Neu tool tra ve "da tim toan kho" trong khi thuc te chi tim
        trong tai lieu Daikin, model se tin nham rang khong con tai
        lieu nao khac - mot kieu noi doi lang le voi chinh minh.
        """
        if not auto_scope:
            return category, brand
        return (category or detect_category(query),
                brand or detect_brand(query, self.brands))

    def search(self, query: str, k: int = 5, *, category: str | None = None,
               brand: str | None = None, auto_scope: bool = True) -> list[Hit]:
        """`auto_scope`: tu doan nganh hang/thuong hieu tu cau hoi.

        Goi tu agent thi nen truyen `category`/`brand` ro rang (model da
        biet nguoi dung hoi ve gi). `auto_scope` la duong lui khi khong
        co thong tin do.
        """
        category, brand = self.resolve_scope(query, category, brand, auto_scope)
        retriever = self._scoped(category, brand) if (category or brand) else self._bm25
        ranked = retriever.search(query, k=k)
        hits = []
        for rank, cid in enumerate(ranked, start=1):
            c = self.by_id[cid]
            hits.append(Hit(cid, rank, c.doc_title, c.heading, c.content))
        return hits
