// Resources inside rg-<org>-<env>. Defaults everywhere except what the design needs.
param env string

@description('Short name of the organisation, used in every resource name.')
param org string
param location string
param keyVaultOfficerPrincipalId string
param storageWriterPrincipalId string
param storageReaderPrincipalId string
param repoConfiguration object
param ciDataFactoryPrincipalId string

var roles = {
  storageBlobDataContributor: 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
  storageBlobDataReader: '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1'
  keyVaultSecretsUser: '4633458b-17de-408a-b874-0445c86b69e6'
  keyVaultSecretsOfficer: 'b86a8fe4-44ce-4948-aee5-eccb2c155cd7'
  dataFactoryContributor: '673868aa-7521-48a0-acc6-0f60742d39f5'
}

resource factory 'Microsoft.DataFactory/factories@2018-06-01' = {
  name: 'adf-${org}-${env}'
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: empty(repoConfiguration) ? {} : {
    repoConfiguration: repoConfiguration
  }
}

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'storage${org}${env}'
  location: location
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    isHnsEnabled: true // ADLS Gen2
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' existing = {
  parent: storage
  name: 'default'
}

resource container 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: 'focus-erp-data-raw'
}

// Warehouse and marts as Parquet, written by data-transformation-dbt.
resource analyticsContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: 'focus-erp-data-analytics'
}

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: 'kv-${org}-${env}'
  location: location
  properties: {
    tenantId: tenant().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: true // default is access policies in this API version
  }
}

resource factoryStorageRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, factory.id, roles.storageBlobDataContributor)
  scope: storage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataContributor)
    principalId: factory.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource factoryKeyVaultRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(keyVault.id, factory.id, roles.keyVaultSecretsUser)
  scope: keyVault
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.keyVaultSecretsUser)
    principalId: factory.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource officerKeyVaultRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(keyVaultOfficerPrincipalId)) {
  name: guid(keyVault.id, keyVaultOfficerPrincipalId, roles.keyVaultSecretsOfficer)
  scope: keyVault
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.keyVaultSecretsOfficer)
    principalId: keyVaultOfficerPrincipalId
    principalType: 'User'
  }
}

resource writerStorageRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(storageWriterPrincipalId)) {
  name: guid(storage.id, storageWriterPrincipalId, roles.storageBlobDataContributor)
  scope: storage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataContributor)
    principalId: storageWriterPrincipalId
    principalType: 'User'
  }
}

resource readerStorageRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(storageReaderPrincipalId)) {
  name: guid(storage.id, storageReaderPrincipalId, roles.storageBlobDataReader)
  scope: storage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataReader)
    principalId: storageReaderPrincipalId
    principalType: 'User'
  }
}

// Lets the ingestion repo's CI deploy factory JSON to this environment.
resource ciDataFactoryRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(ciDataFactoryPrincipalId)) {
  name: guid(resourceGroup().id, ciDataFactoryPrincipalId, roles.dataFactoryContributor)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.dataFactoryContributor)
    principalId: ciDataFactoryPrincipalId
    principalType: 'ServicePrincipal'
  }
}

output factoryName string = factory.name
output factoryPrincipalId string = factory.identity.principalId
