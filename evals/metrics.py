"""Metric cho retrieval va truy van san pham.

Khong dung LLM-as-judge o tang nay. Nhung cau hoi nay co dap an xac
dinh (dung chunk nao, dung SKU nao), nen do truc tiep duoc - re hon,
nhanh hon, va khong dao dong giua cac lan chay.

LLM judge de danh cho tang tren: cau tra loi cuoi cung co bam nguon
khong, co bia khong. Do la viec cua sp-09.
"""

from __future__ import annotations

import math


def hit_at_k(ranked: list[str], gt: list[str], k: int) -> float:
    """1.0 neu co BAT KY ground truth nao nam trong top-k.

    Dung "bat ky" vi mot so cau hoi co nhieu doan tra loi dung nhu nhau
    (phan lien he ho tro giong het nhau o ca 6 tai lieu).
    """
    return 1.0 if set(ranked[:k]) & set(gt) else 0.0


def recall_at_k(ranked: list[str], gt: list[str], k: int) -> float:
    """Ty le ground truth lay duoc trong top-k."""
    if not gt:
        return 0.0
    return len(set(ranked[:k]) & set(gt)) / len(gt)


def reciprocal_rank(ranked: list[str], gt: list[str]) -> float:
    """1/thu hang cua ket qua dung dau tien. 0 neu khong co."""
    gts = set(gt)
    for i, doc in enumerate(ranked, start=1):
        if doc in gts:
            return 1.0 / i
    return 0.0


def ndcg_at_k(ranked: list[str], gt: list[str], k: int) -> float:
    """nDCG nhi phan: moi ground truth co diem lien quan = 1."""
    if not gt:
        return 0.0
    gts = set(gt)
    dcg = sum(1.0 / math.log2(i + 1) for i, d in enumerate(ranked[:k], start=1) if d in gts)
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(gts), k) + 1))
    return dcg / ideal if ideal else 0.0


def set_prf(predicted: list[str], gt: list[str]) -> tuple[float, float, float]:
    """Precision / recall / F1 cho truy van san pham.

    Truy van co dieu kien KHONG phai bai toan xep hang: tra ve thieu
    san pham hay thua san pham khong thoa dieu kien deu la sai. Nen do
    bang tap hop, khong do bang recall@k.
    """
    p_set, g_set = set(predicted), set(gt)
    if not p_set and not g_set:
        return 1.0, 1.0, 1.0
    tp = len(p_set & g_set)
    precision = tp / len(p_set) if p_set else 0.0
    recall = tp / len(g_set) if g_set else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return precision, recall, f1


def summarize(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0
