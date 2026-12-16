"""End-to-end graph tests: pause/resume, brief, batches, malformed LLM."""
from __future__ import annotations

from langgraph.types import Command

from src.graph import build_graph
from src.schemas import Brief
from tests.fakes import AmbiguousAssessLLM, BadExtractLLM, install, make_postings


def _initial(role="Data Analyst", location="Bangalore"):
    return {
        "request": {"role": role, "location": location, "seniority": "any", "work_mode": "any", "currency": "INR", "details": ""},
        "country_code": "in",
    }


def test_pause_and_resume_same_thread(monkeypatch):
    install(monkeypatch, make_postings(40), assess=AmbiguousAssessLLM())
    g = build_graph()
    cfg = {"configurable": {"thread_id": "pause-1"}}

    first = g.invoke(_initial("Engineer", "Texas"), config=cfg)
    assert "__interrupt__" in first
    questions = first["__interrupt__"][0].value["questions"]
    assert 1 <= len(questions) <= 3

    second = g.invoke(Command(resume={"answer": "software engineer, Austin"}), config=cfg)
    assert "__interrupt__" not in second
    assert second["status"] == "done"
    clarifications = second.get("clarifications") or []
    assert clarifications and clarifications[0]["answer"].startswith("software engineer")
    assert second["request"]["role"] == "Software Engineer"


def test_full_graph_produces_brief_and_markdown(monkeypatch):
    postings = make_postings(40, salary=True)
    install(monkeypatch, postings)
    g = build_graph()
    r = g.invoke(_initial(), config={"configurable": {"thread_id": "full-1"}})

    assert r["status"] == "done"
    brief = Brief.model_validate(r["brief"])
    assert brief.compensation.status == "ok"
    assert brief.compensation.median is not None
    assert brief.recommendation.job_title
    md = r["markdown"]
    assert "## Demand" in md and "## Pay" in md and "Jobs by Adzuna" in md


def test_more_than_200_postings_split_and_merged(monkeypatch):
    postings = make_postings(250)
    install(monkeypatch, postings)
    g = build_graph()
    r = g.invoke(_initial(), config={"configurable": {"thread_id": "big-1"}})

    batch_results = r["batch_results"]
    ids = [item["posting_id"] for b in batch_results for item in b["results"]]
    assert len(batch_results) == 7
    assert len(ids) == 250
    assert len(set(ids)) == 250


def test_malformed_llm_output_skips_batch_without_crash(monkeypatch):
    postings = make_postings(40)
    install(monkeypatch, postings, extract=BadExtractLLM())
    g = build_graph()
    r = g.invoke(_initial(), config={"configurable": {"thread_id": "bad-1"}})

    assert r["status"] == "done"
    ids = [item["posting_id"] for b in r["batch_results"] for item in b["results"]]
    assert len(ids) == 40 and len(set(ids)) == 40
    assert any("skill extraction skipped" in e for e in (r.get("errors") or []))
