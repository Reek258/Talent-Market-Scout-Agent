"""Adzuna API client."""
from __future__ import annotations

from typing import Any

import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from src.config import (
    ADZUNA_APP_ID,
    ADZUNA_APP_KEY,
    ADZUNA_BASE_URL,
    REQUEST_TIMEOUT_SECONDS,
    RESULTS_PER_PAGE,
)
from src.schemas import Posting, SearchResult


class AdzunaError(RuntimeError):
    pass


def _require_credentials() -> None:
    if not ADZUNA_APP_ID or not ADZUNA_APP_KEY:
        raise AdzunaError(
            "Missing Adzuna credentials. Set ADZUNA_APP_ID and ADZUNA_APP_KEY in .env."
        )


@retry(
    retry=retry_if_exception_type((requests.Timeout, requests.ConnectionError)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    reraise=True,
)
def _get(url: str, params: dict[str, Any]) -> dict[str, Any]:
    resp = requests.get(url, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
    if resp.status_code == 429:
        raise AdzunaError("Adzuna rate limit hit (429). Try again later or use cached responses.")
    if resp.status_code >= 500:
        resp.raise_for_status()
    if resp.status_code >= 400:
        raise AdzunaError(f"Adzuna request failed ({resp.status_code}): {resp.text[:200]}")
    return resp.json()


def search_jobs(
    what: str,
    where: str,
    country: str = "in",
    page: int = 1,
    max_days_old: int | None = None,
    results_per_page: int = RESULTS_PER_PAGE,
) -> SearchResult:
    """Fetch one page of jobs from Adzuna."""
    _require_credentials()
    url = f"{ADZUNA_BASE_URL}/{country}/search/{page}"
    params: dict[str, Any] = {
        "app_id": ADZUNA_APP_ID,
        "app_key": ADZUNA_APP_KEY,
        "what": what,
        "where": where,
        "results_per_page": min(max(results_per_page, 1), 50),
    }
    if max_days_old is not None:
        params["max_days_old"] = max_days_old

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
