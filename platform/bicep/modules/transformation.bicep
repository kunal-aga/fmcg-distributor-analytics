// dbt as a manually started Container Apps job, in rg-<org>-<env>. Needs environment.bicep's
// storage and Key Vault, and the GHCR token already set in Key Vault as ghcr-read-token.
param env string

@description('Short name of the organisation, used in every resource name.')
param org string
param location string

@description('dbt image, e.g. ghcr.io/<github-org>/data-transformation-dbt:latest.')
param dbtImage string

@description('GitHub user who owns the ghcr-read-token (classic token, read:packages only).')
param ghcrUsername string

var roles = {
  storageBlobDataReader: '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1'
  storageBlobDataContributor: 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
  keyVaultSecretsUser: '4633458b-17de-408a-b874-0445c86b69e6'
  containerAppsJobsOperator: 'b9a307c4-5aa3-4b52-ba60-2b17c136cd7b'
}

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: 'storage${org}${env}'

  resource blobService 'blobServices' existing = {
    name: 'default'

    resource raw 'containers' existing = {
      name: 'focus-erp-data-raw'
    }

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

resource factory 'Microsoft.DataFactory/factories@2018-06-01' existing = {
  name: 'adf-${org}-${env}'
}

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2024-11-30' = {
  name: 'id-${org}-dbt-${env}'
  location: location
}

resource rawReaderRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage::blobService::raw.id, identity.id, roles.storageBlobDataReader)
  scope: storage::blobService::raw
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataReader)
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource analyticsWriterRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage::blobService::analytics.id, identity.id, roles.storageBlobDataContributor)
  scope: storage::blobService::analytics
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataContributor)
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

resource logs 'Microsoft.OperationalInsights/workspaces@2026-03-01' = {
  name: 'log-${org}-${env}'
  location: location
}

resource containerEnv 'Microsoft.App/managedEnvironments@2026-07-01' = {
  name: 'cae-${org}-${env}'
  location: location
  properties: {
    workloadProfiles: [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
    ]
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
  }
}

resource job 'Microsoft.App/jobs@2026-07-01' = {
  name: 'caj-${org}-dbt-${env}'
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
      triggerType: 'Manual'
      replicaTimeout: 1800
      replicaRetryLimit: 0
      manualTriggerConfig: {
        parallelism: 1
        replicaCompletionCount: 1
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
          name: 'dbt'
          image: dbtImage
          // A local full build peaked at about 0.75 GB, so the smallest size (0.5 GiB) is too small.
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: [
            { name: 'DBT_TARGET', value: env }
            { name: 'STORAGE_ACCOUNT', value: storage.name }
            { name: 'AZURE_CLIENT_ID', value: identity.properties.clientId } // picks this identity for DuckDB's credential chain
          ]
        }
      ]
    }
  }
  dependsOn: [ghcrTokenRole]
}

// Lets the factory's pl_orchestrate start the job and read its executions. Start permission also
// lets it use the job's secrets.
resource factoryJobRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(job.id, factory.id, roles.containerAppsJobsOperator)
  scope: job
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.containerAppsJobsOperator)
    principalId: factory.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

output jobName string = job.name
