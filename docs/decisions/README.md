# Decision records

One page per decision: the context, the options considered, what was chosen and what it cost. Build 0 was the first AWS prototype, build 1 the LangGraph agent, build 2 the data platform and MCP server.

| No. | Decision | Build | Status |
|---|---|---|---|
| [0001](0001-azure-over-aws.md) | Azure over AWS for the cloud | 0 | Accepted |
| [0002](0002-front-end-is-claude.md) | Hand the front end to Claude's apps through a remote MCP server | 2 | Accepted |
| [0003](0003-business-rules-in-the-warehouse.md) | Every business rule in the warehouse; marts only join and sum | 2 | Accepted |
| [0004](0004-one-sql-tool-over-marts.md) | One read-only SQL tool over clean marts, not many narrow skills | 2 | Accepted |
| [0005](0005-duckdb-and-dbt-job.md) | DuckDB in memory over Parquet, and dbt Fusion as a Container Apps Job | 2 | Accepted |
| [0006](0006-ingestion-full-copy-with-snapshots.md) | Data Factory with linked self-hosted runtimes, full copies and snapshot history | 2 | Accepted |
| [0007](0007-orchestrate-in-data-factory.md) | Orchestrate in Data Factory, Monday to Saturday, no retries, email on failure | 2 | Accepted |
| [0008](0008-entra-sign-in.md) | Microsoft Entra sign-in, not Auth0 | 2 | Accepted |
| [0009](0009-write-tools-need-approval.md) | Write tools behind "Needs approval", plus server guardrails | 2 | Accepted |
| [0010](0010-least-privilege-identities-and-manual-infra.md) | Federated CI, least-privilege identities, infrastructure deployed by hand | 2 | Accepted |
| [0011](0011-usage-analytics-with-redaction.md) | Usage analytics with redaction before data leaves Azure | 2 | Accepted |
| [0012](0012-reference-data-as-seeds.md) | Curated reference data as dbt seeds | 2 | Accepted |
| [0013](0013-build-1-skills-as-tools.md) | Build 1: from text-to-SQL to skills-as-tools | 1 | Superseded by 0004 |
| [0014](0014-build-1-fuzzy-entity-resolution.md) | Build 1: deterministic fuzzy entity resolution over LLM matching | 1 | Superseded by 0004 |
| [0015](0015-build-1-memory.md) | Build 1: memory design | 1 | Superseded by 0002 |
