"""Phase 3 evals: tool calling args (live LLM) + dedupe (fixed)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from src.nodes.search import SEARCH_SYSTEM, collect_and_dedupe
from src.tools.adzuna import search_jobs_tool
from src.config import GEMINI_MODEL, GOOGLE_API_KEY


def run_tool_call_case():
    """Live LLM decides tool args; we don't execute the tool."""
    from langchain_google_genai import ChatGoogleGenerativeAI

    llm = ChatGoogleGenerativeAI(model=GEMINI_MODEL, google_api_key=GOOGLE_API_KEY or None, temperature=0)
    llm_with_tools = llm.bind_tools([search_jobs_tool])
    req = {"role": "Data Analyst", "location": "Bangalore", "seniority": "any", "work_mode": "any", "currency": "local", "details": ""}
    plan = {"role_queries": ["Data Analyst"], "location": "Bangalore", "country_code": "in", "max_days_old": 30, "target_count": 50}
    messages = [
        SystemMessage(content=SEARCH_SYSTEM),
        HumanMessage(content=f"Find job postings for this request.\nRequest: {req}\nPlan: {plan}\nCountry code: in\nUse search_jobs tool. When enough info is gathered, respond with a brief summary and no tool calls."),
    ]
    resp = llm_with_tools.invoke(messages)
    tool_calls = getattr(resp, "tool_calls", None) or []
    ok = False
    reason = ""
    if not tool_calls:
        reason = f"no tool call; content={str(resp.content)[:120]}"
    else:
        tc = tool_calls[0]
        name = tc.get("name")
        args = tc.get("args") or {}
        what = str(args.get("what", "")).lower()
        where = str(args.get("where", "")).lower()
        country = str(args.get("country", "")).lower()
        checks = [
            name == "search_jobs",
            ("data" in what and "analyst" in what),
            ("bangalore" in where or "bengaluru" in where or "india" in where),
            country in ("in", "india", ""),
        ]
        ok = all(checks)
        reason = f"name={name} args={args}"
    return ok, reason


def run_dedupe_case():
    # 10 postings including 3 duplicates (2 dup by id, 1 dup by normalized title+company+location)
    postings = []
    for i in range(1, 8):  # 7 unique
        postings.append({
            "id": str(i), "title": f"Data Analyst {i}", "company": f"Co{i}", "location": "Bangalore",
            "description": "", "created": "2026-01-01", "salary_min": None, "salary_max": None,
            "salary_is_predicted": 0, "url": f"http://x/{i}", "currency": "INR",
        })
    # dup by id
    postings.append({**postings[0], "title": "Data Analyst 1 duplicate title"})
    postings.append({**postings[1], "company": "Different but same id"})
    # dup by normalized title+company+location (different id)
    postings.append({**postings[2], "id": "999", "title": " data   analyst 3 ", "company": "CO3", "location": "bangalore"})
    assert len(postings) == 10

    state = {
        "request": {"role": "Data Analyst", "location": "Bangalore"},
        "messages": [
            ToolMessage(content="Fetched 10 postings", tool_call_id="c1", name="search_jobs",
                        artifact={"postings": postings, "total_available": 100, "page": 1, "query": {}})
        ],
    }
    out = collect_and_dedupe(state)
    got = out.get("postings") or []
    ids = [p["id"] for p in got]
    ok = len(got) == 7 and ids == ["1","2","3","4","5","6","7"]
    return ok, f"len={len(got)} ids={ids}"


def main():
    results = []

    # Dedupe case (deterministic)
    expected = "10 in (incl 3 dups) -> 7 out, ids 1-7"
    try:
        ok, actual = run_dedupe_case()
    except Exception as e:
        ok, actual = False, f"ERROR {type(e).__name__}: {e}"
    results.append({
        "id": "P3-dedupe",
        "what_it_checks": "Dedupes by id then normalized title+company+location",
        "input": "10 postings including 3 duplicates",
        "expected": expected,
        "actual": actual,
        "pass": ok,
    })

    # Live LLM tool-call case (run 3 times)
    has_google = bool(os.getenv("GOOGLE_API_KEY"))
    runs = []
    if has_google:
        for i in range(3):
            try:
                ok, reason = run_tool_call_case()
                runs.append((ok, reason))
            except Exception as e:
                runs.append((False, f"ERROR {type(e).__name__}: {e}"))
        passed = sum(1 for ok, _ in runs if ok)
        results.append({
            "id": "P3-tool-args-live",
            "what_it_checks": "LIVE LLM calls search_jobs with sensible args",
            "input": "Data Analyst, Bangalore (clear request)",
            "expected": "tool call name=search_jobs; what contains data analyst; where contains bangalore/bengaluru; country=in (pass rate reported)",
            "actual": f"pass_rate={passed}/3; runs={runs}",
            "pass": passed >= 2,  # property-based, allow 1 flaky miss
        })
    else:
        results.append({
            "id": "P3-tool-args-live",
            "what_it_checks": "LIVE LLM calls search_jobs with sensible args",
            "input": "Data Analyst, Bangalore (clear request)",
            "expected": "tool call name=search_jobs; sensible args",
            "actual": "SKIPPED (no GOOGLE_API_KEY)",
            "pass": None,
        })

    print(f"{'ID':<22} {'PASS':<6} EXPECTED")
    print(f"{'':22} {'':6} ACTUAL")
    print("-" * 150)
    for r in results:
        p = {True: "PASS", False: "FAIL", None: "SKIP"}[r["pass"]]
        print(f"{r['id']:<22} {p:<6} {r['expected']}")
        print(f"{'':22} {'':6} {str(r['actual'])[:240]}")

    out = Path(__file__).resolve().parents[1] / "evals" / "results" / "phase3.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Phase 3 Eval Results", "", "Date: 2026-12-12", "", "| ID | What it checks | Input | Expected | Actual | PASS/FAIL |", "|---|---|---|---|---|---|"]
    for r in results:
        p = {True: "PASS", False: "FAIL", None: "SKIP"}[r["pass"]]
        actual = str(r["actual"]).replace("\n", " ").replace("|", "/")[:300]
        lines.append(f"| {r['id']} | {r['what_it_checks']} | {r['input']} | {r['expected']} | {actual} | {p} |")
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved: {out}")
    return 0 if all(r["pass"] is not False for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
