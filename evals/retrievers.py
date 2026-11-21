"""Cac retriever de so sanh.

Baseline-0 la BM25 thuan Python - chay duoc ngay, khong can Postgres
hay model embedding. Muc dich: co mot con so TRUOC khi lam bat ky toi
uu nao. Khong co baseline thi "cai thien 30%" la cau noi suong.

Cac retriever sau (vector, hybrid, rerank) cam vao cung giao dien
`search(query, k) -> list[chunk_id]`, nen bang so lieu so sanh duoc
theo tung cot.

Ghi chu ve tieng Viet: tach tu bang khoang trang cho ra AM TIET chu
khong phai TU ("máy giặt" -> "máy", "giặt"). Nen co them bigram am
tiet, neu khong "máy giặt" va "máy lạnh" trong nhu nhau mot nua.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def tokenize(text: str, bigrams: bool = True) -> list[str]:
    text = unicodedata.normalize("NFC", text.lower())
    text = _PUNCT.sub(" ", text)
    units = [t for t in text.split() if t]
    if not bigrams:
        return units
    return units + [f"{a}_{b}" for a, b in zip(units, units[1:])]


@dataclass
class Doc:
    doc_id: str
    text: str


class BM25Retriever:
    """Okapi BM25. k1/b dung mac dinh pho bien, khong tune theo eval set.

    Tune sieu tham so tren chinh tap danh gia la tu lua: diem len nhung
    chi vi thuoc bai, khong phai vi tim kiem tot hon.
    """

    name = "bm25"

    def __init__(self, docs: list[Doc], k1: float = 1.5, b: float = 0.75,
                 bigrams: bool = True) -> None:
        self.k1, self.b, self.bigrams = k1, b, bigrams
        self.doc_ids = [d.doc_id for d in docs]
        self.tokens = [tokenize(d.text, bigrams) for d in docs]
        self.lengths = [len(t) for t in self.tokens]
        self.avg_len = sum(self.lengths) / len(self.lengths) if self.lengths else 0.0
        self.tf = [Counter(t) for t in self.tokens]

        df: Counter[str] = Counter()
        for toks in self.tokens:
            df.update(set(toks))
        n = len(docs)
        self.idf = {
            term: math.log(1 + (n - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def search(self, query: str, k: int = 10) -> list[str]:
        q_terms = tokenize(query, self.bigrams)
        scores: list[tuple[float, int]] = []
        for i, tf in enumerate(self.tf):
            score = 0.0
            dl = self.lengths[i]
            for term in q_terms:
                freq = tf.get(term)
                if not freq:
                    continue
                denom = freq + self.k1 * (1 - self.b + self.b * dl / self.avg_len)
                score += self.idf.get(term, 0.0) * freq * (self.k1 + 1) / denom
            if score > 0:
                scores.append((score, i))
        scores.sort(key=lambda x: (-x[0], x[1]))
        return [self.doc_ids[i] for _, i in scores[:k]]


class BM25NoBigram(BM25Retriever):
    """BM25 chi dung am tiet don - de do xem bigram giup duoc bao nhieu."""

    name = "bm25-unigram"

    def __init__(self, docs: list[Doc]) -> None:
        super().__init__(docs, bigrams=False)
