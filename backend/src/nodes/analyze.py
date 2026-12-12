"""Analysis nodes: batch skill extraction + merge/stats."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field
from langchain_core.messages import SystemMessage, HumanMessage

from src.config import BATCH_SIZE, GEMINI_MODEL, GOOGLE_API_KEY
from src.prompts import EXTRACT_SKILLS_SYSTEM
from src.state import GraphState
from src.stats import build_stats


class PostingSkills(BaseModel):
    posting_id: str
    skills: list[str] = Field(default_factory=list)


class BatchSkillsResult(BaseModel):
    results: list[PostingSkills] = Field(default_factory=list)


def _llm(model_name: str | None = None):
    from langchain_google_genai import ChatGoogleGenerativeAI
    return ChatGoogleGenerativeAI(
        model=model_name or GEMINI_MODEL,
        google_api_key=GOOGLE_API_KEY or None,
        temperature=0,
    )


def prepare_batches(state: GraphState) -> dict[str, Any]:
    postings = list(state.get("postings") or [])
    # no-op node; batches are fanned out by conditional edge
    return {"status": "analysing", "assumptions": [f"Prepared {((len(postings)-1)//BATCH_SIZE)+1 if postings else 0} analysis batch(es) of up to {BATCH_SIZE}."]}


def fan_out_batches(state: GraphState):
    from langgraph.types import Send
    postings = list(state.get("postings") or [])
    if not postings:
        return [Send("merge_and_compute", state)]
    sends = []
    for i in range(0, len(postings), BATCH_SIZE):
        batch = postings[i:i+BATCH_SIZE]
        sends.append(Send("analyse_batch", {"batch": batch, "batch_index": i // BATCH_SIZE}))
    return sends


def analyse_batch(state: dict[str, Any], llm=None) -> dict[str, Any]:
    batch = list(state.get("batch") or [])
    batch_index = state.get("batch_index")
    if not batch:
        return {"batch_results": []}

    lines = []
    for p in batch:
        lines.append({
            "posting_id": str(p.get("id")),
            "title": p.get("title"),
            "company": p.get("company"),
            "description": (p.get("description") or "")[:800],
        })
    msg = [
        ("system", EXTRACT_SKILLS_SYSTEM),
        ("human", f"Extract skills for these postings (JSON array):\n{lines}"),
    ]

    def _invoke(model_name: str | None = None):
        use_llm = llm or _llm(model_name=model_name)
        structured = use_llm.with_structured_output(BatchSkillsResult)
        return structured.invoke(msg)

    last_err = None
    # retry once on same model
    for attempt in range(2):
        try:
            res: BatchSkillsResult = _invoke()
            results = [r.model_dump() for r in res.results]
            seen = {str(r.get("posting_id")) for r in results}
            for p in batch:
                pid = str(p.get("id"))
                if pid not in seen:
                    results.append({"posting_id": pid, "skills": []})
            return {"batch_results": [{"batch_index": batch_index, "results": results}]}
        except Exception as e:
            last_err = e

    # fallback model attempt (only when not using injected mock llm)
    if llm is None:
        try:
            res: BatchSkillsResult = _invoke(model_name="gemini-2.5-flash")
            results = [r.model_dump() for r in res.results]
            seen = {str(r.get("posting_id")) for r in results}
            for p in batch:
                pid = str(p.get("id"))
                if pid not in seen:
                    results.append({"posting_id": pid, "skills": []})
            return {
                "batch_results": [{"batch_index": batch_index, "results": results, "fallback_model": "gemini-2.5-flash"}],
                "assumptions": [f"Batch {batch_index} used fallback model after extraction failure."],
            }
        except Exception as e:
            last_err = e

    # skip batch but keep ids
    fallback = [{"posting_id": str(p.get("id")), "skills": []} for p in batch]
    return {
        "batch_results": [{"batch_index": batch_index, "results": fallback, "error": str(last_err)}],
        "errors": [f"Batch {batch_index} skill extraction skipped after retries/fallback: {type(last_err).__name__}: {last_err}"],
    }


def merge_and_compute(state: GraphState) -> dict[str, Any]:
    postings = list(state.get("postings") or [])
    batch_results = list(state.get("batch_results") or [])
    total_available = int(state.get("total_available") or 0)
    target_currency = ((state.get("request") or {}).get("currency") or "local")
    # resolve local currency
    if target_currency.lower() == "local":
        cc = (state.get("country_code") or "in").lower()
        target_currency = "INR" if cc == "in" else "USD"
    stats = build_stats(postings, batch_results, total_available=total_available, target_currency=target_currency)
    return {"stats": stats, "status": "computed"}
