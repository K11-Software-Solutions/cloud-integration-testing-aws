"""Azure adapters for the cloudtest ports, built on the Azure SDK for Python.

    BlobStore            ObjectStore     azure-storage-blob
    ServiceBusQueue      MessageQueue    azure-servicebus (a queue, or its dead-letter sub-queue)
    TopicTestSubscription NotificationSink  a test-owned subscription on the Service Bus topic
    CosmosTable          KeyValueTable   azure-cosmos (NoSQL API)
    ContainerLogSearch   LogSearch       LOCAL STAND-IN: reads the Functions host's console via `docker logs`
    LogAnalyticsSearch   LogSearch       Azure: KQL over Application Insights traces. Written, NOT RUN.

Run against the local emulators (docker-compose.azure.yml). Pointing them at Azure needs endpoints and a
credential instead of the emulator connection strings; see tutorial azure/10 (NOT RUN).
"""
import datetime as dt
import json
import subprocess
import time

from ..ports import LogEvent, Message
from .emulators import FUNCTIONS_CONTAINER


class BlobStore:
    def __init__(self, service, container):
        self.container = service.get_container_client(container)

    def put(self, key, body, metadata=None):
        """Upload (overwrite) and return the new ETag. Metadata names must be valid C# identifiers on Azure,
        so use correlation_id, not correlation-id."""
        r = self.container.get_blob_client(key).upload_blob(body, overwrite=True, metadata=metadata or {})
        return r["etag"].strip('"')

    def get(self, key):
        return self.container.download_blob(key).readall()

    def exists(self, key):
        return self.container.get_blob_client(key).exists()

    def properties(self, key):
        return self.container.get_blob_client(key).get_blob_properties()


class ServiceBusQueue:
    """A queue (or its dead-letter sub-queue). receive() uses RECEIVE_AND_DELETE, because the tests own the
    queues they read (rejects, dead-letter, test subscription) and collect every message once."""

    def __init__(self, client, queue=None, topic=None, subscription=None, dead_letter=False):
        self.client, self.queue, self.topic, self.subscription = client, queue, topic, subscription
        self.dead_letter = dead_letter

    def _receiver(self, wait):
        from azure.servicebus import ServiceBusReceiveMode, ServiceBusSubQueue
        kw = {"receive_mode": ServiceBusReceiveMode.RECEIVE_AND_DELETE, "max_wait_time": wait}
        if self.dead_letter:
            kw["sub_queue"] = ServiceBusSubQueue.DEAD_LETTER
        if self.topic:
            return self.client.get_subscription_receiver(self.topic, self.subscription, **kw)
        return self.client.get_queue_receiver(self.queue, **kw)

    def send(self, body, **properties):
        from azure.servicebus import ServiceBusMessage
        msg = ServiceBusMessage(body, **properties)
        with self.client.get_queue_sender(self.queue) as s:
            s.send_messages(msg)
        return msg.message_id

    def receive(self, max_messages=10, wait_seconds=1):
        with self._receiver(wait_seconds) as r:
            got = r.receive_messages(max_message_count=max_messages, max_wait_time=wait_seconds)
            return [Message(str(m.message_id), str(m), {
                "subject": m.subject, "correlation_id": m.correlation_id, "delivery_count": m.delivery_count,
                "application_properties": {(k.decode() if isinstance(k, bytes) else k):
                                           (v.decode() if isinstance(v, bytes) else v)
                                           for k, v in (m.application_properties or {}).items()},
                "dead_letter_reason": m.dead_letter_reason}) for m in got]

    def delete(self, message):
        pass  # already removed: RECEIVE_AND_DELETE

    def approximate_depth(self):
        """The emulator has no management API for Python, so count by peeking (fine for a lab's small queues)."""
        with self._receiver(1) as r:
            return {"visible": len(r.peek_messages(max_message_count=250)), "in_flight": None}


class MessageCollector:
    """Drains a queue the tests own and keeps every message, so several tests can look at the same messages."""

    def __init__(self, queue, parse=json.loads):
        self.queue, self.parse, self.seen = queue, parse, []

    def drain(self):
        while True:
            batch = self.queue.receive(25, wait_seconds=1)
            if not batch:
                return self.seen
            for m in batch:
                try:
                    body = self.parse(m.body)
                except ValueError:
                    body = {"raw": m.body}
                self.seen.append({"id": m.id, "body": body, "attributes": m.attributes, "raw": m.body})

    def matching(self, predicate):
        self.drain()
        return [m for m in self.seen if predicate(m)]


