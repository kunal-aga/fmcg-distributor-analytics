// Grants a factory identity Contributor on one shared SHIR, which linking requires.
param sharedFactoryName string
param sharedIrName string
param principalId string

@description('Resource ID of the factory being linked. Used for the role name so what-if can resolve it.')
param factoryId string

var contributor = 'b24988ac-6180-42a0-ab88-20f7382dd24c'

resource sharedFactory 'Microsoft.DataFactory/factories@2018-06-01' existing = {
  name: sharedFactoryName
}

resource sharedIr 'Microsoft.DataFactory/factories/integrationRuntimes@2018-06-01' existing = {
  parent: sharedFactory
  name: sharedIrName
}

resource role 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(sharedIr.id, factoryId, contributor)
  scope: sharedIr
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', contributor)
    principalId: principalId
    principalType: 'ServicePrincipal'
  }
}

output sharedIrId string = sharedIr.id
