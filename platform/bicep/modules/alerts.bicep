// Emails alertEmail when a pl_orchestrate run fails. Uses the factory's built-in PipelineFailedRuns
// metric, so the pipelines need no alerting code. Stateless (autoMitigate off): one email per
// 5-minute window with a failure, no "resolved" email, and a rule that never sits in a fired state.
param env string

@description('Short name of the organisation, used in every resource name.')
param org string

@description('Address that gets the failure email.')
param alertEmail string

resource factory 'Microsoft.DataFactory/factories@2018-06-01' existing = {
  name: 'adf-${org}-${env}'
}

resource actionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: 'ag-${org}-${env}'
  location: 'global'
  properties: {
    groupShortName: '${org}-${env}'
    enabled: true
    emailReceivers: [
      {
        name: 'email'
        emailAddress: alertEmail
        useCommonAlertSchema: true
      }
    ]
  }
}

resource orchestrateFailedAlert 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'alert-${org}-orchestrate-failed-${env}'
  location: 'global'
  properties: {
    description: 'A pl_orchestrate run in adf-${org}-${env} failed. Check the run in ADF monitoring.'
    severity: 1
    enabled: true
    autoMitigate: false
    scopes: [factory.id]
    evaluationFrequency: 'PT5M'
    windowSize: 'PT5M'
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          criterionType: 'StaticThresholdCriterion'
          name: 'failed_runs'
          metricName: 'PipelineFailedRuns'
          dimensions: [
            {
              name: 'Name'
              operator: 'Include'
              values: ['pl_orchestrate']
            }
          ]
          operator: 'GreaterThan'
          threshold: 0
          timeAggregation: 'Total'
        }
      ]
    }
    actions: [
      {
        actionGroupId: actionGroup.id
      }
    ]
  }
}
