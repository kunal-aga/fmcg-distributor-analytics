"""Main analyst node with skill-first routing and optional SQL fallback.

Core behavior:
1. Reads user query and language preference.
2. Injects memory as a dedicated system message (defaults only).
3. Runs a ReAct loop over skills + resolve_entity tool:
    - resolve_entity can be called on demand when entity references appear.
    - Canonical resolved IDs are maintained as account_id/product_id lists.
    - Skill-specific args (customer_id/supplier_id/account_id) are mapped at call time.
4. If account-oriented skills return no rows, the model retries other account-centric
    skills based on prompt guidance before giving up.
5. Falls back to direct SQL ReAct only when skill path produced no final answer.
"""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Any

from azure.cosmos import CosmosClient
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.config import get_stream_writer
from langgraph.types import interrupt
from langgraph.errors import GraphInterrupt

import config
from agent.state import AgentState
from tools.entity_resolution_tool import resolve_entity
from tools.skills import SKILL_TOOL_MAP, SKILL_TOOLS
from tools.sql_tool import execute_sql_tool

_PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"
logger = logging.getLogger(__name__)
_FOLLOWUP_REFERENTS = {
    "it",
    "its",
    "that",
    "this",
    "those",
    "these",
    "same",
    "above",
    "previous",
    "earlier",
    "them",
} #needed?


# ── Prompt ──────────────────────────────────────────────────────────────────
def _load_prompt() -> str:
    path = _PROMPTS_DIR / "analyst.md"
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        logger.warning("analyst.md not found — using minimal fallback")
        return "You are a data analyst. Use the available skills to answer the user's question."


# ── LLMs ────────────────────────────────────────────────────────────────────
_llm_main = ChatOpenAI(
    model=config.LLM_MODEL,
    temperature=0,
    base_url=config.OPENAI_BASE_URL,
    api_key=config.OPENAI_API_KEY,
    stream_usage=True,
)

_llm_with_sql_tool = _llm_main.bind_tools([execute_sql_tool]) # separate LLM instance for SQL fallback?

# ReAct loop: tool_choice="auto" lets the LLM call multiple skills or respond directly.
_skill_llm_react = _llm_main.bind_tools([*SKILL_TOOLS, resolve_entity], tool_choice="auto")


# ── Cosmos memory ────────────────────────────────────────────────────────────
def _load_memory_context(user_id: str) -> str:
    """Load active user preferences from Cosmos; return as a formatted string."""
    try:
        conn_str = config.COSMOS_DB_CONNECTION_STRING
        if not conn_str:
            return ""
        client = CosmosClient.from_connection_string(conn_str)
        container = (
            client
            .get_database_client(config.COSMOS_DB_DATABASE)
            .get_container_client(config.COSMOS_MEMORIES_CONTAINER)
        )
        docs = list(container.query_items(
            query=(
                "SELECT c.fact FROM c "
                "WHERE c.userId = @uid AND c.status = 'active' "
                "AND (NOT IS_DEFINED(c.type) OR c.type != 'lang_pref') "
                "ORDER BY c.extracted_at DESC"
            ),
            parameters=[{"name": "@uid", "value": user_id}],
        ))
        facts = [d["fact"] for d in docs if d.get("fact")]
        if not facts:
            return ""
        lines = "\n".join(f"  - {f}" for f in facts)
        return f"\n\n## User Preferences (from past conversations)\n{lines}"
    except Exception:
        logger.exception("analyst: failed to load memory for user '%s'", user_id)
        return ""


def _normalize_id_list(value: Any) -> list[int]:
    """Normalize int/list-like inputs into a deduplicated list of ints."""
    if value is None:
        return []
    items = value if isinstance(value, list) else [value]
    out: list[int] = []
    for item in items:
        try:
            item_id = int(item)
        except (TypeError, ValueError):
            continue
        if item_id not in out:
            out.append(item_id)
    return out


def _append_unique(target: list[int], values: list[int]) -> None:
    for val in values:
        if val not in target:
            target.append(val)


