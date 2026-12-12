# Data platform

Every Monday to Saturday evening, Data Factory copies 12 ERP tables from the shop's SQL Server to Azure Data Lake Storage as Parquet, then starts a dbt job that cleans them into a star schema and business-named marts. The marts are what Claude queries through the [MCP server](../build-2-mcp/). This folder holds the ingestion pipelines, the dbt project, and [how the ERP was decoded](erp-decoding.md).

```mermaid
flowchart LR
    subgraph shop["Shop PC (on-prem)"]
        focus[("Focus ERP<br/>SQL Server Express<br/>one database per fiscal year")]
        shir["Self-hosted<br/>integration runtime"]
        focus --- shir
    end
    subgraph azure["Azure"]
        adf["Data Factory<br/>pl_orchestrate<br/>Mon–Sat 8 PM IST"]
        raw[("raw/<br/>database=/table/load_time=<br/>Parquet, every load kept")]
        dbt["Container Apps Job<br/>dbt Fusion + DuckDB<br/>in memory"]
        ana[("analytics/<br/>warehouse + marts<br/>Parquet, latest build")]
        alert["Azure Monitor<br/>email on failure"]
    end
    shir -- "precheck, full copy" --> adf
    adf -- write --> raw
    adf -- "start, poll" --> dbt
    raw --> dbt --> ana
    adf -. failed run .-> alert
    ana --> mcp["MCP server<br/>(build-2-mcp)"]
```

A prod run takes 6–8 minutes: about 5 minutes of copying over the shop's slow upload and about 1 minute of dbt.

## Design highlights

- **Full copy, every load kept.** Each yearly database is a few tens of MB, and SQL Server Express has no change data capture, so every run copies whole tables. Raw keeps every load as a snapshot; staging reads the newest. ([0006](../docs/decisions/0006-ingestion-full-copy-with-snapshots.md))
- **A raw layout DuckDB can read in one pass.** `database=<db>/<table>/load_time=<utc>/` lets one glob read every year and load, with database and load time as columns.
- **Tuned for a 17–90 KB/s upload.** Snappy Parquet, 4 MB upload blocks and a 30-minute copy timeout, after the default block timed out.
- **Business rules in one layer.** Staging decodes and renames only; the warehouse holds every rule; marts only join, rename and sum. ([0003](../docs/decisions/0003-business-rules-in-the-warehouse.md))
- **dbt on in-memory DuckDB, as a job.** No database server: the job starts, builds 82–90 nodes in 12–31 seconds, writes Parquet and exits. ([0005](../docs/decisions/0005-duckdb-and-dbt-job.md))
- **Fail fast, alert, no retries.** A `SELECT 1` precheck fails in about 3 seconds when the shop PC is off; any failure emails the owner. ([0007](../docs/decisions/0007-orchestrate-in-data-factory.md))
- **Curated names in Git.** Product and account curation are dbt seeds, reviewed in pull requests and tested. ([0012](../docs/decisions/0012-reference-data-as-seeds.md))

## The model

Two facts at the finest grain, four dimensions, nine marts.

```mermaid
erDiagram
    dim_date ||--o{ fct_item_lines : voucher_date
    dim_product ||--o{ fct_item_lines : product_id
    dim_account ||--o{ fct_item_lines : counterparty_account_id
    dim_voucher_type ||--o{ fct_item_lines : voucher_type_id
    dim_date ||--o{ fct_ledger_postings : posting_date
    dim_account ||--o{ fct_ledger_postings : account_id
    dim_voucher_type ||--o{ fct_ledger_postings : voucher_type_id
    ref_products |o--|| dim_product : curates
    ref_accounts |o--|| dim_account : curates
```

| Mart | One row per | Years |
|---|---|---|
| `sales_lines`, `purchase_lines` | Line; returns are negative rows | All |
| `sales_invoices`, `purchase_vouchers` | Invoice or voucher | All |
| `products` | Product, with lifetime sales | All |
| `account_statement` | Ledger posting, with running balance | All |
| `stock_on_hand`, `account_balances`, `open_bills` | Product, account, open bill | Newest only |

Modelling rules: activity (sales, purchases, payments) sums across all years without opening vouchers; positions (stock, balances, open bills) come from the newest database only, openings included. Facts use business signs: sales and purchases positive, returns negative, balances debit minus credit.

