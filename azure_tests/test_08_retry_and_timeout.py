"""Transient failures and timeouts must be retried and recover; the retry, lock and timeout settings must fit
together. The behaviour tests use lab-only fault injection (blob metadata "chaos", honoured only when the app setting
ALLOW_CHAOS is true, which deploy_local.py sets for the emulators and main.bicep never sets)."""
import json
import os

from cloudtest.azure import json_lines
from conftest import AGREED_MAX_DELIVERIES, ROOT, app_settings_in_template, arm_resources


def _iso_seconds(value):
    """PT30S / PT1M -> seconds, 00:05:00 -> seconds (the two duration formats Azure uses here)."""
    if value.startswith("PT"):
        v, total = value[2:], 0
        for unit, mult in (("H", 3600), ("M", 60), ("S", 1)):
            if unit in v:
                n, v = v.split(unit, 1)
                total += int(n) * mult
        return total
    h, m, s = value.split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)


def _intake_config():
    with open(os.path.join(ROOT, ".azure-lab", "servicebus-config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    queues = {q["Name"]: q["Properties"] for q in cfg["UserConfig"]["Namespaces"][0]["Queues"]}
    return queues["intake"]


def test_transient_failure_is_retried_and_the_file_loads(lab, fault_batches):
    batch = fault_batches["transient"]
    assert lab.settle(batch) == "complete", "a file that fails once must not end up in the dead-letter queue"
    lines = json_lines(lab.log_lines(batch.correlation_id, ["validator"]))
    assert any(l["message"].startswith("file failed") and l["attempt"] == 1 for l in lines)
    assert any(l["message"] == "load complete" and l["attempt"] == 2 for l in lines)


def test_timed_out_attempt_is_retried_and_the_file_loads_once(lab, fault_batches):
    batch = fault_batches["timeout"]
    assert lab.settle(batch) == "complete", "a file whose first attempt timed out must be retried, not dead-lettered"
    rec = lab.batches.get({"batch_id": batch.batch_id})
    assert rec["loaded"] == 4
    assert len(lab.topic_for(batch)) == 1


def test_a_slow_file_that_loaded_was_not_also_dead_lettered(lab, fault_batches):
    """If the message lock expires while an attempt is still running, Service Bus treats the delivery as failed: it
    delivers the message again, or dead-letters it, while the first attempt goes on and loads the file. Someone then
    finds a 'failed' file in the dead-letter queue that actually loaded (and may resubmit it). This test was added after
    the D05 run showed exactly that: the file loaded at 40 s, and its message was dead-lettered at 30 s."""
    batch = fault_batches["timeout"]
    assert lab.settle(batch) == "complete"
    assert lab.dlq_for(batch) == [], "the file loaded, but its message was also dead-lettered (the lock expired mid-attempt)"


def test_max_delivery_count_matches_the_agreed_retry_policy(lab, parameters):
    assert _intake_config()["MaxDeliveryCount"] == AGREED_MAX_DELIVERIES, "deployed intake queue (emulator config)"
    assert parameters["maxDeliveryCount"] == AGREED_MAX_DELIVERIES, "parameter given to main.bicep"


def test_the_message_lock_outlives_a_running_attempt(lab, parameters):
    """Service Bus redelivers a message whose lock expires, even while the first attempt is still running. The
    Functions host renews the lock, so the lock must either outlast the function timeout or be renewed for longer."""
    lock = _iso_seconds(_intake_config()["LockDuration"])
    timeout = _iso_seconds(parameters["functionTimeout"])
    renewal = _iso_seconds(parameters["maxAutoLockRenewalDuration"])
    assert lock >= timeout or renewal >= timeout, \
        "lock %d s, function timeout %d s, auto-renewal %d s: a slow attempt loses its lock" % (lock, timeout, renewal)


def test_template_dead_letters_expired_messages_and_keeps_them_14_days(arm):
    queues = {q["name"].split("/")[-1].strip("')]").split("'")[-1]: q["properties"]
              for q in arm_resources(arm, "Microsoft.ServiceBus/namespaces/queues")}
    intake = [p for n, p in queues.items() if "intake" in n][0]
    assert intake["deadLetteringOnMessageExpiration"] is True
    assert intake["defaultMessageTimeToLive"] == "P14D"
    assert app_settings_in_template(arm)["ALLOW_CHAOS"] == "false", "fault injection must be off on Azure"