def _truncate_text(text: Any, max_chars: int = 900) -> str:
    if isinstance(text, str):
        raw = text
    else:
        try:
            raw = json.dumps(text, default=str)
        except Exception:
            raw = str(text)

    stripped = raw.strip()
    if len(stripped) <= max_chars:
        return stripped
    return stripped[:max_chars].rstrip() + "\n...[truncated for context window]"


def _build_recent_history_messages(
    messages: list[Any],
    latest_human_index: int,
    max_messages: int = 6,
) -> list[Any]:
    """Return recent Human/AI messages before the current query.

    Keeps history lightweight by clipping long turns.
    """
    if latest_human_index <= 0:
        return []

    start = max(0, latest_human_index - max_messages) #TBD: maybe the root cause for duplicate messages into Analyst node after HITL response
    history: list[Any] = []
    for msg in messages[start:latest_human_index]:
        if isinstance(msg, HumanMessage):
            clipped = _truncate_text(msg.content)
            if clipped:
                history.append(HumanMessage(content=clipped))
        elif isinstance(msg, AIMessage):
            clipped = _truncate_text(msg.content)
            if clipped:
                history.append(AIMessage(content=clipped))
    return history


def _is_referential_followup(query: str) -> bool: #signs of over-engineering? maybe let LLM figure this itself with correct message history
    tokens = set(re.findall(r"[a-zA-Z]+", (query or "").lower()))
    return bool(tokens & _FOLLOWUP_REFERENTS)


def _entity_display_name(candidate: dict[str, Any], fallback_prefix: str) -> str:
    """Return a stable human-readable label for HITL options."""
    for field in ("name_cleansed", "name_raw", "base_product_name"):
        value = candidate.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return f"{fallback_prefix} {candidate.get('id', '')}".strip() #whats fallback_prefix?


def _prepare_skill_args(
    skill_name: str,
    raw_args: Any,
    resolved_ids: dict[str, list[int]],
) -> dict[str, Any]:
    """Apply canonical-ID mapping and filter args to each skill schema."""
    args = dict(raw_args or {})

    # account_id can be passed by the model as canonical ID even for sales/purchase skills.
    explicit_account_ids = _normalize_id_list(args.pop("account_id", None))
    explicit_product_ids = _normalize_id_list(args.get("product_id")) #pop vs get()

    # Guard against empty/invalid ID filters from model output (e.g., "", [], None).
    # If these are left in args, they can bypass canonical-ID mapping and cause broad queries.
    if "customer_id" in args:
        normalized_customer_ids = _normalize_id_list(args.get("customer_id"))
        if normalized_customer_ids:
            args["customer_id"] = normalized_customer_ids
        else:
            args.pop("customer_id", None)

    if "supplier_id" in args:
        normalized_supplier_ids = _normalize_id_list(args.get("supplier_id"))
        if normalized_supplier_ids:
            args["supplier_id"] = normalized_supplier_ids
        else:
            args.pop("supplier_id", None)

    if "product_id" in args:
        if explicit_product_ids:
            args["product_id"] = explicit_product_ids
        else:
            args.pop("product_id", None)

    if explicit_account_ids:
        _append_unique(resolved_ids["account_ids"], explicit_account_ids)
    if explicit_product_ids:
        _append_unique(resolved_ids["product_ids"], explicit_product_ids)

    account_ids = explicit_account_ids or resolved_ids["account_ids"]
    product_ids = explicit_product_ids or resolved_ids["product_ids"]

    if skill_name.startswith("sales_") and account_ids and "customer_id" not in args:
        args["customer_id"] = account_ids
    if skill_name.startswith("purchase_") and account_ids and "supplier_id" not in args:
        args["supplier_id"] = account_ids
    if skill_name in {"ledger", "ledger_aggregated"} and account_ids and "account_id" not in args:
        args["account_id"] = account_ids

    # Product canonical IDs map directly where supported.
    if product_ids and "product_id" not in args and skill_name in {
        "sales_line_item",
        "sales_aggregated",
        "purchase_line_item",
        "purchase_aggregated",
        "stock_movement",
        "stock_movement_aggregated",
    }:
        args["product_id"] = product_ids

    skill_tool = SKILL_TOOL_MAP.get(skill_name)
    if skill_tool and skill_tool.args_schema:
        allowed = set(getattr(skill_tool.args_schema, "model_fields", {}).keys())
        args = {k: v for k, v in args.items() if k in allowed}

    return args #useful for clean skill/tool call args, but doesn't langgraph's tool binding and State already do this? 


