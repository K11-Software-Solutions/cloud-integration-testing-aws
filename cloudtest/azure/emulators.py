"""Endpoints and keys of the local emulators (docker-compose.azure.yml).

The keys below are NOT secrets. They are the fixed development keys that Microsoft publishes for the emulators
(the Azurite account key and the Cosmos DB emulator key are the same on every machine), and the Service Bus
emulator ignores the key value. They only work against emulators on your own machine.
"""
AZURITE_ACCOUNT = "devstoreaccount1"
AZURITE_ACCOUNT_KEY = "Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw=="
COSMOS_KEY = "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw=="

STORAGE_CONNECTION = ("DefaultEndpointsProtocol=http;AccountName=%s;AccountKey=%s;"
                      "BlobEndpoint=http://127.0.0.1:10000/%s;" % (AZURITE_ACCOUNT, AZURITE_ACCOUNT_KEY, AZURITE_ACCOUNT))
SERVICEBUS_CONNECTION = ("Endpoint=sb://127.0.0.1;SharedAccessKeyName=RootManageSharedAccessKey;"
                         "SharedAccessKey=SAS_KEY_VALUE;UseDevelopmentEmulator=true;")
SERVICEBUS_HEALTH = "http://127.0.0.1:5300/health"
COSMOS_ENDPOINT = "http://127.0.0.1:8081/"  # 127.0.0.1, not localhost: on Windows "localhost" tries IPv6 first and every call waits ~2 s
FUNCTIONS_URL = "http://127.0.0.1:7071"
FUNCTIONS_CONTAINER = "claims-lab-functions"


def inside_network():
    """The same endpoints as seen from another container on the compose network (service names, not localhost)."""
    return {
        "STORAGE_CONNECTION": ("DefaultEndpointsProtocol=http;AccountName=%s;AccountKey=%s;"
                               "BlobEndpoint=http://azurite:10000/%s;QueueEndpoint=http://azurite:10001/%s;"
                               "TableEndpoint=http://azurite:10002/%s;"
                               % (AZURITE_ACCOUNT, AZURITE_ACCOUNT_KEY, AZURITE_ACCOUNT, AZURITE_ACCOUNT,
                                  AZURITE_ACCOUNT)),
        "SERVICEBUS_CONNECTION": SERVICEBUS_CONNECTION.replace("sb://127.0.0.1", "sb://servicebus"),
        "COSMOS_ENDPOINT": "http://cosmos:8081/",
    }
