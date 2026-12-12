"""Graph wiring."""
from __future__ import annotations

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver

from src.state import GraphState
from src.nodes.intake import intake, assess_request, ask_user, route_after_assess
from src.nodes.plan import plan_search


def _end_placeholder(state: GraphState) -> dict:
    return {"status": "done_phase2"}


def build_graph(checkpointer=None):
    g = StateGraph(GraphState)
    g.add_node("intake", intake)
    g.add_node("assess_request", assess_request)
    g.add_node("ask_user", ask_user)
    g.add_node("plan_search", plan_search)
    g.add_node("end_phase2", _end_placeholder)

    g.add_edge(START, "intake")
    g.add_edge("intake", "assess_request")
    g.add_conditional_edges("assess_request", route_after_assess, {
        "ask_user": "ask_user",
        "plan_search": "plan_search",
    })
    g.add_edge("ask_user", "assess_request")
    g.add_edge("plan_search", "end_phase2")
    g.add_edge("end_phase2", END)

    return g.compile(checkpointer=checkpointer or MemorySaver())


graph = None


def get_graph():
    global graph
    if graph is None:
        graph = build_graph()
    return graph
