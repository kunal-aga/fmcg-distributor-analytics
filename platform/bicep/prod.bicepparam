using 'main.bicep'

param env = 'prod'
param org = '<org>'

// The owner's Azure user, so the SQL password secret can be set by hand.
param keyVaultOfficerPrincipalId = '<owner-object-id>'

// Same user, read-only, so prod raw and analytics data can be queried from a laptop.
param storageReaderPrincipalId = '<owner-object-id>'

// CI identities (app registrations made with az).
param ciDataFactoryPrincipalId = '<ci-principal-id>' // sp-github-data-factory-prod
param ciPlatformPrincipalId = '<ci-principal-id>' // sp-github-platform-prod

// dbt job (caj-<org>-dbt-<env>). The image is pushed by data-transformation-dbt on merge to main.
param dbtImage = 'ghcr.io/<github-org>/data-transformation-dbt:latest'
param ghcrUsername = '<github-user>' // owner of the classic read:packages token in ghcr-read-token

// MCP server (ca-<org>-mcp-server-prod). The image is pushed by mcp-server on merge to main.
param mcpImage = 'ghcr.io/<github-org>/mcp-server:latest'
param entraClientId = '<entra-client-id>' // app-<org>-mcp-server-prod, from the infra/entra deployment
param ciMcpServerPrincipalId = '<ci-principal-id>' // sp-github-mcp-server-prod
param agentcatProjectId = '<agentcat-project-id>' // AgentCat project (free plan, shared with dev; events tagged env)

// Gets an email when pl_orchestrate fails (ag-<org>-<env>, alert-<org>-orchestrate-failed-<env>).
param alertEmail = '<alert-email>'
