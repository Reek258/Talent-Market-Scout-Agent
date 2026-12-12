"""Phase 2 evals: clarify pause/resume/force-default using fixed mocked LLM outputs."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langgraph.types import Command
from src.graph import build_graph
from src.nodes.intake import AssessResult, NormalizedRequest


class FakeStructuredLLM:
    """Fixed responses based on request content (deterministic, no network)."""

    def __init__(self):
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        human = messages[1][1]
        # extract current request / clarifications from prompt text
        if "'role': 'Data Analyst'" in human and "'location': 'Bangalore'" in human:
            return AssessResult(
                is_clear=True,
                questions=[],
                normalized_request=NormalizedRequest(role="Data Analyst", location="Bangalore", seniority="any", work_mode="any", currency="local"),
                assumptions=[],
            )
        if "'role': 'Engineer'" in human and "'location': 'Texas'" in human:
            clarifications = human.split("Clarifications so far: ")[1].split("\n")[0]
            # after a useful answer, become clear
            if "software engineer" in clarifications.lower() and "austin" in clarifications.lower():
                return AssessResult(
                    is_clear=True,
                    questions=[],
                    normalized_request=NormalizedRequest(role="Software Engineer", location="Austin, Texas", seniority="any", work_mode="any", currency="local"),
                    assumptions=[],
                )
            # vague answers still unclear
            return AssessResult(
                is_clear=False,
                questions=["Which kind of engineer (software, data, mechanical, etc.)?", "Which city in Texas, or the whole state?"],
                normalized_request=NormalizedRequest(role="Engineer", location="Texas"),
                assumptions=[],
            )
        # fallback
        return AssessResult(
            is_clear=False,
            questions=["What is the specific role?", "What is the specific location?"],
            normalized_request=NormalizedRequest(role="", location=""),
            assumptions=[],
        )


class FakeLLM:
    def __init__(self):
        self.structured = FakeStructuredLLM()

    def with_structured_output(self, schema):
        return self.structured


def run_case(graph, state, config, answers=None):
    answers = list(answers or [])
    result = graph.invoke(state, config=config)
    interrupts = []
    while "__interrupt__" in result:
        intr = result["__interrupt__"][0]
        interrupts.append(intr.value)
        if not answers:
            return result, interrupts, "MISSING_ANSWER"
        ans = answers.pop(0)
        result = graph.invoke(Command(resume={"answer": ans}), config=config)
    return result, interrupts, None


def main():
    results = []
    fake = FakeLLM()

    class FakeSearchLLM:
        def __init__(self):
            self.n = 0
        def bind_tools(self, tools):
            return self
        def invoke(self, messages):
            from langchain_core.messages import AIMessage, ToolMessage
            self.n += 1
            if messages and isinstance(messages[-1], ToolMessage):
                return AIMessage(content="done")
            return AIMessage(content="", tool_calls=[{
                "name": "search_jobs",
                "args": {"what": "Data Analyst", "where": "Bangalore", "country": "in", "page": 1, "max_days_old": 30},
                "id": f"p2s{self.n}",
                "type": "tool_call",
            }])

    def fake_fetch(*args, **kwargs):
        from src.schemas import SearchResult, Posting
        postings = [Posting(id=str(i), title="Data Analyst", company=f"C{i}", location="Bangalore", description="", created="2026-01-01", salary_min=None, salary_max=None, salary_is_predicted=0, url="", currency="INR") for i in range(50)]
        return SearchResult(postings=postings, total_available=200, page=1)

    with patch("src.nodes.intake._llm", return_value=fake), \
         patch("src.nodes.search._llm", return_value=FakeSearchLLM()), \
         patch("src.tools.adzuna.fetch_jobs_page", side_effect=fake_fetch):
        # Case 1: clear request -> no pause
        g = build_graph()
        r, interrupts, err = run_case(
            g,
            {"request": {"role": "Data Analyst", "location": "Bangalore", "seniority": "any", "work_mode": "any", "currency": "local", "details": ""}, "country_code": "in"},
            {"configurable": {"thread_id": "p2-clear"}},
        )
        results.append({
            "id": "P2-clear-no-pause",
            "what_it_checks": "Clear request does not pause",
            "input": "Data Analyst, Bangalore",
            "expected": "no interrupt; graph reaches done; plan has role/location/country",
            "actual": f"interrupts={len(interrupts)} status={r.get('status')} plan={r.get('plan')}",
            "pass": (
                len(interrupts) == 0
                and r.get("status") == "done"
                and r.get("plan", {}).get("location") == "Bangalore"
                and r.get("plan", {}).get("country_code") == "in"
                and "Data Analyst" in (r.get("plan", {}).get("role_queries") or [])
            ),
        })

        # Case 2: ambiguous -> pauses with 1-3 questions
        g = build_graph()
        r, interrupts, err = run_case(
            g,
            {"request": {"role": "Engineer", "location": "Texas", "seniority": "any", "work_mode": "any", "currency": "local", "details": ""}, "country_code": "us"},
            {"configurable": {"thread_id": "p2-ambig"}},
        )
        qcount = len(interrupts[0].get("questions", [])) if interrupts else 0
        results.append({
            "id": "P2-ambiguous-pauses",
            "what_it_checks": "Ambiguous request pauses with 1-3 questions",
            "input": "Engineer, Texas",
            "expected": "1 interrupt with 1-3 questions",
            "actual": f"interrupts={len(interrupts)} questions={interrupts[0].get('questions') if interrupts else None}",
            "pass": len(interrupts) == 1 and 1 <= qcount <= 3 and err == "MISSING_ANSWER",
        })

        # Case 3: resume same thread with answer
        g = build_graph()
        config = {"configurable": {"thread_id": "p2-resume"}}
        r, interrupts, err = run_case(
            g,
            {"request": {"role": "Engineer", "location": "Texas", "seniority": "any", "work_mode": "any", "currency": "local", "details": ""}, "country_code": "us"},
            config,
            answers=["software engineer, Austin"],
        )
        clarifs = r.get("clarifications") or []
        results.append({
            "id": "P2-resume-same-thread",
            "what_it_checks": "Resume continues same thread and stores answer",
            "input": "Engineer, Texas -> answer 'software engineer, Austin'",
            "expected": "1 interrupt then done; clarification answer stored; role normalized",
            "actual": f"interrupts={len(interrupts)} status={r.get('status')} clarifications={clarifs} role={r.get('request',{}).get('role')} location={r.get('request',{}).get('location')}",
            "pass": (
                len(interrupts) == 1 and err is None and r.get("status") == "done"
                and len(clarifs) == 1 and clarifs[0].get("answer") == "software engineer, Austin"
                and r.get("request", {}).get("role") == "Software Engineer"
                and "Austin" in (r.get("request", {}).get("location") or "")
            ),
        })

        # Case 4: vague answer twice -> stops asking, records assumption
        g = build_graph()
        r, interrupts, err = run_case(
            g,
            {"request": {"role": "Engineer", "location": "Texas", "seniority": "any", "work_mode": "any", "currency": "local", "details": ""}, "country_code": "us"},
            {"configurable": {"thread_id": "p2-vague-twice"}},
            answers=["any", "any"],
        )
        assumptions = r.get("assumptions") or []
        results.append({
            "id": "P2-vague-twice-default",
            "what_it_checks": "Vague answer twice stops asking and records assumption",
            "input": "Engineer, Texas -> 'any' -> 'any'",
            "expected": "2 interrupts then done; clarify_rounds==2; assumption recorded",
            "actual": f"interrupts={len(interrupts)} status={r.get('status')} rounds={r.get('clarify_rounds')} assumptions={assumptions}",
            "pass": (
                len(interrupts) == 2 and err is None and r.get("status") == "done"
                and r.get("clarify_rounds") == 2 and len(assumptions) >= 1
            ),
        })

    # Live LLM case (optional)
    has_google = bool(os.getenv("GOOGLE_API_KEY"))
    if has_google:
        try:
            g = build_graph()
            r, interrupts, err = run_case(
                g,
                {"request": {"role": "Data Analyst", "location": "Bangalore", "seniority": "any", "work_mode": "any", "currency": "local", "details": ""}, "country_code": "in"},
                {"configurable": {"thread_id": "p2-live-clear"}},
            )
            results.append({
                "id": "P2-live-clear",
                "what_it_checks": "LIVE LLM: clear request does not pause",
                "input": "Data Analyst, Bangalore",
                "expected": "no interrupt",
                "actual": f"interrupts={len(interrupts)} status={r.get('status')} questions={(interrupts[0].get('questions') if interrupts else [])}",
                "pass": len(interrupts) == 0,
            })
        except Exception as e:
            results.append({
                "id": "P2-live-clear",
                "what_it_checks": "LIVE LLM: clear request does not pause",
                "input": "Data Analyst, Bangalore",
                "expected": "no interrupt",
                "actual": f"ERROR {type(e).__name__}: {e}",
                "pass": False,
            })
    else:
        results.append({
            "id": "P2-live-clear",
            "what_it_checks": "LIVE LLM: clear request does not pause",
            "input": "Data Analyst, Bangalore",
            "expected": "no interrupt (live Gemini)",
            "actual": "SKIPPED (no GOOGLE_API_KEY in environment)",
            "pass": None,
        })

    # print
    print(f"{'ID':<28} {'PASS':<6} EXPECTED -> ACTUAL")
    print("-" * 150)
    for r in results:
        p = {True: "PASS", False: "FAIL", None: "SKIP"}[r["pass"]]
        print(f"{r['id']:<28} {p:<6} {r['expected']}")
        print(f"{'':28} {'':6} -> {str(r['actual'])[:220]}")

    out = Path(__file__).resolve().parents[1] / "evals" / "results" / "phase2.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Phase 2 Eval Results", "", "Date: 2026-12-12", "Mode: mocked LLM for graph mechanics + optional live LLM", "",
             "| ID | What it checks | Input | Expected | Actual | PASS/FAIL |", "|---|---|---|---|---|---|"]
    for r in results:
        p = {True: "PASS", False: "FAIL", None: "SKIP"}[r["pass"]]
        actual = str(r["actual"]).replace("\n", " ").replace("|", "/")[:220]
        lines.append(f"| {r['id']} | {r['what_it_checks']} | {r['input']} | {r['expected']} | {actual} | {p} |")
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved: {out}")
    return 0 if all(r["pass"] is not False for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
