// Linked SHIR in the new factory. Same name in every factory so pipelines don't change.
param factoryName string
param sharedIrId string

resource factory 'Microsoft.DataFactory/factories@2018-06-01' existing = {
  name: factoryName
}

resource linkedIr 'Microsoft.DataFactory/factories/integrationRuntimes@2018-06-01' = {
  parent: factory
  name: 'ir-shir-onprem'
  properties: {
    type: 'SelfHosted'
    typeProperties: {
      linkedInfo: {
        authorizationType: 'RBAC'
        resourceId: sharedIrId
      }
    }
  }
}
