"""Transient failures and timeouts must be retried and recover; the retry and timeout settings must fit
together. The behaviour tests use lab-only fault injection (S3 metadata "chaos", honoured only when the stack
is deployed with AllowChaos=true, which deploy.py does for LocalStack only)."""
import json

from cloudtest.aws import json_lines
from conftest import AGREED_MAX_RECEIVES


def test_transient_failure_is_retried_and_the_file_loads(lab, fault_batches):
    batch = fault_batches["transient"]
    outcome = lab.settle(batch, 150)
    assert outcome == "complete", "a file that fails once must not end up in the DLQ"
    lines = json_lines(lab.log_lines(batch.correlation_id, ["/aws/lambda/claims-lab-validator"]))
    assert any(l["message"].startswith("file failed") and l["attempt"] == 1 for l in lines)
    assert any(l["message"] == "load complete" and l["attempt"] == 2 for l in lines)


def test_timed_out_attempt_is_retried_and_the_file_loads(lab, fault_batches):
    batch = fault_batches["timeout"]
    outcome = lab.settle(batch, 150)
    assert outcome == "complete", "a file whose first attempt timed out must be retried, not dead-lettered"
    rec = lab.batches.get({"batch_id": batch.batch_id})
    assert rec["loaded"] == 4
    assert len(lab.sns_for(batch)) == 1


def test_visibility_timeout_is_at_least_six_times_the_function_timeout(lab):
    visibility = int(lab.intake.attributes()["VisibilityTimeout"])
    timeout = lab.session.client("lambda").get_function_configuration(FunctionName="claims-lab-validator")["Timeout"]
    assert visibility >= 6 * timeout, "visibility %d s < 6 x function timeout %d s" % (visibility, timeout)


def test_max_receive_count_matches_the_agreed_retry_policy(lab):
    redrive = lab.intake.attributes().get("RedrivePolicy")
    assert redrive, "no redrive policy"
    assert int(json.loads(redrive)["maxReceiveCount"]) == AGREED_MAX_RECEIVES


def test_dlq_keeps_messages_longer_than_the_source_queue(lab):
    sqs = lab.session.client("sqs")
    dlq = sqs.get_queue_attributes(QueueUrl=lab.out["IntakeDLQUrl"], AttributeNames=["MessageRetentionPeriod"])
    src = lab.intake.attributes()
    assert int(dlq["Attributes"]["MessageRetentionPeriod"]) > int(src["MessageRetentionPeriod"])
