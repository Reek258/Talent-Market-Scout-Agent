"""Markdown rendering tests."""
from __future__ import annotations

from src.nodes.brief import write_brief, render
from src.stats import build_stats
from tests.fakes import make_postings


def _state(postings):
    batch_results = [{"posting_id": p["id"], "skills": ["SQL", "Python"]} for p in postings]
    stats = build_stats(postings, batch_results, total_available=120, target_currency="INR")
    return {
        "request": {"role": "Data Analyst", "location": "Bangalore", "currency": "INR"},
        "postings": postings,
        "batch_results": batch_results,
        "total_available": 120,
        "retry_count": 1,
        "assumptions": ["Assumption A"],
        "errors": [],
        "clarifications": [{"question": "Which city?", "answer": "Bangalore"}],
        "stats": stats,
    }


def test_render_has_all_sections_and_attribution():
    postings = make_postings(10, salary=True)
    out = write_brief(_state(postings))
    md = render({"brief": out["brief"]})["markdown"]
    for header in ["## Demand", "## Pay", "## Skills", "## Insights", "## Recommendation", "## Run notes"]:
        assert header in md
    assert "Jobs by Adzuna" in md
    assert "Which city?" in md
    assert "Assumption A" in md


def test_render_insufficient_salary_message():
    postings = make_postings(10, salary=False)
    out = write_brief(_state(postings))
    md = render({"brief": out["brief"]})["markdown"]
    assert "Not enough postings state pay" in md or "insufficient" in md.lower()
