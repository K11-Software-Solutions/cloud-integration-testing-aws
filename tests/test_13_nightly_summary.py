"""The nightly summary: EventBridge schedule -> summary Lambda -> summaries/<date>.json in S3.
We do not wait until 06:00. We check the schedule's wiring, then invoke the function with the same event
EventBridge would send, and reconcile its numbers against two other sources."""
import datetime as dt
import json
from decimal import Decimal



def test_schedule_runs_nightly_and_targets_the_summary_function(lab):
    ev = lab.session.client("events")
    rule = ev.describe_rule(Name=lab.out["NightlySummaryRuleName"])
    assert rule["ScheduleExpression"] == "cron(0 6 * * ? *)"
    assert rule["State"] == "ENABLED"
    targets = ev.list_targets_by_rule(Rule=rule["Name"])["Targets"]
    assert [t["Arn"].split(":")[-1] for t in targets] == ["claims-lab-summary"]


def _invoke_summary(lab, today):
    fired = (today + dt.timedelta(days=1)).isoformat() + "T06:00:00Z"
    event = {"version": "0", "id": "test-schedule-event", "detail-type": "Scheduled Event", "source": "aws.events",
             "time": fired, "resources": [], "detail": {}}
    r = lab.session.client("lambda").invoke(FunctionName="claims-lab-summary", Payload=json.dumps(event).encode())
    assert "FunctionError" not in r, r["Payload"].read()
    return json.loads(r["Payload"].read())


def _scan_batches(lab, day):
    paginator = lab.session.client("dynamodb").get_paginator("scan")
    out = []
    for page in paginator.paginate(TableName=lab.out["BatchesTableName"]):
        for i in page["Items"]:
            if i.get("status", {}).get("S") == "COMPLETE":
                out.append({k: list(v.values())[0] for k, v in i.items()})
    return out


def test_summary_reconciles_with_the_table_and_the_batch_records(lab, loaded, fault_batches):
    # Every file must settle first (eventual consistency): loaded, or parked in the DLQ.
    for b in list(lab.uploaded):
        lab.settle(b)
    today = dt.datetime.now(dt.timezone.utc).date()
    result = _invoke_summary(lab, today)
    assert result["load_date"] == today.isoformat()

    stored = json.loads(lab.reports.get(result["key"]))
    assert stored == {k: v for k, v in result.items() if k != "key"}

    items = lab.claims.query_index("load_date-index", "load_date", today.isoformat())
    assert stored["claims_loaded"] == len(items)
    assert Decimal(stored["total_paid"]) == sum(i["paid_amount"] for i in items)

    batches = _scan_batches(lab, today)
    assert stored["claims_loaded"] == sum(int(b["loaded"]) for b in batches), \
        "summary and batch records disagree on claims loaded"
