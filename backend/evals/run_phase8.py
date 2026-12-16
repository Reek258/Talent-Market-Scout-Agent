"""Phase 8 evals: FastAPI endpoints (start / pause / resume / error / CORS). Mocked graph."""
from __future__ import annotations

import sys
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

import api
from src.schemas import Posting, SearchResult
from tests.fakes import (
    AmbiguousAssessLLM,
    ClearAssessLLM,
    ExtractAllLLM,
    FixedWordingLLM,
    OneCallSearchLLM,
    make_postings,
)


@contextmanager
def patched_seams(assess=None, postings=None, extract=None):
    postings = postings if postings is not None else make_postings(40, salary=True)

    def fetch(*a, **k):
        return SearchResult(postings=[Posting(**p) for p in postings], total_available=len(postings), page=1)

    with patch("src.nodes.intake._llm", return_value=(assess or ClearAssessLLM())), \
         patch("src.nodes.search._llm", return_value=OneCallSearchLLM()), \
         patch("src.nodes.analyze._llm", return_value=(extract or ExtractAllLLM())), \
         patch("src.nodes.brief._llm", return_value=FixedWordingLLM()), \
         patch("src.tools.adzuna.fetch_jobs_page", side_effect=fetch):
        yield


class BoomGraph:
    def invoke(self, *a, **k):
        raise RuntimeError("boom")


def case_clear_run():
    with patched_seams():
        with TestClient(api.app) as client:
            r = client.post("/runs", json={"role": "Data Analyst", "location": "Bangalore"})
    d = r.json()
    ok = r.status_code == 200 and d["status"] == "done" and bool(d["brief"]) and bool(d["markdown"])
    return ok, f"http={r.status_code} status={d.get('status')} brief={bool(d.get('brief'))} md={bool(d.get('markdown'))}"


def case_pause():
    with patched_seams(assess=AmbiguousAssessLLM()):
        with TestClient(api.app) as client:
            r = client.post("/runs", json={"role": "Engineer", "location": "Texas"})
    d = r.json()
    qs = d.get("questions") or []
    ok = r.status_code == 200 and d["status"] == "needs_input" and 1 <= len(qs) <= 3
    return ok, f"http={r.status_code} status={d.get('status')} questions={qs}"


def case_resume():
    with patched_seams(assess=AmbiguousAssessLLM()):
        with TestClient(api.app) as client:
            first = client.post("/runs", json={"role": "Engineer", "location": "Texas"}).json()
            tid = first["thread_id"]
            second = client.post(f"/runs/{tid}/resume", json={"answer": "software engineer, Austin"})
    d = second.json()
    ok = second.status_code == 200 and d["status"] == "done" and d["thread_id"] == tid and bool(d["brief"]) and bool(d["markdown"])
    return ok, f"same_thread={d.get('thread_id') == tid} status={d.get('status')} brief={bool(d.get('brief'))} md={bool(d.get('markdown'))}"


def case_unknown_thread():
    with patched_seams():
        with TestClient(api.app) as client:
            r = client.post("/runs/nope/resume", json={"answer": "x"})
    ok = r.status_code == 404
    return ok, f"http={r.status_code} body={r.json().get('detail')}"


def case_graph_error():
    with patch("api.build_graph", return_value=BoomGraph()):
        with TestClient(api.app) as client:
            r = client.post("/runs", json={"role": "Data Analyst", "location": "Bangalore"})
    d = r.json()
    ok = r.status_code == 200 and d["status"] == "error" and "boom" in (d.get("error") or "")
    return ok, f"http={r.status_code} status={d.get('status')} error={d.get('error')}"


def case_cors():
    with patched_seams(postings=make_postings(5)):
        with TestClient(api.app) as client:
            r = client.get("/health", headers={"Origin": "http://localhost:5173"})
    ok = r.status_code == 200 and r.headers.get("access-control-allow-origin") == "http://localhost:5173"
    return ok, f"http={r.status_code} allow_origin={r.headers.get('access-control-allow-origin')}"


def main():
    cases = [
        ("P8-clear-run", "POST /runs returns done with brief+markdown", "Data Analyst, Bangalore", "200, status done, brief+markdown", case_clear_run),
        ("P8-pause", "Ambiguous request returns needs_input with questions", "Engineer, Texas", "200, needs_input, 1-3 questions", case_pause),
        ("P8-resume", "POST resume continues same thread to done", "Engineer, Texas -> software engineer, Austin", "200, done, same thread, brief+markdown", case_resume),
        ("P8-unknown", "Resume unknown thread returns 404", "thread_id=nope", "404", case_unknown_thread),
        ("P8-graph-error", "Graph exception maps to status=error", "invoke raises", "200, status error, message", case_graph_error),
        ("P8-cors", "CORS allows only the frontend origin", "Origin header", "access-control-allow-origin=http://localhost:5173", case_cors),
    ]

    results = []
    for cid, what, inp, expected, fn in cases:
        try:
            ok, actual = fn()
        except Exception as e:  # noqa: BLE001
            ok, actual = False, f"ERROR {type(e).__name__}: {e}"
        results.append({"id": cid, "what": what, "input": inp, "expected": expected, "actual": str(actual), "pass": ok})

    print(f"{'ID':<20} {'PASS':<6} EXPECTED")
    print(f"{'':20} {'':6} ACTUAL")
    print("-" * 140)
    for r in results:
        p = {True: "PASS", False: "FAIL", None: "SKIP"}[r["pass"]]
        print(f"{r['id']:<20} {p:<6} {r['expected']}")
        print(f"{'':20} {'':6} {r['actual'][:240]}")

    out = Path(__file__).resolve().parents[1] / "evals" / "results" / "phase8.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Phase 8 Eval Results", "", "Date: 2026-12-13", "", "| ID | What it checks | Input | Expected | Actual | PASS/FAIL |", "|---|---|---|---|---|---|"]
    for r in results:
        p = {True: "PASS", False: "FAIL", None: "SKIP"}[r["pass"]]
        lines.append(f"| {r['id']} | {r['what']} | {r['input']} | {r['expected']} | {r['actual'].replace('|', '/')[:300]} | {p} |")
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved: {out}")
    return 0 if all(r["pass"] is not False for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
