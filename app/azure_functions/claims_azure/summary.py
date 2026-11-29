"""Nightly summary. Trigger: a timer, NCRONTAB "0 0 6 * * *" (06:00 UTC every day).

Summarises the claims loaded on the previous UTC day and writes summaries/<date>.json to the reports container.
The same code is behind a second, key-protected HTTP function (POST /api/ops/summary?date=YYYY-MM-DD) so an
operator, or a test, can re-run the summary for a given day without waiting for 06:00.
"""
import datetime as dt
import json
import os
from collections import Counter
from decimal import Decimal

from .common import Log, blob_service, container

LOG = Log("summary")
SCHEDULE = "0 0 6 * * *"


def summarise(claims, day):
    """Cosmos DB returns query results in pages; iterating the query reads every page."""
    count, total, by_pos, batches = 0, Decimal("0"), Counter(), set()
    query = "SELECT c.paid_amount, c.place_of_service, c.batch_id FROM c WHERE c.load_date = @d"
    for item in claims.query_items(query, parameters=[{"name": "@d", "value": day}], enable_cross_partition_query=True,
                                   max_item_count=100):
        count += 1
        total += Decimal(item["paid_amount"])
        by_pos[item["place_of_service"]] += 1
        batches.add(item["batch_id"])
    return {"load_date": day, "claims_loaded": count, "total_paid": str(total), "batches": len(batches),
            "by_place_of_service": dict(sorted(by_pos.items()))}


def run(day, run_id):
    log = LOG.bind(run_id, load_date=day)
    summary = summarise(container("CLAIMS_CONTAINER"), day)
    key = "summaries/%s.json" % day
    blob = blob_service().get_blob_client(os.environ["REPORTS_CONTAINER"], key)
    from azure.storage.blob import ContentSettings
    blob.upload_blob(json.dumps(summary, indent=2).encode(), overwrite=True,
                     content_settings=ContentSettings(content_type="application/json"))
    log.info("summary written", key=key, claims_loaded=summary["claims_loaded"], batches=summary["batches"])
    return {"key": key, **summary}


def previous_day(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    return (now.date() - dt.timedelta(days=1)).isoformat()
