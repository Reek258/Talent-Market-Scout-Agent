"""Adzuna API client and LangChain tool."""
from __future__ import annotations

from typing import Any

import requests
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception,
)
from langchain_core.tools import tool

from src.config import (
    ADZUNA_APP_ID,
    ADZUNA_APP_KEY,
    ADZUNA_BASE_URL,
    REQUEST_TIMEOUT_SECONDS,
    RESULTS_PER_PAGE,
    MAX_PAGES_PER_CALL,
)
from src.schemas import Posting, SearchResult


class AdzunaError(RuntimeError):
    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


class AdzunaJSONError(ValueError):
    """Adzuna returned a body that is not valid JSON."""


def _require_credentials() -> None:
    if not ADZUNA_APP_ID or not ADZUNA_APP_KEY:
        raise AdzunaError(
            "Missing Adzuna credentials. Set ADZUNA_APP_ID and ADZUNA_APP_KEY in .env."
        )


def _should_retry(exc: BaseException) -> bool:
    if isinstance(exc, (requests.Timeout, requests.ConnectionError)):
        return True
    if isinstance(exc, AdzunaError):
        return exc.retryable
    if isinstance(exc, ValueError):  # bad JSON and similar
        return True
    return False


@retry(
    retry=retry_if_exception(_should_retry),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    reraise=True,
)
def _get(url: str, params: dict[str, Any]) -> dict[str, Any]:
    resp = requests.get(url, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
    if resp.status_code == 429:
        raise AdzunaError("Adzuna rate limit hit (429). Try again later or use cached responses.", retryable=True)
    if resp.status_code >= 500:
        raise AdzunaError(f"Adzuna server error ({resp.status_code}). Retry later.", retryable=True)
    if resp.status_code >= 400:
        raise AdzunaError(f"Adzuna request failed ({resp.status_code}): {resp.text[:200]}", retryable=False)
    try:
        return resp.json()
    except ValueError as e:
        raise AdzunaJSONError(f"Adzuna returned invalid JSON: {e}") from e


def fetch_jobs_page(
    what: str,
    where: str,
    country: str = "in",
    page: int = 1,
    max_days_old: int | None = None,
    results_per_page: int = RESULTS_PER_PAGE,
) -> SearchResult:
    """Fetch one page of jobs from Adzuna."""
    _require_credentials()
    country = (country or "in").strip().lower()
    page = max(1, min(int(page), MAX_PAGES_PER_CALL))
    results_per_page = min(max(int(results_per_page), 1), 50)
    url = f"{ADZUNA_BASE_URL}/{country}/search/{page}"
    params: dict[str, Any] = {
        "app_id": ADZUNA_APP_ID,
        "app_key": ADZUNA_APP_KEY,
        "what": what,
        "where": where,
        "results_per_page": results_per_page,
    }
    if max_days_old is not None:
        params["max_days_old"] = int(max_days_old)

    data = _get(url, params)
    postings: list[Posting] = []
    for item in data.get("results", []):
        loc = item.get("location", {}) or {}
        company = item.get("company", {}) or {}
        area = loc.get("display_name") or ", ".join(loc.get("area", [])[-2:])
        postings.append(
            Posting(
                id=str(item.get("id", "")),
                title=item.get("title", "") or "",
                company=company.get("display_name", "") or "",
                location=area or "",
                description=item.get("description", "") or "",
                created=item.get("created", "") or "",
                salary_min=item.get("salary_min"),
                salary_max=item.get("salary_max"),
                salary_is_predicted=item.get("salary_is_predicted"),
                url=item.get("redirect_url", "") or "",
                currency=(item.get("salary_currency") or "").upper(),
            )
        )
    return SearchResult(
        postings=postings,
        total_available=int(data.get("count", 0) or 0),
        page=page,
    )


# Backward-compatible name used by Phase 1.
def search_jobs(*args, **kwargs) -> SearchResult:
    return fetch_jobs_page(*args, **kwargs)


@tool("search_jobs", response_format="content_and_artifact")
def search_jobs_tool(
    what: str,
    where: str,
    country: str = "in",
    page: int = 1,
    max_days_old: int = 30,
) -> tuple[str, dict[str, Any]]:
    """Search live job postings from Adzuna. Use specific role titles and locations."""
    try:
        result = fetch_jobs_page(
            what=what,
            where=where,
            country=country,
            page=page,
            max_days_old=max_days_old,
        )
    except Exception as e:
        return (f"ERROR: {type(e).__name__}: {e}", {"error": str(e), "postings": [], "total_available": 0})

    postings = [p.model_dump() for p in result.postings]
    summary = (
        f"Fetched {len(postings)} postings (total_available={result.total_available}, "
        f"page={result.page}, what='{what}', where='{where}', country='{country}', max_days_old={max_days_old})."
    )
    return summary, {
        "postings": postings,
        "total_available": result.total_available,
        "page": result.page,
        "query": {"what": what, "where": where, "country": country, "max_days_old": max_days_old},
    }
