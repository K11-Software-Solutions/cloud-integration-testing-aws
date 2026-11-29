"""Validation function. Trigger: the Service Bus intake queue, which receives Event Grid "BlobCreated" events.

For each claims file:
  1. Idempotency guard: skip the file if this exact content was already loaded for this batch.
  2. Read and validate the CSV.
  3. Valid rows -> Cosmos DB claims container (id = claim_id, so a re-write replaces, never duplicates).
  4. Rejected rows -> Service Bus rejects queue (row number, claim id and reason codes; no PHI).
  5. Publish one "load complete" message to the Service Bus topic, then mark the batch COMPLETE.

If the function raises, the Functions host abandons the message and Service Bus delivers it again; after
MaxDeliveryCount deliveries Service Bus moves it to the queue's dead-letter sub-queue.

One real difference from the AWS version: an Azure blob's ETag changes on EVERY write, even when the bytes are
identical. S3's ETag is the MD5 of the content. So the guard here keys on a SHA-256 of the content, not the ETag.
"""
import hashlib
import json
import os
import time
import urllib.parse
import uuid

from claims_app import validation

from .common import Log, blob_service, container, defect, service_bus, utc_now
from .writer import write_items

LOG = Log("validator")
LEASE_SECONDS = 15  # a crashed attempt gives up its claim on the batch after this long


def blob_from_event(event):
    """Event Grid BlobCreated: subject is /blobServices/default/containers/<container>/blobs/<name>."""
    subject = event["subject"]
    _, rest = subject.split("/containers/", 1)
    container_name, blob_name = rest.split("/blobs/", 1)
    return container_name, urllib.parse.unquote(blob_name)


def _claim_batch(batches, batch_id, fingerprint, owner, now_epoch):
    """Only one attempt at a time may process a batch, and a COMPLETE batch with the same content is never redone.
    `owner` is the Service Bus message id: a redelivery of the SAME message may take over its own lease (its earlier
    attempt has ended, or Service Bus would not have redelivered it). A duplicate event is a different message."""
    from azure.core import MatchConditions
    from azure.cosmos import exceptions
    new = {"id": batch_id, "batch_id": batch_id, "fingerprint": fingerprint, "status": "IN_PROGRESS",
           "lease_until": now_epoch + LEASE_SECONDS, "owner": owner}
    try:
        doc = batches.read_item(batch_id, partition_key=batch_id)
    except exceptions.CosmosResourceNotFoundError:
        try:
            batches.create_item(new)
            return True
        except exceptions.CosmosResourceExistsError:
            return False  # another attempt created it a moment ago
    if doc.get("status") == "COMPLETE":
        if doc.get("fingerprint") == fingerprint:
            return False  # this exact content was already loaded
    elif doc.get("lease_until", 0) >= now_epoch and doc.get("owner") != owner:
        return False  # another attempt holds a live lease
    for k in ("received", "loaded", "rejected", "correlation_id"):  # keep the last counts until replaced
        if k in doc:
            new[k] = doc[k]
    try:
        batches.replace_item(batch_id, new, etag=doc["_etag"], match_condition=MatchConditions.IfNotModified)
        return True
    except exceptions.CosmosAccessConditionFailedError:
        return False  # lost the race to another attempt


def _chaos(metadata, attempt, log):
    """Lab-only fault injection, honoured only when the app was deployed with ALLOW_CHAOS=true."""
    if os.environ.get("ALLOW_CHAOS") != "true":
        return
    mode = metadata.get("chaos")
    if mode == "fail-first-attempt" and attempt == 1:
        log.warning("chaos: failing the first attempt on purpose")
        raise RuntimeError("chaos: simulated downstream failure on attempt 1")
    if mode == "timeout-first-attempt" and attempt == 1:
        log.warning("chaos: sleeping past the function timeout on purpose")
        time.sleep(int(os.environ.get("CHAOS_SLEEP_SECONDS", "40")))


def _claim_doc(row, batch_id, load_date, correlation_id):
    doc = {k: row[k] for k in validation.REQUIRED_COLUMNS}
    # paid_amount stays a string: JSON numbers are doubles, and money must not be rounded.
    doc.update({"id": row["claim_id"], "batch_id": batch_id, "load_date": load_date, "correlation_id": correlation_id})
    return doc