## Proof the data is right

Every invoice and purchase voucher in both fiscal years matches the ERP's own totals. Key checks are dbt tests that fail the evening run.

| Check | Result |
|---|---|
| Ledger balances to zero in each yearly database | 0.00 difference, both years |
| Sales invoices and returns = ERP invoice totals | About 30,000 vouchers, 0 mismatches |
| Purchase vouchers and returns = ERP invoice totals | About 3,000 vouchers, 0 mismatches |
| Item lines = sales and purchase ledger, per voucher | dbt test passes |
| Open bills = account balance, per bill-wise account | 64 of 65 accounts |
| Stock movements = the ERP's own item balances | 97% of product-days |
| HSN tax code on every product sold | 100%, both years |

The gaps are documented rather than hidden ([erp-decoding.md](erp-decoding.md#what-the-review-left-documented-not-fixed)).

## Problems solved

- Copies timed out after about 31 minutes: the default upload block sent a whole table in one request; fixed with 4 MB blocks.
- A run hung for hours when the shop PC went offline: Data Factory has no pipeline timeout; fixed with a copy timeout and a 3-second precheck.
- Parquet copies failed: the gateway needs 64-bit Java; ran CSV meanwhile and wrote a step-by-step guide for the shop PC.
- The dbt job couldn't read storage: DuckDB's default credential chain ignores a user-assigned identity; set the managed-identity provider explicitly and linked the CA bundle in the image.
- Dates near March 2026 were right and others off by days: the inherited formula was a straight-line guess; found the packed format.
- A purchase-return test failed on prod data: the model assumed returns carry no discount; fixed the mapping.
- The date dimension ran to the year 2156: three invoices had a typo; corrected in staging, listed by a warning test.
- Dimensions held group rows: `Type & 128` marks a leaf, not "active"; groups dropped, parent group kept as a column.

## Files

| Path | What it shows |
|---|---|
| [`ingestion/pipeline/pl_orchestrate.json`](ingestion/pipeline/pl_orchestrate.json) | Precheck, ingestion, start and poll the dbt job, fail on dbt failure |
| [`ingestion/pipeline/pl_ingest_full_copy.json`](ingestion/pipeline/pl_ingest_full_copy.json) | ForEach full copy of 12 tables, upload tuning |
| [`ingestion/dataset/ds_storage_raw_parquet.json`](ingestion/dataset/ds_storage_raw_parquet.json) | The `database=/table/load_time=` layout |
| [`ingestion/trigger/`](ingestion/trigger/), [`linkedService/`](ingestion/linkedService/), [`integrationRuntime/`](ingestion/integrationRuntime/) | Schedule, Key Vault-backed SQL login, the linked gateway |
| [`dbt/macros/focus_to_date.sql`](dbt/macros/focus_to_date.sql), [`focus_binary_to_int.sql`](dbt/macros/focus_binary_to_int.sql) | Packed dates and binary flags |
| [`dbt/models/raw/_focus__sources.yml`](dbt/models/raw/_focus__sources.yml) | One source glob over every database and load |
| [`dbt/models/staging/`](dbt/models/staging/) | Newest load per database, decoding, no joins |
| [`dbt/models/warehouse/fct_item_lines.sql`](dbt/models/warehouse/fct_item_lines.sql) | Tax-slot mapping per voucher type, business signs |
| [`dbt/models/warehouse/fct_ledger_postings.sql`](dbt/models/warehouse/fct_ledger_postings.sql) | Both sides of every posting, debit and credit split |
| [`dbt/models/marts/`](dbt/models/marts/) | Nine marts that only join, rename and sum |
| [`dbt/tests/`](dbt/tests/) | Reconciliation tests (errors) and curation and data warnings |
| [`dbt/seeds/`](dbt/seeds/) | Curated names; **synthetic sample rows** in this repo |
| [`dbt/Dockerfile`](dbt/Dockerfile), [`profiles.yml`](dbt/profiles.yml) | One-shot job image; laptop and managed-identity targets |

Names in angle brackets (`<org>`, `<subscription-id>`) are placeholders. The code is a snapshot for reading: it is not wired to run from this repo.
