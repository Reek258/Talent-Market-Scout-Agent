"""Unit tests for pure-Python stats."""
from __future__ import annotations

from datetime import datetime, timezone

from src.stats import (
    build_stats,
    compute_confidence,
    compute_demand,
    compute_outlook,
    compute_salary,
    compute_skills,
)


def _posting(**kw):
    base = {
        "id": "1",
        "title": "Data Analyst",
        "company": "Acme",
        "location": "Bangalore",
        "description": "",
        "created": "2026-12-05T00:00:00Z",
        "salary_min": None,
        "salary_max": None,
        "salary_is_predicted": 0,
        "currency": "INR",
    }
    base.update(kw)
    return base


def test_demand_counts_and_employers():
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    postings = [
        _posting(id="1", company="A", created="2026-12-10T00:00:00Z"),
        _posting(id="2", company="A", created="2026-12-05T00:00:00Z"),
        _posting(id="3", company="B", created="2026-10-01T00:00:00Z"),
    ]
    d = compute_demand(postings, total_available=99, now=now)
    assert d["relevant_postings"] == 3
    assert d["total_available"] == 99
    assert d["posted_last_7_days"] == 2
    assert d["posted_older_than_30_days"] == 1
    assert d["unique_employers"] == 2


def test_salary_excludes_predicted_and_computes_percentiles():
    postings = [
        _posting(id="1", salary_min=400000, salary_max=400000),
        _posting(id="2", salary_min=600000, salary_max=600000),
        _posting(id="3", salary_min=800000, salary_max=800000),
        _posting(id="4", salary_min=1000000, salary_max=1000000),
        _posting(id="5", salary_min=1200000, salary_max=1200000),
        _posting(id="6", salary_min=5000000, salary_max=5000000, salary_is_predicted=1),
    ]
    s = compute_salary(postings, target_currency="INR")
    assert s["status"] == "ok"
    assert s["predicted_excluded"] == 1
    assert s["postings_with_disclosed_salary"] == 5
    assert s["median"] == 800000.0
    assert s["p25"] == 600000.0
    assert s["p75"] == 1000000.0


def test_salary_insufficient_when_few_disclosed():
    postings = [_posting(id=str(i), salary_min=None, salary_max=None) for i in range(10)]
    s = compute_salary(postings, target_currency="INR")
    assert s["status"] == "insufficient_data"
    assert s["band"] is None


def test_salary_excludes_hourly_values():
    postings = [_posting(id=str(i), salary_min=100, salary_max=100) for i in range(6)]
    s = compute_salary(postings, target_currency="INR")
    assert s["excluded_period_ambiguous"] == 6
    assert s["status"] == "insufficient_data"


def test_salary_converts_usd_to_inr():
    postings = [_posting(id=str(i), salary_min=100000, salary_max=100000, currency="USD") for i in range(5)]
    s = compute_salary(postings, target_currency="INR")
    assert s["status"] == "ok"
    assert s["median"] == 8300000.0
    assert any("Converted USD to INR" in n for n in s["notes"])


def test_skill_alias_counted_once_per_posting():
    skills = compute_skills(
        [
            {"posting_id": "1", "skills": ["Postgres", "PostgreSQL", "SQL"]},
            {"posting_id": "2", "skills": ["Python"]},
        ]
    )
    names = {s["name"]: s["count"] for s in skills["top_skills"]}
    assert names["PostgreSQL"] == 1
    assert names["SQL"] == 1
    assert names["Python"] == 1
    assert skills["total_postings_analysed"] == 2


def test_confidence_mapping():
    assert compute_confidence(35) == "High"
    assert compute_confidence(15) == "Medium"
    assert compute_confidence(4) == "Low"
    assert compute_confidence(35, has_consistent_signal=False) == "Medium"


def test_outlook_hard_to_fill():
    demand = {"unique_employers": 5, "share_older_than_30_days": 0.5}
    assert compute_outlook(demand, {})["value"] == "Hard to fill"


def test_outlook_competitive():
    demand = {"unique_employers": 40, "share_older_than_30_days": 0.1}
    assert compute_outlook(demand, {})["value"] == "Competitive"


def test_outlook_favourable():
    demand = {"unique_employers": 5, "share_older_than_30_days": 0.1}
    assert compute_outlook(demand, {})["value"] == "Favourable"


def test_build_stats_shape():
    postings = [_posting(id=str(i), salary_min=600000, salary_max=600000) for i in range(6)]
    stats = build_stats(postings, [], total_available=10, target_currency="INR")
    assert set(stats) == {"demand", "salary", "skills", "confidence", "hiring_outlook"}
    assert stats["hiring_outlook"]["value"] in ("Favourable", "Competitive", "Hard to fill")
