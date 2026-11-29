"""At-least-once delivery: Event Grid and Service Bus can deliver the same event twice. Processing it twice must not
change the result. We send a duplicate BlobCreated event onto the intake queue, the way a redelivery would look.

Azure-specific trap: a blob's ETag changes on every write, even when the bytes are identical (S3's ETag is the MD5 of
the content). An idempotency guard keyed on the ETag would reload a file that was simply uploaded again."""
from cloudtest.azure import json_lines
from cloudtest.wait import wait_until
from data.generate_claims import to_csv


def _replay_and_settle(lab, batch, replays=1):
    for _ in range(replays):
        lab.replay_event(batch)

    def settled():  # clean: the duplicate is logged and skipped; broken: a second topic message arrives
        skipped = [l for l in json_lines(lab.log_lines(batch.correlation_id, ["validator"]))
                   if l["message"].startswith("duplicate event")]
        return len(skipped) >= replays or len(lab.topic_for(batch)) > 1
    wait_until(settled, timeout=60, what="duplicate event for %s to be processed" % batch.batch_id)


def test_duplicate_event_does_not_change_the_data(lab, fault_batches):
    batch = lab.upload_generated("duplicate-event", 6, 2)
    first = lab.wait_complete(batch)
    claims_before = lab.claims.query_index(None, "batch_id", batch.batch_id)

    _replay_and_settle(lab, batch, replays=2)

    after = lab.batches.get({"batch_id": batch.batch_id})
    assert (after["received"], after["loaded"], after["rejected"]) == (first["received"], first["loaded"], first["rejected"])
    assert len(lab.claims.query_index(None, "batch_id", batch.batch_id)) == len(claims_before)
    assert len(lab.topic_for(batch)) == 1, "duplicate event sent another load-complete message"
    assert len(lab.rejects_for(batch)) == 2, "duplicate event queued the rejects again"


def test_same_file_uploaded_twice_is_loaded_once_although_the_etag_changed(lab, fault_batches):
    batch = lab.upload_generated("same-file-twice", 5, 1)
    lab.wait_complete(batch)
    body = lab.inbound.get(batch.key)
    new_etag = lab.inbound.put(batch.key, body, {"correlation_id": batch.correlation_id})  # same bytes
    assert new_etag != batch.etag, "Azure gives identical content a new ETag on every write"

    def skipped():
        return [l for l in json_lines(lab.log_lines(batch.correlation_id, ["validator"]))
                if l["message"].startswith("duplicate event")] or len(lab.topic_for(batch)) > 1
    wait_until(skipped, timeout=60, what="second upload of %s to be processed" % batch.batch_id)
    assert len(lab.topic_for(batch)) == 1
    assert lab.batches.get({"batch_id": batch.batch_id})["received"] == 6


def test_corrected_file_with_new_content_is_reloaded(lab, fault_batches):
    """Idempotency must not block a genuine correction: same name, different content."""
    batch = lab.upload_generated("correction", 4, 0)
    first = lab.wait_complete(batch)
    rows = [dict(r, paid_amount="1.23") for r in batch.rows]
    lab.inbound.put(batch.key, to_csv(rows), {"correlation_id": batch.correlation_id})
    wait_until(lambda: (lambda b: b if b and b.get("fingerprint") != first["fingerprint"] and b["status"] == "COMPLETE"
                        else None)(lab.batches.get({"batch_id": batch.batch_id})), timeout=60, what="corrected file loaded")
    for r in rows:
        assert lab.claims.get({"claim_id": r["claim_id"]})["paid_amount"] == "1.23"
