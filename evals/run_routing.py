#!/usr/bin/env python3
"""Do do chinh xac chon cong cu (tool-selection accuracy).

    PYTHONPATH=src python3 -m evals.run_routing

Chi so nay quan trong vi chon sai cong cu thi retrieval tot den may
cung vo ich - agent se tra loi dung quy trinh nhung sai viec.

Hien chay bo luat (khong LLM). Khi co API key, them router dung model
vao `ROUTERS` va so cung mot bang - do la cach duy nhat biet LLM co
thuc su hon mot bo luat don gian khong.

In ca ma tran nham lan, khong chi mot con so: chon nham
search_products thanh search_manual va khong chiu tu choi cau ngoai
pham vi la hai loi rat khac nhau ve hau qua.
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from app.agent.prompts import PROMPT_VERSION  # noqa: E402
from app.agent.routing import RuleBasedRouter  # noqa: E402

DATASET = ROOT / "evals" / "dataset" / "eval_v1.jsonl"
REPORTS = ROOT / "evals" / "reports"
LABELS = ["search_products", "compare_specs", "search_manual", "none"]

ROUTERS = {"rule-based": RuleBasedRouter}


def git_rev() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="routing")
    args = ap.parse_args()

    questions = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines()]

    results = {}
    for name, cls in ROUTERS.items():
        router = cls()
        rows = []
        for q in questions:
            got = router.predict(q["question"])
            rows.append({"id": q["id"], "type": q["type"],
                         "expected": q["expected_tool"], "got": got,
                         "ok": got == q["expected_tool"]})
        results[name] = rows

    print(f"\nTool-selection accuracy — {len(questions)} câu\n")
    head = f"{'router':<14}{'tổng':>8}" + "".join(f"{t[:14]:>16}" for t in
                                                  ["search_products", "compare_specs",
                                                   "search_manual", "none"])
    print(head)
    print("─" * len(head))
    for name, rows in results.items():
        overall = sum(r["ok"] for r in rows) / len(rows)
        cells = ""
        for label in LABELS:
            sub = [r for r in rows if r["expected"] == label]
            cells += f"{(sum(r['ok'] for r in sub) / len(sub)):>16.3f}" if sub else f"{'—':>16}"
        print(f"{name:<14}{overall:>8.3f}{cells}")

    for label in LABELS:
        n = sum(1 for q in questions if q["expected_tool"] == label)
        print(f"    {label}: {n} câu")

    for name, rows in results.items():
        wrong = [r for r in rows if not r["ok"]]
        print(f"\n{name}: {len(wrong)}/{len(rows)} câu chọn sai")
        confusion: Counter = Counter((r["expected"], r["got"]) for r in wrong)
        for (exp, got), count in confusion.most_common():
            print(f"    cần {exp:<16} → chọn {got:<16} ({count} câu)")
        by_q = defaultdict(list)
        for r in wrong:
            by_q[(r["expected"], r["got"])].append(r["id"])
        for (exp, got), ids in list(by_q.items())[:4]:
            sample = next(q for q in questions if q["id"] == ids[0])
            print(f"      ví dụ {ids[0]}: {sample['question'][:60]}")
            print(f"              cần {exp}, chọn {got}")

    REPORTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out = REPORTS / f"{stamp}_{args.label}.json"
    out.write_text(json.dumps({
        "label": args.label,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "git_rev": git_rev(),
        "python": platform.python_version(),
        "prompt_version": PROMPT_VERSION,
        "metric": "tool_selection_accuracy",
        "n_questions": len(questions),
        "results": {
            name: {
                "overall": sum(r["ok"] for r in rows) / len(rows),
                "by_expected": {
                    label: (sum(r["ok"] for r in rows if r["expected"] == label)
                            / max(1, sum(1 for r in rows if r["expected"] == label)))
                    for label in LABELS
                },
                "per_question": rows,
            } for name, rows in results.items()
        },
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n✓ Báo cáo: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
