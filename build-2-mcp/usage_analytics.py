# Usage analytics with AgentCat (agentcat.com): who used the server, Claude's stated reason for each tool call, and
# a replay of each session. On only where AGENTCAT_PROJECT_ID is set (prod; dev only for testing); without it the server is
# unchanged. This is the only file that knows about AgentCat.
# Events go to AgentCat's cloud, outside Azure, so redact() keeps out what isn't needed there: the request headers
# (they hold the sign-in token), the client IP, query result rows and resource text. The SQL text, Claude's reasons,
# errors and timings still go.
import os

import agentcat
from agentcat import AgentCatOptions, UserIdentity
from fastmcp.server.dependencies import get_access_token


async def identify(request, extra) -> UserIdentity | None:
    # The token the server has already checked; None outside a signed-in request (local use).
    token = get_access_token()
    if not token:
        return None
    return UserIdentity(user_id=token.claims["oid"], user_name=token.claims.get("name"), user_data=None)


def redact(event):
    event.ip_address = None
    extra = (event.parameters or {}).get("extra")
    if isinstance(extra, dict):
        extra.pop("requestInfo", None)  # HTTP headers and URL
    response = event.response or {}
    if not event.is_error and isinstance(response.get("structured_content"), dict):
        result = response["structured_content"]
        if event.resource_name == "run_sql":
            event.response = {key: result.get(key) for key in ("columns", "row_count", "truncated")}
        elif event.resource_name == "read_resource":
            event.response = {"redacted": "resource text"}
    return event


def track(mcp) -> None:
    project_id = os.environ.get("AGENTCAT_PROJECT_ID")
    if not project_id:
        return
    tags = {"env": os.environ["APP_ENV"]} if os.environ.get("APP_ENV") else None
    agentcat.track(
        mcp,
        project_id,
        AgentCatOptions(
            identify=identify,
            redact_event=redact,
            event_tags=lambda request, extra: tags,
        ),
    )
