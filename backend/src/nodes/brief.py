"""Brief writing node: numbers from stats, wording from the LLM."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field

from src.config import GEMINI_MODEL, GOOGLE_API_KEY
from src.prompts import BRIEF_SYSTEM
from src.schemas import (
    Brief,
    CompensationSection,
    DemandSection,
    EmployerCount,
    HiringOutlook,
    Insight,
    QAPair,
    Recommendation,
    RunNotes,
    SalaryBand,
    SkillItem,
    SkillsSection,
)
from src.state import GraphState

LIMITATIONS = [
    "Job postings show demand, not candidate supply.",
    "Adzuna descriptions are short snippets, so some skills may be missed.",
    "Country coverage and salary disclosure vary by market.",
    "Paused runs are lost if the server restarts.",
]


class BriefWording(BaseModel):
    summary: str = ""
    insights: list[str] = Field(default_factory=list)
    recommendation_title: str = ""


def _llm(model_name: str | None = None):
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=model_name or GEMINI_MODEL,
        google_api_key=GOOGLE_API_KEY or None,
        temperature=0,
    )


# --- number validation -------------------------------------------------------

_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
_YEAR_RE = re.compile(r"^(19|20)\d{2}$")


def _extract_numbers(text: str) -> list[float]:
    out: list[float] = []
    for raw in _NUM_RE.findall(text or ""):
        try:
            out.append(float(raw.replace(",", "")))
        except ValueError:
            continue
    return out


def _allowed_numbers(stats: dict[str, Any]) -> set[float]:
    allowed: set[float] = set()

    def add(*vals: Any) -> None:
        for v in vals:
            if v is None:
                continue
            try:
                f = float(v)
            except (TypeError, ValueError):
                continue
            allowed.add(round(f, 2))

    demand = stats.get("demand") or {}
    add(
        demand.get("relevant_postings"),
        demand.get("total_available"),
        demand.get("with_created_date"),
        demand.get("posted_last_7_days"),
        demand.get("posted_last_30_days"),
        demand.get("posted_older_than_30_days"),
        demand.get("unique_employers"),
    )
    for key in ("share_last_7_days", "share_last_30_days", "share_older_than_30_days"):
        share = demand.get(key)
        if share is not None:
            add(round(float(share) * 100, 1), round(float(share) * 100))
    for emp in demand.get("top_employers") or []:
        add(emp.get("count"))

    salary = stats.get("salary") or {}
    add(
        salary.get("median"),
        salary.get("p25"),
        salary.get("p75"),
        salary.get("min"),
        salary.get("max"),
        salary.get("sample_size"),
        salary.get("postings_with_disclosed_salary"),
        salary.get("predicted_excluded"),
    )
    rate = salary.get("disclosure_rate")
    if rate is not None:
        add(round(float(rate) * 100, 1), round(float(rate) * 100))

    skills = stats.get("skills") or {}
    add(skills.get("total_postings_analysed"), skills.get("postings_with_skills"))
    for skill in skills.get("top_skills") or []:
        add(skill.get("count"))
        share = skill.get("share")
        if share is not None:
            add(round(float(share) * 100, 1), round(float(share) * 100))

    return allowed


def _has_unverified_number(text: str, allowed: set[float]) -> bool:
    for n in _extract_numbers(text):
        raw = str(int(n)) if n.is_integer() else str(n)
        if _YEAR_RE.match(raw):
            continue
        if n <= 10:  # small words/ordinals like "3 findings" are harmless
            continue
        if any(abs(n - a) <= max(1.0, abs(a) * 0.01) for a in allowed):
            continue
        return True
    return False


# --- wording -----------------------------------------------------------------


def _fallback_summary(role: str, location: str, stats: dict[str, Any]) -> str:
    demand = stats.get("demand") or {}
    outlook = stats.get("hiring_outlook") or {}
    n = int(demand.get("relevant_postings") or 0)
    employers = int(demand.get("unique_employers") or 0)
    outlook_word = str(outlook.get("value") or "Favourable").lower()
    return (
        f"We found {n} relevant postings for {role} near {location or 'the requested location'}, "
        f"spanning {employers} employers. Based on posting recency and employer spread, "
        f"the role looks {outlook_word}. Treat this as directional demand, not candidate supply."
    )


def _get_wording(
    role: str,
    location: str,
    stats: dict[str, Any],
    llm: Any = None,
) -> tuple[BriefWording, list[str]]:
    errors: list[str] = []
    allowed = _allowed_numbers(stats)
    try:
        use_llm = llm or _llm()
        structured = use_llm.with_structured_output(BriefWording)
        wording: BriefWording = structured.invoke(
            [
                ("system", BRIEF_SYSTEM),
                (
                    "human",
                    f"Role: {role}\nLocation: {location}\n"
                    f"Computed statistics (for context only, do not repeat digits): {stats}",
                ),
            ]
        )
    except Exception as e:  # no API key, bad output, network, etc.
        errors.append(f"Brief wording fell back to deterministic text: {type(e).__name__}: {e}")
        return BriefWording(summary=_fallback_summary(role, location, stats)), errors

    text = " ".join([wording.summary, *wording.insights])
    if _has_unverified_number(text, allowed):
        errors.append(
            "LLM wording contained a number not found in stats; replaced summary with deterministic text."
        )
        wording.summary = _fallback_summary(role, location, stats)
        wording.insights = []
    return wording, errors


# --- node --------------------------------------------------------------------


def _build_demand(stats: dict[str, Any]) -> DemandSection:
    d = stats.get("demand") or {}
    conf = (stats.get("confidence") or {}).get("demand", "Low")
    return DemandSection(
        relevant_postings=int(d.get("relevant_postings") or 0),
        total_available=int(d.get("total_available") or 0),
        posted_last_7_days=int(d.get("posted_last_7_days") or 0),
        posted_last_30_days=int(d.get("posted_last_30_days") or 0),
        unique_employers=int(d.get("unique_employers") or 0),
        top_employers=[
            EmployerCount(name=str(e.get("name") or ""), count=int(e.get("count") or 0))
            for e in (d.get("top_employers") or [])
        ],
        confidence=conf,
    )


def _build_compensation(stats: dict[str, Any]) -> CompensationSection:
    s = stats.get("salary") or {}
    conf = (stats.get("confidence") or {}).get("salary", "Low")
    status = s.get("status") or "insufficient_data"
    band = None
    if status == "ok" and s.get("band"):
        band = SalaryBand(
            low=float(s["band"]["low"]),
            high=float(s["band"]["high"]),
            currency=s["band"].get("currency", s.get("currency", "")),
            basis=s["band"].get("basis", "annual"),
        )
    if status == "insufficient_data":
        note = "Not enough postings state pay to give a range."
    else:
        note = f"Based on {int(s.get('sample_size') or s.get('postings_with_disclosed_salary') or 0)} postings with stated pay."
    return CompensationSection(
        status=status,
        currency=str(s.get("currency") or ""),
        median=s.get("median"),
        p25=s.get("p25"),
        p75=s.get("p75"),
        sample_size=int(s.get("sample_size") or s.get("postings_with_disclosed_salary") or 0),
        disclosure_rate=float(s.get("disclosure_rate") or 0.0),
        band=band,
        confidence=conf,
        note=note,
    )


def _build_skills(stats: dict[str, Any]) -> SkillsSection:
    sk = stats.get("skills") or {}
    conf = (stats.get("confidence") or {}).get("skills", "Low")
    return SkillsSection(
        total_postings_analysed=int(sk.get("total_postings_analysed") or 0),
        top_skills=[
            SkillItem(
                name=str(item.get("name") or ""),
                count=int(item.get("count") or 0),
                share=float(item.get("share") or 0.0),
            )
            for item in (sk.get("top_skills") or [])
        ],
        confidence=conf,
    )


def write_brief(state: GraphState, llm: Any = None) -> dict[str, Any]:
    stats = state.get("stats") or {}
    req = state.get("request") or {}
    role = str(req.get("role") or "")
    location = str(req.get("location") or "")
    postings = list(state.get("postings") or [])
    posting_ids = [str(p.get("id")) for p in postings if p.get("id")][:50]

    wording, errors = _get_wording(role, location, stats, llm=llm)

    demand = _build_demand(stats)
    compensation = _build_compensation(stats)
    skills = _build_skills(stats)

    outlook_raw = stats.get("hiring_outlook") or {}
    outlook = HiringOutlook(
        value=outlook_raw.get("value", "Favourable"),
        reason=str(outlook_raw.get("reason") or ""),
        rule=str(outlook_raw.get("rule") or ""),
    )

    evidence_count = demand.relevant_postings
    findings = [f for f in (wording.insights or []) if str(f).strip()][:3]
    if not findings:
        findings = [
            f"{demand.relevant_postings} relevant postings were analysed across {demand.unique_employers} employers."
        ]
    insights = [
        Insight(
            finding=str(f),
            confidence=demand.confidence,
            evidence_count=evidence_count,
            posting_ids=posting_ids,
        )
        for f in findings
    ]

    top_skill_names = [s.name for s in skills.top_skills[:5]]
    recommendation = Recommendation(
        job_title=(wording.recommendation_title or role).strip(),
        salary_band=compensation.band,
        top_skills=top_skill_names,
    )

    qa = [
        QAPair(question=str(c.get("question") or ""), answer=str(c.get("answer") or ""))
        for c in (state.get("clarifications") or [])
        if isinstance(c, dict)
    ]

    assumptions = list(state.get("assumptions") or [])
    errors_all = list(state.get("errors") or []) + errors

    run_notes = RunNotes(
        questions_and_answers=qa,
        postings_analysed=len(postings),
        retries=int(state.get("retry_count") or 0),
        assumptions=assumptions,
        errors=errors_all,
        limitations=LIMITATIONS,
        model=GEMINI_MODEL,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )

    brief = Brief(
        role=role,
        location=location,
        summary=wording.summary or _fallback_summary(role, location, stats),
        demand=demand,
        compensation=compensation,
        skills=skills,
        insights=insights,
        recommendation=recommendation,
        hiring_outlook=outlook,
        run_notes=run_notes,
    )

    return {
        "brief": brief.model_dump(),
        "errors": errors,
        "status": "briefed",
    }


def render(state: GraphState) -> dict[str, Any]:
    from src.render import render_markdown

    brief = state.get("brief") or {}
    markdown = render_markdown(brief)
    return {"markdown": markdown, "status": "rendered"}
