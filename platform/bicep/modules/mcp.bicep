// MCP server (mcp-server) as a Container App, in rg-<org>-<env>. Needs environment.bicep's storage and
// Key Vault, transformation.bicep's Container Apps environment, and the GHCR token in Key Vault as ghcr-read-token.
param env string

@description('Short name of the organisation, used in every resource name.')
param org string
param location string

@description('MCP server image, e.g. ghcr.io/<github-org>/mcp-server:latest.')
param mcpImage string

@description('GitHub user who owns the ghcr-read-token (classic token, read:packages only).')
param ghcrUsername string

@description('Client ID of app-<org>-mcp-server-<env> (infra/entra), which signs people in.')
param entraClientId string

@description('Object ID of sp-github-mcp-server-<env>, which rolls out new images from CI. Empty to skip.')
param ciMcpServerPrincipalId string

@description('Resource ID of the Pipeline Operator custom role, which lets the server start and cancel pl_orchestrate runs.')
param pipelineOperatorRoleId string

@description('AgentCat project ID (proj_...) for usage analytics. Empty turns it off.')
param agentcatProjectId string = ''

var roles = {
  storageBlobDataReader: '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1'
  keyVaultSecretsUser: '4633458b-17de-408a-b874-0445c86b69e6'
  contributor: 'b24988ac-6180-42a0-ab88-20f7382dd24c'
  managedIdentityOperator: 'f1a07417-d97a-45cb-824c-7a7467783830'
}

var appName = 'ca-${org}-mcp-server-${env}'

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: 'storage${org}${env}'

  resource blobService 'blobServices' existing = {
    name: 'default'

    resource analytics 'containers' existing = {
      name: 'focus-erp-data-analytics'
    }
  }
}

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: 'kv-${org}-${env}'

  resource ghcrToken 'secrets' existing = {
    name: 'ghcr-read-token'
  }
}

resource containerEnv 'Microsoft.App/managedEnvironments@2026-07-01' existing = {
  name: 'cae-${org}-${env}'
}

resource factory 'Microsoft.DataFactory/factories@2018-06-01' existing = {
  name: 'adf-${org}-${env}'
}

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2024-11-30' = {
  name: 'id-${org}-mcp-server-${env}'
  location: location
}

// Read the marts only: no access to the raw container, which holds personal data.
resource analyticsReaderRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage::blobService::analytics.id, identity.id, roles.storageBlobDataReader)
  scope: storage::blobService::analytics
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataReader)
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource ghcrTokenRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(keyVault::ghcrToken.id, identity.id, roles.keyVaultSecretsUser)
  scope: keyVault::ghcrToken
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.keyVaultSecretsUser)
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// Start, follow and cancel pl_orchestrate runs (the refresh tools). This factory only, and no right to edit it.
resource factoryRunRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(factory.id, identity.id, pipelineOperatorRoleId)
  scope: factory
  properties: {
    roleDefinitionId: pipelineOperatorRoleId
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource app 'Microsoft.App/containerApps@2026-07-01' = {
  name: appName
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  properties: {
    environmentId: containerEnv.id
    workloadProfileName: 'Consumption'
    configuration: {
      ingress: {
        external: true
        targetPort: 8000
      }
      secrets: [
        {
          name: 'ghcr-read-token'
          keyVaultUrl: keyVault::ghcrToken.properties.secretUri
          identity: identity.id
        }
      ]
      registries: [
        {
          server: 'ghcr.io'
          username: ghcrUsername
          passwordSecretRef: 'ghcr-read-token'
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'mcp'
          image: mcpImage
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: concat([
            { name: 'APP_ENV', value: env } // tags usage analytics events with the environment
            { name: 'STORAGE_ACCOUNT', value: storage.name }
            { name: 'AZURE_CLIENT_ID', value: identity.properties.clientId } // DuckDB signs in to storage as this identity
            { name: 'PUBLIC_BASE_URL', value: 'https://${appName}.${containerEnv.properties.defaultDomain}' }
            { name: 'ENTRA_TENANT_ID', value: tenant().tenantId }
            { name: 'ENTRA_CLIENT_ID', value: entraClientId }
            { name: 'DATA_FACTORY_ID', value: factory.id } // the factory whose pl_orchestrate the refresh tools run
          ], empty(agentcatProjectId) ? [] : [
            { name: 'AGENTCAT_PROJECT_ID', value: agentcatProjectId } // usage analytics (build-2-mcp/usage_analytics.py)
          ])
        }
      ]
      // Scales to zero when idle. One replica at most: MCP sessions live in the replica's memory.
      scale: {
        minReplicas: 0
        maxReplicas: 1
      }
    }
  }
  dependsOn: [ghcrTokenRole]
}

// CI sets a new image on this app only. Updating the app also needs the right to attach its identity.
resource ciAppRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(ciMcpServerPrincipalId)) {
  name: guid(app.id, ciMcpServerPrincipalId, roles.contributor)
  scope: app
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.contributor)
    principalId: ciMcpServerPrincipalId
    principalType: 'ServicePrincipal'
  }
}

resource ciIdentityRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(ciMcpServerPrincipalId)) {
  name: guid(identity.id, ciMcpServerPrincipalId, roles.managedIdentityOperator)
  scope: identity
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.managedIdentityOperator)
    principalId: ciMcpServerPrincipalId
    principalType: 'ServicePrincipal'
  }
}

output appUrl string = 'https://${app.properties.configuration.ingress.fqdn}/mcp'
