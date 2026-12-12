# 0009. Write tools behind Claude's "Needs approval", plus server guardrails

Build: 2 · Status: accepted

## Context
Starting or cancelling a data refresh changes state, and it can now happen from a phone. Build 1 had a refresh button with a confirmation dialog. The MCP way for a server to ask for confirmation, elicitation, was not supported by Claude's apps.

## Options considered
- Server-side confirmation prompts through elicitation: not available in the client.
- No confirmation: a stray call could start or cancel runs.
- Claude's per-tool permission, plus limits enforced by the server.

## Decision
On the connector, `start_data_refresh` and `cancel_data_refresh` are set to "Needs approval", so Claude asks before each call. The server also refuses a start while a run is in progress, within 30 minutes of the last success, or after 10 manual runs in 24 hours. It counts these from the factory's own run history and keeps no state. Its identity holds a custom role that can start, read and cancel runs but not edit the factory.

## Consequences
Approval is a client setting the server cannot enforce, so the limits are the backstop. Because the guardrails read the run history, they survive the server scaling to zero.