def _resolve_entity_with_hitl(
    raw_args: Any,
    resolved_ids: dict[str, list[int]],
    hitl_budget: dict[str, int],
) -> dict[str, Any]:
    """Call resolve_entity and optionally run HITL disambiguation for medium confidence."""
    mention = str((raw_args or {}).get("mention", "")).strip()
    if not mention:
        return {"error": "Missing mention for resolve_entity"}

    result = resolve_entity.invoke({"mention": mention})
    accounts = result.get("accounts", [])
    products = result.get("products", [])
    candidates = result.get("candidates", [])

    selected_account_ids: list[int] = []
    selected_product_ids: list[int] = []
    high = config.ENTITY_HIGH_THRESHOLD
    medium = config.ENTITY_MEDIUM_THRESHOLD

    hint_value = str(
        (raw_args or {}).get("entity_group")
        or (raw_args or {}).get("entity_type_hint") #?
        or (raw_args or {}).get("entity_type") #?
        or ""
    ).strip().lower()
    account_hints = {"account", "accounts", "customer", "supplier", "bank", "cash", "ledger", "bank/cash"}
    product_hints = {"product", "products", "item", "sku"}

    hinted_group: str | None
    if hint_value in account_hints:
        hinted_group = "account"
    elif hint_value in product_hints:
        hinted_group = "product"
    else:
        hinted_group = None

    ranked_group = str(result.get("top_entity_group") or "").strip().lower()
    if hinted_group:
        likely_group = hinted_group
    elif ranked_group in {"account", "product", "ambiguous"}:
        likely_group = ranked_group
    elif accounts and not products:
        likely_group = "account"
    elif products and not accounts:
        likely_group = "product"
    elif accounts and products:
        likely_group = "ambiguous"
    else:
        likely_group = "" #overkill? 

    if accounts and likely_group in {"account", "ambiguous", ""}:
        top = accounts[0]
        if top.get("confidence", 0.0) >= high:
            selected_account_ids = [int(top["id"])]
        elif top.get("confidence", 0.0) >= medium and hitl_budget.get("remaining", 0) > 0:
            hitl_budget["remaining"] = max(0, hitl_budget.get("remaining", 0) - 1)
            options = accounts[:5]
            chosen = interrupt({
                "type": "entity_choice",
                "entity_type": "account",
                "question": f"Which account did you mean for '{mention}'?",
                "options": [
                    {
                        "id": c["id"],
                        "name_cleansed": _entity_display_name(c, "Account"),
                        "name_raw": c.get("name_raw"),
                        "entity_type": c.get("entity_type", "account"),
                        "confidence": c.get("confidence", 0),
                    }
                    for c in options
                ],
                "default": options[0]["id"],
            })
            try:
                chosen_id = int(chosen)
            except (TypeError, ValueError):
                chosen_id = None
            if chosen_id is not None:
                selected_account_ids = [chosen_id]

    resolved_primary = bool(selected_account_ids or selected_product_ids)
    if products and likely_group in {"product", "ambiguous", ""} and not resolved_primary: #code redundant for accounts vs products?
        top = products[0]
        if top.get("confidence", 0.0) >= high:
            selected_product_ids = [int(top["id"])]
        elif top.get("confidence", 0.0) >= medium:
            options = products[:5]
            if len(options) == 1:
                selected_product_ids = [int(options[0]["id"])]
            elif hitl_budget.get("remaining", 0) > 0:
                hitl_budget["remaining"] = max(0, hitl_budget.get("remaining", 0) - 1)
                chosen = interrupt({
                    "type": "entity_choice",
                    "entity_type": "product",
                    "question": f"Which product did you mean for '{mention}'?",
                    "options": [
                        {
                            "id": c["id"],
                            "name_cleansed": _entity_display_name(c, "Product"),
                            "name_raw": c.get("name_raw"),
                            "entity_type": "product",
                            "confidence": c.get("confidence", 0),
                        }
                        for c in options
                    ],
                    "default": options[0]["id"],
                })
                try:
                    chosen_id = int(chosen)
                except (TypeError, ValueError):
                    chosen_id = None
                if chosen_id is not None:
                    selected_product_ids = [chosen_id]

    _append_unique(resolved_ids["account_ids"], selected_account_ids)
    _append_unique(resolved_ids["product_ids"], selected_product_ids)

    return {
        "mention": mention,
        "accounts": accounts,
        "products": products,
        "candidates": candidates,
        "top_entity_group": likely_group or None,
        "selected_account_ids": selected_account_ids,
        "selected_product_ids": selected_product_ids,
        "resolved_ids": resolved_ids,
    }


