"""Azure adapters: NOT IMPLEMENTED and NOT RUN. A sketch of how the same ports map to Azure SDK calls.

To add them, implement each class with the SDK named below and point the tests at them. Local emulators:
Azurite (Blob, Queue, Table storage), the Cosmos DB emulator, and the Service Bus emulator.
See tutorial 13 for the full service mapping.
"""


class BlobStore:  # ObjectStore -> azure-storage-blob: ContainerClient.upload_blob / download_blob
    def __init__(self, *a, **kw):
        raise NotImplementedError("Azure adapter not implemented in this lab")


class ServiceBusQueue:  # MessageQueue -> azure-servicebus: ServiceBusSender.send_messages,
    # ServiceBusReceiver.receive_messages / complete_message; dead-letter = queue_name + "/$DeadLetterQueue"
    def __init__(self, *a, **kw):
        raise NotImplementedError("Azure adapter not implemented in this lab")


class CosmosTable:  # KeyValueTable -> azure-cosmos: ContainerProxy.read_item / query_items
    def __init__(self, *a, **kw):
        raise NotImplementedError("Azure adapter not implemented in this lab")


class LogAnalyticsSearch:  # LogSearch -> azure-monitor-query: LogsQueryClient.query_workspace with KQL, e.g.
    # AppTraces | where Message has "<correlation id>"   (Application Insights / Log Analytics)
    def __init__(self, *a, **kw):
        raise NotImplementedError("Azure adapter not implemented in this lab")
