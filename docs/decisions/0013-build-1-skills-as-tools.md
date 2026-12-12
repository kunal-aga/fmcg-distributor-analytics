# 0013. Build 1: from text-to-SQL to skills-as-tools

Build: 1 · Status: superseded by [0004](0004-one-sql-tool-over-marts.md)

## Context
The first agent graph was a linear text-to-SQL pipeline: an intent parser, an analyst node with a SQL tool, and a formatter. The SQL it wrote was shallow for real questions, and it confused names: "purchases of X" could mean a product, a customer or a supplier. I wrote up four architectures with their trade-offs before changing it.

## Options considered
- v2, a ReAct agent with one SQL tool: quick, but still free SQL over messy views.
- v3, specialised parameterised tools: the most accurate, but every new question needs code.
- v4, a semantic layer of clean views: the right long-term bet, but a large investment first.
- Guided workflows, or skill buttons in the UI: too rigid for conversation.
- A separate entity-resolver node: graph complexity for what is a lookup.

## Decision
I moved to skills-as-tools: 13 narrow skills, each with hand-written SQL over the semantic views, picked by the model in a ReAct loop of at most six calls, with free SQL kept as a last resort and another skill tried when one returned no rows.

## Consequences
Covered questions became reliable and testable. Each new kind of question needed a new skill or parameter, and parameters were enforced only by the prompt, so the model sometimes sent empty or invented ones. The review's own conclusion, that the semantic layer was the long-term bet, is what build 2 carried out.
