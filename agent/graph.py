from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.memory import InMemoryStore

from agent.nodes import (
    analyze_postings_node,
    approve_plan,
    assess_clarity,
    broaden,
    clarify,
    fetch_postings,
    finalize,
    intake,
    plan_search,
    route_after_approval,
    route_after_assess,
    route_after_fetch,
    route_after_plan,
    write_brief,
)
from agent.state import ScoutState


def build_graph(*, checkpointer=None, store=None):
    builder = StateGraph(ScoutState)
    builder.add_node("intake", intake)
    builder.add_node("assess_clarity", assess_clarity)
    builder.add_node("clarify", clarify)
    builder.add_node("plan_search", plan_search)
    builder.add_node("approve_plan", approve_plan)
    builder.add_node("fetch_postings", fetch_postings)
    builder.add_node("broaden", broaden)
    builder.add_node("analyze_postings", analyze_postings_node)
    builder.add_node("write_brief", write_brief)
    builder.add_node("finalize", finalize)

    builder.add_edge(START, "intake")
    builder.add_edge("intake", "assess_clarity")
    builder.add_conditional_edges(
        "assess_clarity",
        route_after_assess,
        {
            "clarify": "clarify",
            "plan_search": "plan_search",
        },
    )
    builder.add_edge("clarify", "assess_clarity")
    builder.add_conditional_edges(
        "plan_search",
        route_after_plan,
        {
            "approve_plan": "approve_plan",
            "fetch_postings": "fetch_postings",
        },
    )
    builder.add_conditional_edges(
        "approve_plan",
        route_after_approval,
        {
            "plan_search": "plan_search",
            "fetch_postings": "fetch_postings",
        },
    )
    builder.add_conditional_edges(
        "fetch_postings",
        route_after_fetch,
        {
            "analyze_postings": "analyze_postings",
            "broaden": "broaden",
        },
    )
    builder.add_edge("broaden", "fetch_postings")
    builder.add_edge("analyze_postings", "write_brief")
    builder.add_edge("write_brief", "finalize")
    builder.add_edge("finalize", END)

    return builder.compile(
        checkpointer=checkpointer or InMemorySaver(),
        store=store or InMemoryStore(),
    )
