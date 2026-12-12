"""
tools/skills/sales_invoice.py — Invoice-level sales data (one row per invoice).

Uses gold.vw_invoices — cleansed customer_name embedded in view.

Filter params: date_from, date_to, invoice_no, customer_id
Columns returned: invoice_no, invoice_date, customer_name, 
                  total_items, total_gross
"""

from __future__ import annotations

import logging

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from tools.sql_tool import run_query
from tools.skills._utils import safe_date, safe_id, get_fy_start

logger = logging.getLogger(__name__)


class SalesInvoiceInput(BaseModel):
    date_from: str | None = Field(
        default=None,
        description="ISO YYYY-MM-DD start date. Default: current FY start.",
    )
    date_to: str | None = Field(
        default=None,
        description="ISO YYYY-MM-DD end date. Default: today.",
    )
    invoice_no: list[int] | None = Field(
        default=None,
        description="Filter to one or more invoice numbers (e.g. [1024, 1025]).",
    )
    customer_id: list[int] | None = Field(
        default=None,
        description="Filter to one or more customer IDs from resolved_entities (e.g. [10, 11]). None = all customers.",
    )


def sales_invoice(
    date_from: str | None = None,
    date_to: str | None = None,
    invoice_no: list[int] | None = None,
    customer_id: list[int] | None = None,
) -> dict:
    """Retrieve invoice-level sales data (one row per invoice, no line duplication).

    Use for: invoice history, total per invoice, customer invoice count.
    Prefer over sales_line_item when you need invoice totals (not per-product breakdown).

    Returns:
        {"rows": [...], "row_count": N, "skill": "sales_invoice"}
    """
    d_from = safe_date(date_from) or get_fy_start()
    d_to = safe_date(date_to)

    where_parts = [f"i.invoice_date >= '{d_from}'"]
    if d_to:
        where_parts.append(f"i.invoice_date <= '{d_to}'")
    if customer_id is not None and len(customer_id) > 0:
        ids_str = ",".join(str(safe_id(cid)) for cid in customer_id)
        where_parts.append(f"i.customer_id IN ({ids_str})")
    if invoice_no is not None and len(invoice_no) > 0:
        ids_str = ",".join(str(safe_id(ino)) for ino in invoice_no)
        where_parts.append(f"i.invoice_no IN ({ids_str})")

    where = " AND ".join(where_parts)

    sql = f"""
SELECT
    TOP 500 -- safety limit, should not be used when aggregating/deriving metrics
    i.invoice_date,
    i.invoice_no,
    i.customer_id,
    i.customer_name,
    i.total_items,
    i.total_gross
FROM gold.vw_sales_invoice i
WHERE {where}
ORDER BY i.invoice_date DESC, i.invoice_no DESC
"""
    rows = run_query(sql)
    logger.info("[sales_invoice] rows=%d", len(rows))
    return {"rows": rows, "row_count": len(rows), "skill": "sales_invoice"}


sales_invoice_tool = StructuredTool.from_function(
    func=sales_invoice,
    name="sales_invoice",
    description=(
        "Retrieve invoice-level sales data — one row per invoice (no line duplication). "
        "Use for: invoice history, total per invoice, how many invoices a customer has, "
        "invoice count in a period. Prefer over sales_line_item when you don't need product breakdown. "
        "Output columns: invoice_date, invoice_no, customer_id, customer_name, total_items, total_gross."
    ),
    args_schema=SalesInvoiceInput,
    return_direct=False,
)
