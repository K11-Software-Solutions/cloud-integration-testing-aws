"""Poison messages: a file that can never be processed must be retried a bounded number of times and then
parked in the dead-letter queue, where someone can look at it. It must not block the queue or loop forever."""
from cloudtest.aws import json_lines
from conftest import AGREED_MAX_RECEIVES

DLQ_WAIT = 200  # 3 attempts x 30 s visibility timeout, plus LocalStack polling


def _attempts(lab, batch):
    lines = json_lines(lab.log_lines(batch.correlation_id, ["/aws/lambda/claims-lab-validator"]))
    return sorted(l["attempt"] for l in lines if l["message"].startswith("file failed"))


def test_poison_file_lands_in_the_dlq(lab, fault_batches):
    batch = fault_batches["poison"]
    assert lab.settle(batch, DLQ_WAIT) == "dlq", "poison file did not reach the DLQ within %d s" % DLQ_WAIT
    assert len(lab.dlq_for(batch)) == 1


def test_poison_file_was_tried_exactly_the_agreed_number_of_times(lab, fault_batches):
    batch = fault_batches["poison"]
    assert lab.settle(batch, DLQ_WAIT) == "dlq"
    assert _attempts(lab, batch) == list(range(1, AGREED_MAX_RECEIVES + 1))


def test_file_missing_required_columns_lands_in_the_dlq(lab, fault_batches):
    batch = fault_batches["missing_columns"]
    assert lab.settle(batch, DLQ_WAIT) == "dlq"
    lines = json_lines(lab.log_lines(batch.correlation_id, ["/aws/lambda/claims-lab-validator"]))
    assert any("required column(s) missing" in l.get("error", "") for l in lines)


def test_poison_file_leaves_no_partial_data(lab, fault_batches):
    batch = fault_batches["poison"]
    lab.settle(batch, DLQ_WAIT)  # whatever happened to it, it must not have left data behind
    rec = lab.batches.get({"batch_id": batch.batch_id})
    assert rec is None or rec["status"] != "COMPLETE"
    assert lab.claims.query_index("batch_id-index", "batch_id", batch.batch_id) == []
    assert lab.sns_for(batch) == []


def test_intake_queue_has_a_redrive_policy(lab):
    attrs = lab.intake.attributes()
    assert "RedrivePolicy" in attrs, "intake queue has no dead-letter queue"
