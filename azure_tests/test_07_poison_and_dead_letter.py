"""Poison messages: a file that can never be processed must be delivered a bounded number of times and then moved
to the intake queue's dead-letter sub-queue ($DeadLetterQueue), where someone can look at it.

Difference from SQS: when a function fails, the host abandons the message and Service Bus redelivers it at once
(there is no visibility timeout to wait out), so the three attempts take seconds, not minutes."""
from cloudtest.azure import json_lines
from conftest import AGREED_MAX_DELIVERIES

DLQ_WAIT = 120


def _attempts(lab, batch):
    lines = json_lines(lab.log_lines(batch.correlation_id, ["validator"]))
    return sorted(l["attempt"] for l in lines if l["message"].startswith("file failed"))


def test_poison_file_lands_in_the_dead_letter_queue(lab, fault_batches):
    batch = fault_batches["poison"]
    assert lab.settle(batch, DLQ_WAIT) == "dlq", "poison file was not dead-lettered within %d s" % DLQ_WAIT
    assert len(lab.dlq_for(batch)) == 1


def test_dead_letter_reason_is_max_delivery_count_exceeded(lab, fault_batches):
    batch = fault_batches["poison"]
    assert lab.settle(batch, DLQ_WAIT) == "dlq"
    assert lab.dlq_for(batch)[0]["attributes"]["dead_letter_reason"] == "MaxDeliveryCountExceeded"


def test_poison_file_was_tried_exactly_the_agreed_number_of_times(lab, fault_batches):
    batch = fault_batches["poison"]
    assert lab.settle(batch, DLQ_WAIT) == "dlq"
    assert _attempts(lab, batch) == list(range(1, AGREED_MAX_DELIVERIES + 1))


def test_file_missing_required_columns_lands_in_the_dead_letter_queue(lab, fault_batches):
    batch = fault_batches["missing_columns"]
    assert lab.settle(batch, DLQ_WAIT) == "dlq"
    lines = json_lines(lab.log_lines(batch.correlation_id, ["validator"]))
    assert any("required column(s) missing" in l.get("error", "") for l in lines)


def test_poison_file_leaves_no_partial_data(lab, fault_batches):
    batch = fault_batches["poison"]
    lab.settle(batch, DLQ_WAIT)
    rec = lab.batches.get({"batch_id": batch.batch_id})
    assert rec is None or rec["status"] != "COMPLETE"
    assert lab.claims.query_index(None, "batch_id", batch.batch_id) == []
    assert lab.topic_for(batch) == []
