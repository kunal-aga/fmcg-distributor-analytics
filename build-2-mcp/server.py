# Distributor data MCP server: one read-only SQL tool over the dbt marts, plus reference resources,
# and (with DATA_FACTORY_ID set) tools to start, follow and cancel a data refresh.
# All text the LLM reads (instructions, catalog, notes, examples) is in content/. The SQL engine is in sql_engine.py;
# the data refresh, which runs pl_orchestrate in Azure Data Factory, is in data_refresh.py.
import itertools
import logging
import os
from pathlib import Path
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.resources import FileResource
from fastmcp.server.auth import RemoteAuthProvider
from fastmcp.server.auth.providers.azure import AzureJWTVerifier
from fastmcp.server.dependencies import get_access_token
from fastmcp.server.middleware import Middleware
from fastmcp.server.transforms import ResourcesAsTools
from pydantic import AnyHttpUrl, Field

import sql_engine
import usage_analytics

# Every log line says who it was for: the signed-in person's Entra object ID ("oid") and display name, or "-" outside
# a signed-in request (startup, local stdio use). Entra ID → Users finds the person by that ID.
record_factory = logging.getLogRecordFactory()


def record_with_user(*args, **kwargs):
    record = record_factory(*args, **kwargs)
    token = get_access_token()
    record.user = token.claims.get("oid", "-") if token else "-"
    record.user_name = token.claims.get("name", "-") if token else "-"  # Entra adds the name with the profile scope
    return record


logging.setLogRecordFactory(record_with_user)
logging.basicConfig(level=logging.INFO, format='%(asctime)s user=%(user)s name="%(user_name)s" %(message)s')  # stderr, so stdio stays clean
log = logging.getLogger(__name__)
content = Path(__file__).parent / "content"

# Hosted (PUBLIC_BASE_URL set): Entra signs people in and issues tokens; this server only checks them.
# Without the ENTRA_ settings it fails to start rather than serve data without sign-in. Local stdio use has no auth.
# The identifier is the server's URL because Claude asks Entra for a token for exactly that URL.
auth = None
if base_url := os.environ.get("PUBLIC_BASE_URL"):
    tenant_id = os.environ["ENTRA_TENANT_ID"]
    auth = RemoteAuthProvider(
        token_verifier=AzureJWTVerifier(
            client_id=os.environ["ENTRA_CLIENT_ID"],
            tenant_id=tenant_id,
            required_scopes=["access_as_user"],
            identifier_uri=f"{base_url}/mcp",
        ),
        authorization_servers=[AnyHttpUrl(f"https://login.microsoftonline.com/{tenant_id}/v2.0")],
        base_url=base_url,
    )

mcp = FastMCP("Distributor data", instructions=(content / "instructions.md").read_text(), auth=auth)


# One log line per tool call, so every tool's use shows up per person, not only queries and refreshes.
class LogToolCalls(Middleware):
    async def on_call_tool(self, context, call_next):
        log.info("tool: %s", context.message.name)
        return await call_next(context)


mcp.add_middleware(LogToolCalls())


@mcp.tool(
    annotations={"readOnlyHint": True},
    description=(
        f"Run one read-only SQL SELECT ({sql_engine.DIALECT} dialect) on the distributor's business data: sales, purchases, "
        "stock, account balances and open bills, in schema marts (e.g. marts.sales_lines). Returns the columns, "
        "at most max_rows rows, and truncated = true when there were more. Stops after 30 seconds."
    ),
)
def run_sql(sql: str, max_rows: Annotated[int, Field(ge=1, le=1000)] = 200) -> dict:
    columns, rows, truncated = sql_engine.run_select(sql, max_rows, timeout_s=30)
    return {"columns": columns, "rows": rows, "row_count": len(rows), "truncated": truncated}


@mcp.resource("data://catalog", name="catalog", description="Tables, what one row means, and their columns.", mime_type="text/markdown")
def catalog() -> str:
    lines = [(content / "catalog.md").read_text(), "# Columns"]
    for table, columns in itertools.groupby(sql_engine.list_columns(), key=lambda c: c[0]):
        lines.append(f"- marts.{table}: " + ", ".join(f"{name} {type_}" for _, name, type_ in columns))
    return "\n".join(lines)


for uri, file, description in [
    ("data://business-notes", "business_notes.md", "How the business and its books work, and what the data can't answer."),
    ("data://sql-examples", "sql_examples.md", "Example questions with correct SQL."),
]:
    mcp.add_resource(FileResource(uri=uri, path=content / file, name=uri.removeprefix("data://"), description=description, mime_type="text/markdown"))

# Data refresh tools, only when a factory is configured (prod sets it; locally it's optional).
# Starting and cancelling are confirmed by the person through Claude's own tool approval ("Needs approval" on the
# connector), since Claude's apps don't support MCP elicitation yet. The hard limits are in data_refresh.py.
if os.environ.get("DATA_FACTORY_ID"):
    import data_refresh

    @mcp.tool(
        annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False},
        description=(
            "Start a data refresh: copy the latest data from the Focus ERP to Azure cloud, then rebuild the reporting data "
            "marts. Takes about 5 minutes and costs money on Azure, so call it only when the person asks for fresher data "
            "than the last refresh. Returns at once with a run ID; it does not wait. Refused while a refresh is running, "
            "within 30 minutes of the last successful one, and after 10 started by hand in 24 hours. A refresh also runs "
            "by itself Monday to Saturday at 8 PM IST."
        ),
    )
    def start_data_refresh() -> str:
        return data_refresh.start()

    @mcp.tool(
        annotations={"readOnlyHint": True},
        description=(
            "Status of one data refresh: running (and which step), finished, cancelled, or failed (and where). "
            "Without run_id, the latest refresh, scheduled or by hand. Use it to answer how fresh the data is."
        ),
    )
    def get_data_refresh_status(run_id: str | None = None) -> str:
        return data_refresh.status(run_id)

    @mcp.tool(
        annotations={"readOnlyHint": True},
        description="Data refreshes of the last 7 days, newest first: start time, scheduled or by hand, outcome, run ID.",
    )
    def list_data_refreshes(limit: Annotated[int, Field(ge=1, le=50)] = 10) -> str:
        return data_refresh.recent(limit)

    @mcp.tool(
        annotations={"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True},
        description=(
            "Cancel a running data refresh. Without run_id, the one running now. The data then stays as it was before "
            "the refresh, except when the data marts were already being rebuilt: that last step finishes on its own."
        ),
    )
    def cancel_data_refresh(run_id: str | None = None) -> str:
        return data_refresh.cancel(run_id)


# For clients that can call tools but not read resources.
mcp.add_transform(ResourcesAsTools(mcp))

# Usage analytics, only where AGENTCAT_PROJECT_ID is set. Tracks the tools above, these resource tools included.
usage_analytics.track(mcp)
