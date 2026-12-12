# 0001. Azure over AWS for the cloud

Build: 0 · Status: accepted

Recorded from memory: version 0 left no files.

## Context
The first version was a Slack bot and agent on AWS Lambda. The data lives in an on-prem SQL Server on a shop PC that is off at night, behind a 20–90 KB/s upload. Whatever the agent did, it first needed a dependable way to get that data into the cloud.

## Options considered
- Stay on AWS: the agent was fine there, but syncing an on-prem SQL Server meant building and running more of the pipe myself.
- Azure: SQL Server is a first-class source, and Data Factory's self-hosted integration runtime is a gateway built for exactly this case.

## Decision
I moved to Azure, for the on-prem sync and to keep compute, storage, identity and hosting with one vendor.

## Consequences
The self-hosted gateway installed for build 1 is the one build 2 still uses ([0006](0006-ingestion-full-copy-with-snapshots.md)). One vendor also meant one identity system for people, CI and workloads ([0010](0010-least-privilege-identities-and-manual-infra.md)). The cost of the choice is lock-in to Azure services, which I accepted for a single-maintainer system.
