"""Adzuna client error-handling tests (mocked HTTP)."""
from __future__ import annotations

import requests
import pytest
from tenacity import wait_none

from src.tools import adzuna
from src.tools.adzuna import AdzunaError, AdzunaJSONError, _get, fetch_jobs_page, search_jobs_tool


class FakeResp:
    def __init__(self, status: int, data: dict | None = None, json_exc: Exception | None = None, text: str = ""):
        self.status_code = status
        self._data = data or {}
        self._json_exc = json_exc
        self.text = text

    def json(self):
        if self._json_exc is not None:
            raise self._json_exc
        return self._data


@pytest.fixture(autouse=True)
def _fast_retries(monkeypatch):
    monkeypatch.setattr(adzuna._get.retry, "wait", wait_none())


def test_429_retries_three_times_then_raises(monkeypatch):
    calls = {"n": 0}

    def fake_get(*a, **k):
        calls["n"] += 1
        return FakeResp(429)

    monkeypatch.setattr(adzuna.requests, "get", fake_get)
    with pytest.raises(AdzunaError) as exc:
        _get("http://x", {})
    assert calls["n"] == 3
    assert exc.value.retryable is True


def test_500_retries_three_times_then_raises(monkeypatch):
    calls = {"n": 0}

    def fake_get(*a, **k):
        calls["n"] += 1
        return FakeResp(500)

    monkeypatch.setattr(adzuna.requests, "get", fake_get)
    with pytest.raises(AdzunaError):
        _get("http://x", {})
    assert calls["n"] == 3


def test_timeout_retries_three_times(monkeypatch):
    calls = {"n": 0}

    def fake_get(*a, **k):
        calls["n"] += 1
        raise requests.Timeout("slow")

    monkeypatch.setattr(adzuna.requests, "get", fake_get)
    with pytest.raises(requests.Timeout):
        _get("http://x", {})
    assert calls["n"] == 3


def test_bad_json_retries_then_raises(monkeypatch):
    calls = {"n": 0}

    def fake_get(*a, **k):
        calls["n"] += 1
        return FakeResp(200, json_exc=ValueError("no json"))

    monkeypatch.setattr(adzuna.requests, "get", fake_get)
    with pytest.raises(AdzunaJSONError):
        _get("http://x", {})
    assert calls["n"] == 3


def test_400_is_not_retried(monkeypatch):
    calls = {"n": 0}

    def fake_get(*a, **k):
        calls["n"] += 1
        return FakeResp(400, text="bad request")

    monkeypatch.setattr(adzuna.requests, "get", fake_get)
    with pytest.raises(AdzunaError) as exc:
        _get("http://x", {})
    assert calls["n"] == 1
    assert exc.value.retryable is False


def test_missing_credentials_raises_clear_error(monkeypatch):
    monkeypatch.setattr(adzuna, "ADZUNA_APP_ID", "")
    monkeypatch.setattr(adzuna, "ADZUNA_APP_KEY", "")
    with pytest.raises(AdzunaError) as exc:
        fetch_jobs_page("Data Analyst", "Bangalore")
    assert "Missing Adzuna credentials" in str(exc.value)


def test_tool_returns_error_artifact_on_failure(monkeypatch):
    def boom(*a, **k):
        raise AdzunaError("Adzuna server error (500). Retry later.", retryable=True)

    monkeypatch.setattr(adzuna, "fetch_jobs_page", boom)
    content, artifact = search_jobs_tool.func(what="Data Analyst", where="Bangalore")
    assert "ERROR" in content
    assert artifact["postings"] == []
    assert "500" in artifact["error"]
