"""tools/skills/_utils.py — Shared helpers for skill SQL builders."""

from __future__ import annotations

from datetime import date


def safe_date(value: str | None) -> str | None:
    """Validate an ISO date string (YYYY-MM-DD). Raises ValueError if malformed."""
    if value is None:
        return None
    date.fromisoformat(value)  # raises ValueError on bad format
    return value


def safe_id(value: int | str | None) -> int | None:
    """Coerce entity ID to int. Raises ValueError/TypeError if non-numeric."""
    if value is None:
        return None
    return int(value)


def get_fy_start() -> str:
    """Return the current fiscal year start date (April 1) as ISO YYYY-MM-DD string."""
    today = date.today()
    year = today.year if today.month >= 4 else today.year - 1
    return f"{year}-04-01"
