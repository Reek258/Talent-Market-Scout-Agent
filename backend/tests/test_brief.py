"""Brief writing: number validation and insufficient-salary handling."""
from __future__ import annotations

from src.nodes.brief import BriefWording, write_brief
from src.schemas import Brief
from src.stats import build_stats
from tests.fakes import FixedWordingLLM, make_postings


def _state(postings, stats):
    return {
        "request": {"role": "Data Analyst", "location": "Bangalore", "currency": "INR"},
        "country_code": "in",
        "postings": postings,
        "batch_results": [{"posting_id": p["id"], "skills": ["SQL"]} for p in postings],
        "total_available": 100,
        "retry_count": 0,
        "assumptions": [],
        "errors": [],
        "clarifications": [],
        "stats": stats,
    }


def test_valid_brief_uses_stats_numbers():
    postings = make_postings(8, salary=True)
    stats = build_stats(postings, _state(postings, {})["batch_results"], total_available=100, target_currency="INR")
    out = write_brief(_state(postings, stats))
    brief = Brief.model_validate(out["brief"])
    assert brief.compensation.median == stats["salary"]["median"]
    assert brief.hiring_outlook.value in ("Favourable", "Competitive", "Hard to fill")
    assert not out["errors"]


def test_unverified_number_is_replaced():
    postings = make_postings(8, salary=True)
    stats = build_stats(postings, _state(postings, {})["batch_results"], total_available=100, target_currency="INR")
    bad = BriefWording(summary="We found 98765 postings paying 9999999 INR.", insights=[], recommendation_title="Data Analyst")
    out = write_brief(_state(postings, stats), llm=FixedWordingLLM(bad))
    assert "98765" not in out["brief"]["summary"]
    assert any("not found in stats" in e for e in out["errors"])


def test_insufficient_salary_note_and_null_band():
    postings = make_postings(8, salary=False)
    stats = build_stats(postings, _state(postings, {})["batch_results"], total_available=100, target_currency="INR")
    out = write_brief(_state(postings, stats))
    comp = out["brief"]["compensation"]
    assert comp["status"] == "insufficient_data"
    assert comp["band"] is None
    assert "Not enough postings state pay" in comp["note"]
