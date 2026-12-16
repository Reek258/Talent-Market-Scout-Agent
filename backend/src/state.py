"""Typed graph state."""
from __future__ import annotations

from typing import Annotated, Any, Literal, Optional, TypedDict
from operator import add

from langgraph.graph.message import add_messages


class Request(TypedDict, total=False):
    role: str
    location: str
    seniority: str
    work_mode: str
    currency: str
    details: str


class Clarification(TypedDict, total=False):
    question: str
    answer: str


class Plan(TypedDict, total=False):
    role_queries: list[str]
    location: str
    country_code: str
    max_days_old: int
    target_count: int
    notes: str


class GraphState(TypedDict, total=False):
    # input
    request: Request
    country_code: str

    # clarification
    clarifications: Annotated[list[Clarification], add]
    clarify_rounds: int
    pending_questions: list[str]
    last_answer: str

    # planning/search
    plan: Plan
    messages: Annotated[list[Any], add_messages]
    postings: list[dict]
    total_available: int
    retry_count: int

    # analysis/output
    batch_results: Annotated[list[dict], add]
    stats: dict
    brief: dict
    markdown: str
    assumptions: Annotated[list[str], add]
    errors: Annotated[list[str], add]

    # control
    status: str
