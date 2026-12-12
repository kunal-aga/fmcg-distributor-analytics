"""
tools/skills/__init__.py -- Skill registry for the analyst node.

Each skill is a plain function that executes a focused SQL query and returns
{"rows": [...], "row_count": N, "skill": skill_name}.

SKILL_TOOLS / SKILL_TOOL_MAP: LangChain StructuredTool wrappers used by
analyst.py with bind_tools(tool_choice="any") for typed, validated params.
"""

from tools.skills.account_master import account_master, account_master_tool
from tools.skills.product_master import product_master, product_master_tool
from tools.skills.sales_line_item import sales_line_item, sales_line_item_tool
from tools.skills.sales_invoice import sales_invoice, sales_invoice_tool
from tools.skills.sales_aggregated import sales_aggregated, sales_aggregated_tool
from tools.skills.purchase_line_item import purchase_line_item, purchase_line_item_tool
from tools.skills.purchase_voucher import purchase_voucher, purchase_voucher_tool
from tools.skills.purchase_aggregated import purchase_aggregated, purchase_aggregated_tool
from tools.skills.ledger import ledger, ledger_tool
from tools.skills.ledger_aggregated import ledger_aggregated, ledger_aggregated_tool
from tools.skills.stock_movement import stock_movement, stock_movement_tool
from tools.skills.stock_movement_aggregated import stock_movement_aggregated, stock_movement_aggregated_tool

SKILL_REGISTRY: dict = {
    "account_master": account_master,
    "product_master": product_master,
    "sales_line_item": sales_line_item,
    "sales_invoice": sales_invoice,
    "sales_aggregated": sales_aggregated,
    "purchase_line_item": purchase_line_item,
    "purchase_voucher": purchase_voucher,
    "purchase_aggregated": purchase_aggregated,
    "ledger": ledger,
    "ledger_aggregated": ledger_aggregated,
    "stock_movement": stock_movement,
    "stock_movement_aggregated": stock_movement_aggregated,
}

# StructuredTool wrappers -- used with llm.bind_tools(SKILL_TOOLS, tool_choice="any")
SKILL_TOOLS = [
    account_master_tool,
    product_master_tool,
    sales_line_item_tool,
    sales_invoice_tool,
    sales_aggregated_tool,
    purchase_line_item_tool,
    purchase_voucher_tool,
    purchase_aggregated_tool,
    ledger_tool,
    ledger_aggregated_tool,
    stock_movement_tool,
    stock_movement_aggregated_tool,
]

SKILL_TOOL_MAP: dict = {t.name: t for t in SKILL_TOOLS}

__all__ = [
    "SKILL_REGISTRY",
    "SKILL_TOOLS",
    "SKILL_TOOL_MAP",
    "account_master",
    "account_master_tool",
    "product_master",
    "product_master_tool",
    "sales_line_item",
    "sales_line_item_tool",
    "sales_invoice",
    "sales_invoice_tool",
    "sales_aggregated",
    "sales_aggregated_tool",
    "purchase_line_item",
    "purchase_line_item_tool",
    "purchase_voucher",
    "purchase_voucher_tool",
    "purchase_aggregated",
    "purchase_aggregated_tool",
    "ledger",
    "ledger_tool",
    "ledger_aggregated",
    "ledger_aggregated_tool",
    "stock_movement",
    "stock_movement_tool",
    "stock_movement_aggregated",
    "stock_movement_aggregated_tool",
]

