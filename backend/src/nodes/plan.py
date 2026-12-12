"""Planning/search placeholders (Phase 2 uses plan stub)."""
from __future__ import annotations

from typing import Any
from src.state import GraphState


def plan_search(state: GraphState) -> dict[str, Any]:
    req = state.get("request") or {}
    role = (req.get("role") or "").strip()
    location = (req.get("location") or "").strip()
    country = (state.get("country_code") or "in").strip().lower()
    plan = {
        "role_queries": [role] if role else [],
        "location": location,
        "country_code": country,
        "max_days_old": 30,
        "target_count": 50,
        "notes": "phase2 placeholder plan",
    }
    return {"plan": plan, "status": "planned"}