# ── Fallback SQL ReAct loop ──────────────────────────────────────────────────
def _fallback_sql_loop(messages: list, max_calls: int = 3) -> tuple[list[dict], str | None]:
    """Run a bounded ReAct loop using execute_sql_tool as a fallback.

    Returns (rows, final_answer_or_None).
    """
    last_rows: list[dict] = []
    iteration = 0

    while iteration < max_calls:
        response = _llm_with_sql_tool.invoke(messages)
        messages.append(response)

        if not response.tool_calls:
            return last_rows, response.content

        for tc in response.tool_calls: 
            # we know 1 LLM invoke can trigger multiple tool calls, but does it do in single shot and not iterate?
            # seems like LLM invoke doesnt actually call the tool, it just returns a tool call request, 
            iteration += 1
            tool_result = execute_sql_tool.invoke(tc["args"])
            try:
                parsed = json.loads(tool_result)
                if "error" not in parsed:
                    last_rows = parsed.get("all_rows") or parsed.get("rows", [])
                    # Strip all_rows from LLM context (too large)
                    llm_payload = json.dumps(
                        {k: v for k, v in parsed.items() if k != "all_rows"}, default=str
                    )
                    messages.append(ToolMessage(content=llm_payload, tool_call_id=tc["id"]))
                else:
                    messages.append(ToolMessage(content=tool_result, tool_call_id=tc["id"]))
            except (json.JSONDecodeError, TypeError):
                messages.append(ToolMessage(content=tool_result, tool_call_id=tc["id"]))

    # Final answer after exhausting calls
    if messages and hasattr(messages[-1], "content"):
        return last_rows, messages[-1].content
    return last_rows, None


# ── Skill ReAct loop ─────────────────────────────────────────────────────────
_MAX_SKILL_ITERS = max(1, config.MAX_TOOL_CALLS)


