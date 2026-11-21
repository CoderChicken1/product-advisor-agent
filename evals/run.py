#!/usr/bin/env python3
"""Chay eval, in bang so lieu, luu bao cao JSON.

    PYTHONPATH=src python3 -m evals.run                # chay tat ca retriever co san
    PYTHONPATH=src python3 -m evals.run --only bm25
    PYTHONPATH=src python3 -m evals.run --label baseline-lexical

Bao cao luu vao evals/reports/. File bao cao LA bang chung cho bang
baseline -> after trong README: khong co file, con so tren CV chi la
loi noi.
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from app.retrieval.chunking import load_all_chunks  # noqa: E402
from evals.metrics import (  # noqa: E402
    hit_at_k,
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank,
    summarize,
)
from evals.retrievers import NAMES, build  # noqa: E402

DATASET = ROOT / "evals" / "dataset" / "eval_v1.jsonl"
REPORTS = ROOT / "evals" / "reports"
KS = (1, 3, 5, 10)



def git_rev() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def evaluate(retriever, questions: list[dict]) -> dict:
    per_q, buckets = [], {}
    for q in questions:
        ranked = retriever.search(q["question"], k=max(KS))
        row = {
            "id": q["id"], "difficulty": q["difficulty"],
            "mrr": reciprocal_rank(ranked, q["gt_chunks"]),
            "top1": ranked[0] if ranked else None,
            "gt": q["gt_chunks"],
        }
        for k in KS:
            row[f"hit@{k}"] = hit_at_k(ranked, q["gt_chunks"], k)
            row[f"recall@{k}"] = recall_at_k(ranked, q["gt_chunks"], k)
        row["ndcg@10"] = ndcg_at_k(ranked, q["gt_chunks"], 10)
        per_q.append(row)
        buckets.setdefault(q["difficulty"], []).append(row)

    def agg(rows: list[dict]) -> dict:
        out = {f"hit@{k}": summarize([r[f"hit@{k}"] for r in rows]) for k in KS}
        out |= {f"recall@{k}": summarize([r[f"recall@{k}"] for r in rows]) for k in KS}
        out["mrr"] = summarize([r["mrr"] for r in rows])
        out["ndcg@10"] = summarize([r["ndcg@10"] for r in rows])
        out["n"] = len(rows)
        return out

    return {
        "overall": agg(per_q),
        "by_difficulty": {d: agg(rows) for d, rows in sorted(buckets.items())},
        "per_question": per_q,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="chi chay mot retriever")
    ap.add_argument("--label", default="", help="nhan cho bao cao, vd baseline-lexical")
    args = ap.parse_args()

    if not DATASET.exists():
        raise SystemExit(f"Chua co eval set. Chay: python3 scripts/build_evalset.py")

    questions = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines()]
    manual_qs = [q for q in questions if q["type"] == "manual"]

    chunks = load_all_chunks(ROOT / "data" / "raw" / "manuals")
    docs = chunks

    names = [args.only] if args.only else list(NAMES)
    results = {}
    for name in names:
        if name not in NAMES:
            raise SystemExit(f"Khong co retriever '{name}'. Co: {', '.join(NAMES)}")
        results[name] = evaluate(build(name, chunks), manual_qs)

    # ---- in bang ----
    print(f"\nEval set: {len(questions)} câu ({len(manual_qs)} câu truy hồi tài liệu)")
    print(f"Kho tài liệu: {len(docs)} chunk\n")

    head = f"{'retriever':<16}{'hit@1':>9}{'hit@3':>9}{'hit@5':>9}{'MRR':>9}{'nDCG@10':>10}"
    print(head)
    print("─" * len(head))
    for name, res in results.items():
        o = res["overall"]
        print(f"{name:<16}{o['hit@1']:>9.3f}{o['hit@3']:>9.3f}{o['hit@5']:>9.3f}"
              f"{o['mrr']:>9.3f}{o['ndcg@10']:>10.3f}")

    print("\nTách theo độ khó (hit@5):")
    diffs = sorted({d for res in results.values() for d in res["by_difficulty"]})
    print(f"{'retriever':<16}" + "".join(f"{d:>12}" for d in diffs))
    print("─" * (16 + 12 * len(diffs)))
    for name, res in results.items():
        cells = ""
        for d in diffs:
            b = res["by_difficulty"].get(d)
            cells += f"{b['hit@5']:>12.3f}" if b else f"{'—':>12}"
        print(f"{name:<16}{cells}")
    for d in diffs:
        any_res = next(iter(results.values()))
        if d in any_res["by_difficulty"]:
            print(f"    {d}: {any_res['by_difficulty'][d]['n']} câu")

    # ---- cau sai cua retriever TOT NHAT (theo MRR) ----
    best_name = max(results, key=lambda n: results[n]["overall"]["mrr"])
    best = results[best_name]
    misses = [r for r in best["per_question"] if r["hit@5"] == 0.0]
    near = [r for r in best["per_question"] if r["hit@5"] > 0 and r["hit@1"] == 0.0]
    print(f"\nPhân tích lỗi của retriever tốt nhất: {best_name}")
    if near:
        print(f"  {len(near)} câu đúng trong top-5 nhưng sai vị trí 1 "
              f"(rerank sửa được nhóm này)")
    if misses:
        print(f"  {len(misses)}/{len(manual_qs)} câu KHÔNG lấy được đáp án trong top-5:")
        for r in misses[:8]:
            q = next(x for x in manual_qs if x["id"] == r["id"])
            print(f"    {r['id']} [{r['difficulty']}] {q['question'][:62]}")
            print(f"           cần: {r['gt'][0]}")
            print(f"           lấy: {r['top1']}")
    for r in near[:6]:
        q = next(x for x in manual_qs if x["id"] == r["id"])
        print(f"    ~ {r['id']} [{r['difficulty']}] {q['question'][:58]}")
        print(f"           cần: {r['gt'][0]}")
        print(f"           lấy: {r['top1']}  (MRR {r['mrr']:.2f})")

    # ---- luu bao cao ----
    REPORTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    label = args.label or "-".join(names)
    out = REPORTS / f"{stamp}_{label}.json"
    out.write_text(json.dumps({
        "label": label,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "git_rev": git_rev(),
        "python": platform.python_version(),
        "dataset": DATASET.name,
        "n_questions_total": len(questions),
        "n_questions_manual": len(manual_qs),
        "n_chunks": len(docs),
        "results": {n: {"overall": r["overall"], "by_difficulty": r["by_difficulty"],
                        "per_question": r["per_question"]} for n, r in results.items()},
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n✓ Báo cáo: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
