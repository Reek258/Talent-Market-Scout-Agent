"""Render a Brief (JSON/dict) to Markdown."""
from __future__ import annotations

from typing import Any

from src.schemas import Brief


def _money(value: float | None, currency: str) -> str:
    if value is None:
        return "n/a"
    return f"{value:,.0f} {currency}".strip()


def _pct(share: float | None) -> str:
    if share is None:
        return "n/a"
    return f"{round(share * 100)}%"


def render_markdown(brief: Brief | dict[str, Any]) -> str:
    if isinstance(brief, dict):
        brief = Brief.model_validate(brief)

    lines: list[str] = []
    title = ", ".join(x for x in [brief.role, brief.location] if x) or "Talent market brief"
    lines.append(f"# {title}")
    lines.append("")
    lines.append(f"**{brief.hiring_outlook.value}**: {brief.hiring_outlook.reason}")
    lines.append("")
    if brief.summary:
        lines.append(brief.summary)
        lines.append("")

    # Demand
    d = brief.demand
    lines.append("## Demand")
    lines.append(f"- Relevant postings analysed: **{d.relevant_postings}**")
    lines.append(f"- Total available on Adzuna: **{d.total_available}**")
    lines.append(f"- Posted in last 7 days: **{d.posted_last_7_days}**")
    lines.append(f"- Posted in last 30 days: **{d.posted_last_30_days}**")
    lines.append(f"- Unique employers: **{d.unique_employers}**")
    if d.top_employers:
        top = ", ".join(f"{e.name} ({e.count})" for e in d.top_employers[:5])
        lines.append(f"- Top employers: {top}")
    lines.append(f"- Confidence: **{d.confidence}**")
    lines.append("")

    # Compensation
    c = brief.compensation
    lines.append("## Pay")
    if c.status == "ok" and c.band:
        lines.append(
            f"- Band (25th-75th pct): **{_money(c.band.low, c.band.currency)} - "
            f"{_money(c.band.high, c.band.currency)}**"
        )
        lines.append(f"- Median: **{_money(c.median, c.currency)}**")
        lines.append(f"- Sample size: **{c.sample_size}** postings with stated pay")
        lines.append(f"- Pay disclosure rate: **{_pct(c.disclosure_rate)}**")
    else:
        lines.append(f"- {c.note}")
    lines.append(f"- Confidence: **{c.confidence}**")
    lines.append("")

    # Skills
    s = brief.skills
    lines.append("## Skills")
    if s.top_skills:
        for skill in s.top_skills[:10]:
            lines.append(f"- {skill.name} - {_pct(skill.share)} ({skill.count})")
    else:
        lines.append("- No skills were extracted.")
    lines.append(f"- Confidence: **{s.confidence}**")
    lines.append("")

    # Insights
    lines.append("## Insights")
    if brief.insights:
        for ins in brief.insights:
            lines.append(
                f"- {ins.finding} _[{ins.confidence}, {ins.evidence_count} postings]_"
            )
    else:
        lines.append("- No insights.")
    lines.append("")

    # Recommendation
    r = brief.recommendation
    lines.append("## Recommendation")
    lines.append(f"- Suggested job title: **{r.job_title or 'n/a'}**")
    if r.salary_band:
        lines.append(
            f"- Salary band: **{_money(r.salary_band.low, r.salary_band.currency)} - "
            f"{_money(r.salary_band.high, r.salary_band.currency)}**"
        )
    else:
        lines.append("- Salary band: not enough disclosed pay")
    if r.top_skills:
        lines.append(f"- Lead skills: {', '.join(r.top_skills)}")
    lines.append("")

    # Run notes
    rn = brief.run_notes
    lines.append("## Run notes")
    if rn.questions_and_answers:
        lines.append("**Clarifications**")
        for qa in rn.questions_and_answers:
            lines.append(f"- Q: {qa.question}")
            lines.append(f"  A: {qa.answer}")
    lines.append(f"- Postings analysed: {rn.postings_analysed}")
    lines.append(f"- Search retries: {rn.retries}")
    if rn.assumptions:
        lines.append("**Assumptions**")
        for a in rn.assumptions:
            lines.append(f"- {a}")
    if rn.errors:
        lines.append("**Errors**")
        for e in rn.errors:
            lines.append(f"- {e}")
    lines.append("**Limitations**")
    for lim in rn.limitations:
        lines.append(f"- {lim}")
    if rn.model:
        lines.append(f"- Model: {rn.model}")
    if rn.generated_at:
        lines.append(f"- Generated: {rn.generated_at}")
    lines.append("")

    lines.append("---")
    lines.append("Jobs by Adzuna")
    return "\n".join(lines)
