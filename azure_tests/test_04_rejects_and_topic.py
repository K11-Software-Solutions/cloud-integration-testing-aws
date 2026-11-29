"""Invalid rows go to the rejects queue with the right reason; one "load complete" message goes to the Service Bus
topic. The topic check reads a test-owned subscription (see cloudtest/azure TopicTestSubscription)."""
from cloudtest.wait import wait_until
from claims_app.validation import PHI_COLUMNS


def _topic(lab, batch):
    return wait_until(lambda: lab.topic_for(batch), timeout=30, what="load-complete message on the topic")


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
    msgs = _topic(lab, loaded)
    assert len(msgs) == 1, "expected 1 message, got %d" % len(msgs)


def test_load_complete_counts_are_right(lab, loaded):
    body = _topic(lab, loaded)[0]["body"]
    assert body["received"] == len(loaded.expected["valid"]) + len(loaded.expected["invalid"])
    assert body["loaded"] == len(loaded.expected["valid"])
    assert body["rejected"] == len(loaded.expected["invalid"])
    assert body["loaded"] + body["rejected"] == body["received"]
    assert body["correlation_id"] == loaded.correlation_id


def test_load_complete_has_subject_and_batch_id_property_for_subscription_filters(lab, loaded):
    attrs = _topic(lab, loaded)[0]["attributes"]
    assert attrs["application_properties"].get("batch_id") == loaded.batch_id
    assert attrs["subject"] == "claims load complete"


def test_messages_carry_the_correlation_id_as_a_message_property(lab, loaded):
    assert _topic(lab, loaded)[0]["attributes"]["correlation_id"] == loaded.correlation_id
    assert {m["attributes"]["correlation_id"] for m in lab.rejects_for(loaded)} == {loaded.correlation_id}
