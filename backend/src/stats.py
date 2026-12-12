"""Pure-Python stats: demand, salary, skills."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from statistics import median
from typing import Any

from src.config import (
    USD_TO_INR,
    MIN_DISCLOSED_SALARIES,
    CONFIDENCE_HIGH_MIN,
    CONFIDENCE_MEDIUM_MIN,
    HARD_TO_FILL_OLD_SHARE,
    COMPETITIVE_EMPLOYER_COUNT,
)

SKILL_ALIASES = {
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "postgre sql": "PostgreSQL",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "py": "Python",
    "python": "Python",
    "ms excel": "Excel",
    "microsoft excel": "Excel",
    "excel": "Excel",
    "powerbi": "Power BI",
    "power bi": "Power BI",
    "aws": "AWS",
    "amazon web services": "AWS",
    "gcp": "GCP",
    "google cloud": "GCP",
    "google cloud platform": "GCP",
    "sql": "SQL",
    "mysql": "MySQL",
    "ms sql": "SQL Server",
    "sql server": "SQL Server",
    "tableau": "Tableau",
    "r": "R",
    "pandas": "Pandas",
    "numpy": "NumPy",
}


def _norm_skill(s: str) -> str:
    raw = " ".join(str(s or "").strip().split())
    key = raw.lower().replace(".", "").replace("-", " ")
    key = " ".join(key.split())
    return SKILL_ALIASES.get(key, raw if raw else "")


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        # Adzuna: 2026-11-06T08:53:55Z
        v = value.replace("Z", "+00:00")
        dt = datetime.fromisoformat(v)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def compute_demand(postings: list[dict], total_available: int = 0, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    created_dates = [_parse_dt(p.get("created")) for p in postings]
    created_dates = [d for d in created_dates if d is not None]
    last_7 = sum(1 for d in created_dates if (now - d).days <= 7)
    last_30 = sum(1 for d in created_dates if (now - d).days <= 30)
    older_30 = sum(1 for d in created_dates if (now - d).days > 30)
    employers = [str(p.get("company") or "").strip() for p in postings if str(p.get("company") or "").strip()]
    top_employers = Counter(employers).most_common(10)
    n = len(postings)
    return {
        "relevant_postings": n,
        "total_available": int(total_available or 0),
        "with_created_date": len(created_dates),
        "posted_last_7_days": last_7,
        "posted_last_30_days": last_30,
        "posted_older_than_30_days": older_30,
        "share_last_7_days": round(last_7 / n, 4) if n else 0.0,
        "share_last_30_days": round(last_30 / n, 4) if n else 0.0,
        "share_older_than_30_days": round(older_30 / len(created_dates), 4) if created_dates else None,
        "unique_employers": len(set(employers)),
        "top_employers": [{"name": name, "count": count} for name, count in top_employers],
    }


def _convert_amount(amount: float, currency: str, target: str, notes: list[str]) -> float | None:
    c = (currency or "").upper()
    t = (target or "").upper()
    if not c or c == t:
        return amount
    if c == "USD" and t in ("INR",):
        notes.append(f"Converted USD to INR at {USD_TO_INR} (configurable).")
        return amount * USD_TO_INR
    if c == "INR" and t == "USD":
        notes.append(f"Converted INR to USD at 1/{USD_TO_INR} (configurable).")
        return amount / USD_TO_INR
    # unsupported conversion
    return None


def _annualize(amount: float, currency: str) -> tuple[float | None, str | None]:
    """Return (annual_amount, exclusion_reason). Heuristic: Adzuna is usually annual."""
    c = (currency or "").upper()
    a = float(amount)
    # clearly hourly
    if a <= 500:
        return None, "excluded_value_looks_hourly"
    # likely monthly for INR/USD ranges where annual would be much larger
    if c == "INR" and a <= 200000:
        # could be monthly salary (e.g. 50000/month) but ambiguous; exclude to be safe
        return None, "excluded_value_looks_monthly_or_ambiguous"
    if c == "USD" and a <= 30000:
        return None, "excluded_value_looks_monthly_or_hourly_ambiguous"
    return a, None


def _percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    k = (len(sorted_vals) - 1) * p
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return float(sorted_vals[f])
    return float(sorted_vals[f] + (k - f) * (sorted_vals[c] - sorted_vals[f]))


def compute_salary(postings: list[dict], target_currency: str = "INR") -> dict[str, Any]:
    notes: list[str] = []
    disclosed = []
    predicted_excluded = 0
    missing = 0
    excluded_non_convertible = 0
    excluded_period = 0
    seen_amounts = []

    for p in postings:
        smin = p.get("salary_min")
        smax = p.get("salary_max")
        pred = p.get("salary_is_predicted")
        cur = (p.get("currency") or p.get("salary_currency") or "").upper() or target_currency.upper()
        if smin is None and smax is None:
            missing += 1
            continue
        if pred == 1 or pred is True:
            predicted_excluded += 1
            continue
        # compute representative annual amount for this posting
        vals = [float(x) for x in [smin, smax] if x is not None]
        if not vals:
            missing += 1
            continue
        raw = sum(vals) / len(vals)
        annual, reason = _annualize(raw, cur)
        if annual is None:
            excluded_period += 1
            if reason:
                notes.append(f"Excluded posting {p.get('id')}: {reason} ({raw} {cur}).")
            continue
        converted = _convert_amount(annual, cur, target_currency.upper(), notes)
        if converted is None:
            excluded_non_convertible += 1
            notes.append(f"Excluded posting {p.get('id')}: unsupported currency conversion {cur}->{target_currency}.")
            continue
        seen_amounts.append(converted)
        disclosed.append({
            "id": p.get("id"),
            "value": converted,
            "currency": target_currency.upper(),
            "min": _convert_amount(_annualize(float(smin), cur)[0], cur, target_currency.upper(), []) if smin is not None and _annualize(float(smin), cur)[0] is not None and _convert_amount(_annualize(float(smin), cur)[0], cur, target_currency.upper(), []) is not None else None,
            "max": _convert_amount(_annualize(float(smax), cur)[0], cur, target_currency.upper(), []) if smax is not None and _annualize(float(smax), cur)[0] is not None and _convert_amount(_annualize(float(smax), cur)[0], cur, target_currency.upper(), []) is not None else None,
        })

    n = len(seen_amounts)
    out: dict[str, Any] = {
        "currency": target_currency.upper(),
        "basis": "annual",
        "postings_with_disclosed_salary": n,
        "predicted_excluded": predicted_excluded,
        "missing_salary": missing,
        "excluded_non_convertible": excluded_non_convertible,
        "excluded_period_ambiguous": excluded_period,
        "disclosure_rate": round(n / len(postings), 4) if postings else 0.0,
        "notes": sorted(set(notes)),
    }
    if n < MIN_DISCLOSED_SALARIES:
        out.update({
            "status": "insufficient_data",
            "min": None,
            "p25": None,
            "median": None,
            "p75": None,
            "max": None,
            "band": None,
        })
        return out

    vals = sorted(seen_amounts)
    # outlier trim using IQR fence
    q1 = _percentile(vals, 0.25)
    q3 = _percentile(vals, 0.75)
    iqr = q3 - q1
    lo = q1 - 1.5 * iqr
    hi = q3 + 1.5 * iqr
    trimmed = [v for v in vals if lo <= v <= hi]
    outlier_count = len(vals) - len(trimmed)
    used = trimmed if len(trimmed) >= MIN_DISCLOSED_SALARIES else vals
    if outlier_count > 0 and used is trimmed:
        out["notes"].append(f"Removed {outlier_count} outlier salary value(s) using IQR fence.")
    out["notes"] = sorted(set(out["notes"]))

    used_sorted = sorted(used)
    p25 = _percentile(used_sorted, 0.25)
    p50 = _percentile(used_sorted, 0.50)
    p75 = _percentile(used_sorted, 0.75)
    out.update({
        "status": "ok",
        "min": round(min(used_sorted), 2),
        "p25": round(p25, 2),
        "median": round(p50, 2),
        "p75": round(p75, 2),
        "max": round(max(used_sorted), 2),
        "band": {"low": round(p25, 2), "high": round(p75, 2), "currency": target_currency.upper(), "basis": "annual"},
        "sample_size": len(used_sorted),
        "outliers_removed": outlier_count if used is trimmed else 0,
    })
    return out


def compute_skills(batch_results: list[dict]) -> dict[str, Any]:
    # batch_results items: {"posting_id":..., "skills":[...]} or {"results":[...]}
    counts: Counter[str] = Counter()
    postings_with_skills = 0
    seen_per_posting: dict[str, set[str]] = {}

    def add(posting_id: str, skills: list[Any]):
        pid = str(posting_id or "").strip()
        if not pid:
            return
        bucket = seen_per_posting.setdefault(pid, set())
        clean = []
        for s in skills or []:
            norm = _norm_skill(str(s))
            if not norm:
                continue
            key = norm.lower()
            if key in bucket:
                continue
            bucket.add(key)
            clean.append(norm)
        if clean:
            nonlocal postings_with_skills
            postings_with_skills += 1
            counts.update(clean)

    for item in batch_results or []:
        if isinstance(item, dict) and "results" in item and isinstance(item["results"], list):
            for r in item["results"]:
                if isinstance(r, dict):
                    add(r.get("posting_id") or r.get("id"), r.get("skills") or [])
        elif isinstance(item, dict):
            add(item.get("posting_id") or item.get("id"), item.get("skills") or [])

    total = len(seen_per_posting)
    ranked = []
    for name, count in counts.most_common():
        ranked.append({
            "name": name,
            "count": count,
            "share": round(count / total, 4) if total else 0.0,
        })
    return {
        "total_postings_analysed": total,
        "postings_with_skills": postings_with_skills,
        "top_skills": ranked[:20],
    }


def compute_confidence(evidence_count: int, has_consistent_signal: bool = True) -> str:
    if evidence_count >= CONFIDENCE_HIGH_MIN and has_consistent_signal:
        return "High"
    if evidence_count >= CONFIDENCE_MEDIUM_MIN:
        return "Medium"
    return "Low"


def compute_outlook(demand: dict[str, Any], salary: dict[str, Any]) -> dict[str, Any]:
    employers = int(demand.get("unique_employers") or 0)
    share_old = demand.get("share_older_than_30_days")
    # 1. Hard to fill
    if share_old is not None and share_old >= HARD_TO_FILL_OLD_SHARE:
        return {
            "value": "Hard to fill",
            "reason": f"{round(share_old*100)}% of postings with dates are older than 30 days, suggesting roles stay open longer.",
            "rule": "hard_to_fill_old_share",
        }
    # 2. Competitive
    if employers >= COMPETITIVE_EMPLOYER_COUNT:
        return {
            "value": "Competitive",
            "reason": f"{employers} different employers are hiring for this role in the observed results.",
            "rule": "competitive_employer_count",
        }
    # 3. Favourable
    return {
        "value": "Favourable",
        "reason": "Demand appears present but not highly fragmented across many employers and postings do not show a strong stale-posting signal.",
        "rule": "default_favourable",
    }


def build_stats(postings: list[dict], batch_results: list[dict], total_available: int = 0, target_currency: str = "INR") -> dict[str, Any]:
    demand = compute_demand(postings, total_available=total_available)
    salary = compute_salary(postings, target_currency=target_currency)
    skills = compute_skills(batch_results)
    outlook = compute_outlook(demand, salary)
    confidence = {
        "demand": compute_confidence(demand.get("relevant_postings", 0)),
        "salary": compute_confidence(salary.get("postings_with_disclosed_salary", 0)),
        "skills": compute_confidence(skills.get("total_postings_analysed", 0)),
    }
    return {
        "demand": demand,
        "salary": salary,
        "skills": skills,
        "confidence": confidence,
        "hiring_outlook": outlook,
    }
