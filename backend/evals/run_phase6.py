"""Phase 6 evals: structured brief + number validation + markdown render. Mocked LLM."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.nodes.brief import BriefWording, write_brief, render
from src.schemas import Brief
from src.stats import build_stats


def _postings(with_salary: bool = True):
    base = [
        {"id": "1", "title": "Data Analyst", "company": "Acme", "location": "Bangalore", "description": "SQL Python", "created": "2026-12-05T00:00:00Z", "salary_min": 400000, "salary_max": 400000, "salary_is_predicted": 0, "url": "", "currency": "INR"},
        {"id": "2", "title": "Data Analyst", "company": "Beta", "location": "Bangalore", "description": "SQL", "created": "2026-12-06T00:00:00Z", "salary_min": 600000, "salary_max": 600000, "salary_is_predicted": 0, "url": "", "currency": "INR"},
        {"id": "3", "title": "Data Analyst", "company": "Gamma", "location": "Bangalore", "description": "Python", "created": "2026-12-07T00:00:00Z", "salary_min": 800000, "salary_max": 800000, "salary_is_predicted": 0, "url": "", "currency": "INR"},
        {"id": "4", "title": "Data Analyst", "company": "Delta", "location": "Bangalore", "description": "Excel", "created": "2026-12-08T00:00:00Z", "salary_min": 1000000, "salary_max": 1000000, "salary_is_predicted": 0, "url": "", "currency": "INR"},
        {"id": "5", "title": "Data Analyst", "company": "Epsilon", "location": "Bangalore", "description": "Tableau", "created": "2026-12-09T00:00:00Z", "salary_min": 1200000, "salary_max": 1200000, "salary_is_predicted": 0, "url": "", "currency": "INR"},
        {"id": "6", "title": "Data Analyst", "company": "Zeta", "location": "Bangalore", "description": "SQL", "created": "2026-12-10T00:00:00Z", "salary_min": None, "salary_max": None, "salary_is_predicted": 0, "url": "", "currency": "INR"},
        {"id": "7", "title": "Data Analyst", "company": "Eta", "location": "Bangalore", "description": "Python", "created": "2026-12-11T00:00:00Z", "salary_min": None, "salary_max": None, "salary_is_predicted": 0, "url": "", "currency": "INR"},
    ]
    if not with_salary:
        for p in base:
            p["salary_min"] = None
            p["salary_max"] = None
    return base


def _batch_results():
    return [
        {"posting_id": "1", "skills": ["SQL", "Python"]},
        {"posting_id": "2", "skills": ["SQL"]},
        {"posting_id": "3", "skills": ["Python", "Pandas"]},
        {"posting_id": "4", "skills": ["Excel", "SQL"]},
        {"posting_id": "5", "skills": ["Tableau", "SQL"]},
        {"posting_id": "6", "skills": ["SQL"]},
        {"posting_id": "7", "skills": ["Python"]},
    ]


class FakeWordingLLM:
    def __init__(self, wording: BriefWording):
        self._wording = wording

    def with_structured_output(self, schema):
        wording = self._wording

        class S:
            def invoke(self, messages):
                return wording

        return S()


def _state(stats, postings):
    return {
        "request": {"role": "Data Analyst", "location": "Bangalore", "currency": "INR"},
        "country_code": "in",
        "postings": postings,
        "batch_results": _batch_results(),
        "total_available": 250,
        "retry_count": 1,
        "assumptions": ["Test assumption recorded."],
        "errors": [],
        "clarifications": [{"question": "Which city?", "answer": "Bangalore"}],
        "stats": stats,
    }


def case_valid_brief():
    postings = _postings(with_salary=True)
    stats = build_stats(postings, _batch_results(), total_available=250, target_currency="INR")
    wording = BriefWording(
        summary="Strong, steady demand for analysts across many employers.",
        insights=["SQL is requested in most analyst postings."],
        recommendation_title="Data Analyst",
    )
    out = write_brief(_state(stats, postings), llm=FakeWordingLLM(wording))
    brief = out["brief"]
    model = Brief.model_validate(brief)
    ok = (
        model.compensation.median == stats["salary"]["median"] == 800000.0
        and model.hiring_outlook.value in ("Favourable", "Competitive", "Hard to fill")
        and len(model.insights) >= 1
        and len(model.insights[0].posting_ids) > 0
        and model.recommendation.salary_band is not None
        and model.run_notes.postings_analysed == len(postings)
        and not out.get("errors")
    )
    actual = (
        f"valid=True median={model.compensation.median} outlook={model.hiring_outlook.value} "
        f"insights={len(model.insights)} evidence_ids={len(model.insights[0].posting_ids)} "
        f"band={model.recommendation.salary_band is not None} notes_postings={model.run_notes.postings_analysed} "
        f"errors={out.get('errors')}"
    )
    return ok, actual


def case_number_check():
    postings = _postings(with_salary=True)
    stats = build_stats(postings, _batch_results(), total_available=250, target_currency="INR")
    wording = BriefWording(
        summary="We found 98765 postings paying about 9999999 INR.",
        insights=["Snapshot looks large."],
        recommendation_title="Data Analyst",
    )
    out = write_brief(_state(stats, postings), llm=FakeWordingLLM(wording))
    brief = out["brief"]
    text = brief["summary"] + " " + " ".join(i["finding"] for i in brief["insights"])
    rejected = "98765" not in text and "9999999" not in text
    errored = any("not found in stats" in e for e in out.get("errors") or [])
    ok = rejected and errored and Brief.model_validate(brief) is not None
    actual = f"rejected={rejected} errored={errored} summary='{brief['summary'][:90]}'"
    return ok, actual


def case_render():
    postings = _postings(with_salary=True)
    stats = build_stats(postings, _batch_results(), total_available=250, target_currency="INR")
    wording = BriefWording(
        summary="Strong, steady demand for analysts.",
        insights=["SQL is requested in most postings."],
        recommendation_title="Data Analyst",
    )
    out = write_brief(_state(stats, postings), llm=FakeWordingLLM(wording))
    r = render({"brief": out["brief"]})
    md = r["markdown"]
    required = ["## Demand", "## Pay", "## Skills", "## Insights", "## Recommendation", "## Run notes", "Jobs by Adzuna", "800,000"]
    missing = [x for x in required if x not in md]
    ok = not missing and len(md) > 200
    return ok, f"missing={missing} length={len(md)}"


def case_insufficient_salary():
    postings = _postings(with_salary=False)
    stats = build_stats(postings, _batch_results(), total_available=250, target_currency="INR")
    wording = BriefWording(
        summary="Demand is present but pay is not disclosed.",
        insights=["Few postings share pay details."],
        recommendation_title="Data Analyst",
    )
    out = write_brief(_state(stats, postings), llm=FakeWordingLLM(wording))
    brief = out["brief"]
    comp = brief["compensation"]
    r = render({"brief": brief})
    ok = (
        comp["status"] == "insufficient_data"
        and comp["band"] is None
        and "Not enough postings state pay" in r["markdown"]
    )
    return ok, f"status={comp['status']} band={comp['band']} note_rendered={'Not enough postings state pay' in r['markdown']}"


def main():
    cases = [
        ("P6-brief-valid", "Fixed stats produce a valid Brief with numbers from stats", "7 postings, 5 disclosed (4-12 lakh)", "median=800000, one outlook, insights+ids, band set, no errors", case_valid_brief),
        ("P6-number-check", "LLM wording with numbers not in stats is rejected", "LLM says 98765 postings / 9999999 INR", "bogus numbers removed; error recorded", case_number_check),
        ("P6-render-md", "render produces required markdown sections + attribution", "valid brief", "sections Demand/Pay/Skills/Insights/Recommendation/Run notes + Jobs by Adzuna", case_render),
        ("P6-insufficient-salary", "No disclosed pay yields insufficient_data + null band + note", "postings with no salary", "status=insufficient_data band=None note rendered", case_insufficient_salary),
    ]

    results = []
    for cid, what, inp, expected, fn in cases:
        try:
            ok, actual = fn()
        except Exception as e:
            ok, actual = False, f"ERROR {type(e).__name__}: {e}"
        results.append({"id": cid, "what": what, "input": inp, "expected": expected, "actual": str(actual), "pass": ok})

    print(f"{'ID':<24} {'PASS':<6} EXPECTED")
    print(f"{'':24} {'':6} ACTUAL")
    print("-" * 150)
    for r in results:
        p = {True: "PASS", False: "FAIL", None: "SKIP"}[r["pass"]]
        print(f"{r['id']:<24} {p:<6} {r['expected']}")
        print(f"{'':24} {'':6} {r['actual'][:260]}")

    out = Path(__file__).resolve().parents[1] / "evals" / "results" / "phase6.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Phase 6 Eval Results", "", "Date: 2026-12-13", "", "| ID | What it checks | Input | Expected | Actual | PASS/FAIL |", "|---|---|---|---|---|---|"]
    for r in results:
        p = {True: "PASS", False: "FAIL", None: "SKIP"}[r["pass"]]
        lines.append(f"| {r['id']} | {r['what']} | {r['input']} | {r['expected']} | {r['actual'].replace('|', '/')[:300]} | {p} |")
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved: {out}")
    return 0 if all(r["pass"] is not False for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
