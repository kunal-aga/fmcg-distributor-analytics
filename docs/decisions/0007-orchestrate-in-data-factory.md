# 0007. Orchestrate in Data Factory, Monday to Saturday, no retries, email on failure

Build: 2 · Status: accepted

## Context
Build 1 refreshed only on demand: first through a Logic App, which sometimes triggered twice and dropped the HTTP call at 65 seconds, then by calling the Data Factory API from the app. An hourly schedule was abandoned because a run took about 20 minutes. The shop closes on Sundays, and the PC is often off when a run is due.

## Options considered
- A GitHub Actions cron: a second place to look for failures.
- Logic Apps or event triggers: more moving parts.
- Automatic retries: failures are mostly the shop PC being off, so a retry would usually fail too.

## Decision
A parent pipeline, `pl_orchestrate`, runs a `SELECT 1` precheck through the gateway, the ingestion pipeline, then starts the dbt job through the Azure REST API with the factory's managed identity, polls it every 30 seconds for up to 40 minutes, and fails unless it succeeded. It runs Monday to Saturday at 8 PM IST, and on demand from Claude. There are no retries; an Azure Monitor alert on failed runs sends an email.

## Consequences
One pipeline gives one pass or fail and a built-in metric to alert on. An offline gateway now fails in about 3 seconds instead of hanging: Data Factory has no pipeline-level timeout, so hang protection sits on the copy and the polling loop. A forced failure emailed an alert about 4 minutes later, and the first scheduled prod run took 7.6 minutes. A failed run waits for a rerun from Claude or the next evening.
