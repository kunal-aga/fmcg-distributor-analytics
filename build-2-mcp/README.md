# MCP server

A remote MCP server that lets Claude (desktop, web and phone) answer business questions from the dbt marts with read-only SQL, and start a data refresh on demand. Claude's own apps are the front end, so there is no UI to maintain. It runs on Azure Container Apps behind Microsoft Entra sign-in, and scales to zero when idle.

```mermaid
sequenceDiagram
    participant U as Owner or staff
    participant C as Claude app
    participant E as Microsoft Entra
    participant M as MCP server<br/>(FastMCP + DuckDB)
    participant S as analytics/marts<br/>(Parquet)
    participant F as Data Factory
    U->>C: "Who owes us the most?"
    C->>E: OAuth sign-in (once)
    C->>M: read data://catalog, data://sql-examples
    C->>M: run_sql(SELECT ... FROM marts.account_balances)
    M->>S: DuckDB reads the Parquet files
    M-->>C: rows (max 1,000)
    C-->>U: answer
    U->>C: "Refresh the data"
    C->>U: Needs approval?
    C->>M: start_data_refresh
    M->>F: check run history, start pl_orchestrate
```

## Design highlights

- **Claude is the front end.** A custom connector works in every Claude app, including mobile; the server only serves data. ([0002](../docs/decisions/0002-front-end-is-claude.md))
- **One SQL tool over clean marts.** `run_sql` takes one `SELECT` on schema `marts`, returns 200 rows by default and 1,000 at most, stops at 30 seconds and logs every query. New questions need no code. ([0004](../docs/decisions/0004-one-sql-tool-over-marts.md))
- **Content in three layers.** Tool descriptions decide routing; [server instructions](content/instructions.md) carry only the facts that would otherwise produce a wrong answer; the [catalogue](content/catalog.md), [business notes](content/business_notes.md) and [SQL examples](content/sql_examples.md) are read on demand. The test for each line: would a wrong answer follow if the model never read it? A rule is added only after a real wrong answer, and every SQL example is run against the data first.
- **The identity is the security boundary.** The server's managed identity can read only the analytics container, never raw (which holds personal data). DuckDB's storage secret is scoped to that container, local file access is off, and each query must parse as exactly one `SELECT`.
- **Sign-in without secrets.** Entra issues tokens and the server only verifies them; access is granted per user in Entra. ([0008](../docs/decisions/0008-entra-sign-in.md))
- **Write tools need approval, and the server enforces limits.** Refreshes are refused while one runs, within 30 minutes of the last success, or after 10 manual runs in 24 hours, counted from the factory's run history, so the server keeps no state. ([0009](../docs/decisions/0009-write-tools-need-approval.md))
- **One file per external system.** `sql_engine.py` is the only file that knows DuckDB, `data_refresh.py` the only one that knows Data Factory, `usage_analytics.py` the only one that knows the analytics service. Moving to Azure SQL means replacing one file.
- **Usage analytics, redacted.** Every tool call, with Claude's stated reason, goes to an analytics service after the sign-in token, client IP, result rows and resource text are removed. ([0011](../docs/decisions/0011-usage-analytics-with-redaction.md))

## Tools

| Tool | Kind | Behaviour |
|---|---|---|
| `run_sql` | Read only | One DuckDB `SELECT` over `marts`; row cap, 30 s limit, logged |
| `list_resources`, `read_resource` | Read only | Resources as tools, for clients that only call tools |
| `get_data_refresh_status`, `list_data_refreshes` | Read only | Current step of a refresh, or where and why it failed; the last 7 days |
| `start_data_refresh` | Write | Starts `pl_orchestrate` and returns at once, within the limits above |
| `cancel_data_refresh` | Write, destructive | Cancels a running refresh |

## Known limitation

Answer quality is checked by hand through real-use feedback; an automated regression set of questions with known answers is the next step. Data accuracy is proven separately, by reconciliations and dbt tests ([data platform](../data/README.md#proof-the-data-is-right)).

## Problems solved

- Auth0 stopped accepting new Claude connections: each connection registered its own client and filled the free plan's limit; moved to Entra with one app per environment.
- Write tools couldn't ask for confirmation: Claude's apps don't support MCP elicitation; used per-tool "Needs approval" plus server-side limits.
- Dev and prod chats merged in analytics: the free plan allows one project; analytics runs in prod only.
- Analytics showed every call as its own session: Claude caches a connector's tool list; refresh the connector after the tools change.

## Files

| File | What it shows |
|---|---|
| [`server.py`](server.py) | Tools, resources, sign-in; no engine or factory code |
| [`sql_engine.py`](sql_engine.py) | Read-only guardrails: scoped storage secret, local files off, single-`SELECT` parse, row cap, timeout |
| [`data_refresh.py`](data_refresh.py) | Start, follow and cancel refreshes; limits read from the factory's run history |
| [`usage_analytics.py`](usage_analytics.py) | Identity from the token and redaction before events leave Azure |
| [`content/`](content/) | Every word the model reads; names in examples are fictional |
| [`Dockerfile`](Dockerfile), [`requirements.txt`](requirements.txt) | The image the Container App runs |

Names in angle brackets are placeholders. The code is a snapshot for reading: it is not wired to run from this repo.
