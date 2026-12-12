"""
tools/skills/ledger.py — Line-level ledger transactions (one row per ledger entry).

Uses gold.vw_ledger — cleansed account names embedded in view.

Filter params: date_from, date_to, account_id, voucher_type_name
Key behaviour: account_id filter matches the posting account only.

Columns returned: transaction_date, voucher_no, voucher_type_name,
                  account_id, account_name, account_type,
                  contra_id, contra_name, contra_type, amount
"""

from __future__ import annotations

import logging
from typing import Literal

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from tools.sql_tool import run_query
from tools.skills._utils import safe_date, safe_id, get_fy_start

logger = logging.getLogger(__name__)

VoucherTypeName = Literal[
    "Sales Invoices GST",
    "Purchases Vouchers GST",
    "Payments",
    "Receipts",
    "Journal Entries",
    "Opening Balances",
    "Sales Returns",
    "Purchases Returns",
]


class LedgerInput(BaseModel):
    date_from: str | None = Field(
        default=None,
        description="ISO YYYY-MM-DD start date. Default: current FY start (April 1).",
    )
    date_to: str | None = Field(
        default=None,
        description="ISO YYYY-MM-DD end date. Default: today.",
    )
    account_id: list[int] | None = Field(
        default=None,
        description=(
            "Filter to one or more account IDs from resolved_entities. "
            "Matches rows where account_id equals the given ID(s). "
            "Use for: ledger of a specific customer, supplier, or expense account."
        ),
    )
    voucher_type_name: list[VoucherTypeName] | None = Field(
        default=None,
        description=(
            "Filter by voucher type names. "
            "Valid values: 'Sales Invoices GST', 'Purchases Vouchers GST', 'Payments', 'Receipts', "
            "'Journal Entries', 'Opening Balances', 'Sales Returns', 'Purchases Returns'. "
            "None = all voucher types."
        ),
    )


def ledger(
    date_from: str | None = None,
    date_to: str | None = None,
    account_id: list[int] | None = None,
    voucher_type_name: list[str] | None = None,
) -> dict:
    """Retrieve line-level ledger transactions (one row per ledger entry).

    Key: account_id filter matches the posting account only.

    Use for: account statement, transaction history for a customer/supplier/account,
    cash flow entries, voucher-level audit.

    Returns:
        {"rows": [...], "row_count": N, "skill": "ledger"}
    """
    d_from = safe_date(date_from) or get_fy_start()
    d_to = safe_date(date_to)

    where_parts = [f"l.transaction_date >= '{d_from}'"]
    if d_to:
        where_parts.append(f"l.transaction_date <= '{d_to}'")

    if account_id is not None and len(account_id) > 0:
        ids_str = ",".join(str(safe_id(aid)) for aid in account_id)
        where_parts.append(f"l.account_id IN ({ids_str})")

    if voucher_type_name is not None and len(voucher_type_name) > 0:
        escaped = [f"'{v.replace(chr(39), chr(39)+chr(39))}'" for v in voucher_type_name]
        where_parts.append(f"l.voucher_type_name IN ({','.join(escaped)})")

    where = " AND ".join(where_parts)

    sql = f"""
SELECT
    TOP 500 -- safety limit, should not be used when aggregating/deriving metrics
    l.transaction_date,
    l.voucher_no,
    l.voucher_type_name,
    l.account_id,
    l.account_name,
    l.account_type,
    l.contra_id,
    l.contra_name,
    l.contra_type,
    l.amount
FROM gold.vw_ledger l
WHERE {where}
ORDER BY l.transaction_date DESC, l.voucher_no DESC
"""
    rows = run_query(sql)
    logger.info("[ledger] rows=%d", len(rows))
    return {"rows": rows, "row_count": len(rows), "skill": "ledger"}


ledger_tool = StructuredTool.from_function(
    func=ledger,
    name="ledger",
    description=(
        "Retrieve line-level ledger transactions (one row per entry). "
        "account_id filter matches the posting account only. "
        "Use for: account statement, transaction history for a customer/supplier/GL account, "
        "voucher-level audit trail. Prefer ledger_aggregated for summary/trend analysis. "
        "Output columns: transaction_date, voucher_no, voucher_type_name, account_id, account_name, "
        "account_type, contra_id, contra_name, contra_type, amount."
    ),
    args_schema=LedgerInput,
    return_direct=False,
)
