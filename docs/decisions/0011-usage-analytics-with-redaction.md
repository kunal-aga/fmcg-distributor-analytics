# 0011. Usage analytics with redaction before data leaves Azure

Build: 2 · Status: accepted

## Context
With Claude as the front end, I could no longer see conversations. Log Analytics recorded every tool call and query, but not why Claude made the call or how a session unfolded, which is what finding a wrong answer needs.

## Options considered
- Log Analytics only: no reasons, no replays.
- Self-hosted AgentCat: enterprise plan only, with 4 vCPU, 16 GB, Kafka and Postgres to run.
- AgentCat's export-only mode into Application Insights: keeps data in Azure; kept for a later version.
- AgentCat cloud on its free plan.

## Decision
I added AgentCat cloud in prod. `usage_analytics.py` is the only file that knows about it. Before an event leaves Azure it removes the request headers (the sign-in token), the client IP, the result rows of every query (keeping column names and row count) and resource text. It sends the user's ID and name, the SQL text, Claude's stated reason, errors and timings.

## Consequences
I can replay sessions and read why each tool was called. Some data does leave Azure, which I accepted after redaction. The free plan allows one project, which merged dev and prod chats, so analytics is off in dev except while testing a change. Claude caches a connector's tool list, so the connector must be refreshed after the tools change.
