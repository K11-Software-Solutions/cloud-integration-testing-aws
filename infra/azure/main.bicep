// The Azure version of the claims intake lab, for a real subscription. NOT DEPLOYED for this repository:
// it is compiled with `bicep build` (CI does this) and its compiled form is checked by the static tests, but it
// has never been run against Azure. Locally, infra/azure/deploy_local.py renders the same parameters into the
// emulators' configuration instead. See tutorial azure/10 for how to deploy it to a sandbox subscription.
//
//   az group create -n claims-lab-rg -l westeurope
//   az deployment group create -g claims-lab-rg -f infra/azure/main.bicep
//   (then publish app/azure_functions with `func azure functionapp publish <functionAppName>`)
//
// Design: no keys or connection strings in the app. The function app has a system-assigned managed identity,
// and each data-plane role below gives it only what one function needs. The API key lives in Key Vault and
// reaches the app as a Key Vault reference.

@description('Short prefix for resource names (lower case letters and digits).')
@minLength(3)
@maxLength(11)
param prefix string = 'claimslab'

param location string = resourceGroup().location

@description('Service Bus deliveries before a message is dead-lettered (the agreed retry policy is 3).')
@minValue(1)
param maxDeliveryCount int = 3

@description('Service Bus peek-lock duration on the intake queue (ISO 8601).')
param lockDuration string = 'PT30S'

@description('host.json functionTimeout, set through an app setting.')
param functionTimeout string = '00:00:10'

@description('How long the Functions host keeps renewing a message lock.')
param maxAutoLockRenewalDuration string = '00:05:00'

@description('LAB DEFECT D04 only. Never true in a real deployment.')
param grantBroadAccess bool = false

@description('LAB DEFECT D06 only. Empty = the API key is a Key Vault reference.')
@secure()
param apiKeyLiteral string = ''

@description('The API key stored in Key Vault. A new random value on each deployment unless you pass one.')
@secure()
param apiKeyValue string = newGuid()

var suffix = uniqueString(resourceGroup().id)
var storageName = take('${prefix}${suffix}', 24)
var appName = '${prefix}-func-${suffix}'

// Built-in role definition ids (the same in every tenant). keyVaultReader is the role named
// "Key Vault Secrets User": it can read secret values, nothing else.
var roles = {
  storageBlobDataReader: '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1'
  storageBlobDataContributor: 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
  serviceBusDataReceiver: '4f6d3b9b-027b-4f4c-9142-0e5a2a2247e0'
  serviceBusDataSender: '69a216fc-b8fb-44d8-bc22-1f3c2cd27a39'
  keyVaultReader: '4633458b-17de-408a-b874-0445c86b69e6'
  contributor: 'b24988ac-6180-42a0-ab88-20f7382dd24c'
}
var cosmosDataContributor = '00000000-0000-0000-0000-000000000002' // Cosmos DB Built-in Data Contributor

// ---------------------------------------------------------------- observability
resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: '${prefix}-logs-${suffix}'
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource insights 'Microsoft.Insights/components@2020-02-02' = {
  name: '${prefix}-ai-${suffix}'
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: workspace.id
    DisableLocalAuth: true
  }
}

// ---------------------------------------------------------------- storage
resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }
}

resource blobs 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource inbound 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobs
  name: 'inbound'
  properties: { publicAccess: 'None' }
}

resource reports 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobs
  name: 'reports'
  properties: { publicAccess: 'None' }
}

// ---------------------------------------------------------------- messaging
resource bus 'Microsoft.ServiceBus/namespaces@2022-10-01-preview' = {
  name: '${prefix}-sb-${suffix}'
  location: location
  sku: { name: 'Standard', tier: 'Standard' }
  properties: { disableLocalAuth: true, minimumTlsVersion: '1.2' }
}

resource intake 'Microsoft.ServiceBus/namespaces/queues@2022-10-01-preview' = {
  parent: bus
  name: 'intake'
  properties: {
    maxDeliveryCount: maxDeliveryCount
    lockDuration: lockDuration
    defaultMessageTimeToLive: 'P14D'
    deadLetteringOnMessageExpiration: true
  }
}

resource rejects 'Microsoft.ServiceBus/namespaces/queues@2022-10-01-preview' = {
  parent: bus
  name: 'rejects'
  properties: { maxDeliveryCount: 10, lockDuration: 'PT30S', defaultMessageTimeToLive: 'P14D' }
}

