"""LOCAL STAND-IN FOR EVENT GRID. Not part of the app, and not needed on Azure.

On Azure, an Event Grid system topic on the storage account has a subscription that delivers
Microsoft.Storage.BlobCreated events for blobs ending in ".csv" in the inbound container to the Service Bus
intake queue (see infra/azure/main.bicep). Event Grid has no local emulator, so this script does the same job
on the emulators: it lists the inbound container every second and, for each new or changed blob (by ETag),
sends one event in the Event Grid schema to the intake queue.

Differences from the real thing, stated plainly: it polls (up to about a second of delay), it does not retry
failed deliveries the way Event Grid does, and it sends each event exactly once (Event Grid is at-least-once;
the duplicate-event tests send duplicates on purpose instead).
"""
import datetime as dt
import json
import os
import time
import uuid

from azure.servicebus import ServiceBusClient, ServiceBusMessage
from azure.storage.blob import BlobServiceClient

CONTAINER = os.environ["INBOUND_CONTAINER"]
SUFFIX = ".csv"


def event_for(account, blob):
    return {
        "id": str(uuid.uuid4()),
        "topic": "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/local/providers/"
                 "Microsoft.Storage/storageAccounts/%s" % account,
        "subject": "/blobServices/default/containers/%s/blobs/%s" % (CONTAINER, blob.name),
        "eventType": "Microsoft.Storage.BlobCreated",
        "eventTime": dt.datetime.now(dt.timezone.utc).isoformat(),
        "data": {"api": "PutBlob", "contentType": blob.content_settings.content_type, "contentLength": blob.size,
                 "blobType": "BlockBlob", "eTag": blob.etag, "url": "%s/%s/%s" % (account_url, CONTAINER, blob.name),
                 "sequencer": "%032x" % int(time.time() * 1e6)},
        "dataVersion": "", "metadataVersion": "1",
    }


blobs = BlobServiceClient.from_connection_string(os.environ["STORAGE_CONNECTION"])
account_url = blobs.url.rstrip("/")
inbound = blobs.get_container_client(CONTAINER)
seen = {}
print("eventgrid shim: watching container %r, sending to queue %r" % (CONTAINER, os.environ["INTAKE_QUEUE"]))
with ServiceBusClient.from_connection_string(os.environ["SERVICEBUS_CONNECTION"]) as sb:
    with sb.get_queue_sender(os.environ["INTAKE_QUEUE"]) as sender:
        while True:
            try:
                for blob in inbound.list_blobs():
                    if blob.name.endswith(SUFFIX) and seen.get(blob.name) != blob.etag:
                        seen[blob.name] = blob.etag
                        event = event_for(blobs.account_name, blob)
                        sender.send_messages(ServiceBusMessage(json.dumps(event), message_id=event["id"],
                                                               content_type="application/json"))
                        print("sent BlobCreated for %s (etag %s)" % (blob.name, blob.etag))
            except Exception as e:  # the container may not exist yet during a redeploy
                print("shim: %r" % e)
                time.sleep(2)
            time.sleep(1)
