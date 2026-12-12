"""
tools/skills/sales_aggregated.py — Aggregated sales metrics with flexible grouping.

Combines multiple dimensions (temporal, customer, product) in a single query.
Uses gold.vw_sales_lines (which includes pre-computed temporal columns: day, week, month, quarter, year).

group_by examples:
  - ["customer_id"]: Top customers by revenue
  - ["product_id"]: Top products by revenue + qty
  - ["month"]: Monthly sales trend
  - ["customer_id", "month"]: Customer revenue by month
  - ["product_category", "quarter"]: Product category performance by quarter
  - []: Total revenue and invoice count for the period

order_by: Always descending. Choose from: invoice_count, customer_count, product_count, 
         line_item_count, total_bulk_quantity, total_gross (default).
"""

from __future__ import annotations

import logging
from typing import Literal

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field, field_validator

from tools.sql_tool import run_query
from tools.skills._utils import safe_date, safe_id, get_fy_start

logger = logging.getLogger(__name__)


# Valid grouping dimensions (includes pre-computed temporal columns from gold.vw_sales_lines)
GroupByDimension = Literal[
    "customer_id", "product_id",
    "product_base_name", "product_category",
    "day", "week", "month", "quarter", "year"
]

# Valid metrics for ordering (always descending)
OrderByMetric = Literal[
    "invoice_count", "customer_count", "product_count",
    "line_item_count", "total_bulk_quantity", "total_gross"
]


class SalesAggregatedInput(BaseModel):
    date_from: str | None = Field(
        default=None,
        description="ISO YYYY-MM-DD start date. Default: current FY start (April 1).",
    )
    date_to: str | None = Field(
        default=None,
        description="ISO YYYY-MM-DD end date. Default: today.",
    )
    customer_id: list[int] | None = Field(
        default=None,
        description="Filter to one or more customer IDs (e.g. [10, 11]).",
    )
    product_id: list[int] | None = Field(
        default=None,
        description="Filter to one or more product IDs (e.g. [101, 102]).",
    )
    product_base_name: list[str] | None = Field(
        default=None,
        description="Filter by base product names (e.g. ['Brand F Coconut Oil', 'Brand A Soap']). Matches all SKUs.",
    )
    product_category: list[str] | None = Field(
        default=None,
        description="Filter by product categories (e.g. ['Oils', 'Shampoo']).",
    )
    group_by: list[GroupByDimension] = Field(
        default_factory=list,
        description=(
            "Grouping dimensions. Can combine multiple (e.g. ['customer_id', 'month']). "
            "Temporal: day, week, month, quarter, year. "
            "Entity: customer_id, product_id, product_base_name, product_category. "
            "Empty [] = overall totals for the period."
        ),
    )
    order_by: OrderByMetric = Field(
        default="total_gross",
        description=(
            "Sort metric (always descending). Choose from: invoice_count, customer_count, "
            "product_count, line_item_count, total_bulk_quantity, total_gross (default)."
        ),
    )

    @field_validator("group_by", mode="before")
    @classmethod
    def validate_group_by(cls, v):
        """Convert single string to list, validate all items."""
        if v is None:
            return []
        if isinstance(v, str):
            v = [v]
        elif not isinstance(v, list):
            raise ValueError("group_by must be a list or single string")
        return v



