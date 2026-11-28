"""Troubleshooting with logs: one search by correlation id must show a file's whole journey.
LocalStack 4.14 community has no X-Ray, so tracing here means correlation ids in structured logs."""
import uuid

from cloudtest.aws import json_lines
from cloudtest.wait import wait_until


def _journey(lab, batch):
    return [line.get("message") for line in json_lines(lab.log_lines(batch.correlation_id))]


def test_one_search_by_correlation_id_shows_the_whole_journey(lab, loaded):
    steps = wait_until(lambda: (lambda s: s if "load complete" in s else None)(_journey(lab, loaded)),
                       timeout=45, what="log lines for %s" % loaded.correlation_id)
    for step in ["file received", "claims written", "claim rejected", "load complete"]:
        assert step in steps, "missing log step %r; found %s" % (step, sorted(set(steps)))


def test_every_validator_log_line_for_a_batch_has_the_correlation_id(lab, loaded):
    lines = [l for l in json_lines(lab.log_lines(loaded.batch_id, ["/aws/lambda/claims-lab-validator"]))
             if l.get("batch_id") == loaded.batch_id]
    assert lines, "no structured log lines found for batch %s" % loaded.batch_id
    missing = [l["message"] for l in lines if l.get("correlation_id") != loaded.correlation_id]
    assert not missing, "%d line(s) without the correlation id, e.g. %r" % (len(missing), missing[:3])


def test_api_logs_the_callers_correlation_id(lab, loaded):
    cid = "api-" + uuid.uuid4().hex
    r = lab.api_get("/claims/" + loaded.expected["valid"][0]["claim_id"], headers={"X-Correlation-Id": cid})
    assert r.headers.get("X-Correlation-Id") == cid
    lines = wait_until(lambda: json_lines(lab.log_lines(cid, ["/aws/lambda/claims-lab-api"])), timeout=30,
                       what="API log line with %s" % cid)
    assert any(l.get("correlation_id") == cid and l["message"] == "claim returned" for l in lines), lines


def test_log_lines_are_json_with_level_and_function(lab, loaded):
    lines = json_lines(lab.log_lines(loaded.batch_id, ["/aws/lambda/claims-lab-validator"]))
    assert lines
    for l in lines:
        assert {"ts", "level", "function", "message"} <= set(l), l


def test_log_groups_keep_logs_30_days_in_the_template(template):
    # Checked in the template: LocalStack 4.14 accepts RetentionInDays but does not report it back.
    groups = [r["Properties"] for r in template["Resources"].values() if r["Type"] == "AWS::Logs::LogGroup"]
    assert len(groups) == 3
    assert all(g.get("RetentionInDays") == 30 for g in groups)
