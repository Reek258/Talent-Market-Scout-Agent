"""Search collection: dedupe and relevance filtering."""
from __future__ import annotations

from langchain_core.messages import ToolMessage

from src.nodes.search import collect_and_dedupe, route_after_collect


def _tm(postings, total=0):
    return ToolMessage(content="ok", tool_call_id="t1", artifact={"postings": postings, "total_available": total})


def _p(pid, title="Data Analyst", company=None, location="Bangalore"):
    return {"id": str(pid), "title": title, "company": company or f"Co{pid}", "location": location}


def test_dedupe_by_id_then_title_company_location():
    postings = [
        _p(1),
        _p(2),
        _p(3),
        _p(4),
        _p(5),
        _p(6),
        _p(7),
        _p(1),  # duplicate id
        _p(99, company="Co3"),  # duplicate title+company+location of id 3
        _p(2),  # duplicate id again
    ]
    state = {"messages": [_tm(postings)], "request": {"role": "Data Analyst"}}
    out = collect_and_dedupe(state)
    ids = [p["id"] for p in out["postings"]]
    assert len(ids) == len(set(ids))
    assert len(ids) == 7


def test_relevance_filter_keeps_matching_titles():
    postings = [
        _p(1, title="Data Analyst"),
        _p(2, title="Data Analyst II"),
        _p(3, title="Accountant"),
    ]
    state = {"messages": [_tm(postings)], "request": {"role": "Data Analyst"}}
    out = collect_and_dedupe(state)
    titles = [p["title"] for p in out["postings"]]
    assert "Accountant" not in titles
    assert len(titles) == 2


def test_route_broaden_when_too_few():
    state = {"postings": [{"id": str(i)} for i in range(5)], "retry_count": 0}
    assert route_after_collect(state) == "broaden_search"


def test_route_analyse_when_enough():
    state = {"postings": [{"id": str(i)} for i in range(50)], "retry_count": 0}
    assert route_after_collect(state) == "analyse_or_end"


def test_route_stops_broadening_after_max_retries():
    state = {"postings": [{"id": "1"}], "retry_count": 2}
    assert route_after_collect(state) == "analyse_or_end"
