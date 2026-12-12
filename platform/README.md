# Platform

All Azure infrastructure is Bicep: one template for both environments, with dev and prod parameter files, deployed by hand after a what-if. Application code (factory pipelines, dbt image, MCP server image) reaches prod only through GitHub Actions, signed in with federated identity, so CI stores no secrets.

```mermaid
flowchart TB
    subgraph gh["GitHub (one repo per component)"]
        pr["Pull request"] --> main["Merge to main"]
    end
    subgraph ci["GitHub Actions, federated identity"]
        whatif["platform: post what-if<br/>for dev and prod"]
        adfv["data-factory: validate"]
        adfd["data-factory: deploy ARM<br/>to the prod factory"]
        img["dbt and MCP server:<br/>build and push images"]
    end
    subgraph az["Azure: one resource group per environment"]
        rg["Factory, storage, Key Vault,<br/>Container Apps job and app,<br/>identities, roles, alert"]
    end
    person["Maintainer"]
    pr --> whatif & adfv
    main --> adfd & img
    adfd --> rg
    img --> rg
    whatif -. "reviewed" .-> person
    person -- "az deployment sub what-if, then create" --> rg
```

## Design highlights

- **Infrastructure by hand, after a what-if.** Infra changes rarely and can be destructive, so a person reviews each deploy; CI only posts what-ifs on pull requests. ([0010](../docs/decisions/0010-least-privilege-identities-and-manual-infra.md))
- **Code by CI only.** The prod factory is never edited by hand: merging to `main` exports and deploys its ARM template with prod overrides. The dev factory is the only Git-connected one.
- **No stored CI secrets.** Each repo signs in to Azure with OpenID Connect against its own app registration per environment.
- **One identity per workload, scoped narrowly.** The factory, the dbt job and the MCP server each have their own identity, with roles on one container, job, app or factory.
- **Custom roles where built-ins over-grant.** Pipeline Operator lets the MCP server start, read and cancel runs without editing the factory; Deployment What-If lets CI preview without deploying.
- **Platform defaults everywhere.** Only what the design needs is set; no extra hardening the system doesn't use.
- **Scale to zero.** The dbt job runs per start, the MCP app runs 0–1 replicas, the factory bills per activity run.

## Identities and roles

| Identity | Role → scope | Why |
|---|---|---|
| Data factory (system-assigned) | Storage Blob Data Contributor → storage account | Write raw Parquet |
| | Key Vault Secrets User → vault | Read the SQL login's password |
| | Container Apps Jobs Operator → the dbt job | Start dbt and read its executions |
| | Contributor → its shared gateway in the legacy factory | Use the linked runtime |
| dbt job (user-assigned) | Storage Blob Data Reader → raw container | Read raw |
| | Storage Blob Data Contributor → analytics container | Write warehouse and marts |
| | Key Vault Secrets User → the registry token | Pull the image |
| MCP server (user-assigned) | Storage Blob Data Reader → analytics container | Read marts only |
| | Pipeline Operator (custom) → the prod factory | Start, read and cancel runs |
| | Key Vault Secrets User → the registry token | Pull the image |
| CI, data-factory repo (federated) | Data Factory Contributor → resource group | Deploy the factory |
| CI, mcp-server repo (federated) | Contributor → the one Container App; Managed Identity Operator → its identity | Roll out a new image |
| CI, platform repo (federated) | Reader + Deployment What-If (custom) → subscription | Preview Bicep, change nothing |

One secret is stored on purpose: a read-only GitHub token for the private container registry, in Key Vault.

## Problems solved

- CI sign-in failed after a repo rename: GitHub's token subject includes org and repo IDs, not just names; the federated credential subject is read from GitHub's API.
- What-if always showed some changes: unresolvable principal IDs and Azure-filled properties; documented as known noise.
- Alerts weren't delivered at first: Azure emails a verification link after the first deploy of the action group.
- The new factories needed the shop's gateway without reinstalling it: they link to runtimes owned by the legacy factory, which must therefore stay.

## Files

| Path | What it shows |
|---|---|
| [`bicep/main.bicep`](bicep/main.bicep) | Resource group, modules, custom roles |
| [`bicep/modules/environment.bicep`](bicep/modules/environment.bicep) | Factory, storage with two containers, Key Vault, role assignments |
| [`bicep/modules/transformation.bicep`](bicep/modules/transformation.bicep) | Log Analytics, Container Apps environment, dbt job and identity |
| [`bicep/modules/mcp.bicep`](bicep/modules/mcp.bicep) | MCP Container App, identity, roles, settings |
| [`bicep/modules/alerts.bicep`](bicep/modules/alerts.bicep) | Failed-run alert from the factory's built-in metric |
| [`bicep/entra/`](bicep/entra/) | The sign-in app registration (Microsoft Graph Bicep) |
| [`bicep/shir-link/`](bicep/shir-link/) | Linking new factories to the legacy factory's gateways |
| [`bicep/*.bicepparam`](bicep/) | Dev and prod parameters, **placeholders only** |
| [`ci/`](ci/) | Workflows from each repo, named `<repo>--<workflow>.yml` |

The workflows are kept as examples, outside `.github/workflows/`, so nothing runs in this repo; paths inside them refer to each component's own repo. Names in angle brackets (`<org>`, `<owner-object-id>`) are placeholders.
