"""At-least-once delivery: S3 and SQS can deliver the same event twice. Processing it twice must not change
the result. We replay the exact S3 event onto the intake queue, the way a duplicate delivery would look."""
import json

from cloudtest.aws import json_lines
from cloudtest.wait import wait_until


def s3_event(bucket, key, etag):
    return json.dumps({"Records": [{"eventVersion": "2.1", "eventSource": "aws:s3", "eventName": "ObjectCreated:Put",
                                    "s3": {"bucket": {"name": bucket}, "object": {"key": key, "eTag": etag}}}]})


def _replay_and_settle(lab, batch, replays=1):
    for _ in range(replays):
        lab.intake.send(s3_event(lab.out["InboundBucketName"], batch.key, batch.etag))

    def settled():  # clean: the duplicate is logged and skipped; broken: a second SNS message arrives
        skipped = [l for l in json_lines(lab.log_lines(batch.correlation_id, ["/aws/lambda/claims-lab-validator"]))
                   if l["message"].startswith("duplicate event")]
        return len(skipped) >= replays or len(lab.sns_for(batch)) > 1
    # Wait for THIS batch's duplicates only. Waiting for the whole intake queue to drain would also wait for the
    # poison files still being retried by other tests (that made this test flaky in an early run).
    wait_until(settled, timeout=60, what="duplicate event for %s to be processed" % batch.batch_id)


def test_duplicate_s3_event_does_not_change_the_data(lab, fault_batches):
    batch = lab.upload_generated("duplicate-event", 6, 2)
    first = lab.wait_complete(batch)
    claims_before = lab.claims.query_index("batch_id-index", "batch_id", batch.batch_id)

    _replay_and_settle(lab, batch, replays=2)

    after = lab.batches.get({"batch_id": batch.batch_id})
    assert (after["received"], after["loaded"], after["rejected"]) == (first["received"], first["loaded"], first["rejected"])
    assert len(lab.claims.query_index("batch_id-index", "batch_id", batch.batch_id)) == len(claims_before)
    assert len(lab.sns_for(batch)) == 1, "duplicate event sent another load-complete message"
    assert len(lab.rejects_for(batch)) == 2, "duplicate event queued the rejects again"


def test_same_file_uploaded_twice_is_loaded_once(lab, fault_batches):
    batch = lab.upload_generated("same-file-twice", 5, 1)
    lab.wait_complete(batch)
    body = lab.inbound.get(batch.key)
    lab.inbound.put(batch.key, body, {"correlation-id": batch.correlation_id})  # same bytes -> same ETag
    _replay_and_settle(lab, batch, replays=1)
    assert len(lab.sns_for(batch)) == 1
    assert lab.batches.get({"batch_id": batch.batch_id})["received"] == 6


def test_corrected_file_with_new_content_is_reloaded(lab, fault_batches):
    """Idempotency must not block a genuine correction: same key, different content (new ETag)."""
    batch = lab.upload_generated("correction", 4, 0)
    lab.wait_complete(batch)
    rows = [dict(r, paid_amount="1.23") for r in batch.rows]
    from data.generate_claims import to_csv
    new_etag = lab.inbound.put(batch.key, to_csv(rows), {"correlation-id": batch.correlation_id})
    wait_until(lambda: (lambda b: b if b and b.get("etag") == new_etag and b["status"] == "COMPLETE" else None)(
        lab.batches.get({"batch_id": batch.batch_id})), timeout=60, what="corrected file loaded")
    for r in rows:
        assert str(lab.claims.get({"claim_id": r["claim_id"]})["paid_amount"]) == "1.23"