def sales_aggregated(
    date_from: str | None = None,
    date_to: str | None = None,
    customer_id: list[int] | None = None,
    product_id: list[int] | None = None,
    product_base_name: list[str] | None = None,
    product_category: list[str] | None = None,
    group_by: list[str] | None = None,
    order_by: str = "total_gross",
) -> dict:
    """Retrieve aggregated sales metrics with flexible multi-dimensional grouping.

    Use for: top customers/products, sales trends, revenue analysis by any combination of dimensions.

    Returns:
        {"rows": [...], "row_count": N, "skill": "sales_aggregated"}
    """
    if group_by is None:
        group_by = []

    d_from = safe_date(date_from) or get_fy_start()
    d_to = safe_date(date_to)

    # Build WHERE clause
    where_parts = [f"s.invoice_date >= '{d_from}'"]
    if d_to:
        where_parts.append(f"s.invoice_date <= '{d_to}'")
    if customer_id is not None and len(customer_id) > 0:
        ids_str = ",".join(str(safe_id(cid)) for cid in customer_id)
        where_parts.append(f"s.customer_id IN ({ids_str})")
    if product_id is not None and len(product_id) > 0:
        ids_str = ",".join(str(safe_id(pid)) for pid in product_id)
        where_parts.append(f"s.product_id IN ({ids_str})")
    if product_base_name and len(product_base_name) > 0:
        escaped_names = [f"'{name.replace(chr(39), chr(39)+chr(39))}'" for name in product_base_name]
        names_str = ",".join(escaped_names)
        where_parts.append(f"s.base_product_name IN ({names_str})")
    if product_category and len(product_category) > 0:
        escaped_cats = [f"'{cat.replace(chr(39), chr(39)+chr(39))}'" for cat in product_category]
        cats_str = ",".join(escaped_cats)
        where_parts.append(f"s.product_category IN ({cats_str})")

    where = " AND ".join(where_parts)

    # Build SELECT and GROUP BY clauses dynamically
    select_parts = []

    # Add temporal dimensions (all use pre-computed columns from view)
    temporal_dims = [g for g in group_by if g in ["day", "week", "month", "quarter", "year"]]
    for col_name in temporal_dims:
        select_parts.append(f"s.{col_name}")

    # Add entity dimensions
    if "customer_id" in group_by:
        select_parts.append("s.customer_id")
        select_parts.append("s.customer_name")

    if "product_id" in group_by:
        select_parts.append("s.product_id")
        select_parts.append("s.product_name")
        select_parts.append("s.base_product_name")
        select_parts.append("s.product_category")

    if "product_base_name" in group_by:
        select_parts.append("s.base_product_name")

    if "product_category" in group_by:
        select_parts.append("s.product_category")

    # Build GROUP BY clause (only if there are dimensions)
    if select_parts:
        group_clause = f"GROUP BY {', '.join(select_parts)}"
    else:
        group_clause = ""

    # Always add aggregation metrics
    select_parts.append(
        "COUNT(DISTINCT CONCAT(CAST(s.invoice_no AS VARCHAR(50)), '|', COALESCE(s._source_db, ''))) AS invoice_count"
    )
    select_parts.append("COUNT(DISTINCT s.customer_id) AS customer_count")
    select_parts.append("COUNT(DISTINCT s.product_id) AS product_count")
    select_parts.append("COUNT(*) AS line_item_count")
    select_parts.append("ROUND(SUM(CAST(s.line_gross AS DECIMAL(18, 2))), 2) AS total_gross")
    select_parts.append("MIN(s.invoice_date) AS first_invoice_date")
    select_parts.append("MAX(s.invoice_date) AS last_invoice_date")

    if "product_id" in group_by:
        select_parts.append("ROUND(SUM(CAST(s.bulk_quantity AS DECIMAL(18, 2))), 2) AS total_bulk_quantity")
        select_parts.append("ROUND(AVG(CAST(s.bulk_unit_price AS DECIMAL(18, 2))), 2) AS avg_bulk_unit_price")
        select_parts.append("ROUND(MIN(CAST(s.bulk_unit_price AS DECIMAL(18, 2))), 2) AS min_bulk_unit_price")
        select_parts.append("ROUND(MAX(CAST(s.bulk_unit_price AS DECIMAL(18, 2))), 2) AS max_bulk_unit_price")

    select_clause = ",\n    ".join(select_parts)

    order_by_parts = [f"s.{dim} DESC" for dim in temporal_dims] + [f"{order_by} DESC"]
    order_clause = ", ".join(order_by_parts)

    sql = f"""
SELECT
    {select_clause}
FROM gold.vw_sales_lines s
WHERE {where}
{group_clause}
ORDER BY {order_clause}
"""

    logger.info(
        "[sales_aggregated] group_by=%s order_by=%s",
        group_by, order_by
    )
    rows = run_query(sql)
    logger.info("[sales_aggregated] returned %d rows", len(rows))
    return {"rows": rows, "row_count": len(rows), "skill": "sales_aggregated"}


sales_aggregated_tool = StructuredTool.from_function(
    func=sales_aggregated,
    name="sales_aggregated",
    description=(
        "Retrieve aggregated sales metrics with flexible multi-dimensional grouping. "
        "Combine temporal (day/week/month/quarter/year), customer, and product dimensions. "
        "Use for: top customers, best-selling products, sales trends, revenue by category. "
        "Set group_by to a list like ['customer_id', 'month'] or [] for overall totals. "
        "Order by descending metric: invoice_count, customer_count, product_count, "
        "line_item_count, total_bulk_quantity, or total_gross (default). "
        "Output columns (dynamic per group_by + fixed metrics): invoice_count, customer_count, "
        "product_count, line_item_count, total_gross, first_invoice_date, last_invoice_date. "
        "When product_id in group_by: also total_bulk_quantity, avg_bulk_unit_price, min_bulk_unit_price, max_bulk_unit_price."
    ),
    args_schema=SalesAggregatedInput,
    return_direct=False,
)
