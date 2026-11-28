"""Validation function. Trigger: SQS intake queue, which receives S3 "object created" events.

For each claims file:
  1. Idempotency guard: skip the file if this exact object (bucket, key, ETag) was already loaded.
  2. Read and validate the CSV.
  3. Valid rows -> DynamoDB claims table (key = claim_id, so a re-write replaces, never duplicates).
  4. Rejected rows -> SQS rejects queue (row number, claim id and reason codes; no PHI).
  5. Publish one "load complete" message to SNS, then mark the batch COMPLETE.

Delivery is at-least-once end to end: if the function dies between steps 4 and 5, SQS retries the file and
the rejects and SNS message can be sent again. Consumers de-duplicate by batch_id (tutorial 06).
"""
import json
import os
import time
import urllib.parse
import uuid
from decimal import Decimal

from botocore.exceptions import ClientError

from .. import validation
from ..common import Log, client, defect, utc_now
from ..writer import write_items

LOG = Log("validator")
LEASE_SECONDS = 15  # a crashed or timed-out attempt gives up its claim on the batch after this long


def _ddb_item(row, batch_id, load_date, correlation_id):
    return {
        "claim_id": {"S": row["claim_id"]}, "batch_id": {"S": batch_id}, "load_date": {"S": load_date},
        "member_id": {"S": row["member_id"]}, "member_name": {"S": row["member_name"]},
        "member_dob": {"S": row["member_dob"]}, "provider_id": {"S": row["provider_id"]},
        "service_date": {"S": row["service_date"]}, "place_of_service": {"S": row["place_of_service"]},
        "procedure_code": {"S": row["procedure_code"]}, "paid_amount": {"N": str(Decimal(row["paid_amount"]))},
        "correlation_id": {"S": correlation_id},
    }


def _claim_batch(ddb, table, batch_id, etag, now_epoch):
    """Conditional write: only one attempt at a time may process a batch, and a COMPLETE batch is never redone."""
    try:
        ddb.put_item(
            TableName=table,
            Item={"batch_id": {"S": batch_id}, "etag": {"S": etag}, "status": {"S": "IN_PROGRESS"},
                  "lease_until": {"N": str(now_epoch + LEASE_SECONDS)}},
            ConditionExpression="attribute_not_exists(batch_id) OR (#s <> :complete AND lease_until < :now) "
                                "OR (#s = :complete AND etag <> :etag)",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":complete": {"S": "COMPLETE"}, ":now": {"N": str(now_epoch)},
                                       ":etag": {"S": etag}})
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def _chaos(metadata, receive_count, context, log):
    """Lab-only fault injection, honoured only when the stack was deployed with AllowChaos=true."""
    if os.environ.get("ALLOW_CHAOS") != "true":
        return
    mode = metadata.get("chaos")
    if mode == "fail-first-attempt" and receive_count == 1:
        log.warning("chaos: failing the first attempt on purpose")
        raise RuntimeError("chaos: simulated downstream failure on attempt 1")
    if mode == "timeout-first-attempt" and receive_count == 1:
        log.warning("chaos: sleeping past the function timeout on purpose")
        time.sleep(context.get_remaining_time_in_millis() / 1000.0 + 2)


def process_file(bucket, key, receive_count, context):
    """Load one file. On any error, log it (with the correlation id once known) and re-raise."""
    batch_id = os.path.splitext(os.path.basename(key))[0]
    ctx = {"log": LOG.bind(batch_id=batch_id, attempt=receive_count)}
    try:
        return _load(bucket, key, batch_id, receive_count, context, ctx)
    except Exception as e:
        ctx["log"].error("file failed, SQS will retry it", error_type=type(e).__name__, error=str(e)[:300])
        raise


def _load(bucket, key, batch_id, receive_count, context, ctx):
    s3, ddb, sqs, sns = client("s3"), client("dynamodb"), client("sqs"), client("sns")
    claims_table, batches_table = os.environ["CLAIMS_TABLE"], os.environ["BATCHES_TABLE"]

    obj = s3.get_object(Bucket=bucket, Key=key)
    metadata = obj.get("Metadata", {})
    correlation_id = metadata.get("correlation-id") or str(uuid.uuid4())
    etag = obj["ETag"].strip('"')
    log = ctx["log"] = ctx["log"].bind(correlation_id)
    log.info("file received", bucket=bucket, key=key, size_bytes=obj["ContentLength"])

    if not defect("D01") and not _claim_batch(ddb, batches_table, batch_id, etag, int(time.time())):
        log.info("duplicate event: batch already loaded or in progress, skipping")
        return "duplicate"

    _chaos(metadata, receive_count, context, log)
    rows = validation.parse_csv(obj["Body"].read())
    load_date = utc_now().date().isoformat()
    valid, rejected = validation.split(rows, utc_now().date())

    write_items(ddb, claims_table, [_ddb_item(r, batch_id, load_date, correlation_id) for r in valid])
    log.info("claims written", loaded=len(valid))

    for item in rejected:
        body = {"batch_id": batch_id, "correlation_id": correlation_id, "row_number": item["row_number"],
                "claim_id": item["claim_id"], "reasons": item["reasons"]}
        sqs.send_message(QueueUrl=os.environ["REJECTS_QUEUE_URL"], MessageBody=json.dumps(body))
        if defect("D03"):
            log.warning("claim rejected", record=item["row"], reasons=item["reasons"])  # D03: whole row (PHI) logged
        else:
            log.warning("claim rejected", row_number=item["row_number"], claim_id=item["claim_id"],
                        reasons=item["reasons"])

    loaded = len(rows) if defect("D08") else len(valid)  # D08: rejected rows counted as loaded
    summary = {"batch_id": batch_id, "correlation_id": correlation_id, "received": len(rows), "loaded": loaded,
               "rejected": len(rejected), "load_date": load_date}
    sns.publish(TopicArn=os.environ["LOAD_COMPLETE_TOPIC_ARN"], Subject="claims load complete",
                Message=json.dumps(summary),
                MessageAttributes={"batch_id": {"DataType": "String", "StringValue": batch_id}})

    counts = {":r": {"N": str(len(rows))}, ":l": {"N": str(loaded)}, ":j": {"N": str(len(rejected))}}
    if defect("D01"):  # D01: counters added to, so a duplicate event doubles them
        update = "ADD received :r, loaded :l, rejected :j SET #s = :c, correlation_id = :cid, etag = :e"
    else:
        update = "SET received = :r, loaded = :l, rejected = :j, #s = :c, correlation_id = :cid, etag = :e"
    ddb.update_item(TableName=batches_table, Key={"batch_id": {"S": batch_id}}, UpdateExpression=update,
                    ExpressionAttributeNames={"#s": "status"},
                    ExpressionAttributeValues={**counts, ":c": {"S": "COMPLETE"}, ":cid": {"S": correlation_id},
                                               ":e": {"S": etag}})
    log.info("load complete", received=len(rows), loaded=loaded, rejected=len(rejected))
    return "loaded"


def handler(event, context):
    failures = []
    for record in event.get("Records", []):
        receive_count = int(record.get("attributes", {}).get("ApproximateReceiveCount", "1"))
        try:
            s3_event = json.loads(record["body"])
            if s3_event.get("Event") == "s3:TestEvent":  # S3 sends this once when the notification is set up
                continue
            for s3_record in s3_event.get("Records", []):
                bucket = s3_record["s3"]["bucket"]["name"]
                key = urllib.parse.unquote_plus(s3_record["s3"]["object"]["key"])
                process_file(bucket, key, receive_count, context)
        except Exception:  # already logged; report this message as failed so SQS makes it visible again
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}