resource loadComplete 'Microsoft.ServiceBus/namespaces/topics@2022-10-01-preview' = {
  parent: bus
  name: 'load-complete'
  properties: { defaultMessageTimeToLive: 'P14D' }
}

resource opsSubscription 'Microsoft.ServiceBus/namespaces/topics/subscriptions@2022-10-01-preview' = {
  parent: loadComplete
  name: 'operations'
  properties: { maxDeliveryCount: 10, lockDuration: 'PT30S', deadLetteringOnMessageExpiration: true }
}

// Event Grid: BlobCreated for *.csv in the inbound container -> intake queue. Event Grid delivers with the
// system topic's managed identity, which needs Azure Service Bus Data Sender on the queue.
resource storageEvents 'Microsoft.EventGrid/systemTopics@2023-12-15-preview' = {
  name: '${prefix}-events-${suffix}'
  location: location
  identity: { type: 'SystemAssigned' }
  properties: {
    source: storage.id
    topicType: 'Microsoft.Storage.StorageAccounts'
  }
}

resource eventsCanSend 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(intake.id, storageEvents.id, roles.serviceBusDataSender)
  scope: intake
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.serviceBusDataSender)
    principalId: storageEvents.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource blobCreatedToIntake 'Microsoft.EventGrid/systemTopics/eventSubscriptions@2023-12-15-preview' = {
  parent: storageEvents
  name: 'inbound-csv-to-intake'
  dependsOn: [ eventsCanSend ]
  properties: {
    eventDeliverySchema: 'EventGridSchema'
    deliveryWithResourceIdentity: {
      identity: { type: 'SystemAssigned' }
      destination: {
        endpointType: 'ServiceBusQueue'
        properties: { resourceId: intake.id }
      }
    }
    filter: {
      includedEventTypes: [ 'Microsoft.Storage.BlobCreated' ]
      subjectBeginsWith: '/blobServices/default/containers/inbound/blobs/'
      subjectEndsWith: '.csv'
    }
    retryPolicy: { maxDeliveryAttempts: 30, eventTimeToLiveInMinutes: 1440 }
  }
}

// ---------------------------------------------------------------- data
resource cosmos 'Microsoft.DocumentDB/databaseAccounts@2024-05-15' = {
  name: '${prefix}-cosmos-${suffix}'
  location: location
  kind: 'GlobalDocumentDB'
  properties: {
    databaseAccountOfferType: 'Standard'
    disableLocalAuth: true
    locations: [ { locationName: location, failoverPriority: 0 } ]
    capabilities: [ { name: 'EnableServerless' } ]
  }
}

resource database 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases@2024-05-15' = {
  parent: cosmos
  name: 'claimslab'
  properties: { resource: { id: 'claimslab' } }
}

resource claims 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers@2024-05-15' = {
  parent: database
  name: 'claims'
  properties: { resource: { id: 'claims', partitionKey: { paths: [ '/claim_id' ], kind: 'Hash' } } }
}

resource batches 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers@2024-05-15' = {
  parent: database
  name: 'batches'
  properties: { resource: { id: 'batches', partitionKey: { paths: [ '/batch_id' ], kind: 'Hash' } } }
}

// ---------------------------------------------------------------- secrets
resource vault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: take('${prefix}kv${suffix}', 24)
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
  }
}

resource apiKeySecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: vault
  name: 'claims-api-key'
  properties: { value: apiKeyValue }
}

// ---------------------------------------------------------------- function app
// Linux Consumption (Y1) keeps the template short. For a new production app Microsoft recommends the Flex
// Consumption plan instead (Linux Consumption is being retired); the app settings and roles stay the same.
resource plan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: '${prefix}-plan-${suffix}'
  location: location
  sku: { name: 'Y1', tier: 'Dynamic' }
  kind: 'functionapp'
  properties: { reserved: true }
}

