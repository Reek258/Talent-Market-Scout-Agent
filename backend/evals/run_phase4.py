"""Phase 4 evals: broaden retry behavior (mocked tool + mocked LLM)."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_core.messages import AIMessage
from langgraph.types import Command
from src.graph import build_graph
from src.nodes.intake import AssessResult, NormalizedRequest


class FakeStructuredLLM:
    def invoke(self, messages):
        human = messages[1][1]
        if "Data Analyst" in human and "Bangalore" in human:
            return AssessResult(is_clear=True, questions=[], normalized_request=NormalizedRequest(role="Data Analyst", location="Bangalore"), assumptions=[])
        if "NicheRole" in human:
            return AssessResult(is_clear=True, questions=[], normalized_request=NormalizedRequest(role="NicheRole", location="Smalltown"), assumptions=[])
        return AssessResult(is_clear=True, questions=[], normalized_request=NormalizedRequest(role="Role", location="Loc"), assumptions=[])

class FakeAssessLLM:
    def with_structured_output(self, schema):
        return FakeStructuredLLM()

class FakeSearchLLM:
    """Always makes one tool call then stops."""
    def __init__(self):
        self.calls = 0
    def bind_tools(self, tools):
        return self
    def invoke(self, messages):
        self.calls += 1
        # if last message is a tool message, stop
        from langchain_core.messages import ToolMessage
        if messages and isinstance(messages[-1], ToolMessage):
            return AIMessage(content="done")
        # make one search call
        # use plan location/role if present in message
        content = str(messages[-1].content)
        what = "NicheRole"
        where = "Smalltown"
        if "Data Analyst" in content:
            what = "Data Analyst"
            where = "Bangalore"
        # extract plan hints
        if "role_queries" in content and "business analyst" in content.lower():
            what = "business analyst"
        if "Karnataka" in content:
            where = "Karnataka"
        return AIMessage(content="", tool_calls=[{"name":"search_jobs","args":{"what":what,"where":where,"country":"in","page":1,"max_days_old":30},"id":f"c{self.calls}","type":"tool_call"}])


def make_postings(n, prefix="p"):
    return [{"id":f"{prefix}{i}","title":f"Data Analyst {i}","company":f"C{i}","location":"Bangalore","description":"","created":"2026-01-01","salary_min":None,"salary_max":None,"salary_is_predicted":0,"url":"","currency":"INR"} for i in range(n)]


def main():
    results = []

    # Case 1: always 5 results -> exactly 2 retries then continues
    call_count = {"n": 0}
    def fake_fetch(*args, **kwargs):
        call_count["n"] += 1
        from src.schemas import SearchResult, Posting
        postings = [Posting(**p) for p in make_postings(5, prefix=f"r{call_count['n']}_")]
        return SearchResult(postings=postings, total_available=5, page=1)

    with patch("src.nodes.intake._llm", return_value=FakeAssessLLM()), \
         patch("src.nodes.search._llm", return_value=FakeSearchLLM()), \
         patch("src.tools.adzuna.fetch_jobs_page", side_effect=fake_fetch):
        g = build_graph()
        r = g.invoke({"request":{"role":"NicheRole","location":"Smalltown","seniority":"any","work_mode":"any","currency":"local","details":""},"country_code":"in"}, config={"configurable":{"thread_id":"p4-few"}})
    assumptions = r.get("assumptions") or []
    broaden_notes = [a for a in assumptions if "Retry" in str(a)]
    results.append({
        "id": "P4-few-retries",
        "what_it_checks": "Too few postings triggers exactly 2 broaden retries then continues",
        "input": "NicheRole, Smalltown (mock returns 5 each time)",
        "expected": "retry_count==2; 2 broaden notes; status done; postings kept",
        "actual": f"retry_count={r.get('retry_count')} broaden_notes={broaden_notes} status={r.get('status')} postings={len(r.get('postings') or [])}",
        "pass": r.get("retry_count")==2 and len(broaden_notes)==2 and r.get("status")=="done" and len(r.get("postings") or []) > 0,
    })

    # Case 2: 50 results first time -> 0 retries
    def fake_fetch_many(*args, **kwargs):
        from src.schemas import SearchResult, Posting
        postings = [Posting(**p) for p in make_postings(50, prefix="m")]
        return SearchResult(postings=postings, total_available=200, page=1)

    with patch("src.nodes.intake._llm", return_value=FakeAssessLLM()), \
         patch("src.nodes.search._llm", return_value=FakeSearchLLM()), \
         patch("src.tools.adzuna.fetch_jobs_page", side_effect=fake_fetch_many):
        g = build_graph()
        r = g.invoke({"request":{"role":"Data Analyst","location":"Bangalore","seniority":"any","work_mode":"any","currency":"local","details":""},"country_code":"in"}, config={"configurable":{"thread_id":"p4-enough"}})
    broaden_notes = [a for a in (r.get("assumptions") or []) if "Retry" in str(a)]
    results.append({
        "id": "P4-enough-no-retry",
        "what_it_checks": "Enough postings means no broaden retries",
        "input": "Data Analyst, Bangalore (mock returns 50)",
        "expected": "retry_count==0; no broaden notes; status done",
        "actual": f"retry_count={r.get('retry_count')} broaden_notes={broaden_notes} status={r.get('status')} postings={len(r.get('postings') or [])}",
        "pass": int(r.get("retry_count") or 0)==0 and len(broaden_notes)==0 and r.get("status")=="done" and len(r.get("postings") or [])==50,
    })

    print(f"{'ID':<24} {'PASS':<6} EXPECTED")
    print(f"{'':24} {'':6} ACTUAL")
    print("-" * 150)
    for r in results:
        p = {True:'PASS',False:'FAIL',None:'SKIP'}[r['pass']]
        print(f"{r['id']:<24} {p:<6} {r['expected']}")
        print(f"{'':24} {'':6} {str(r['actual'])[:240]}")
    out = Path(__file__).resolve().parents[1] / "evals" / "results" / "phase4.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Phase 4 Eval Results","","Date: 2026-12-12","","| ID | What it checks | Input | Expected | Actual | PASS/FAIL |","|---|---|---|---|---|---|"]
    for r in results:
        p = {True:'PASS',False:'FAIL',None:'SKIP'}[r['pass']]
        lines.append(f"| {r['id']} | {r['what_it_checks']} | {r['input']} | {r['expected']} | {str(r['actual']).replace('|','/')[:260]} | {p} |")
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved: {out}")
    return 0 if all(r['pass'] is not False for r in results) else 1

if __name__ == "__main__":
    raise SystemExit(main())
