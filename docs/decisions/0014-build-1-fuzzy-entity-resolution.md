# 0014. Build 1: deterministic fuzzy entity resolution over LLM matching

Build: 1 · Status: superseded by [0004](0004-one-sql-tool-over-marts.md)

## Context
Users named customers, suppliers and products loosely, in English, Hindi and transliterations. Sending the full master lists to the model to pick a match cost about 75,000 input tokens per lookup.

## Options considered
- LLM matching over the master lists: accurate, slow and expensive.
- Vector search: parked as more than the problem needed.
- A dedicated resolver node in the graph: needless complexity.
- A fuzzy-matching tool with tunable thresholds.

## Decision
A `resolve_entity` tool ranks accounts and products with rapidfuzz. Matches above 0.85 resolve on their own; between 0.50 and 0.85 the agent pauses with a LangGraph interrupt and asks the user to pick, at most once per turn. Curated records get a small score bonus.

## Consequences
Lookups became cheap, deterministic and testable. The human pause had a side effect never fully fixed: a run split into two traces after the interrupt. In build 2 there is no resolver: the marts carry clean names, the business notes tell Claude to match with `ILIKE`, and Claude asks when several match.
