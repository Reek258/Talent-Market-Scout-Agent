"""Phase 2 CLI: run graph with interrupt/resume support."""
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

    # handle interrupts
    while "__interrupt__" in result:
        intr = result["__interrupt__"][0]
        payload = intr.value
        print("INTERRUPT:" + json.dumps(payload, ensure_ascii=False))
        questions = payload.get("questions") or []
        for i, q in enumerate(questions, 1):
            print(f"Q{i}: {q}")
        answer = input("Answer> ").strip()
        result = graph.invoke(Command(resume={"answer": answer}), config=config)

    print("DONE")
    print(json.dumps({
        "thread_id": thread_id,
        "status": result.get("status"),
        "request": result.get("request"),
        "clarifications": result.get("clarifications"),
        "clarify_rounds": result.get("clarify_rounds"),
        "assumptions": result.get("assumptions"),
        "plan": result.get("plan"),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
