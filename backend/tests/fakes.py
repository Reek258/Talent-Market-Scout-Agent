"""Shared fakes for graph tests."""
from __future__ import annotations

import ast

from langchain_core.messages import AIMessage, ToolMessage

from src.nodes.analyze import BatchSkillsResult, PostingSkills
from src.nodes.brief import BriefWording
from src.nodes.intake import AssessResult, NormalizedRequest
from src.schemas import Posting, SearchResult


class ClearAssessLLM:
    def with_structured_output(self, schema):
        class S:
            def invoke(self, messages):
                return AssessResult(
                    is_clear=True,
                    questions=[],
                    normalized_request=NormalizedRequest(
                        role="Data Analyst", location="Bangalore"
                    ),
                    assumptions=[],
                )

        return S()


class AmbiguousAssessLLM:
    """Not clear on the first round; clear once a clarification is recorded."""

    def with_structured_output(self, schema):
        class S:
            def invoke(self, messages):
                text = str(messages[-1][1])
                if "Clarify rounds used: 0" in text:
                    return AssessResult(
                        is_clear=False,
                        questions=["Which kind of engineer?", "Which city in Texas?"],
                        normalized_request=NormalizedRequest(role="Engineer", location="Texas"),
                        assumptions=[],
                    )
                return AssessResult(
                    is_clear=True,
                    questions=[],
                    normalized_request=NormalizedRequest(
                        role="Software Engineer", location="Austin"
                    ),
                    assumptions=[],
                )

        return S()


class OneCallSearchLLM:
    """Makes a single search tool call, then a final summary."""

    def __init__(self):
        self.calls = 0

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.calls += 1
        if messages and isinstance(messages[-1], ToolMessage):
            return AIMessage(content="done")
        return AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "search_jobs",
                    "args": {"what": "Data Analyst", "where": "Bangalore", "country": "in", "page": 1, "max_days_old": 30},
                    "id": f"c{self.calls}",
                    "type": "tool_call",
                }
            ],
        )


class ExtractAllLLM:
    """Extracts SQL+Python for every posting id found in the prompt."""

    def with_structured_output(self, schema):
        return self

    def invoke(self, messages):
        text = messages[1][1]
        start = text.find("[")
        arr = ast.literal_eval(text[start:]) if start != -1 else []
        return BatchSkillsResult(
            results=[
                PostingSkills(posting_id=str(x["posting_id"]), skills=["SQL", "Python"])
                for x in arr
            ]
        )


class BadExtractLLM:
    """Always raises, to exercise retry/skip fallback."""

    def with_structured_output(self, schema):
        return self

    def invoke(self, messages):
        raise ValueError("malformed LLM output")


class FixedWordingLLM:
    def __init__(self, wording: BriefWording | None = None):
        self._wording = wording or BriefWording(
            summary="Steady demand for analysts across several employers.",
            insights=["SQL appears in most postings."],
            recommendation_title="Data Analyst",
        )

    def with_structured_output(self, schema):
        wording = self._wording

        class S:
            def invoke(self, messages):
                return wording

        return S()


def make_postings(n: int, salary: bool = False, prefix: str = "p") -> list[dict]:
    rows = []
    for i in range(n):
        rows.append(
            {
                "id": f"{prefix}{i}",
                "title": "Data Analyst",
                "company": f"C{i}",
                "location": "Bangalore",
                "description": "SQL Python",
                "created": "2026-12-05T00:00:00Z",
                "salary_min": (400000 + i * 10000) if salary else None,
                "salary_max": (400000 + i * 10000) if salary else None,
                "salary_is_predicted": 0,
                "url": "",
                "currency": "INR",
            }
        )
    return rows


def install(monkeypatch, postings, assess=None, search=None, extract=None, wording=None):
    """Patch every LLM seam and the Adzuna fetch with in-memory fakes."""
    monkeypatch.setattr("src.nodes.intake._llm", lambda *a, **k: (assess or ClearAssessLLM()))
    monkeypatch.setattr("src.nodes.search._llm", lambda *a, **k: (search or OneCallSearchLLM()))
    monkeypatch.setattr("src.nodes.analyze._llm", lambda *a, **k: (extract or ExtractAllLLM()))
    monkeypatch.setattr("src.nodes.brief._llm", lambda *a, **k: (wording or FixedWordingLLM()))
    monkeypatch.setattr(
        "src.tools.adzuna.fetch_jobs_page",
        lambda *a, **k: SearchResult(
            postings=[Posting(**p) for p in postings],
            total_available=len(postings),
            page=1,
        ),
    )
