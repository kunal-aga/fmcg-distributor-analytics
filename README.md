# FMCG distributor analytics

A data platform and a remote MCP server that let a wholesale distributor's owner and staff ask everyday business questions in Claude, on a phone, and get answers from their accounting data, reconciled to the ERP.

## The problem

The business is an FMCG wholesale distributor in India. Its books are in Focus ERP, on SQL Server Express on a shop PC that is switched off at night and uploads at 20–90 KB/s. The ERP has no documented schema. The owner and staff wanted plain-language answers about sales, purchases, stock, balances and open bills, in English or Hindi, on their phones.

## How it evolved

**Version 0.** A Slack bot and agent on AWS Lambda. I moved to Azure because SQL Server and Data Factory's self-hosted gateway handled the on-prem sync well, and one vendor kept everything together. (From memory: no files survive.)

**Build 1 (March–May 2026).** A custom LangGraph agent behind a Chainlit web app: 13 skills with hand-written SQL, fuzzy entity resolution with clarifying questions, Hindi voice, charts and per-user memory, used by 8 accounts. It worked, but it taught me that the LLM wasn't the hard part: the messy ERP data and the missing semantic layer were, and a solo maintainer couldn't sustain a whole product. [Build 1 →](build-1-agent/)

**Build 2 (October–November 2026, live in prod).** I moved the business rules into a tested data layer (Data Factory, ADLS, dbt on DuckDB) and handed the front end to Claude's own apps through a remote MCP server. The first scheduled prod run came nine days after work started.

```mermaid
flowchart LR
    subgraph b1["Build 1: rules spread across the stack"]
        direction TB
        a1["Chainlit app<br/>(mine)"] --> g1["LangGraph agent<br/>rules in prompts"]
        g1 --> s1["13 skills<br/>rules in skill SQL"]
        s1 --> v1[("Azure SQL views<br/>rules in view SQL")]
    end
    subgraph b2["Build 2: rules in one tested layer"]
        direction TB
        a2["Claude apps<br/>(not mine)"] --> m2["MCP server<br/>one read-only SQL tool"]
        m2 --> k2[("Marts<br/>join and sum only")]
        k2 --> w2[("dbt warehouse<br/>every business rule, tested")]
    end
    b1 -- "rules moved into the warehouse,<br/>front end handed to Claude" --> b2
```

## Build 2 architecture

```mermaid
flowchart LR
    focus[("Focus ERP<br/>shop PC")] -- "self-hosted<br/>gateway" --> adf["Data Factory<br/>Mon–Sat 8 PM IST<br/>precheck, full copy"]
    adf --> raw[("ADLS raw<br/>Parquet snapshots")]
    adf -- "start, poll" --> dbt["dbt Fusion on DuckDB<br/>Container Apps Job"]
    raw --> dbt --> marts[("ADLS warehouse<br/>and marts, Parquet")]
    marts --> mcp["MCP server<br/>FastMCP + DuckDB<br/>Container App, scales to zero"]
    mcp <-- "MCP over HTTPS,<br/>Entra sign-in" --> claude["Claude<br/>desktop, web, phone"]
    mcp -. "refresh on demand" .-> adf
    adf -. "failed run" .-> email["Email alert"]
```

Infrastructure is Bicep, deployed by hand after a what-if; application code reaches prod only through GitHub Actions with federated identity.

## Results

- **Reconciled data.** Every sales invoice and purchase voucher in both fiscal years matches the ERP's own totals, with zero mismatches, and the ledger balances to 0.00; dbt tests fail the evening run if that breaks. [Details →](data/README.md#proof-the-data-is-right)
- **Faster refresh.** A full refresh takes 6–8 minutes, against about 20 for build 1's sync; an offline shop PC now fails the run in about 3 seconds and emails an alert.
- **Nothing idle to pay for.** The dbt job runs per start, the MCP server scales to zero, and there is no database server. For contrast, build 1 cost $43.64 for most of April 2026, two-thirds of it the Azure SQL database.
- **No front end to maintain.** The same connector works in Claude on desktop, web and phone.

## Key decisions

- [Put every business rule in the warehouse; marts only join and sum](docs/decisions/0003-business-rules-in-the-warehouse.md), so a rule is fixed and tested once.
- [Hand the front end to Claude's apps through a remote MCP server](docs/decisions/0002-front-end-is-claude.md), because the custom app's upkeep was the real cost.
- [One read-only SQL tool over clean marts, not many narrow skills](docs/decisions/0004-one-sql-tool-over-marts.md), so new questions need no code.
- [DuckDB in memory over Parquet, with dbt as a Container Apps Job](docs/decisions/0005-duckdb-and-dbt-job.md), because the data is tens of MB and a database server was the fragile, costly part.
- [Full copies with snapshot history](docs/decisions/0006-ingestion-full-copy-with-snapshots.md), because SQL Server Express has no change data capture and the ERP moves edited rows elsewhere.

All 15 records, including the rejected options and build 1's superseded designs, are in [docs/decisions](docs/decisions/).

## What's in this repo

| Folder | What it holds |
|---|---|
| [`data/`](data/) | Ingestion pipelines, the dbt project, reconciliations, and [how the ERP was decoded](data/erp-decoding.md) |
| [`build-2-mcp/`](build-2-mcp/) | The MCP server and the content layer Claude reads |
| [`platform/`](platform/) | Bicep for both environments, identities and roles, CI workflows as examples |
| [`build-1-agent/`](build-1-agent/) | The LangGraph agent, what it solved, what broke, and what build 2 stopped maintaining |
| [`docs/decisions/`](docs/decisions/) | One record per decision |

This is a curated snapshot of private repos, scrubbed for publication: business names, identifiers and amounts are replaced with fictional names and `<placeholders>`, volumes are rounded, and the seed data is synthetic. It is not wired to run end to end, and nothing deploys from it.

## Known limitation

Answer quality is checked by hand through real-use feedback; an automated regression set of questions with known answers is the next step. Data accuracy is proven separately, by reconciliations and dbt tests.

## Licence

No open-source licence: the code is shared for reading. It was written for one client's systems and is not offered for reuse.
