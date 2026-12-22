targetScope = 'resourceGroup'

@minLength(4)
@description('Existing Sentinel-enabled workspace in this resource group.')
param workspaceName string

@description('Region of the existing workspace.')
param location string

@description('Noma client ID. One Noma connection is supported per workspace in this reference.')
param clientId string = ''

@secure()
@description('Only needed for polling. Supply the Noma client secret through a secure parameter source.')
param clientSecret string = ''

@description('Opt in to recurring live Noma API collection. False omits the poller resource but does not delete an existing poller; explicitly delete the workspace-scoped NomaIssues poller resource to stop collection.')
param pollingEnabled bool = false

var tableConfig = loadJsonContent('../../../../Solutions/Noma/Data Connectors/NomaSecurityIssuesLogs_ccf/NomaSecurityIssuesLogs_Table.json')
var dcrConfig = loadJsonContent('../../../../Solutions/Noma/Data Connectors/NomaSecurityIssuesLogs_ccf/NomaSecurityIssuesLogs_DCR.json')
var definitionConfig = loadJsonContent('../../../../Solutions/Noma/Data Connectors/NomaSecurityIssuesLogs_ccf/NomaSecurityIssuesLogs_connectorDefinition.json')
var ui = definitionConfig.properties.connectorUiConfig
var pollerConfig = loadJsonContent('../../../../Solutions/Noma/Data Connectors/NomaSecurityIssuesLogs_ccf/NomaSecurityIssuesLogs_PollerConfig.json')[0]

resource workspace 'Microsoft.OperationalInsights/workspaces@2025-02-01' existing = {
  name: workspaceName
}

resource table 'Microsoft.OperationalInsights/workspaces/tables@2025-02-01' = {
  parent: workspace
  name: tableConfig.name
  properties: tableConfig.properties
}

resource endpoint 'Microsoft.Insights/dataCollectionEndpoints@2023-03-11' = {
  name: 'dce-noma-issues'
  location: location
  properties: {
    description: 'Noma CCF issue snapshot ingestion endpoint.'
    networkAcls: {
      publicNetworkAccess: 'Enabled'
    }
  }
}

resource rule 'Microsoft.Insights/dataCollectionRules@2023-03-11' = {
  name: dcrConfig.name
  location: location
  properties: union(dcrConfig.properties, {
    dataCollectionEndpointId: endpoint.id
    destinations: {
      logAnalytics: [
        {
          name: 'NomaWorkspace'
          workspaceResourceId: workspace.id
        }
      ]
    }
  })
  dependsOn: [table]
}

resource definition 'Microsoft.SecurityInsights/dataConnectorDefinitions@2025-09-01' = {
  scope: workspace
  name: definitionConfig.name
  kind: 'Customizable'
  properties: {
    // The standalone API omits graphQueriesTableName and sampleQueries on readback.
    connectorUiConfig: {
      id: ui.id
      title: ui.title
      publisher: ui.publisher
      descriptionMarkdown: ui.descriptionMarkdown
      graphQueries: ui.graphQueries
      dataTypes: ui.dataTypes
      connectivityCriteria: ui.connectivityCriteria
      availability: ui.availability
      permissions: ui.permissions
      instructionSteps: ui.instructionSteps
    }
  }
}

resource poller 'Microsoft.SecurityInsights/dataConnectors@2025-09-01' = if (pollingEnabled) {
  scope: workspace
  name: pollerConfig.name
  kind: 'RestApiPoller'
  properties: union(pollerConfig.properties, {
    auth: union(pollerConfig.properties.auth, {
      userName: {
        key: pollerConfig.properties.auth.userName.key
        value: pollingEnabled && empty(trim(clientId)) ? fail('A Noma client ID is required for polling.') : clientId
      }
      password: {
        key: pollerConfig.properties.auth.password.key
        value: pollingEnabled && empty(trim(clientSecret)) ? fail('A Noma client secret is required for polling.') : clientSecret
      }
    })
    addOnAttributes: union(pollerConfig.properties.addOnAttributes, {
      clientId: clientId
    })
    dcrConfig: {
      dataCollectionEndpoint: endpoint.properties.logsIngestion.endpoint
      dataCollectionRuleImmutableId: rule.properties.immutableId
      streamName: pollerConfig.properties.dcrConfig.streamName
    }
  })
  dependsOn: [definition]
}

output tableName string = table.name
output dcrImmutableId string = rule.properties.immutableId
output logsIngestionEndpoint string = endpoint.properties.logsIngestion.endpoint
output pollingRequested bool = pollingEnabled
