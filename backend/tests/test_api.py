"""FastAPI endpoint tests (mocked graph seams)."""
from __future__ import annotations

from fastapi.testclient import TestClient

import api
from tests.fakes import AmbiguousAssessLLM, install, make_postings


def test_clear_run_returns_done_with_brief(monkeypatch):
    install(monkeypatch, make_postings(40, salary=True))
    with TestClient(api.app) as client:
        resp = client.post("/runs", json={"role": "Data Analyst", "location": "Bangalore"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "done"
    assert data["thread_id"]
    assert data["brief"] and data["markdown"]
    assert data["brief"]["compensation"]["status"] == "ok"


def test_ambiguous_run_pauses_then_resumes(monkeypatch):
    install(monkeypatch, make_postings(40), assess=AmbiguousAssessLLM())
    with TestClient(api.app) as client:
        first = client.post("/runs", json={"role": "Engineer", "location": "Texas"})
        assert first.status_code == 200
        data = first.json()
        assert data["status"] == "needs_input"
        assert 1 <= len(data["questions"]) <= 3
        thread_id = data["thread_id"]

        second = client.post(f"/runs/{thread_id}/resume", json={"answer": "software engineer, Austin"})
        assert second.status_code == 200
        done = second.json()
        assert done["status"] == "done"
        assert done["brief"] and done["markdown"]


def test_resume_unknown_thread_returns_404(monkeypatch):
    install(monkeypatch, make_postings(10))
    with TestClient(api.app) as client:
        resp = client.post("/runs/does-not-exist/resume", json={"answer": "x"})
    assert resp.status_code == 404


def test_cors_allows_frontend_origin(monkeypatch):
    install(monkeypatch, make_postings(5))
    with TestClient(api.app) as client:
        resp = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