def _run_skill_react_loop(
    system_messages: list[SystemMessage],
    history_messages: list[Any],
    human_msg: HumanMessage,
    resolved_ids: dict[str, list[int]],
) -> tuple[list[dict], str | None, str, dict[str, list[int]], list[dict[str, Any]]]:
    """ReAct loop: LLM calls skills sequentially, then synthesises a final answer.

    After each skill result the LLM decides whether to:
      - Call another skill (more data needed)
      - Respond directly with an answer or a clarifying question

    Returns (all_rows, final_answer, last_skill_name, resolved_ids, results_meta).
    """
    messages: list = [*system_messages, *history_messages, human_msg]
    all_rows: list[dict] = []
    results_meta: list[dict[str, Any]] = []
    last_skill = "unknown"
    hitl_budget = {"remaining": 1}
    call_index = 0

    try:
        stream_writer = get_stream_writer()
    except Exception:
        stream_writer = None

    def _emit_skill_progress(event: str, skill_name: str, raw_args: Any, **extra: Any) -> None:
        if not stream_writer:
            return
        payload: dict[str, Any] = {
            "type": "skill_progress",
            "event": event,
            "skill_name": skill_name,
            "raw_args": raw_args,
            "call_index": call_index,
        }
        payload.update(extra)
        try:
            stream_writer(payload)
        except Exception:
            logger.debug("[analyst] failed to emit stream event", exc_info=True)

    for _ in range(_MAX_SKILL_ITERS):
        response = _skill_llm_react.invoke(messages)
        messages.append(response)

        if not response.tool_calls:
            # LLM chose to respond directly — answer or clarifying question
            return all_rows, response.content or None, last_skill, resolved_ids, results_meta

        for tc in response.tool_calls:
            last_skill = tc["name"]
            logger.info("[analyst] react tool_call=%s args=%s", tc["name"], tc["args"])
            if tc["name"] == "resolve_entity":
                try:
                    resolver_payload = _resolve_entity_with_hitl(tc.get("args"), resolved_ids, hitl_budget)
                    payload = json.dumps(resolver_payload, default=str)
                except GraphInterrupt:
                    # HITL disambiguation — let LangGraph runner handle it
                    raise
                except Exception as exc:
                    logger.error("[analyst] resolve_entity failed: %s", exc)
                    return (
                        all_rows,
                        "Entity resolution is temporarily unavailable due to a system issue. Please try again in a moment.",
                        last_skill,
                        resolved_ids,
                        results_meta,
                    )
                messages.append(ToolMessage(content=payload, tool_call_id=tc["id"]))
                continue

            skill_tool = SKILL_TOOL_MAP.get(tc["name"])
            if not skill_tool:
                messages.append(
                    ToolMessage(
                        content=json.dumps({"error": f"Unknown tool: {tc['name']}"}),
                        tool_call_id=tc["id"],
                    )
                )
                continue

            call_index += 1
            _emit_skill_progress("start", tc["name"], tc.get("args"))
            started_at = time.perf_counter()
            try:
                prepared_args = _prepare_skill_args(tc["name"], tc.get("args"), resolved_ids)
                result = skill_tool.invoke(prepared_args)
                rows = result.get("rows", [])
                annotated_rows = []
                for row in rows:
                    if isinstance(row, dict):
                        tagged = dict(row)
                        tagged.setdefault("_skill", tc["name"])
                        annotated_rows.append(tagged)
                    else:
                        annotated_rows.append(row)
                row_start = len(all_rows)
                all_rows.extend(annotated_rows)
                results_meta.append({
                    "skill": tc["name"],
                    "columns": list(rows[0].keys()) if rows else [],
                    "row_count": len(rows),
                    "row_start": row_start,
                })
                duration_ms = int((time.perf_counter() - started_at) * 1000)

                _emit_skill_progress(
                    "complete",
                    tc["name"],
                    tc.get("args"),
                    row_count=len(rows),
                    duration_ms=duration_ms,
                )

                payload_dict: dict[str, Any] = {
                    "skill": tc["name"],
                    "skill_args": prepared_args,
                    "rows": rows[:50],
                    "row_count": len(rows),
                    "resolved_ids": resolved_ids,
                }

                payload = json.dumps(payload_dict, default=str)
            except Exception as exc:
                logger.warning("[analyst] tool %s failed: %s", tc["name"], exc)
                duration_ms = int((time.perf_counter() - started_at) * 1000)
                _emit_skill_progress(
                    "error",
                    tc["name"],
                    tc.get("args"),
                    error=str(exc),
                    duration_ms=duration_ms,
                )
                payload = json.dumps({"error": str(exc)})

            messages.append(ToolMessage(content=payload, tool_call_id=tc["id"]))

    # Exhausted iterations — force a final synthesis
    logger.warning("[analyst] ReAct loop exhausted %d iterations — forcing synthesis", _MAX_SKILL_ITERS)
    final = _llm_main.invoke(messages) #add a system message to tell it to synthesize final answer? instead of simply using the LLM without tools.
    return all_rows, final.content or None, last_skill, resolved_ids, results_meta


