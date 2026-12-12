# 0006. Data Factory with linked self-hosted runtimes, full copies and snapshot history

Build: 2 · Status: accepted

## Context
The source is SQL Server Express on a shop PC that is off at night, with an upload as low as 17 KB/s. Express has no change data capture, and Focus moves edited and deleted vouchers to other tables instead of updating rows. The self-hosted gateway was already installed and working, owned by build 1's factory.

## Options considered
- A new gateway per factory: reinstalling over the shop's connection was a risk for no gain.
- A custom upload agent, or Azure Functions: easier code, less reliable for on-prem access than the gateway.
- Change data capture (Express can't), timestamps (miss deletes), watermarks (parked), audit triggers (planned, for invoice edit history).
- File format: CSV and gzip CSV, against Parquet, which needs 64-bit Java on the gateway PC.
- Raw layout: date folders per run, or table before database, against `database=<db>/<table>/load_time=<utc>/`.

## Decision
The new dev and prod factories link to the existing gateways. Each run copies 12 tables in full as snappy Parquet, in 4 MB blocks with a 30-minute timeout. Every load is kept under `database=/<table>/load_time=`, and staging reads the newest load of each database.

## Consequences
Copies are simple and always consistent, and the history of snapshots is free. The first prod copy moved about 220,000 rows (about 24 MB) in under 5 minutes. Two problems shaped the settings: ADF's default block sent a whole table in one request and timed out after about 31 minutes, and Parquet failed until Java was installed on the shop PC. The old factory must stay alive because it owns the gateways, and raw storage grows forever until a retention policy is added.
