# 0010. Federated CI, least-privilege identities, and infrastructure deployed by hand

Build: 2 · Status: accepted

## Context
Build 1 kept a service-principal secret and a SQL admin login in environment variables, built its factory in the portal, and kept everything in one repo that became hard to manage. Build 2 has five components and two environments, with one maintainer.

## Options considered
- Stored CI secrets: simple, but secrets to leak and rotate.
- Built-in roles: Data Factory Contributor, the narrowest one that can start a run, can also edit pipelines; Contributor can change anything.
- Terraform, and deploying infrastructure on merge.
- A monorepo.

## Decision
GitHub Actions sign in with federated identity, so CI stores no secrets. Each workload has its own managed identity, scoped to one container, job, app or factory; the MCP server cannot read the raw container, which holds personal data. Two custom roles fill gaps: Pipeline Operator (start, read and cancel runs) and Deployment What-If. One read-only registry token in Key Vault is the documented exception. Infrastructure is one Bicep template with dev and prod parameter files, deployed by hand after a what-if; CI only posts what-ifs on pull requests. There is one repo per component plus a platform repo, and merging application code to `main` deploys it to prod.

## Consequences
There is one secret to rotate instead of several. Renaming a repo broke CI sign-in, because GitHub's token subject carries org and repo IDs, not just names. What-if output carries some permanent noise. GitHub Free has no required reviewers on private repos, so there is no review gate before prod: an accepted risk, softened by validation and what-if on every pull request.
