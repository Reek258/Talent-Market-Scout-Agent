"""Current agent CLI (Phases 1-4): clarify + real search + dedupe + broaden."""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langgraph.types import Command
from src.graph import build_graph


def main() -> int:
    role = sys.argv[1] if len(sys.argv) > 1 else "Data Analyst"
    location = sys.argv[2] if len(sys.argv) > 2 else "Bangalore"
    thread_id = sys.argv[3] if len(sys.argv) > 3 else str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    graph = build_graph()
    state = {"request": {"role": role, "location": location, "seniority": "any", "work_mode": "any", "currency": "local", "details": ""}, "country_code": "in"}
    result = graph.invoke(state, config=config)

    while "__interrupt__" in result:
        intr = result["__interrupt__"][0]
        payload = intr.value
        print("INTERRUPT:" + json.dumps(payload, ensure_ascii=False))
        for i, q in enumerate(payload.get("questions") or [], 1):
            print(f"Q{i}: {q}")
        answer = input("Answer> ").strip()
        result = graph.invoke(Command(resume={"answer": answer}), config=config)

    postings = result.get("postings") or []
    stats = result.get("stats") or {}
    print("DONE")
    print(json.dumps({
        "thread_id": thread_id,
        "status": result.get("status"),
        "request": result.get("request"),
        "plan": result.get("plan"),
        "retry_count": result.get("retry_count"),
        "total_available": result.get("total_available"),
        "postings_count": len(postings),
        "sample_postings": [
            {"title": p.get("title"), "company": p.get("company"), "location": p.get("location"), "salary_min": p.get("salary_min"), "salary_max": p.get("salary_max"), "salary_is_predicted": p.get("salary_is_predicted")}
            for p in postings[:5]
        ],
        "stats": stats,
        "brief": result.get("brief"),
        "assumptions": result.get("assumptions"),
        "errors": result.get("errors"),
    }, ensure_ascii=False, indent=2))
    if result.get("markdown"):
        print("\n----- BRIEF (Markdown) -----\n")
        print(result["markdown"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
