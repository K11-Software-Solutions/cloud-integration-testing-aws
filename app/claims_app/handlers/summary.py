"""Nightly summary function. Trigger: EventBridge schedule rule cron(0 6 * * ? *).

Summarises the claims loaded on the previous UTC day and writes summaries/<date>.json to the reports bucket.
An EventBridge scheduled event carries the time it fired in "time"; tests invoke the function with the same
event shape, so they do not have to wait for 06:00.
"""
import datetime as dt
import json
import os
from collections import Counter
from decimal import Decimal

from ..common import Log, client

LOG = Log("summary")


def summarise(ddb, table, day):
    count, total, by_pos, batches = 0, Decimal("0"), Counter(), set()
    kwargs = {"TableName": table, "IndexName": "load_date-index", "KeyConditionExpression": "load_date = :d",
              "ExpressionAttributeValues": {":d": {"S": day}},
              "ProjectionExpression": "paid_amount, place_of_service, batch_id"}
    while True:
        page = ddb.query(**kwargs)
        for item in page["Items"]:
            count += 1
            total += Decimal(item["paid_amount"]["N"])
            by_pos[item["place_of_service"]["S"]] += 1
            batches.add(item["batch_id"]["S"])
        if "LastEvaluatedKey" not in page:  # results come in pages of up to 1 MB: keep reading
            break
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    return {"load_date": day, "claims_loaded": count, "total_paid": str(total), "batches": len(batches),
            "by_place_of_service": dict(sorted(by_pos.items()))}


def handler(event, context):
    fired = dt.datetime.fromisoformat(event.get("time", dt.datetime.now(dt.timezone.utc).isoformat()).replace("Z", "+00:00"))
    day = (fired.date() - dt.timedelta(days=1)).isoformat()
    log = LOG.bind(event.get("id") or "summary-" + day, load_date=day)
    summary = summarise(client("dynamodb"), os.environ["CLAIMS_TABLE"], day)
    key = "summaries/%s.json" % day
    client("s3").put_object(Bucket=os.environ["REPORTS_BUCKET"], Key=key, Body=json.dumps(summary, indent=2).encode(),
                            ContentType="application/json")
    log.info("summary written", key=key, claims_loaded=summary["claims_loaded"], batches=summary["batches"])
    return {"key": key, **summary}
