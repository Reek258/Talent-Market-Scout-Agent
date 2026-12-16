"""Phase 7 evals: failure handling (429, 500, timeout, bad JSON, malformed LLM)."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests
from tenacity import wait_none

from src.graph import build_graph
from src.schemas import Posting, SearchResult
from src.tools import adzuna
from src.tools.adzuna import AdzunaError, AdzunaJSONError, _get
from tests.fakes import (
    BadExtractLLM,
    ClearAssessLLM,
    FixedWordingLLM,
    OneCallSearchLLM,
    make_postings,
)

adzuna._get.retry.wait = wait_none()  # no backoff sleeps during evals


class FakeResp:
    def __init__(self, status, json_exc=None, data=None, text=""):
        self.status_code = status
        self._json_exc = json_exc
        self._data = data or {}
        self.text = text

    def json(self):
        if self._json_exc is not None:
            raise self._json_exc
        return self._data


def _initial(role="Data Analyst", location="Bangalore"):
    return {
        "request": {"role": role, "location": location, "seniority": "any", "work_mode": "any", "currency": "INR", "details": ""},
        "country_code": "in",
    }


def _retry_case(status=None, exc=None):
    calls = {"n": 0}

    def fake_get(*a, **k):
        calls["n"] += 1
        if exc is not None:
            raise exc
        return FakeResp(status, json_exc=ValueError("bad") if status == 200 else None, text="err")

    with patch("src.tools.adzuna.requests.get", fake_get):
        try:
            _get("http://x", {})
            return False, "no error raised", calls["n"]
        except Exception as e:  # noqa: BLE001
            return True, f"{type(e).__name__}: {e}", calls["n"]


def case_429():
    ok, msg, n = _retry_case(status=429)
    return (ok and n == 3), f"attempts={n} raised={msg}"


def case_500():
    ok, msg, n = _retry_case(status=500)
    return (ok and n == 3), f"attempts={n} raised={msg}"


def case_timeout():
    ok, msg, n = _retry_case(exc=requests.Timeout("slow"))
    return (ok and n == 3), f"attempts={n} raised={msg}"


def case_bad_json():
    ok, msg, n = _retry_case(status=200)
    return (ok and n == 3 and "AdzunaJSONError" in msg), f"attempts={n} raised={msg}"


def case_tool_artifact():
    def boom(*a, **k):
        raise AdzunaError("Adzuna server error (500). Retry later.", retryable=True)

    with patch("src.tools.adzuna.fetch_jobs_page", side_effect=boom):
        content, artifact = adzuna.search_jobs_tool.func(what="Data Analyst", where="Bangalore")
    ok = "ERROR" in content and artifact["postings"] == [] and "500" in artifact["error"]
    return ok, f"content={content[:60]} artifact_err={artifact['error'][:60]}"


def case_graph_survives_fetch_failure():
    def boom(*a, **k):
        raise AdzunaError("Adzuna rate limit hit (429).", retryable=True)

    with patch("src.nodes.intake._llm", return_value=ClearAssessLLM()), \
         patch("src.nodes.search._llm", return_value=OneCallSearchLLM()), \
         patch("src.nodes.analyze._llm", return_value=BadExtractLLM()), \
         patch("src.nodes.brief._llm", return_value=FixedWordingLLM()), \
         patch("src.tools.adzuna.fetch_jobs_page", side_effect=boom):
        g = build_graph()
        r = g.invoke(_initial(), config={"configurable": {"thread_id": "p7-fetchfail"}})

    errors = r.get("errors") or []
    ok = (
        r.get("status") == "done"
        and bool(r.get("brief"))
        and bool(r.get("markdown"))
        and any("429" in str(e) or "rate limit" in str(e).lower() for e in errors)
    )
    return ok, f"status={r.get('status')} brief={bool(r.get('brief'))} errors_sample={errors[:1]}"


def case_malformed_llm():
    postings = make_postings(40)
    def fake_fetch(*a, **k):
        return SearchResult(postings=[Posting(**p) for p in postings], total_available=len(postings), page=1)

    with patch("src.nodes.intake._llm", return_value=ClearAssessLLM()), \
         patch("src.nodes.search._llm", return_value=OneCallSearchLLM()), \
         patch("src.nodes.analyze._llm", return_value=BadExtractLLM()), \
         patch("src.nodes.brief._llm", return_value=FixedWordingLLM()), \
         patch("src.tools.adzuna.fetch_jobs_page", side_effect=fake_fetch):
        g = build_graph()
        r = g.invoke(_initial(), config={"configurable": {"thread_id": "p7-badllm"}})

    ids = [item["posting_id"] for b in r.get("batch_results") or [] for item in b["results"]]
    ok = (
        r.get("status") == "done"
        and len(ids) == 40
        and len(set(ids)) == 40
        and any("skill extraction skipped" in e for e in (r.get("errors") or []))
    )
    return ok, f"status={r.get('status')} ids={len(ids)} unique={len(set(ids))} errors={[e for e in (r.get('errors') or []) if 'skipped' in e][:1]}"


def main():
    cases = [
        ("P7-429-retry", "429 rate limit retries with backoff then fails cleanly", "HTTP 429 always", "3 attempts then AdzunaError", case_429),
        ("P7-500-retry", "500 server error retries then fails cleanly", "HTTP 500 always", "3 attempts then AdzunaError", case_500),
        ("P7-timeout-retry", "Timeout retries then fails cleanly", "requests.Timeout always", "3 attempts then Timeout", case_timeout),
        ("P7-badjson-retry", "Bad JSON retries then raises JSON error", "invalid body", "3 attempts then AdzunaJSONError", case_bad_json),
        ("P7-tool-artifact", "Tool returns error artifact instead of crashing", "fetch raises 500", "content ERROR + empty postings + error string", case_tool_artifact),
        ("P7-graph-fetch-fail", "Graph finishes and records fetch errors", "all fetches raise 429", "status done, brief+markdown built, 429 in errors", case_graph_survives_fetch_failure),
        ("P7-malformed-llm", "Malformed LLM output skips batch without crash", "extraction LLM always raises", "status done, 40 ids preserved, error noted", case_malformed_llm),
    ]

    results = []
    for cid, what, inp, expected, fn in cases:
        try:
            ok, actual = fn()
        except Exception as e:  # noqa: BLE001
            ok, actual = False, f"ERROR {type(e).__name__}: {e}"
        results.append({"id": cid, "what": what, "input": inp, "expected": expected, "actual": str(actual), "pass": ok})

    print(f"{'ID':<24} {'PASS':<6} EXPECTED")
    print(f"{'':24} {'':6} ACTUAL")
    print("-" * 150)
    for r in results:
        p = {True: "PASS", False: "FAIL", None: "SKIP"}[r["pass"]]
        print(f"{r['id']:<24} {p:<6} {r['expected']}")
        print(f"{'':24} {'':6} {r['actual'][:260]}")

    out = Path(__file__).resolve().parents[1] / "evals" / "results" / "phase7.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Phase 7 Eval Results", "", "Date: 2026-12-13", "", "| ID | What it checks | Input | Expected | Actual | PASS/FAIL |", "|---|---|---|---|---|---|"]
    for r in results:
        p = {True: "PASS", False: "FAIL", None: "SKIP"}[r["pass"]]
        lines.append(f"| {r['id']} | {r['what']} | {r['input']} | {r['expected']} | {r['actual'].replace('|', '/')[:300]} | {p} |")
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved: {out}")
    return 0 if all(r["pass"] is not False for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
