#!/usr/bin/env python3
"""Do do chinh xac chon cong cu (tool-selection accuracy).

    PYTHONPATH=src python3 -m evals.run_routing

Chi so nay quan trong vi chon sai cong cu thi retrieval tot den may
cung vo ich - agent se tra loi dung quy trinh nhung sai viec.

    PYTHONPATH=src python3 -m evals.run_routing --routers rule-based,llm

Bo luat la MOC SO SANH. So cung mot bang voi router LLM la cach duy
nhat biet model co thuc su hon mot bo luat viet trong nua tieng khong
- con so tran troi khong tra loi duoc cau do.

Router LLM di dung duong agent that di (cung prompt, cung schema tool)
va co cache ra dia, nen chay lai khong ton them tien.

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
from app.tools import default_toolset  # noqa: E402
from evals.routers import build_routers  # noqa: E402

DATASET = ROOT / "evals" / "dataset" / "eval_v1.jsonl"
REPORTS = ROOT / "evals" / "reports"
DATA = ROOT / "data" / "raw"
LABELS = ["search_products", "compare_specs", "search_manual", "none"]


def git_rev() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="routing")
    ap.add_argument("--routers", default="rule-based",
                    help="danh sach cach nhau dau phay: rule-based, llm")
    args = ap.parse_args()

    questions = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines()]
    names = [n.strip() for n in args.routers.split(",") if n.strip()]

    # Chi doc du lieu khi thuc su can - router LLM can schema tool that,
    # bo luat thi khong.
    tools = default_toolset(DATA) if any(n != "rule-based" for n in names) else {}
    routers = build_routers(names, tools)

    results, usage = {}, {}
    for name, router in routers.items():
        texts = [q["question"] for q in questions]
        got_all = (router.predict_many(texts) if hasattr(router, "predict_many")
                   else [router.predict(t) for t in texts])
        rows = [{"id": q["id"], "type": q["type"], "expected": q["expected_tool"],
                 "got": got, "ok": got == q["expected_tool"]}
                for q, got in zip(questions, got_all)]
        results[name] = rows
        if getattr(router, "usage", None):
            usage[name] = router.usage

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

    # Cac ca model khong goi tool nao: vua co the la tu choi dung, vua
    # co the la hoi lai cho ro. Prompt that CO bao model hoi lai khi
    # thieu thong tin, nen day la nhap nhang co that cua phep do, phai
    # doc bang mat chu khong duoc lam tron thanh mot con so.
    for name, router in routers.items():
        texts = getattr(router, "no_tool_text", {})
        if not texts:
            continue
        wrong_ids = {r["id"] for r in results[name] if not r["ok"] and r["got"] == "none"}
        if not wrong_ids:
            continue
        print(f"\n{name}: {len(wrong_ids)} câu model KHÔNG gọi tool nhưng đáng lẽ phải gọi")
        print("   (từ chối đúng hay hỏi lại cho rõ? đọc câu chữ rồi quyết)")
        for q in questions:
            if q["id"] not in wrong_ids:
                continue
            reply = texts.get(q["question"], "")
            print(f"    {q['id']}: {q['question'][:62]}")
            print(f"       model đáp: {reply[:80]}")

    for name, u in usage.items():
        print(f"\n{name}: {u['calls']} lần gọi thật, {u['cached']} lấy từ cache; "
              f"{u['input_tokens']:,} token vào / {u['output_tokens']:,} token ra")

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
        "routers": names,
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
                **({"usage": usage[name]} if name in usage else {}),
                **({"no_tool_text": {
                    q["id"]: routers[name].no_tool_text.get(q["question"], "")
                    for q in questions
                    if q["question"] in getattr(routers[name], "no_tool_text", {})
                }} if getattr(routers[name], "no_tool_text", None) else {}),
            } for name, rows in results.items()
        },
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n✓ Báo cáo: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
