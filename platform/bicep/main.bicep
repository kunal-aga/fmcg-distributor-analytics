// Core infra for one environment: resource group, data factory, storage, Key Vault and roles.
targetScope = 'subscription'

@allowed(['dev', 'prod'])
param env string

@description('Short name of the organisation, used in every resource name.')
param org string

param location string = 'westus2'

@description('Object ID of a user who should be able to set Key Vault secrets by hand. Empty to skip.')
param keyVaultOfficerPrincipalId string = ''

@description('Object ID of a user who runs dbt locally and writes to storage. Empty to skip.')
param storageWriterPrincipalId string = ''

@description('Object ID of a user who queries storage from a laptop, read-only. Empty to skip.')
param storageReaderPrincipalId string = ''

@description('GitHub Git configuration for the factory. Only the dev factory sets this.')
param repoConfiguration object = {}

@description('Object ID of sp-github-data-factory-<env>, which deploys the factory from CI. Empty to skip.')
param ciDataFactoryPrincipalId string = ''

@description('Object ID of sp-github-platform-<env>, which runs what-if on platform PRs. Empty to skip.')
param ciPlatformPrincipalId string = ''

@description('dbt image the transformation job runs.')
param dbtImage string

@description('GitHub user who owns the ghcr-read-token secret in Key Vault.')
param ghcrUsername string

@description('MCP server image.')
param mcpImage string

@description('Client ID of app-<org>-mcp-server-<env> (infra/entra), which signs people in to the MCP server.')
param entraClientId string

@description('Object ID of sp-github-mcp-server-<env>, which rolls out new MCP server images from CI. Empty to skip.')
param ciMcpServerPrincipalId string = ''

@description('AgentCat project ID (proj_...) for MCP server usage analytics. Empty turns it off.')
param agentcatProjectId string = ''

@description('Address that gets an email when pl_orchestrate fails.')
param alertEmail string

var roles = {
  reader: 'acdd72a7-3385-48ef-bd42-f606fba81ae7'
}

resource rg 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: 'rg-${org}-${env}'
  location: location
}

module resources 'modules/environment.bicep' = {
  name: '${org}-resources-${env}'
  scope: rg
  params: {
    env: env
    org: org
    location: location
    keyVaultOfficerPrincipalId: keyVaultOfficerPrincipalId
    storageWriterPrincipalId: storageWriterPrincipalId
    storageReaderPrincipalId: storageReaderPrincipalId
    repoConfiguration: repoConfiguration
    ciDataFactoryPrincipalId: ciDataFactoryPrincipalId
  }
}

module transformation 'modules/transformation.bicep' = {
  name: '${org}-transformation-${env}'
  scope: rg
  params: {
    env: env
    org: org
    location: location
    dbtImage: dbtImage
    ghcrUsername: ghcrUsername
  }
  dependsOn: [resources]
}

module alerts 'modules/alerts.bicep' = {
  name: '${org}-alerts-${env}'
  scope: rg
  params: {
    env: env
    org: org
    alertEmail: alertEmail
  }
  dependsOn: [resources]
}

module mcp 'modules/mcp.bicep' = {
  name: '${org}-mcp-${env}'
  scope: rg
  params: {
    env: env
    org: org
    location: location
    mcpImage: mcpImage
    ghcrUsername: ghcrUsername
    entraClientId: entraClientId
    ciMcpServerPrincipalId: ciMcpServerPrincipalId
    pipelineOperatorRoleId: pipelineOperatorRole.id
    agentcatProjectId: agentcatProjectId
  }
  dependsOn: [transformation]
}

// Start, list, follow and cancel pipeline runs, without the right to change the factory.
// Data Factory Contributor, the narrowest built-in role that can start a run, can also edit pipelines.
resource pipelineOperatorRole 'Microsoft.Authorization/roleDefinitions@2022-04-01' = {
  name: guid(subscription().id, 'pipeline-operator')
  properties: {
    roleName: 'Pipeline Operator'
    description: 'Start, read and cancel Data Factory pipeline runs.'
    permissions: [
      {
        actions: [
          'Microsoft.DataFactory/factories/pipelines/createrun/action'
          'Microsoft.DataFactory/factories/pipelineruns/read'
          'Microsoft.DataFactory/factories/pipelineruns/cancel/action'
          'Microsoft.DataFactory/factories/querypipelineruns/action'
          'Microsoft.DataFactory/factories/querypipelineruns/read' // what the run query is actually checked against
          'Microsoft.DataFactory/factories/pipelineruns/queryactivityruns/action'
          'Microsoft.DataFactory/factories/pipelineruns/queryactivityruns/read'
        ]
      }
    ]
    assignableScopes: [subscription().id]
  }
}

// What-if needs Microsoft.Resources/deployments/*, which Reader lacks. With only Reader plus this
// role, the platform CI identity can preview a deployment but not write any resource.
resource whatIfRole 'Microsoft.Authorization/roleDefinitions@2022-04-01' = {
  name: guid(subscription().id, 'deployment-what-if')
  properties: {
    roleName: 'Deployment What-If'
    description: 'Run ARM/Bicep what-if. Pair with Reader.'
    permissions: [
      {
        actions: ['Microsoft.Resources/deployments/*']
      }
    ]
    assignableScopes: [subscription().id]
  }
}

resource platformReaderRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(ciPlatformPrincipalId)) {
  name: guid(subscription().id, ciPlatformPrincipalId, roles.reader)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.reader)
    principalId: ciPlatformPrincipalId
    principalType: 'ServicePrincipal'
  }
}

resource platformWhatIfRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(ciPlatformPrincipalId)) {
  name: guid(subscription().id, ciPlatformPrincipalId, whatIfRole.id)
  properties: {
    roleDefinitionId: whatIfRole.id
    principalId: ciPlatformPrincipalId
    principalType: 'ServicePrincipal'
  }
}

output factoryName string = resources.outputs.factoryName
output factoryPrincipalId string = resources.outputs.factoryPrincipalId
output dbtJobName string = transformation.outputs.jobName
