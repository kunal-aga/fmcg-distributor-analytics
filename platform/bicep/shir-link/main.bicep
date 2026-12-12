// Links a new factory to a SHIR owned by the old factory in rg-legacy-bi.
// Deploy after infra/main.bicep, since it needs the new factory's identity.
targetScope = 'subscription'

@allowed(['dev', 'prod'])
param env string

@description('Short name of the organisation, used in every resource name.')
param org string

@description('Name of the shared SHIR in the old factory.')
param sharedIrName string

param sharedRgName string = 'rg-legacy-bi'
param sharedFactoryName string = 'adf-legacy'

resource factory 'Microsoft.DataFactory/factories@2018-06-01' existing = {
  name: 'adf-${org}-${env}'
  scope: resourceGroup('rg-${org}-${env}')
}

module sharedIrRole 'modules/shared-ir-role.bicep' = {
  name: '${org}-shir-role-${env}'
  scope: resourceGroup(sharedRgName)
  params: {
    sharedFactoryName: sharedFactoryName
    sharedIrName: sharedIrName
    principalId: factory.identity.principalId
    factoryId: factory.id
  }
}

module linkedIr 'modules/linked-ir.bicep' = {
  name: '${org}-linked-ir-${env}'
  scope: resourceGroup('rg-${org}-${env}')
  params: {
    factoryName: factory.name
    sharedIrId: sharedIrRole.outputs.sharedIrId
  }
}