class TopicTestSubscription(MessageCollector):
    """A test-owned subscription on the load-complete topic: the tests are one more subscriber, the way a
    downstream team would be. On Azure the test would create it with ServiceBusAdministrationClient at session
    start; the emulator's management API is only supported from .NET, so locally it is declared in the
    emulator configuration instead (infra/azure/deploy_local.py)."""

    def __init__(self, client, topic, subscription):
        super().__init__(ServiceBusQueue(client, topic=topic, subscription=subscription))

    def messages(self):
        return self.drain()


class CosmosTable:
    """A Cosmos DB container used as a key-value table. Items are read by id + partition key (both the key value
    in this lab). Cosmos DB indexes every property by default, so query_index needs no named index."""

    def __init__(self, database, name):
        self.container = database.get_container_client(name)

    def get(self, key):
        from azure.cosmos import exceptions
        (_, value), = key.items()
        try:
            return self.container.read_item(value, partition_key=value)
        except exceptions.CosmosResourceNotFoundError:
            return None

    def query_index(self, index, attribute, value):
        return list(self.container.query_items("SELECT * FROM c WHERE c[@a] = @v",
                                               parameters=[{"name": "@a", "value": attribute},
                                                           {"name": "@v", "value": value}],
                                               enable_cross_partition_query=True))

    def all(self):
        return list(self.container.query_items("SELECT * FROM c", enable_cross_partition_query=True))


class ContainerLogSearch:
    """LOCAL STAND-IN for Log Analytics. The Functions host prints each log line of our functions to its console;
    `docker logs -t` gives them with a timestamp. Our lines are JSON objects that start with {"ts":; the source of
    each line is its "function" field (validator, api, summary). On Azure use LogAnalyticsSearch instead."""

    def __init__(self, container=FUNCTIONS_CONTAINER):
        self.container = container

    def all_events(self, sources, since_ms=0):
        since = dt.datetime.fromtimestamp(since_ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # Z: without it docker reads local time
        p = subprocess.run(["docker", "logs", "-t", "--since", since, self.container], capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        wanted = set(sources) if sources else None
        events = []
        for raw in (p.stdout + "\n" + p.stderr).splitlines():
            i = raw.find('{"ts":')
            if i < 0:
                continue
            text = raw[i:].strip()
            try:
                line = json.loads(text)
            except ValueError:
                continue
            if wanted and line.get("function") not in wanted:
                continue
            try:
                ms = int(dt.datetime.fromisoformat(line["ts"]).timestamp() * 1000)
            except (KeyError, ValueError):
                ms = 0
            if ms >= since_ms:
                events.append(LogEvent(ms, text, line.get("function", "")))
        return sorted(events, key=lambda e: e.timestamp_ms)

    def search(self, text, sources, since_ms=0):
        return [e for e in self.all_events(sources, since_ms) if text in e.message]


class LogAnalyticsSearch:
    """Azure: search Application Insights traces in a Log Analytics workspace with KQL. NOT RUN in this lab.
    Needs `pip install azure-monitor-query` and a credential with the Log Analytics Reader role. Traces reach the
    workspace after an ingestion delay (often a minute or more), so callers must wait with wait_until."""

    def __init__(self, workspace_id, credential):
        from azure.monitor.query import LogsQueryClient
        self.client, self.workspace_id = LogsQueryClient(credential), workspace_id

    def all_events(self, sources, since_ms=0):
        start = dt.datetime.fromtimestamp(since_ms / 1000, dt.timezone.utc)
        query = ("AppTraces | where TimeGenerated >= datetime(%s) | where Message startswith '{\"ts\":' "
                 "| project TimeGenerated, Message | order by TimeGenerated asc" % start.isoformat())
        result = self.client.query_workspace(self.workspace_id, query, timespan=(start, dt.datetime.now(dt.timezone.utc)))
        events = []
        for table in result.tables:
            for t, message in table.rows:
                fn = json.loads(message).get("function", "")
                if not sources or fn in sources:
                    events.append(LogEvent(int(t.timestamp() * 1000), message, fn))
        return events

    def search(self, text, sources, since_ms=0):
        return [e for e in self.all_events(sources, since_ms) if text in e.message]


def json_lines(events):
    out = []
    for e in events:
        try:
            out.append(json.loads(e.message))
        except ValueError:
            pass
    return out


def now_ms():
    return int(time.time() * 1000)
