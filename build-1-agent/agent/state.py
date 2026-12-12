"""
agent/state.py — LangGraph state schema.

Long-term memory (Cosmos DB user-memories container):
    - Extraction: memory_extraction node (final node, side-effect only)
    - Loading: analyst node injects facts as system message context
    - /memory command: displays facts with delete actions

State flow:
    analyst           → entity resolution, skill routing, results, final_answer
    chart_generator   → sets chart_spec
    memory_extraction → side-effect only (writes to Cosmos)
"""

from __future__ import annotations

from typing import Annotated, Any, NotRequired, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class InputState(TypedDict):
    """Public input schema — the only fields exposed in LangGraph Studio."""
    messages: Annotated[list[BaseMessage], add_messages]
    user_id: NotRequired[str]
    response_language: NotRequired[str]  # "English" (default) or "Hindi"
    enable_charts: NotRequired[bool]  # True (default) or False


class AgentState(TypedDict):
    # ── Identity ────────────────────────────────────────────────────────────
    user_id: str
    response_language: str  # "English" | "Hindi"

    # ── Conversation ────────────────────────────────────────────────────────
    # Human/AI turns only; tool calls stay local to each node.
    messages: Annotated[list[BaseMessage], add_messages]

    # ── analyst outputs ──────────────────────────────────────────────────────
    skill_name: str | None          # e.g. "sales_line_item" — for Langsmith tracing
    resolved_account_ids: list[int] | None  # canonical resolved account IDs used for skill mapping
    resolved_product_ids: list[int] | None  # canonical resolved product IDs used for skill mapping
    results: list[dict] | None      # current-turn raw SQL rows passed to chart_generator
    results_meta: list[dict[str, Any]] | None  # per-skill-call row metadata for chart context
    results_history: list[dict] | None  # cumulative cross-turn rows (uncapped)
    final_answer: str | None        # text response — added to messages as AIMessage
    user_query: str | None          # latest user query for downstream nodes

    # ── chart output (overwritten each turn) ─────────────────────────────────
    chart_spec: dict[str, Any] | None

    # ── user preferences (session-level) ─────────────────────────────────────
    enable_charts: bool
