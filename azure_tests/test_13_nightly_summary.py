"""The nightly summary: timer trigger -> summaries/<date>.json in the reports container.
We do not wait until 06:00. We check the schedule the host has loaded, then run the same code through the
key-protected re-run route, and reconcile its numbers against two other sources."""
import datetime as dt
import json
from decimal import Decimal

import requests


def test_timer_runs_at_six_utc_every_day(lab):
    cfg = lab.admin("/admin/functions/summary").json()["config"]
    timer, = [b for b in cfg["bindings"] if b["type"] == "timerTrigger"]
    assert timer["schedule"] == "0 0 6 * * *"  # NCRONTAB has a seconds field: sec min hour day month weekday


def test_rerun_route_needs_a_function_key(lab):
    r = requests.post(lab.api_base + "/ops/summary", timeout=30)
    assert r.status_code == 401


def test_summary_reconciles_with_cosmos_and_the_batch_records(lab, loaded, fault_batches):
    for b in list(lab.uploaded):  # every file must settle first: loaded, or dead-lettered
        lab.settle(b)
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    r = lab.admin("/api/ops/summary?date=" + today, method="POST")
    assert r.status_code == 200, r.text
    result = r.json()
    assert result["load_date"] == today

    stored = json.loads(lab.reports.get(result["key"]))
    assert stored == {k: v for k, v in result.items() if k != "key"}

    items = lab.claims.query_index(None, "load_date", today)
    assert stored["claims_loaded"] == len(items)
    assert Decimal(stored["total_paid"]) == sum(Decimal(i["paid_amount"]) for i in items)

    complete = [b for b in lab.batches.all() if b.get("status") == "COMPLETE"]
    assert stored["claims_loaded"] == sum(int(b["loaded"]) for b in complete), \
        "summary and batch records disagree on claims loaded"
