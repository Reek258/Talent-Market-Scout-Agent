"""Intake + clarification nodes."""
from __future__ import annotations

from typing import Any, Literal

from langgraph.types import interrupt
from pydantic import BaseModel, Field

from src.config import MAX_CLARIFY_ROUNDS
from src.prompts import ASSESS_REQUEST_SYSTEM
from src.state import GraphState


class NormalizedRequest(BaseModel):
    role: str = ""
    location: str = ""
    seniority: str = "any"
    work_mode: str = "any"
    currency: str = "local"
    details: str = ""


class AssessResult(BaseModel):
    is_clear: bool
    questions: list[str] = Field(default_factory=list)
    normalized_request: NormalizedRequest = Field(default_factory=NormalizedRequest)
    assumptions: list[str] = Field(default_factory=list)


def _llm(model_name: str | None = None):
    # Imported lazily so tests can monkeypatch without needing API key at import time.
    from langchain_google_genai import ChatGoogleGenerativeAI
    from src.config import GEMINI_MODEL, GOOGLE_API_KEY

    return ChatGoogleGenerativeAI(
        model=model_name or GEMINI_MODEL,
        google_api_key=GOOGLE_API_KEY or None,
        temperature=0,
    )


def intake(state: GraphState) -> dict[str, Any]:
    req = dict(state.get("request") or {})
    # normalize empty fields
    for k in ["role", "location", "seniority", "work_mode", "currency", "details"]:
        req.setdefault(k, "")
    req["seniority"] = req.get("seniority") or "any"
    req["work_mode"] = req.get("work_mode") or "any"
    req["currency"] = req.get("currency") or "local"
    return {
        "request": req,
        "clarifications": [],
        "clarify_rounds": 0,
        "assumptions": [],
        "errors": [],
        "status": "intake",
    }


def assess_request(state: GraphState, llm=None) -> dict[str, Any]:
    llm = llm or _llm()
    structured = llm.with_structured_output(AssessResult)
    req = state.get("request") or {}
    clarifications = state.get("clarifications") or []
    rounds = int(state.get("clarify_rounds") or 0)

    user_msg = (
        f"Current request: {req}\n"
        f"Clarifications so far: {clarifications}\n"
        f"Clarify rounds used: {rounds} (max {MAX_CLARIFY_ROUNDS})\n"
        "Decide if this is clear enough to search job postings."
    )
    result: AssessResult = structured.invoke(
        [("system", ASSESS_REQUEST_SYSTEM), ("human", user_msg)]
    )

    updates: dict[str, Any] = {
        "request": {**req, **result.normalized_request.model_dump()},
        "pending_questions": result.questions[:3],
        "status": "assessed",
    }
    if result.assumptions:
        updates["assumptions"] = result.assumptions

    # force progress after max rounds
    force_clear = (not result.is_clear) and rounds >= MAX_CLARIFY_ROUNDS
    if force_clear:
        updates["pending_questions"] = []
        updates["assumptions"] = (result.assumptions or []) + [
            "Request was still vague after max clarification rounds; proceeded with best-effort defaults."
        ]
        updates["status"] = "assessed_forced_clear"
        return updates

    updates["status"] = "clear" if result.is_clear else "needs_clarification"
    return updates


def ask_user(state: GraphState) -> dict[str, Any]:
    questions = list(state.get("pending_questions") or [])
    # interrupt() must be the pause point; no LLM/API calls before this.
    answer = interrupt(
        {
            "type": "clarification_needed",
            "questions": questions,
        }
    )
    # node restarts from beginning on resume; this code runs after resume
    if isinstance(answer, dict):
        answer_text = str(answer.get("answer") or answer.get("text") or "").strip()
    else:
        answer_text = str(answer or "").strip()

    q_text = " | ".join(questions)
    clarification = {"question": q_text, "answer": answer_text}
    rounds = int(state.get("clarify_rounds") or 0) + 1
    return {
        "clarifications": [clarification],
        "clarify_rounds": rounds,
        "last_answer": answer_text,
        "pending_questions": [],
        "status": "clarified",
    }


def route_after_assess(state: GraphState) -> Literal["ask_user", "plan_search"]:
    if state.get("status") == "needs_clarification" and (state.get("pending_questions") or []):
        return "ask_user"
    return "plan_search"
