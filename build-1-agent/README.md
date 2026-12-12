# Build 1: the LangGraph agent (superseded)

From March to May 2026 I built a custom AI agent that answered the owner's and staff's questions about sales, purchases, stock and balances. It was a LangGraph agent behind a Chainlit web app on Azure Container Apps, over ERP data synced to Azure SQL, with voice input in Hindi and Hinglish, Hindi answers, charts and per-user memory. Eight accounts used it, six of them real people. Build 2 replaced it, and its lessons shaped build 2: this folder keeps the parts that solved real problems.

```mermaid
flowchart LR
    user["Owner or staff<br/>(browser, phone)"] --> ui["Chainlit app<br/>sign-in, settings,<br/>voice in and out"]
    ui --> analyst
    subgraph graph["LangGraph agent"]
        analyst["analyst<br/>ReAct loop, max 6 calls"]
        analyst -- "resolve_entity<br/>(fuzzy match, ask once)" --> analyst
        analyst -- "13 skills<br/>hand-written SQL" --> sql
        analyst -. "free SQL, last resort" .-> sql
        analyst --> chart["chart_generator<br/>(optional)"] --> mem["memory_extraction"]
        analyst --> mem
    end
    sql[("Azure SQL serverless<br/>semantic views")]
    mem --> cosmos[("Cosmos DB<br/>checkpoints, user facts")]
    ui -- "Refresh button" --> adf["Data Factory sync<br/>(about 20 min)"] --> sql
```

## Design highlights

- **Four architectures compared before the redesign.** I wrote up linear text-to-SQL, a ReAct agent with one SQL tool, specialised tools, and a semantic layer, with accuracy, cost, latency and maintenance for each. The review recommended the semantic layer as the long-term bet; build 2 is that bet. ([0013](../docs/decisions/0013-build-1-skills-as-tools.md))
- **Skills as tools, not nodes.** Thirteen narrow skills, each with hand-written SQL, picked by the model; free SQL only as a fallback; another skill tried when one returns no rows.
- **Entity resolution without the LLM.** A fuzzy-matching tool over accounts and products replaced LLM matching that cost about 75,000 input tokens per lookup. ([0014](../docs/decisions/0014-build-1-fuzzy-entity-resolution.md))
- **One human clarification per turn.** When a match was uncertain the graph paused with an interrupt and the app showed buttons; at most one pause per turn, then a plain-text question.
- **Voice for a phone-first shop.** Push-to-talk audio was transcribed in Hindi, with product and account names as a vocabulary hint, translated to English for the agent, and answers could be read aloud.
- **Memory the user could see.** Facts extracted after each answer were listed under `/memory`, each with a Forget button. ([0015](../docs/decisions/0015-build-1-memory.md))

## What broke, and what it taught

- **Memory was noisy.** Extraction saved the agent's own words as user facts until the prompt was rewritten, and the model provider's content filter sometimes blocked it. Lesson: memory needs its own evaluation before it is trusted.
- **Parameters were only as good as the prompt.** Skills sometimes received empty or invented parameters, because nothing but the prompt enforced them.
- **Every new question needed code.** Narrow skills were reliable for what they covered and rigid for everything else.
- **The rules lived in too many places.** Business rules were split across views, skill SQL and prompts, so a fix in one often missed another. Build 2 moved them all into the dbt warehouse.
- **The free-tier database was fragile.** It paused for the rest of a month when the free allowance ran out, and auto-pause made the first question of the day wait.
- **Refresh was slow and brittle.** The sync took about 20 minutes, and the Logic App behind the refresh button sometimes triggered twice; it was removed in favour of calling Data Factory directly.
- **One maintainer carried a whole product.** The agent, the app, sign-in, voice, charts and memory all needed upkeep. That load, more than any single bug, is why build 2 has no front end of its own.

Build 1's Azure cost was $43.64 for 5–29 April 2026: SQL Database $28.73, Container Apps $12.73, Data Factory $1.20, model calls $0.80, Logic Apps $0.13.

## What build 2 stopped maintaining

| Build 1 feature | In build 2 |
|---|---|
| Chainlit web app | Claude's desktop, web and mobile apps through a custom connector |
| Sign-in (usernames and passwords in an environment variable) | Microsoft Entra, with Google for Gmail users |
| Refresh button with a confirmation dialog | `start_data_refresh`, behind Claude's "Needs approval" and server-side limits |
| Clarifying questions (interrupt and buttons) | Claude asks when several names match, as the business notes instruct |
| Entity resolution tool | Clean names in the marts and `ILIKE` matching |
| 13 skills with hand-written SQL | One read-only SQL tool over the marts |
| Charts | Claude's own charts; untested |
| Hindi answers | Claude answering in Hindi; untested |
| Hindi voice input, product-name recognition | Claude's voice input; untested |
| Voice output | Claude's voice mode; untested |
| Per-user memory | None of its own; conversation context is Claude's |
| Streaming skill updates | Claude's own display of tool calls |
| LangSmith traces | Log Analytics plus usage analytics with Claude's reasons |

## Files

| File | Problem it shows |
|---|---|
| [`agent/graph.py`](agent/graph.py), [`agent/state.py`](agent/state.py) | The final graph: analyst, optional chart, memory extraction |
| [`agent/nodes/analyst.py`](agent/nodes/analyst.py) | ReAct loop over skills, on-demand entity resolution, one interrupt per turn, SQL fallback |
| [`agent/nodes/memory_extraction.py`](agent/nodes/memory_extraction.py) | Extracting user facts after an answer, and the guards added after it saved wrong ones |
| [`tools/entity_lookup.py`](tools/entity_lookup.py), [`tools/entity_resolution_tool.py`](tools/entity_resolution_tool.py) | Fuzzy matching across accounts and products, thresholds, a bonus for curated names |
| [`tools/skills/__init__.py`](tools/skills/__init__.py), [`_utils.py`](tools/skills/_utils.py) | The skill registry and shared helpers |
| [`tools/skills/sales_invoice.py`](tools/skills/sales_invoice.py) | A transaction skill: typed parameters, fixed SQL |
| [`tools/skills/sales_aggregated.py`](tools/skills/sales_aggregated.py) | An aggregated skill with group-by options |
| [`tools/skills/ledger.py`](tools/skills/ledger.py) | A ledger skill, filtering by account or contra account |
| [`ui/audio_transcriber.py`](ui/audio_transcriber.py) | Hindi speech to English text with a vocabulary hint; text to speech |
| [`ui/app_excerpts.py`](ui/app_excerpts.py) | The clarification loop and the `/memory` command from the Chainlit app |
| [`prompts/analyst.md`](prompts/analyst.md) | The analyst's instructions: resolution rules, skill routing, language |

The files are trimmed out of a larger project and import modules not included here (configuration, the SQL pool, the data-source loaders), so they don't run on their own. Names in examples are fictional.
