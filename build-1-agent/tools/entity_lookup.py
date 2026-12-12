"""
tools/entity_lookup.py — In-memory entity cache + deterministic fuzzy entity matching.

Cache is loaded once at startup (ui/app.py calls load_entity_cache() on Chainlit start).
fuzzy_match_entities() replaces LLM-based entity resolution with rapidfuzz token_set_ratio.

Cache record shape:
    {
        "id": int,
        "name_raw": str,        # raw ERP name
        "name_cleansed": str,   # human-readable / display name
        "entity_type": str,     # account type label or "product"
        "base_product_name": str | None,  # product brand roll-up (products only)
        "has_ref": bool,        # True if record exists in ref_account_master / has enriched description
    }

Confidence thresholds are tunable via .env:
    ENTITY_HIGH_THRESHOLD   (default 0.85) — auto-resolve without HITL
    ENTITY_MEDIUM_THRESHOLD (default 0.50) — needs HITL (accounts) or analyst (products)
    ENTITY_REF_BOOST        (default 0.05) — bonus for ref-table-enriched records
"""

from __future__ import annotations

import logging
from typing import Any

from rapidfuzz import fuzz

import config

logger = logging.getLogger(__name__)

_entity_cache: list[dict] = []
_entity_cache_load_error: str | None = None
_entity_cache_initialized = False

# Built-in fallback entities; may be extended via config.ENTITY_LOOKUP_EXTRA_ENTITIES.
_HARDCODED_BUILTIN: list[dict] = [
    {"entity_type": "customer", "id": 104, "name_raw": "CASH",     "name_cleansed": "Cash (Customer)",    "base_product_name": None, "has_ref": True},
    {"entity_type": "account",  "id": 105, "name_raw": "BANK 1 CURRENT A/C", "name_cleansed": "Bank 1",   "base_product_name": None, "has_ref": True},
    {"entity_type": "account",  "id": 106, "name_raw": "G Pay",    "name_cleansed": "Google Pay (G Pay)", "base_product_name": None, "has_ref": True},
]

_HARDCODED: list[dict] = [
    *_HARDCODED_BUILTIN,
    *config.ENTITY_LOOKUP_EXTRA_ENTITIES,
]


def load_entity_cache() -> None:
    """Populate the entity cache from reporting schema.

    Called once at Chainlit startup in a background thread — non-fatal on failure.
    """
    global _entity_cache, _entity_cache_load_error, _entity_cache_initialized

    try:
        from tools.sql_tool import run_query  # noqa: PLC0415

        # Accounts: customers and suppliers (with ref enrichment flag)
        account_rows = run_query(
            "SELECT account_id AS id, "
            "       account_name AS name_raw, "
            "       account_name_cleansed AS name_cleansed, "
            "       account_type_final AS entity_type, "
            "       CASE WHEN account_name_cleansed IS NOT NULL THEN 1 ELSE 0 END AS has_ref "
            "FROM gold.vw_accounts "
            "ORDER BY name_cleansed DESC"
        )
        accounts = [
            {
                "id": r["id"],
                "name_raw": r["name_raw"] or "",
                "name_cleansed": r["name_cleansed"] or "",
                "entity_type": str(r.get("entity_type") or "").strip().lower(),
                "base_product_name": None,
                "has_ref": bool(r.get("has_ref", 0)),
            }
            for r in account_rows
        ]

        # Products (with base_product_name for grouping + enrichment flag)
        product_rows = run_query(
            "SELECT product_id AS id, "
            "       product_name AS name_raw, "
            "       product_name_cleansed AS name_cleansed, "
            "       base_product_name, "
            "       CASE WHEN product_name_cleansed IS NOT NULL THEN 1 ELSE 0 END AS has_ref "
            "FROM gold.vw_products "
            "ORDER BY name_cleansed DESC"
        )
        products = [
            {
                "id": r["id"],
                "name_raw": r["name_raw"] or "",
                "name_cleansed": r["name_cleansed"] or "",
                "entity_type": "product",
                "base_product_name": r.get("base_product_name"),
                "has_ref": bool(r.get("has_ref", 0)),
            }
            for r in product_rows
        ]

        _entity_cache = accounts + products + _HARDCODED
        _entity_cache_load_error = None
        logger.info(
            "Entity cache loaded: %d accounts, %d products (%d total)",
            len(accounts),
            len(products),
            len(_entity_cache),
        )
        _entity_cache_initialized = True

    except Exception as exc:
        _entity_cache = []
        _entity_cache_load_error = (
            "Entity cache is unavailable because startup loading failed. "
            "Please retry in a moment."
        )
        logger.warning("Entity cache load failed", exc_info=True)
        logger.debug("Entity cache load exception: %s", exc)
        _entity_cache_initialized = True


_PREFERRED_ACCOUNT_TYPES = {"customer", "supplier", "account",
                            "purchases", "sales", "bank/cash", "tax", "upi", "supplier + customer"
                            }