def process_file(container_name, blob_name, attempt, owner):
    batch_id = os.path.splitext(os.path.basename(blob_name))[0]
    ctx = {"log": LOG.bind(batch_id=batch_id, attempt=attempt)}
    try:
        return _load(container_name, blob_name, batch_id, attempt, owner, ctx)
    except Exception as e:
        ctx["log"].error("file failed, Service Bus will retry it", error_type=type(e).__name__, error=str(e)[:300])
        raise


def _load(container_name, blob_name, batch_id, attempt, owner, ctx):
    blob = blob_service().get_blob_client(container_name, blob_name)
    props = blob.get_blob_properties()
    metadata = props.metadata or {}
    correlation_id = metadata.get("correlation_id") or str(uuid.uuid4())
    log = ctx["log"] = ctx["log"].bind(correlation_id)
    log.info("file received", container=container_name, blob=blob_name, size_bytes=props.size)
    body = blob.download_blob().readall()
    fingerprint = hashlib.sha256(body).hexdigest()
    batches = container("BATCHES_CONTAINER")

    if not defect("D01") and not _claim_batch(batches, batch_id, fingerprint, owner, int(time.time())):
        log.info("duplicate event: batch already loaded or in progress, skipping")
        return "duplicate"

    _chaos(metadata, attempt, log)
    rows = validation.parse_csv(body)
    load_date = utc_now().date().isoformat()
    valid, rejected = validation.split(rows, utc_now().date())

    write_items(container("CLAIMS_CONTAINER"), [_claim_doc(r, batch_id, load_date, correlation_id) for r in valid])
    log.info("claims written", loaded=len(valid))

    from azure.servicebus import ServiceBusMessage
    sb = service_bus()
    if rejected:
        with sb.get_queue_sender(os.environ["REJECTS_QUEUE"]) as sender:
            for item in rejected:
                body_out = {"batch_id": batch_id, "correlation_id": correlation_id, "row_number": item["row_number"],
                            "claim_id": item["claim_id"], "reasons": item["reasons"]}
                sender.send_messages(ServiceBusMessage(json.dumps(body_out), content_type="application/json",
                                                       correlation_id=correlation_id))
                if defect("D03"):
                    log.warning("claim rejected", record=item["row"], reasons=item["reasons"])  # D03: PHI logged
                else:
                    log.warning("claim rejected", row_number=item["row_number"], claim_id=item["claim_id"],
                                reasons=item["reasons"])

    loaded = len(rows) if defect("D08") else len(valid)  # D08: rejected rows counted as loaded
    summary = {"batch_id": batch_id, "correlation_id": correlation_id, "received": len(rows), "loaded": loaded,
               "rejected": len(rejected), "load_date": load_date}
    with sb.get_topic_sender(os.environ["LOAD_COMPLETE_TOPIC"]) as sender:
        sender.send_messages(ServiceBusMessage(json.dumps(summary), subject="claims load complete",
                                               content_type="application/json", correlation_id=correlation_id,
                                               application_properties={"batch_id": batch_id}))

    counts = {"received": len(rows), "loaded": loaded, "rejected": len(rejected)}
    if defect("D01"):  # D01: counters added to, so a duplicate event doubles them
        from azure.cosmos import exceptions
        try:
            doc = batches.read_item(batch_id, partition_key=batch_id)
        except exceptions.CosmosResourceNotFoundError:
            doc = {}
        counts = {k: int(doc.get(k, 0)) + v for k, v in counts.items()}
    batches.upsert_item({"id": batch_id, "batch_id": batch_id, "fingerprint": fingerprint, "status": "COMPLETE",
                         "correlation_id": correlation_id, "blob_etag": props.etag.strip('"'), "lease_until": 0,
                         "owner": owner, **counts})
    log.info("load complete", **{k: v for k, v in summary.items() if k in ("received", "loaded", "rejected")})
    return "loaded"


def handle(body, delivery_count, message_id):
    """Entry point from function_app.py. delivery_count as the Functions host reports it (1 = first delivery)."""
    attempt = max(int(delivery_count or 1), 1)
    try:
        event = json.loads(body)
        if event.get("eventType") == "Microsoft.EventGrid.SubscriptionValidationEvent":
            return "validation"
        if event.get("eventType") != "Microsoft.Storage.BlobCreated":
            LOG.warning("ignoring event", event_type=event.get("eventType"))
            return "ignored"
        container_name, blob_name = blob_from_event(event)
        return process_file(container_name, blob_name, attempt, message_id)
    except Exception:
        if defect("D02"):  # D02: errors swallowed; the message is completed and the file silently dropped
            return "swallowed"
        raise  # the host abandons the message; Service Bus redelivers it, then dead-letters it
