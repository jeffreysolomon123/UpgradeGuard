from langgraph.graph import StateGraph, END
from state import DependencyState
from nodes import (
    changelog_node,
    route_after_changelog,
    diff_fallback_node,
    usage_analysis_node,
    risk_matching_node,
    route_after_risk_matching,
    targeted_recheck_node,
)


def build_graph():
    graph = StateGraph(DependencyState)

    graph.add_node("changelog", changelog_node)
    graph.add_node("diff_fallback", diff_fallback_node)
    graph.add_node("usage_analysis", usage_analysis_node)
    graph.add_node("risk_matching", risk_matching_node)
    graph.add_node("targeted_recheck", targeted_recheck_node)

    graph.set_entry_point("changelog")

    graph.add_conditional_edges(
        "changelog",
        route_after_changelog,
        {
            "trustworthy": "usage_analysis",
            "needs_fallback": "diff_fallback",
        },
    )

    graph.add_edge("diff_fallback", "usage_analysis")
    graph.add_edge("usage_analysis", "risk_matching")

    graph.add_conditional_edges(
        "risk_matching",
        route_after_risk_matching,
        {
            "retry": "targeted_recheck",
            "done": END,
        },
    )

    graph.add_edge("targeted_recheck", "risk_matching")  # loop back

    return graph.compile()
