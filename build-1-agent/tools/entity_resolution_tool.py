"""
tools/entity_resolution_tool.py — LangChain @tool for fuzzy entity resolution.

Wraps the in-memory entity cache lookup (tools/entity_lookup.py) as a native
LangChain tool so the analyst ReAct loop can call it on demand via bind_tools().

The LLM decides which mentions to look up. Analyst logic can use returned
candidates for HITL disambiguation and canonical ID mapping.
"""

from __future__ import annotations

from langchain_core.tools import tool

from tools.entity_lookup import fuzzy_match_entities


@tool
def resolve_entity(mention: str) -> dict:
    """Look up a customer, supplier, or product name in the distributor's database.

    Returns ranked fuzzy-matched candidates with confidence scores.
    Call this for EVERY entity name string the user mentioned — one call per name.

    Args:
        mention: Raw name string from user query (customer, supplier, or product name).

        Returns:
                Dict with:
                    - mention: the input string
                    - accounts: top account-like matches [{id, name_cleansed, entity_type, entity_group, confidence}]
                    - products: top product matches [{id, name_cleansed, entity_type, entity_group, confidence, base_product_name}]
                    - candidates: top cross-entity matches across accounts+products (sorted by confidence)
                    - top_entity_group: account | product | ambiguous | None
                    - top_account_confidence / top_product_confidence / confidence_gap
                Lists are sorted by confidence descending. Empty list means no match found.
    """
    matches = fuzzy_match_entities(mention)
    return {
        "mention": mention,
        "accounts": matches.get("account", [])[:5],
        "products": matches.get("product", [])[:5],
        "candidates": matches.get("all", [])[:10],
        "top_entity_group": matches.get("top_entity_group"),
        "top_account_confidence": matches.get("top_account_confidence", 0.0),
        "top_product_confidence": matches.get("top_product_confidence", 0.0),
        "confidence_gap": matches.get("confidence_gap", 0.0),
    }
