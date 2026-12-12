"""Phase 1 evals: real fetch (if creds) + mocked error case."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.schemas import SearchResult, Posting
from src.tools.adzuna import search_jobs, AdzunaError


def run():
    results = []

    # Case 1: real fetch (skipped if no creds)
    has_creds = bool(os.getenv("ADZUNA_APP_ID")) and bool(os.getenv("ADZUNA_APP_KEY"))
    if has_creds:
        try:
            r = search_jobs("data analyst", "Bangalore", country="in", page=1)
            ok = len(r.postings) > 0 and all(p.title and p.company and p.location for p in r.postings[:5])
            results.append({
                "id": "P1-real-fetch",
                "what_it_checks": "Real Adzuna fetch returns non-empty postings with key fields",
                "input": "what='data analyst', where='Bangalore', country='in'",
                "expected": "non-empty list; first items have title/company/location",
                "actual": f"total_available={r.total_available}, fetched={len(r.postings)}, first={r.postings[0].model_dump() if r.postings else None}",
                "pass": ok,
            })
        except Exception as e:
            results.append({
                "id": "P1-real-fetch",
                "what_it_checks": "Real Adzuna fetch returns non-empty postings with key fields",
                "input": "what='data analyst', where='Bangalore', country='in'",
                "expected": "non-empty list; first items have title/company/location",
                "actual": f"ERROR {type(e).__name__}: {e}",
                "pass": False,
            })
    else:
        results.append({
            "id": "P1-real-fetch",
            "what_it_checks": "Real Adzuna fetch returns non-empty postings with key fields",
            "input": "what='data analyst', where='Bangalore', country='in'",
            "expected": "non-empty list; first items have title/company/location",
            "actual": "SKIPPED (no ADZUNA_APP_ID/ADZUNA_APP_KEY in environment)",
            "pass": None,
        })

    # Case 2: missing creds -> clear error, no crash
    with patch("src.tools.adzuna.ADZUNA_APP_ID", ""), patch("src.tools.adzuna.ADZUNA_APP_KEY", ""):
        try:
            search_jobs("data analyst", "Bangalore")
            results.append({
                "id": "P1-missing-creds",
                "what_it_checks": "Wrong/missing API key gives clear error, no crash",
                "input": "empty ADZUNA_APP_ID/KEY",
                "expected": "AdzunaError with clear message",
                "actual": "NO ERROR RAISED",
                "pass": False,
            })
        except AdzunaError as e:
            msg = str(e)
            ok = "Missing Adzuna credentials" in msg
            results.append({
                "id": "P1-missing-creds",
                "what_it_checks": "Wrong/missing API key gives clear error, no crash",
                "input": "empty ADZUNA_APP_ID/KEY",
                "expected": "AdzunaError mentioning missing credentials",
                "actual": msg,
                "pass": ok,
            })
        except Exception as e:
            results.append({
                "id": "P1-missing-creds",
                "what_it_checks": "Wrong/missing API key gives clear error, no crash",
                "input": "empty ADZUNA_APP_ID/KEY",
                "expected": "AdzunaError mentioning missing credentials",
                "actual": f"UNEXPECTED {type(e).__name__}: {e}",
                "pass": False,
            })

    # print table
    header = f"{'ID':<18} {'PASS':<6} {'Expected':<45} {'Actual'}"
    print(header)
    print("-" * 140)
    for r in results:
        p = {True: "PASS", False: "FAIL", None: "SKIP"}[r["pass"]]
        actual = r["actual"].replace("\n", " ")[:120]
        print(f"{r['id']:<18} {p:<6} {r['expected'][:44]:<45} {actual}")

    out_dir = Path(__file__).resolve().parents[1] / "evals" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "phase1.md"
    lines = ["# Phase 1 Eval Results", "", f"Date: 2026-12-12", "", "| ID | What it checks | Input | Expected | Actual | PASS/FAIL |", "|---|---|---|---|---|---|"]
    for r in results:
        p = {True: "PASS", False: "FAIL", None: "SKIP"}[r["pass"]]
        actual = str(r["actual"]).replace("\n", " ").replace("|", "/")[:200]
        lines.append(f"| {r['id']} | {r['what_it_checks']} | {r['input']} | {r['expected']} | {actual} | {p} |")
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved: {out}")
    return 0 if all(r["pass"] is not False for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(run())
