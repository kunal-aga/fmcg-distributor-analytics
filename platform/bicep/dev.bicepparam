using 'main.bicep'

param env = 'dev'
param org = '<org>'

// The owner's Azure user, so the SQL password secret can be set by hand.
param keyVaultOfficerPrincipalId = '<owner-object-id>'

// Same user, so a local dbt build can write the warehouse and marts Parquet files. Dev only.
param storageWriterPrincipalId = '<owner-object-id>'

// Kept in Bicep so a redeploy doesn't drop the factory's Git connection.
param repoConfiguration = {
  type: 'FactoryGitHubConfiguration'
  accountName: '<github-org>'
  repositoryName: 'data-factory'
  collaborationBranch: 'main'
  rootFolder: '/adf'
}

// CI identities (app registrations made with az).
param ciDataFactoryPrincipalId = '<ci-principal-id>' // sp-github-data-factory-dev
param ciPlatformPrincipalId = '<ci-principal-id>' // sp-github-platform-dev

// dbt job (caj-<org>-dbt-<env>). The image is pushed by data-transformation-dbt on merge to main.
param dbtImage = 'ghcr.io/<github-org>/data-transformation-dbt:latest'
param ghcrUsername = '<github-user>' // owner of the classic read:packages token in ghcr-read-token

// MCP server (ca-<org>-mcp-server-dev). The image is pushed by mcp-server on merge to main; PRs then roll their own out here.
param mcpImage = 'ghcr.io/<github-org>/mcp-server:latest'
param entraClientId = '<entra-client-id>' // app-<org>-mcp-server-dev, from the infra/entra deployment
param ciMcpServerPrincipalId = '<ci-principal-id>' // sp-github-mcp-server-dev
// Usage analytics off in dev: the free plan's one AgentCat project is prod's, and AgentCat merges chats by the same person
// less than 30 minutes apart, dev and prod alike. To test an analytics change, set the project ID here and deploy dev.
param agentcatProjectId = ''

// Gets an email when pl_orchestrate fails (ag-<org>-<env>, alert-<org>-orchestrate-failed-<env>).
param alertEmail = '<alert-email>'
