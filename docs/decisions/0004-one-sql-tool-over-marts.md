# 0004. One read-only SQL tool over clean marts, not many narrow skills

Build: 2 · Status: accepted (supersedes [0013](0013-build-1-skills-as-tools.md))

## Context
Build 1 answered through 13 parameterised skills, each with hand-written SQL, and fell back to free SQL when none fitted. Every new kind of question needed code, and the model sometimes sent empty or invented parameters. Once the data was clean and named for the business ([0003](0003-business-rules-in-the-warehouse.md)), simple SQL became safe enough to hand to the model.

## Options considered
- Many narrow tools, as in build 1: accurate for covered questions, rigid for everything else.
- Free SQL over raw or lightly cleaned views: flexible, but the model would have to know the ERP's quirks.
- One SQL tool over the marts, with the domain knowledge in short, layered content.

## Decision
The server has one `run_sql` tool: a single `SELECT` over the `marts` schema, 200 rows by default and 1,000 at most, a 30-second limit, every query logged. The domain knowledge sits in three layers: tool descriptions (always visible, they decide routing), a few lines of server instructions (only facts that would otherwise produce a wrong answer), and resources read on demand (catalogue, business notes, SQL examples). A rule is added only after a real wrong answer.

## Consequences
New questions need no code. The real security boundary is the server's identity, which can read only the analytics container; the single-`SELECT` parse and the disabled local file access are a second layer. Answer quality now rests on the marts and the content, and it is checked by hand through real use; an automated regression set of questions with known answers is the next step.
