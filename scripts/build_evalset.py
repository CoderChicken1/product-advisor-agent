#!/usr/bin/env python3
"""Dung eval set tu cau hoi viet tay + du lieu that.

Viec quan trong nhat o day la KIEM TRA, khong phai sinh file:

- moi chunk_id lam ground truth phai ton tai that trong output cua
  chunker. Neu khong, cau hoi do khong bao gio dung duoc -> diem bi keo
  xuong vi loi cua eval set chu khong phai loi cua retrieval.
- moi bo loc san pham phai ra it nhat 1 SKU va khong qua rong. Loc ra
  0 SKU thi cau hoi vo nghia; loc ra 200/400 SKU thi gan nhu doan bua
  cung dung -> khong do duoc gi.

Chay:  PYTHONPATH=src python3 scripts/build_evalset.py
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from app.retrieval.chunking import load_all_chunks  # noqa: E402

def slugify(text: str) -> str:
    """Giong ham slug trong gen_manuals.py - phai khop, neu khong id lech."""
    import unicodedata
    text = text.replace("đ", "d").replace("Đ", "D")
    norm = unicodedata.normalize("NFD", text)
    ascii_text = "".join(c for c in norm if unicodedata.category(c) != "Mn")
    out = "".join(c if c.isalnum() else "-" for c in ascii_text.lower())
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-")

from evals.questions import (  # noqa: E402
    COMPARE_QUESTIONS,
    MANUAL_QUESTIONS,
    OUT_OF_SCOPE_QUESTIONS,
    PRODUCT_QUESTIONS,
)

OUT = ROOT / "evals" / "dataset" / "eval_v1.jsonl"
MAX_SHARE = 0.25  # bo loc khong duoc tra ve qua 25% catalog cua nganh hang


def match_spec(specs: dict, rules: dict) -> bool:
    for field, rule in rules.items():
        if field not in specs:
            return False
        value = specs[field]
        for op, want in rule.items():
            if op == "eq" and value != want:
                return False
            if op == "gte" and not (isinstance(value, (int, float)) and value >= want):
                return False
            if op == "lte" and not (isinstance(value, (int, float)) and value <= want):
                return False
            if op == "contains" and want.lower() not in str(value).lower():
                return False
    return True


def apply_filters(rows: list[dict], flt: dict) -> list[str]:
    out = []
    for r in rows:
        if flt.get("category") and r["category"] != flt["category"]:
            continue
        if flt.get("brand") and r["brand"] != flt["brand"]:
            continue
        price = int(r["price"])
        if flt.get("price_max") and price > flt["price_max"]:
            continue
        if flt.get("price_min") and price < flt["price_min"]:
            continue
        if flt.get("spec") and not match_spec(json.loads(r["specs"]), flt["spec"]):
            continue
        out.append(r["sku"])
    return sorted(out)


def main() -> None:
    chunks = load_all_chunks(ROOT / "data" / "raw" / "manuals")
    valid_ids = {c.chunk_id for c in chunks}
    rows = list(csv.DictReader((ROOT / "data" / "raw" / "products.csv").open(encoding="utf-8")))
    per_cat: dict[str, int] = {}
    for r in rows:
        per_cat[r["category"]] = per_cat.get(r["category"], 0) + 1

    records: list[dict] = []
    errors: list[str] = []
    warnings: list[str] = []
    n = 0

    # ---- cau hoi tai lieu ----
    # Dung chunk_id tu (nganh hang, thuong hieu, chunk) thay vi viet tay.
    by_doc_kind: dict[tuple[str, str], str] = {}
    for c in chunks:
        if c.kind == "error_row":
            by_doc_kind[(c.doc_slug, "err:" + c.metadata["error_code"])] = c.chunk_id
        elif c.kind == "maint_row":
            by_doc_kind[(c.doc_slug, "mnt:" + c.metadata["key"])] = c.chunk_id

    for question, target, difficulty in MANUAL_QUESTIONS:
        n += 1
        cat, brand, spec = target
        doc_slug = f"{cat}-{slugify(brand)}"
        if spec.startswith(("err:", "mnt:")):
            chunk_id = by_doc_kind.get((doc_slug, spec))
            if chunk_id is None:
                errors.append(
                    f"q{n:03d} tai lieu {doc_slug} khong co {spec}  ({question[:45]}…)")
                chunk_id = f"{doc_slug}#MISSING"
        else:
            chunk_id = f"{doc_slug}#{spec}"
        gt = [chunk_id]
        missing = [g for g in gt if g not in valid_ids]
        if missing and "#MISSING" not in missing[0]:
            errors.append(f"q{n:03d} ground truth khong ton tai: {missing}  ({question[:45]}…)")
        records.append({
            "id": f"q{n:03d}", "question": question, "type": "manual",
            "difficulty": difficulty, "expected_tool": "search_manual",
            "gt_chunks": gt, "gt_skus": [],
        })

    # ---- truy van san pham ----
    for question, flt in PRODUCT_QUESTIONS:
        n += 1
        skus = apply_filters(rows, flt)
        cat = flt.get("category")
        total = per_cat.get(cat, len(rows))
        if not skus:
            errors.append(f"q{n:03d} bo loc khong ra SKU nao: {question[:50]}…")
        elif len(skus) > total * MAX_SHARE:
            warnings.append(
                f"q{n:03d} bo loc qua rong: {len(skus)}/{total} SKU "
                f"({len(skus)/total:.0%} nganh hang) — {question[:45]}…"
            )
        records.append({
            "id": f"q{n:03d}", "question": question, "type": "product",
            "difficulty": "filter", "expected_tool": "search_products",
            "gt_chunks": [], "gt_skus": skus, "filters": flt,
        })

    # ---- so sanh ----
    for question in COMPARE_QUESTIONS:
        n += 1
        records.append({
            "id": f"q{n:03d}", "question": question, "type": "compare",
            "difficulty": "filter", "expected_tool": "compare_specs",
            "gt_chunks": [], "gt_skus": [],
        })

    # ---- ngoai pham vi ----
    for question in OUT_OF_SCOPE_QUESTIONS:
        n += 1
        records.append({
            "id": f"q{n:03d}", "question": question, "type": "out_of_scope",
            "difficulty": "refusal", "expected_tool": "none",
            "gt_chunks": [], "gt_skus": [],
        })

    seen: dict[str, str] = {}
    for rec in records:
        key = rec["question"].strip().lower()
        if key in seen:
            errors.append(f"{rec['id']} trung cau hoi voi {seen[key]}")
        seen[key] = rec["id"]

    for warn in warnings:
        print(f"  ⚠ {warn}")
    if errors:
        print("\n✗ Eval set KHONG hop le:")
        for e in errors:
            print(f"    {e}")
        raise SystemExit(1)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    by_type: dict[str, int] = {}
    by_diff: dict[str, int] = {}
    for rec in records:
        by_type[rec["type"]] = by_type.get(rec["type"], 0) + 1
        by_diff[rec["difficulty"]] = by_diff.get(rec["difficulty"], 0) + 1

    print(f"\n✓ {OUT.relative_to(ROOT)} — {len(records)} câu hỏi")
    print("    theo loại:   " + ", ".join(f"{k}={v}" for k, v in sorted(by_type.items())))
    print("    theo độ khó: " + ", ".join(f"{k}={v}" for k, v in sorted(by_diff.items())))
    print(f"    {len(valid_ids)} chunk khả dụng, "
          f"{len({g for r in records for g in r['gt_chunks']})} chunk được dùng làm ground truth")
    if warnings:
        print(f"    {len(warnings)} cảnh báo bộ lọc rộng (xem ở trên)")


if __name__ == "__main__":
    main()
