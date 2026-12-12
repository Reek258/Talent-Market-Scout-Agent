"""Search agent nodes."""
from __future__ import annotations

from typing import Any, Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage, RemoveMessage
from langgraph.graph.message import REMOVE_ALL_MESSAGES

from src.config import GEMINI_MODEL, GOOGLE_API_KEY, MAX_SEARCH_CALLS, MIN_RELEVANT_POSTINGS, MAX_BROADEN_RETRIES
from src.state import GraphState
from src.tools.adzuna import search_jobs_tool


SEARCH_SYSTEM = """You are a job-search planner. Use the search_jobs tool to find relevant job postings.

Rules:
- Use the normalized request to choose sensible arguments.
- Prefer specific role title for `what` and city/region for `where`.
- Use the provided country code.
- Start with max_days_old=30 unless the plan suggests otherwise.
- Do not make redundant identical calls.
- Stop calling tools once you have enough results or have tried reasonable variants.
- Return a short text summary when done (no tool calls).
"""


def _llm(model_name: str | None = None):
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=model_name or GEMINI_MODEL,
        google_api_key=GOOGLE_API_KEY or None,
        temperature=0,
    )


def search_agent(state: GraphState, llm=None) -> dict[str, Any]:
    llm = llm or _llm()
    llm_with_tools = llm.bind_tools([search_jobs_tool])

    messages = list(state.get("messages") or [])
    if not messages:
        req = state.get("request") or {}
        plan = state.get("plan") or {}
        messages = [
            SystemMessage(content=SEARCH_SYSTEM),
            HumanMessage(content=(
                f"Find job postings for this request.\n"
                f"Request: {req}\nPlan: {plan}\n"
                f"Country code: {plan.get('country_code') or state.get('country_code') or 'in'}\n"
                f"Use search_jobs tool. When enough info is gathered, respond with a brief summary and no tool calls."
            )),
        ]

    resp = llm_with_tools.invoke(messages)
    return {"messages": [*messages, resp] if not state.get("messages") else [resp], "status": "searching"}


def route_after_search(state: GraphState) -> Literal["tools", "collect_and_dedupe"]:
    messages = list(state.get("messages") or [])
    if not messages:
        return "collect_and_dedupe"
    last = messages[-1]
    tool_calls = getattr(last, "tool_calls", None) or []
    # count how many tool calls have already been made (ToolMessages)
    tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
    if tool_calls and len(tool_msgs) < MAX_SEARCH_CALLS:
        return "tools"
    return "collect_and_dedupe"


def collect_and_dedupe(state: GraphState) -> dict[str, Any]:
    messages = list(state.get("messages") or [])
    raw: list[dict] = []
    total_available = int(state.get("total_available") or 0)
    errors: list[str] = []

    for m in messages:
        if not isinstance(m, ToolMessage):
            continue
        # artifact may be attached by ToolNode
        artifact = getattr(m, "artifact", None)
        if isinstance(artifact, dict):
            raw.extend(artifact.get("postings") or [])
            total_available = max(total_available, int(artifact.get("total_available") or 0))
            if artifact.get("error"):
                errors.append(str(artifact["error"]))
        # fallback: no artifact (shouldn't happen) - ignore to avoid parsing noise

    # include postings already collected in previous passes (broaden retries reset messages)
    existing = list(state.get("postings") or [])
    raw = existing + raw

    # dedupe by id, then normalized title+company+location
    def _norm(s: str) -> str:
        return " ".join(str(s or "").lower().split())

    seen_ids: set[str] = set()
    seen_keys: set[tuple[str, str, str]] = set()
    deduped: list[dict] = []
    for p in raw:
        pid = str(p.get("id") or "").strip()
        key = (_norm(p.get("title")), _norm(p.get("company")), _norm(p.get("location")))
        if pid and pid in seen_ids:
            continue
        if key in seen_keys:
            continue
        if pid:
            seen_ids.add(pid)
        seen_keys.add(key)
        deduped.append(p)

    # basic relevance filter: keep postings whose title contains any role token
    req = state.get("request") or {}
    role = str(req.get("role") or "").lower()
    tokens = [t for t in role.replace("/", " ").replace("-", " ").split() if len(t) > 2]
    relevant = []
    irrelevant = 0
    for p in deduped:
        title = str(p.get("title") or "").lower()
        if not tokens or any(t in title for t in tokens):
            relevant.append(p)
        else:
            irrelevant += 1

    # if filter is too aggressive, fall back
    assumptions = []
    if not relevant and deduped:
        relevant = deduped
        assumptions.append("Relevance title filter removed all postings; kept deduped set.")

    out: dict[str, Any] = {
        "postings": relevant,
        "total_available": total_available,
        "status": "collected",
    }
    if errors:
        out["errors"] = errors
    out["assumptions"] = assumptions + [
        f"Collected {len(raw)} raw postings, {len(deduped)} after dedupe, {len(relevant)} relevant ({irrelevant} filtered)."
    ]
    return out


def route_after_collect(state: GraphState) -> Literal["broaden_search", "analyse_or_end"]:
    postings = state.get("postings") or []
    retries = int(state.get("retry_count") or 0)
    if len(postings) < MIN_RELEVANT_POSTINGS and retries < MAX_BROADEN_RETRIES:
        return "broaden_search"
    return "analyse_or_end"


def broaden_search(state: GraphState) -> dict[str, Any]:
    """Broaden plan and reset messages so search_agent tries again."""
    retries = int(state.get("retry_count") or 0) + 1
    req = state.get("request") or {}
    plan = dict(state.get("plan") or {})
    role = str(req.get("role") or "").strip()
    location = str(plan.get("location") or req.get("location") or "").strip()
    country = str(plan.get("country_code") or state.get("country_code") or "in").lower()

    if retries == 1:
        # add title variants + longer date range
        variants = [role] if role else []
        low = role.lower()
        if "data analyst" in low:
            variants += ["business analyst", "analytics analyst"]
        elif "software engineer" in low or "engineer" in low:
            variants += ["software developer", "backend engineer"]
        elif role:
            variants += [f"junior {role}", f"senior {role}"]
        # dedupe variants
        seen = set()
        role_queries = []
        for v in variants:
            vv = " ".join(v.split()).strip()
            if vv and vv.lower() not in seen:
                seen.add(vv.lower()); role_queries.append(vv)
        plan["role_queries"] = role_queries[:4] or [role]
        plan["max_days_old"] = 60
        note = f"Retry {retries}: broadened title variants to {plan['role_queries']} and max_days_old=60."
    else:
        # widen location (city -> region/state) but never change country
        loc_lower = location.lower()
        widened = location
        if "bangalore" in loc_lower or "bengaluru" in loc_lower:
            widened = "Karnataka"
        elif "austin" in loc_lower:
            widened = "Texas"
        elif "mumbai" in loc_lower:
            widened = "Maharashtra"
        elif "delhi" in loc_lower:
            widened = "Delhi NCR"
        plan["location"] = widened
        plan["max_days_old"] = 60
        note = f"Retry {retries}: widened location from '{location}' to '{widened}' (country unchanged: {country})."

    # reset messages so search_agent starts a new search pass with updated plan
    return {
        "retry_count": retries,
        "plan": plan,
        "messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES)],
        "status": "broadened",
        "assumptions": [note],
    }