resource app 'Microsoft.Web/sites@2023-12-01' = {
  name: appName
  location: location
  kind: 'functionapp,linux'
  identity: { type: 'SystemAssigned' }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    keyVaultReferenceIdentity: 'SystemAssigned'
    siteConfig: {
      linuxFxVersion: 'Python|3.12'
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      appSettings: [
        { name: 'FUNCTIONS_EXTENSION_VERSION', value: '~4' }
        { name: 'FUNCTIONS_WORKER_RUNTIME', value: 'python' }
        { name: 'AzureWebJobsStorage__accountName', value: storage.name }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: insights.properties.ConnectionString }
        { name: 'APPLICATIONINSIGHTS_AUTHENTICATION_STRING', value: 'Authorization=AAD' }
        { name: 'ServiceBusConnection__fullyQualifiedNamespace', value: '${bus.name}.servicebus.windows.net' }
        { name: 'SERVICEBUS_NAMESPACE', value: '${bus.name}.servicebus.windows.net' }
        { name: 'STORAGE_ACCOUNT_URL', value: storage.properties.primaryEndpoints.blob }
        { name: 'COSMOS_ENDPOINT', value: cosmos.properties.documentEndpoint }
        { name: 'COSMOS_DATABASE', value: database.name }
        { name: 'CLAIMS_CONTAINER', value: claims.name }
        { name: 'BATCHES_CONTAINER', value: batches.name }
        { name: 'INBOUND_CONTAINER', value: inbound.name }
        { name: 'REPORTS_CONTAINER', value: reports.name }
        { name: 'INTAKE_QUEUE', value: intake.name }
        { name: 'REJECTS_QUEUE', value: rejects.name }
        { name: 'LOAD_COMPLETE_TOPIC', value: loadComplete.name }
        { name: 'API_KEY', value: empty(apiKeyLiteral) ? '@Microsoft.KeyVault(SecretUri=${apiKeySecret.properties.secretUri})' : apiKeyLiteral }
        { name: 'ALLOW_CHAOS', value: 'false' }
        { name: 'AzureFunctionsJobHost__functionTimeout', value: functionTimeout }
        { name: 'AzureFunctionsJobHost__extensions__serviceBus__maxAutoLockRenewalDuration', value: maxAutoLockRenewalDuration }
      ]
    }
  }
}

// ---------------------------------------------------------------- least-privilege role assignments
var principal = app.identity.principalId

resource readInbound 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(inbound.id, app.id, roles.storageBlobDataReader)
  scope: inbound
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataReader)
    principalId: principal
    principalType: 'ServicePrincipal'
  }
}

resource writeReports 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(reports.id, app.id, roles.storageBlobDataContributor)
  scope: reports
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataContributor)
    principalId: principal
    principalType: 'ServicePrincipal'
  }
}

// The Functions host keeps its own state (timer locks) in the storage account: it needs blob write there.
// Scoped to the host's container would be tighter; the host creates several, so this is at account level.
resource hostStorage 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, app.id, roles.storageBlobDataContributor)
  scope: storage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataContributor)
    principalId: principal
    principalType: 'ServicePrincipal'
  }
}

resource receiveIntake 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(intake.id, app.id, roles.serviceBusDataReceiver)
  scope: intake
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.serviceBusDataReceiver)
    principalId: principal
    principalType: 'ServicePrincipal'
  }
}

resource sendRejects 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(rejects.id, app.id, roles.serviceBusDataSender)
  scope: rejects
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.serviceBusDataSender)
    principalId: principal
    principalType: 'ServicePrincipal'
  }
}

resource sendLoadComplete 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(loadComplete.id, app.id, roles.serviceBusDataSender)
  scope: loadComplete
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.serviceBusDataSender)
    principalId: principal
    principalType: 'ServicePrincipal'
  }
}

resource readApiKey 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(apiKeySecret.id, app.id, roles.keyVaultReader)
  scope: apiKeySecret
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.keyVaultReader)
    principalId: principal
    principalType: 'ServicePrincipal'
  }
}

// Cosmos DB data-plane access is its own RBAC system (sqlRoleAssignments), scoped here to the one database.
resource cosmosData 'Microsoft.DocumentDB/databaseAccounts/sqlRoleAssignments@2024-05-15' = {
  parent: cosmos
  name: guid(database.id, app.id, cosmosDataContributor)
  properties: {
    roleDefinitionId: '${cosmos.id}/sqlRoleDefinitions/${cosmosDataContributor}'
    principalId: principal
    scope: '${cosmos.id}/dbs/${database.name}'
  }
}

// LAB DEFECT D04: the "quick fix" for an access error. Off unless grantBroadAccess is true.
resource broadAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (grantBroadAccess) {
  name: guid(resourceGroup().id, app.id, roles.contributor)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.contributor)
    principalId: principal
    principalType: 'ServicePrincipal'
  }
}

output functionAppName string = app.name
output storageAccountName string = storage.name
output serviceBusNamespace string = '${bus.name}.servicebus.windows.net'
output cosmosEndpoint string = cosmos.properties.documentEndpoint
output keyVaultName string = vault.name
output logAnalyticsWorkspaceId string = workspace.properties.customerId
