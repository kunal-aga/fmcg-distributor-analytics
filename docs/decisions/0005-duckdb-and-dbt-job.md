# 0005. DuckDB in memory over Parquet, and dbt Fusion as a Container Apps Job

Build: 2 · Status: accepted

## Context
Each yearly ERP database is a few tens of MB. Build 1 served from Azure SQL serverless on the free tier: it paused for the rest of a month once the free allowance ran out, auto-pause made the first query wait, and it was two-thirds of build 1's April bill. Transformations ran as SQL scripts inside Data Factory and took 15 minutes or more.

## Options considered
- Azure SQL: familiar, but a server to pay for, size and wake.
- SQLite, or a SQL Server synced from the marts: still a database to keep in step.
- Databricks or dbt Cloud: far more platform than the data needs, and neither fits in-memory DuckDB.
- dbt-core on DuckDB: kept as the fallback.
- For running dbt: a Container App, Functions or Container Instances, against a Container Apps Job.

## Decision
dbt Fusion runs on in-memory DuckDB, reads raw Parquet from ADLS and writes the warehouse and marts back as Parquet. It runs as a Container Apps Job (0.5 vCPU, 1 GiB) that starts, builds everything and exits. The MCP server also uses in-memory DuckDB over the mart files, and `sql_engine.py` is the only file that knows it.

## Consequences
There is no database server. The same project runs on a laptop and in Azure, and a full build of 82–90 nodes takes 12–31 seconds with a peak of about 0.72 GiB. Every run is a full rebuild, and marts are overwritten in place, so a query during the minute-long build could read mixed files; atomic publish is on the roadmap. I checked the Fusion licence for internal use. Moving the serving engine to Azure SQL later means replacing one file.
