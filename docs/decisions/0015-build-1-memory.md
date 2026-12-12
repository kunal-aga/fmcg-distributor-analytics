# 0015. Build 1: memory design

Build: 1 · Status: superseded by [0002](0002-front-end-is-claude.md)

## Context
Users repeated the same preferences (language, how to show amounts, which entities they meant), and follow-up questions needed the thread's earlier turns.

## Options considered
- Per-user Markdown files: simple, hard to query and edit safely.
- A SQLite or Postgres checkpointer: one more database to run.
- Cosmos DB for both thread checkpoints and long-term facts.

## Decision
Short-term memory was LangGraph's Cosmos DB checkpointer, per thread. Long-term memory was facts extracted by an LLM after each answer, stored per user in Cosmos DB and loaded at chat start. A `/memory` command listed the facts, each with a Forget button.

## Consequences
Memory was the noisiest part of build 1. Extraction once saved the agent's own words as user facts, fixed by rewriting the prompt with business examples, and the model provider's content filter sometimes blocked extraction, which was still open when build 1 stopped. Build 2 keeps no memory of its own: conversation context is Claude's job.