# ── Main node ────────────────────────────────────────────────────────────────
def analyst(state: AgentState) -> dict:
    """Analyst node: skill-first ReAct loop with on-demand entity resolution."""
    user_id = (state.get("user_id") or "default_user").strip() or "default_user"
    response_language = (state.get("response_language") or "English").strip() or "English"

    # ── Extract user query ──────────────────────────────────────────────────
    raw_messages = state.get("messages", [])
    query = ""
    latest_human_index = -1
    for idx in range(len(raw_messages) - 1, -1, -1):
        msg = raw_messages[idx]
        if isinstance(msg, HumanMessage):
            query = msg.content
            latest_human_index = idx
            break

    if not query:
        msg = "Please ask a question."
        return {"final_answer": msg, "messages": [AIMessage(content=msg)]}

    recent_history_messages = _build_recent_history_messages(raw_messages, latest_human_index)
    is_followup_query = _is_referential_followup(query) #needed?

    # ── 1. Load long-term memory ────────────────────────────────────────────
    memory_context = "" if user_id == "default_user" else _load_memory_context(user_id)

    # ── 2. Build messages and run ReAct loop ───────────────────────────────
    lang_rule = (
        "\n\nDefault response language is Hindi. "
        "If the current user query explicitly asks for another language, follow the current query."
        if response_language == "Hindi"
        else "\n\nDefault response language is English. "
        "If the current user query explicitly asks for another language, follow the current query."
    )

    system_messages: list[SystemMessage] = [
        SystemMessage(content=_load_prompt() + lang_rule),
    ]
    if memory_context.strip():
        system_messages.append(
            SystemMessage(
                content=memory_context
                + "\nUse these preferences as defaults only. "
                "If the current query conflicts, follow the current query."
            )
        )

    if is_followup_query:
        system_messages.append(
            SystemMessage(
                content=(
                    "The user appears to be making a follow-up request (for example 'it/that/same'). "
                    "Use recent thread context and previously resolved canonical IDs unless the current query explicitly overrides them."
                )
            )
        )

    human_msg = HumanMessage(content=query)
    resolved_ids: dict[str, list[int]] = {
        "account_ids": _normalize_id_list(state.get("resolved_account_ids")) if is_followup_query else [],
        "product_ids": _normalize_id_list(state.get("resolved_product_ids")) if is_followup_query else [],
    }

    rows: list[dict] = []
    results_meta: list[dict[str, Any]] = []
    skill_name_used = "fallback"
    final_answer: str | None = None

    try:
        rows, final_answer, skill_name_used, resolved_ids, results_meta = _run_skill_react_loop(
            system_messages,
            recent_history_messages,
            human_msg,
            resolved_ids,
        )
    except GraphInterrupt:
        # HITL disambiguation — let LangGraph runner handle it
        raise
    except Exception as exc:
        logger.error("[analyst] skill react loop error: %s", exc)

    # ── 4. Fallback: SQL ReAct loop (only if skill loop crashed) ─────────────
    if not final_answer:
        logger.info("[analyst] skill loop produced no answer — falling back to SQL ReAct loop")
        results_meta = []
        from datasources.distributor.connection import get_schema_summary, get_few_shots

        schema = get_schema_summary()
        few_shots = get_few_shots()

        fallback_system = SystemMessage(
            content=(
                _load_prompt()
                + lang_rule
                + "\n\nYou are now in SQL fallback mode because the skill path did not produce a final answer. "
                "Apply SQL-specific constraints strictly and avoid assumptions."
                + f"\n\n## Schema\n{schema}"
                + f"\n\n## Examples\n{few_shots}"
                + "\n\nThe pre-built skills failed. Write and execute "
                "a direct SQL query to answer the user's question."
            )
        )
        fallback_msgs: list = [fallback_system]
        if memory_context.strip():
            fallback_msgs.append(
                SystemMessage(
                    content=memory_context
                    + "\nUse as defaults only. If current query conflicts, follow the current query."
                )
            )
        fallback_msgs.extend(recent_history_messages)
        fallback_msgs.append(HumanMessage(content=query))
        try:
            rows, final_answer = _fallback_sql_loop(fallback_msgs, max_calls=3)
        except Exception as exc:
            logger.error("[analyst] SQL fallback loop error: %s", exc)
            final_answer = (
                "I could not complete your request due to a temporary model or configuration issue. "
                "Please try again in a moment."
            )

    if not final_answer:
        final_answer = (
            f"I was unable to find data for your question after trying {skill_name_used}. "
            "Please try rephrasing or narrowing the date range."
        )

    existing_history = state.get("results_history") or []
    cumulative_results_history = [*existing_history, *rows]

    return {
        "skill_name": skill_name_used,
        "results": rows,
        "results_meta": results_meta,
        "results_history": cumulative_results_history,
        "resolved_account_ids": resolved_ids["account_ids"],
        "resolved_product_ids": resolved_ids["product_ids"],
        "final_answer": final_answer,
        "user_query": query,
        "messages": [AIMessage(content=final_answer)],
    }
