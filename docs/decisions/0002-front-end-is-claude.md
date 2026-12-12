# 0002. Hand the front end to Claude's apps through a remote MCP server

Build: 2 · Status: accepted (supersedes build 1's Chainlit app and [0015](0015-build-1-memory.md))

## Context
Build 1 had its own web app: sign-in, a settings panel, Hindi and voice, charts, chat memory, a refresh button and streaming updates, all on top of the LangGraph agent. It worked for 8 accounts, but every feature was mine to maintain, and the owner and staff mostly wanted answers on a phone.

## Options considered
- Keep the custom agent and its app: proven, but the maintenance load was the problem.
- Build a new web app: the same load, starting again.
- Claude Skills: unverified on mobile at the time, with no sharing on the free plan.
- A remote MCP server, added to Claude as a custom connector, so Claude's own desktop, web and mobile apps are the front end.

## Decision
I built a FastMCP server on Azure Container Apps that exposes the dbt marts through read-only SQL ([0004](0004-one-sql-tool-over-marts.md)) and a few refresh tools, behind Microsoft Entra sign-in ([0008](0008-entra-sign-in.md)).

## Consequences
There is no UI code left to maintain, and the same connector works on desktop, web and phone. In exchange I gave up control of the client: features such as Hindi voice now depend on what Claude's apps do, and I have not tested every build 1 feature there. The server scales to zero, so the first question after a quiet spell waits for a cold start. Client limits shape the design, for example the lack of MCP elicitation ([0009](0009-write-tools-need-approval.md)).
