"""Planning node."""
from __future__ import annotations

from typing import Any
from src.state import GraphState
from src.config import TARGET_POSTINGS


def plan_search(state: GraphState) -> dict[str, Any]:
    req = state.get("request") or {}
    role = (req.get("role") or "").strip()
    location = (req.get("location") or "").strip()
    country = (state.get("country_code") or "in").strip().lower()
    # simple country heuristic from location text
    loc_lower = location.lower()
    if any(x in loc_lower for x in ["texas", "usa", "united states", "new york", "california", "austin"]):
        country = "us"
    if any(x in loc_lower for x in ["bangalore", "bengaluru", "india", "mumbai", "delhi", "pune", "hyderabad"]):
        country = "in"
    plan = {
        "role_queries": [role] if role else [],
        "location": location,
        "country_code": country,
        "max_days_old": 30,
        "target_count": TARGET_POSTINGS,
        "notes": "phase3 plan: single query, model may refine via tool args",
    }
    return {"plan": plan, "country_code": country, "status": "planned"}
