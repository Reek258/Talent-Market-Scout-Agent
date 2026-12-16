"""FastAPI app for the Talent Market Scout agent.

Run one worker only (in-memory MemorySaver holds paused runs; they are lost on
restart — a known limitation).

    uvicorn api:app --reload --port 8000
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from langgraph.types import Command

from src.graph import build_graph

_graph = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _graph
    _graph = build_graph()
    try:
        yield
    finally:
        _graph = None


app = FastAPI(title="Talent Market Scout", lifespan=lifespan)

_frontend_origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[_frontend_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


class RunRequest(BaseModel):
    role: str
    location: str
    seniority: str = "any"
    work_mode: str = "any"
    currency: str = "local"
    details: str = ""
    country_code: str = "in"


class ResumeRequest(BaseModel):
    answer: str = ""
    answers: list[str] = Field(default_factory=list)


class RunResponse(BaseModel):
    thread_id: str
    status: str
    questions: Optional[list[str]] = None
    brief: Optional[dict[str, Any]] = None
    markdown: Optional[str] = None
    error: Optional[str] = None


def _graph_or_500():
    if _graph is None:
        raise HTTPException(status_code=503, detail="Agent graph is not ready.")
    return _graph


def _payload(thread_id: str, state: dict[str, Any]) -> RunResponse:
    interrupts = state.get("__interrupt__")
    if interrupts:
        value = interrupts[0].value if hasattr(interrupts[0], "value") else {}
        questions = (value or {}).get("questions") or []
        return RunResponse(thread_id=thread_id, status="needs_input", questions=questions)

    brief = state.get("brief")
    # Graph built a brief but nothing could be fetched: surface a clear error.
    if not brief and state.get("errors"):
        return RunResponse(
            thread_id=thread_id,
            status="error",
            error="; ".join(str(e) for e in state.get("errors") or []),
        )
    return RunResponse(
        thread_id=thread_id,
        status=state.get("status") or "done",
        brief=brief,
        markdown=state.get("markdown"),
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/runs", response_model=RunResponse)
def create_run(req: RunRequest) -> RunResponse:
    graph = _graph_or_500()
    initial = {
        "request": {
            "role": req.role,
            "location": req.location,
            "seniority": req.seniority,
            "work_mode": req.work_mode,
            "currency": req.currency,
            "details": req.details,
        },
        "country_code": req.country_code,
    }
    config = {"configurable": {"thread_id": _new_thread_id()}}
    thread_id = config["configurable"]["thread_id"]
    try:
        state = graph.invoke(initial, config=config)
    except Exception as e:  # noqa: BLE001
        return RunResponse(thread_id=thread_id, status="error", error=f"{type(e).__name__}: {e}")
    return _payload(thread_id, state)


@app.post("/runs/{thread_id}/resume", response_model=RunResponse)
def resume_run(thread_id: str, req: ResumeRequest, request: Request) -> RunResponse:
    graph = _graph_or_500()
    config = {"configurable": {"thread_id": thread_id}}

    snapshot = graph.get_state(config)
    if snapshot is None or not getattr(snapshot, "values", None):
        raise HTTPException(status_code=404, detail="Unknown thread_id. Start a new run.")

    answer = req.answer.strip()
    if not answer and req.answers:
        answer = "\n".join(f"{i}. {a}" for i, a in enumerate(req.answers, 1) if a.strip())

    try:
        state = graph.invoke(Command(resume={"answer": answer}), config=config)
    except Exception as e:  # noqa: BLE001
        return RunResponse(thread_id=thread_id, status="error", error=f"{type(e).__name__}: {e}")
    return _payload(thread_id, state)


def _new_thread_id() -> str:
    import uuid

    return str(uuid.uuid4())


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=False, workers=1)
