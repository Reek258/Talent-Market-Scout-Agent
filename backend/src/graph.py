"""Graph wiring."""
from __future__ import annotations

from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode

from src.state import GraphState
from src.nodes.intake import intake, assess_request, ask_user, route_after_assess
from src.nodes.plan import plan_search
from src.nodes.search import search_agent, route_after_search, collect_and_dedupe, route_after_collect, broaden_search
from src.nodes.analyze import prepare_batches, fan_out_batches, analyse_batch, merge_and_compute
from src.nodes.brief import write_brief, render
from src.tools.adzuna import search_jobs_tool


def _end_node(state: GraphState) -> dict:
    return {"status": "done"}


def build_graph(checkpointer=None):
    from langgraph.checkpoint.memory import MemorySaver

    g = StateGraph(GraphState)
    g.add_node("intake", intake)
    g.add_node("assess_request", assess_request)
    g.add_node("ask_user", ask_user)
    g.add_node("plan_search", plan_search)
    g.add_node("search_agent", search_agent)
    g.add_node("tools", ToolNode([search_jobs_tool]))
    g.add_node("collect_and_dedupe", collect_and_dedupe)
    g.add_node("broaden_search", broaden_search)
    g.add_node("prepare_batches", prepare_batches)
    g.add_node("analyse_batch", analyse_batch)
    g.add_node("merge_and_compute", merge_and_compute)
    g.add_node("write_brief", write_brief)
    g.add_node("render", render)
    g.add_node("end_node", _end_node)

    g.add_edge(START, "intake")
    g.add_edge("intake", "assess_request")
    g.add_conditional_edges("assess_request", route_after_assess, {
        "ask_user": "ask_user",
        "plan_search": "plan_search",
    })
    g.add_edge("ask_user", "assess_request")
    g.add_edge("plan_search", "search_agent")
    g.add_conditional_edges("search_agent", route_after_search, {
        "tools": "tools",
        "collect_and_dedupe": "collect_and_dedupe",
    })
    g.add_edge("tools", "search_agent")
    g.add_conditional_edges("collect_and_dedupe", route_after_collect, {
        "broaden_search": "broaden_search",
        "analyse_or_end": "prepare_batches",
    })
    g.add_edge("broaden_search", "search_agent")
    g.add_conditional_edges("prepare_batches", fan_out_batches, ["analyse_batch", "merge_and_compute"])
    g.add_edge("analyse_batch", "merge_and_compute")
    g.add_edge("merge_and_compute", "write_brief")
    g.add_edge("write_brief", "render")
    g.add_edge("render", "end_node")
    g.add_edge("end_node", END)

    return g.compile(checkpointer=checkpointer or MemorySaver())


graph = None


def get_graph():
    global graph
    if graph is None:
        graph = build_graph()
    return graph
