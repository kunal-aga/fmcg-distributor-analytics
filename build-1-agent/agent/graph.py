"""
graph.py — LangGraph graph definition for the distributor's BI agent.

Flow:
    analyst
        ├─(enable_charts=True)→ chart_generator
        │                        ↓
        └─(enable_charts=False)→ memory_extraction
                                 ↑
    memory_extraction (extract preferences + user facts)
        ↓
       END

analyst: Entity resolution (inline), HITL interrupts, skill routing, answer synthesis.
chart_generator: optional chart spec.
memory_extraction: side-effect only — writes user prefs to Cosmos.
"""

from __future__ import annotations

from langgraph.graph import StateGraph, END

from agent.state import AgentState, InputState
from agent.nodes.analyst import analyst
from agent.nodes.chart_generator import chart_generator
from agent.nodes.memory_extraction import memory_extraction_node


def _route_after_analyst(state: AgentState) -> str:
    """Route to chart generation only when the user preference enables it."""
    return "chart_generator" if state.get("enable_charts", True) else "memory_extraction"


# ── Build graph ────────────────────────────────────────────────────────────────
builder = StateGraph(AgentState, input_schema=InputState)

builder.add_node("analyst", analyst)
builder.add_node("chart_generator", chart_generator)
builder.add_node("memory_extraction", memory_extraction_node)

builder.set_entry_point("analyst")

builder.add_conditional_edges(
    "analyst",
    _route_after_analyst,
    {
        "chart_generator": "chart_generator",
        "memory_extraction": "memory_extraction",
    },
)
builder.add_edge("chart_generator", "memory_extraction")
builder.add_edge("memory_extraction", END)

# ── Compile ────────────────────────────────────────────────────────────────────
# No checkpointer here — langgraph dev / LangGraph Platform injects it.
# main.py compiles with checkpointer=CosmosDBSaver for production.
graph = builder.compile()
