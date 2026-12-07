targetScope = 'resourceGroup'

@description('Existing Sentinel workspace. This deployment does not recreate or change the workspace.')
@minLength(4)
param workspaceName string

@description('Use the same region as the existing workspace.')
@minLength(1)
param location string

resource workspace 'Microsoft.OperationalInsights/workspaces@2025-02-01' existing = {
  name: workspaceName
}

var tableName = 'NomaDemoFindings_CL'
var streamName = 'Custom-NomaDemoFindings_CL'
var columns = [
  { name: 'TimeGenerated', type: 'datetime' }
  { name: 'DemoRunId', type: 'string' }
  { name: 'IsSynthetic', type: 'boolean' }
  { name: 'FindingId', type: 'string' }
  { name: 'FindingTitle', type: 'string' }
  { name: 'Severity', type: 'string' }
  { name: 'Status', type: 'string' }
  { name: 'AssetId', type: 'string' }
  { name: 'AssetName', type: 'string' }
  { name: 'AssetType', type: 'string' }
  { name: 'Owner', type: 'string' }
  { name: 'Category', type: 'string' }
  { name: 'Description', type: 'string' }
  { name: 'RawData', type: 'dynamic' }
]

resource table 'Microsoft.OperationalInsights/workspaces/tables@2025-02-01' = {
  parent: workspace
  name: tableName
  properties: {
    plan: 'Analytics'
    retentionInDays: 30
    totalRetentionInDays: 30
    schema: {
      name: tableName
      columns: columns
    }
  }
}

resource dcr 'Microsoft.Insights/dataCollectionRules@2023-03-11' = {
  name: 'dcr-noma-demo'
  location: location
  kind: 'Direct'
  tags: {
    workload: 'noma-demo'
    dataMode: 'synthetic-only'
  }
  properties: {
    description: 'Synthetic partner demo only. No Noma API access or scheduled polling.'
    streamDeclarations: {
      '${streamName}': {
        columns: columns
      }
    }
    destinations: {
      logAnalytics: [
        {
          name: 'demoWorkspace'
          workspaceResourceId: workspace.id
        }
      ]
    }
    dataFlows: [
      {
        streams: [streamName]
        destinations: ['demoWorkspace']
        transformKql: 'source | where IsSynthetic == true'
        outputStream: streamName
      }
    ]
  }
  dependsOn: [table]
}

resource definition 'Microsoft.SecurityInsights/dataConnectorDefinitions@2025-09-01' = {
  scope: workspace
  name: 'NomaSyntheticDemo'
  kind: 'Customizable'
  properties: {
    connectorUiConfig: {
      id: 'NomaSyntheticDemo'
      title: 'Noma - SYNTHETIC DEMO (not connected to Noma)'
      publisher: 'Synthetic reference - not an official Noma connector'
      descriptionMarkdown: '**SYNTHETIC DATA ONLY.** This is a manual Logs Ingestion API demonstration, not a live Noma integration. The schema and findings are illustrative, not verified against the Noma GraphQL API. Dummy credentials are not transmitted. Live authentication, queries, pagination, incremental filtering, and API error handling remain unverified.'
      graphQueries: [
        {
          metricName: 'Synthetic findings received'
          legend: 'Synthetic demo findings'
          baseQuery: '${tableName} | where IsSynthetic == true'
        }
      ]
      dataTypes: [
        {
          name: tableName
          lastDataReceivedQuery: '${tableName}\n| where IsSynthetic == true\n| summarize Time = max(TimeGenerated)\n| where isnotempty(Time)'
        }
      ]
      connectivityCriteria: [
        {
          type: 'IsConnectedQuery'
          value: ['${tableName} | where TimeGenerated > ago(7d) and IsSynthetic == true | take 1']
        }
      ]
      availability: {
        isPreview: true
        status: 1
      }
      permissions: {
        resourceProvider: [
          {
            provider: 'Microsoft.OperationalInsights/workspaces'
            providerDisplayName: 'Sentinel demo workspace'
            permissionsDisplayText: 'Workspace read access is required to view the demo.'
            scope: 'Workspace'
            requiredPermissions: {
              read: true
            }
          }
        ]
        customs: [
          {
            name: 'Azure Monitor ingestion'
            description: 'The local demo runner uses Azure sign-in and Monitoring Metrics Publisher on the demo DCR or an inherited scope. No Noma credentials are used.'
          }
        ]
      }
      instructionSteps: [
        {
          title: 'Synthetic demo is provisioned'
          description: 'No Connect action is needed. This entry reflects manually ingested synthetic rows; it does not represent a running API poller.'
          instructions: [
            {
              type: 'Markdown'
              parameters: {
                content: 'From docs/reference/noma-synthetic-demo, configure config.json as described in README.md, then run `python3 demo.py ingest --confirm` and `python3 demo.py verify --wait-seconds 900`. Use demo-queries.kql for investigation examples. Before a live connector can be built, Noma must provide working API credentials and authenticated GraphQL query, paging, and timestamp-filter documentation.'
              }
            }
          ]
        }
        {
          title: 'Query the synthetic findings in Logs'
          description: 'Copy these queries into the workspace Logs editor. All results are synthetic.'
          instructions: [
            {
              type: 'Markdown'
              parameters: {
                content: 'Synthetic severity summary:\n```kql\n${tableName}\n| where TimeGenerated > ago(24h) and IsSynthetic == true\n| summarize Findings=count() by Severity\n```\n\nSynthetic high-priority findings:\n```kql\n${tableName}\n| where TimeGenerated > ago(24h) and IsSynthetic == true\n| where Severity in ("High", "Critical")\n| project TimeGenerated, FindingId, FindingTitle, Severity, AssetName, Owner, DemoRunId\n```'
              }
            }
          ]
        }
      ]
    }
  }
  dependsOn: [dcr]
}

output workspaceResourceId string = workspace.id
output workspaceCustomerId string = workspace.properties.customerId
output tableName string = table.name
output dcrResourceId string = dcr.id
output dcrImmutableId string = dcr.properties.immutableId
output logsIngestionEndpoint string = dcr.properties.endpoints.logsIngestion
output streamName string = streamName
output connectorDefinitionId string = definition.id
output dataMode string = 'synthetic-only'
