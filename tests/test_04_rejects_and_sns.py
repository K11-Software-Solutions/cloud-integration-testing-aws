"""Invalid rows go to the rejects queue with the right reason; one "load complete" message goes to SNS.
The SNS check uses a test-owned SQS queue subscribed to the topic (see cloudtest/aws SnsTestSubscription)."""
from cloudtest.wait import wait_until
from claims_app.validation import PHI_COLUMNS


def test_each_invalid_row_is_on_the_rejects_queue_with_its_reason(lab, loaded):
    want = {i["claim_id"]: i for i in loaded.expected["invalid"]}
    got = wait_until(lambda: (lambda m: m if len(m) >= len(want) else None)(lab.rejects_for(loaded)),
                     timeout=30, what="reject messages")
    by_id = {m["body"]["claim_id"]: m["body"] for m in got}
    assert set(by_id) == set(want)
    for claim_id, item in want.items():
        assert item["reason"] in by_id[claim_id]["reasons"]
        assert by_id[claim_id]["row_number"] == item["row_number"]
        assert by_id[claim_id]["correlation_id"] == loaded.correlation_id


def test_reject_messages_carry_no_phi(lab, loaded):
    for m in lab.rejects_for(loaded):
        assert not (PHI_COLUMNS & set(m["body"])), m["body"]


def test_exactly_one_load_complete_message_per_batch(lab, loaded):
    msgs = wait_until(lambda: lab.sns_for(loaded), timeout=30, what="SNS load-complete message")
    assert len(msgs) == 1, "expected 1 message, got %d" % len(msgs)


def test_load_complete_counts_are_right(lab, loaded):
    body = lab.sns_for(loaded)[0]["body"]["message"]
    assert body["received"] == len(loaded.expected["valid"]) + len(loaded.expected["invalid"])
    assert body["loaded"] == len(loaded.expected["valid"])
    assert body["rejected"] == len(loaded.expected["invalid"])
    assert body["loaded"] + body["rejected"] == body["received"]
    assert body["correlation_id"] == loaded.correlation_id


def test_load_complete_has_batch_id_attribute_for_subscriber_filters(lab, loaded):
    msg = lab.sns_for(loaded)[0]["body"]
    assert msg["message_attributes"].get("batch_id") == loaded.batch_id
    assert msg["subject"] == "claims load complete"