def _dedupe_candidates(candidates: list[dict]) -> list[dict]:
    """Keep the best-scoring candidate per (entity_group, id)."""
    best_by_key: dict[tuple[str, int], dict] = {}
    for candidate in candidates:
        key = (str(candidate.get("entity_group", "")), int(candidate.get("id", 0)))
        existing = best_by_key.get(key)
        if existing is None:
            best_by_key[key] = candidate
            continue

        existing_score = float(existing.get("confidence", 0.0))
        current_score = float(candidate.get("confidence", 0.0))
        if current_score > existing_score:
            best_by_key[key] = candidate
            continue

        if current_score == existing_score and bool(candidate.get("has_ref")) and not bool(existing.get("has_ref")):
            best_by_key[key] = candidate

    ranked = list(best_by_key.values())
    ranked.sort(key=lambda x: (float(x.get("confidence", 0.0)), bool(x.get("has_ref", False))), reverse=True)
    return ranked


def fuzzy_match_entities(term: str) -> dict[str, Any]:
    """Fuzzy-match a user term against the cached entity list.

    Uses rapidfuzz token_set_ratio against name_cleansed + name_raw + base_product_name.
    Ref-table-enriched records get a small confidence boost (ENTITY_REF_BOOST).

    Returns:
        {
            "account": [top-5 account candidates above MEDIUM threshold, sorted by confidence desc],
            "product": [top-5 product candidates above MEDIUM threshold, sorted by confidence desc],
            "all": [top-10 candidates across account+product, sorted by confidence desc],
            "top_entity_group": "account" | "product" | "ambiguous" | None,
            "top_account_confidence": float,
            "top_product_confidence": float,
            "confidence_gap": float,
        }

    Each candidate dict:
        {id, name_cleansed, name_raw, entity_type, confidence, has_ref, base_product_name}
    """
    term = (term or "").strip()
    if not term:
        return {
            "account": [],
            "product": [],
            "all": [],
            "top_entity_group": None,
            "top_account_confidence": 0.0,
            "top_product_confidence": 0.0,
            "confidence_gap": 0.0,
        }
    # Lazy-init cache for non-UI entrypoints (CLI/tests) where startup thread is absent.
    if not _entity_cache_initialized:
        load_entity_cache()

    if _entity_cache_load_error:
        raise RuntimeError(_entity_cache_load_error)
    if not _entity_cache:
        raise RuntimeError("Entity cache is empty. Please retry in a moment.")

    medium = config.ENTITY_MEDIUM_THRESHOLD
    boost = config.ENTITY_REF_BOOST

    accounts: list[dict] = []
    products: list[dict] = []
    combined: list[dict] = []

    for e in _entity_cache:
        # Score against all available name fields, take the max
        fields = [e["name_cleansed"], e["name_raw"]]
        if e.get("base_product_name"):
            fields.append(e["base_product_name"])

        raw_score = max(
            fuzz.token_set_ratio(term, f) for f in fields if f
        ) / 100.0

        # Boost for ref-table-enriched records (prioritise cleansed data).
        # account_type is a weak ranking hint only, never a strict filter.
        type_bonus = 0.01 if str(e.get("entity_type", "")).lower() in _PREFERRED_ACCOUNT_TYPES else 0.0
        score = min(1.0, raw_score + (boost if e["has_ref"] else 0.0) + type_bonus)

        if score < medium:
            continue

        entity_group = "product" if e["entity_type"] == "product" else "account"
        candidate = {
            "id": e["id"],
            "name_cleansed": e["name_cleansed"],
            "name_raw": e["name_raw"],
            "entity_type": e["entity_type"],
            "entity_group": entity_group,
            "confidence": round(score, 3),
            "has_ref": e["has_ref"],
            "base_product_name": e.get("base_product_name"),
        }

        if e["entity_type"] == "product":
            products.append(candidate)
        else:
            # All non-product candidates are treated as account entities.
            accounts.append(candidate)

        combined.append(candidate)

    # Sort by confidence desc, then de-duplicate per (group, id).
    accounts = _dedupe_candidates(accounts)
    products = _dedupe_candidates(products)
    combined = _dedupe_candidates(combined)

    top_account_conf = float(accounts[0]["confidence"]) if accounts else 0.0
    top_product_conf = float(products[0]["confidence"]) if products else 0.0
    gap = round(abs(top_account_conf - top_product_conf), 3)

    if top_account_conf <= 0 and top_product_conf <= 0:
        top_entity_group: str | None = None
    elif top_account_conf > 0 and top_product_conf > 0 and gap <= 0.03:
        top_entity_group = "ambiguous"
    elif top_account_conf >= top_product_conf:
        top_entity_group = "account"
    else:
        top_entity_group = "product"

    return {
        "account": accounts[:5],
        "product": products[:5],
        "all": combined[:10],
        "top_entity_group": top_entity_group,
        "top_account_confidence": top_account_conf,
        "top_product_confidence": top_product_conf,
        "confidence_gap": gap,
    }
