"""Shared helpers for the Azure functions: defect switches, SDK clients, structured logs.

The same code runs on the local emulators and on Azure. What changes is only how a client connects:
  - locally, each service has a connection string or key (the emulators' published development keys);
  - on Azure, there are no keys in the app at all: each client uses the function app's managed identity
    (DefaultAzureCredential) and an endpoint, and RBAC role assignments decide what it may do.
"""
import datetime as dt
import json
import logging
import os

LOGGER = logging.getLogger("claims")
# The Azure SDK logs every HTTP request and its headers at INFO. That is noise in the function logs (and headers are
# not something to ship to a log store by default), so only its warnings and errors are kept.
logging.getLogger("azure").setLevel(logging.WARNING)


def active_defects():
    """Planted defects switched on for this deployment (lab only). Empty in clean mode."""
    return {d.strip().upper() for d in os.environ.get("DEFECTS", "").split(",") if d.strip()}


def defect(defect_id):
    return defect_id in active_defects()


def utc_now():
    return dt.datetime.now(dt.timezone.utc)


_clients = {}


def _credential():
    from azure.identity import DefaultAzureCredential
    return DefaultAzureCredential()


def blob_service():
    if "blob" not in _clients:
        from azure.storage.blob import BlobServiceClient
        conn = os.environ.get("STORAGE_CONNECTION")
        _clients["blob"] = (BlobServiceClient.from_connection_string(conn) if conn
                            else BlobServiceClient(os.environ["STORAGE_ACCOUNT_URL"], credential=_credential()))
    return _clients["blob"]


def service_bus():
    if "sb" not in _clients:
        from azure.servicebus import ServiceBusClient
        conn = os.environ.get("SERVICEBUS_CONNECTION")
        _clients["sb"] = (ServiceBusClient.from_connection_string(conn) if conn
                          else ServiceBusClient(os.environ["SERVICEBUS_NAMESPACE"], credential=_credential()))
    return _clients["sb"]


def cosmos_retry_settings():
    """Throttling (HTTP 429) retries for the Cosmos DB client. The SDK retries 429s itself, waiting as long as
    the service's x-ms-retry-after-ms header says. 9 retries is the SDK default; we state it explicitly.
    Careful: retry_throttle_total=0 does NOT switch retries off. The SDK reads it with `or`, so 0 falls back
    to the default (azure-cosmos 4.17 source)."""
    if defect("D07"):
        return {"retry_throttle_total": 1, "retry_throttle_backoff_max": 1}  # D07: give up almost at once
    return {"retry_throttle_total": 9, "retry_throttle_backoff_max": 30}


def cosmos_db():
    if "cosmos" not in _clients:
        from azure.cosmos import CosmosClient
        endpoint, key = os.environ["COSMOS_ENDPOINT"], os.environ.get("COSMOS_KEY")
        # enable_endpoint_discovery=False: the emulator advertises "localhost" as its region endpoint,
        # which is wrong from inside another container. On Azure it is harmless with a single region.
        client = CosmosClient(endpoint, key or _credential(), enable_endpoint_discovery=False,
                              **cosmos_retry_settings())
        _clients["cosmos"] = client.get_database_client(os.environ["COSMOS_DATABASE"])
    return _clients["cosmos"]


def container(name_setting):
    return cosmos_db().get_container_client(os.environ[name_setting])


class Log:
    """JSON log lines. On Azure they go to Application Insights (table AppTraces in Log Analytics); locally
    the Functions host prints them to the container's console.

    Every line carries the correlation id, so one search finds a file's whole journey.
    Never pass member names, dates of birth or whole claim rows to a log call.
    """

    def __init__(self, function, correlation_id=None, **context):
        self.function = function
        self.correlation_id = correlation_id
        self.context = context

    def bind(self, correlation_id=None, **context):
        return Log(self.function, correlation_id or self.correlation_id, **{**self.context, **context})

    def _emit(self, level, message, fields):
        line = {"ts": utc_now().isoformat(timespec="milliseconds"), "level": level, "function": self.function,
                "message": message}
        if self.correlation_id and not defect("D10"):  # D10: correlation id dropped from every log line
            line["correlation_id"] = self.correlation_id
        line.update(self.context)
        line.update(fields)
        LOGGER.log(getattr(logging, level), json.dumps(line, default=str))

    def info(self, message, **fields):
        self._emit("INFO", message, fields)

    def warning(self, message, **fields):
        self._emit("WARNING", message, fields)

    def error(self, message, **fields):
        self._emit("ERROR", message, fields)
