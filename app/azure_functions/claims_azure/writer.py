"""Write valid claims to Cosmos DB, handling throttling.

Cosmos DB answers a request it cannot serve right now with HTTP 429 (request rate too large) and a
x-ms-retry-after-ms header. The SDK retries 429s itself (see common.cosmos_retry_settings). If it still
gets a 429 after its own retries, the error reaches this writer, which waits and tries again a bounded
number of times, then fails loudly. Swallowing the error would silently lose claims.

There is no cross-partition batch write in Cosmos DB (a transactional batch must share one partition
key, and claims are partitioned by claim_id), so claims are upserted one by one. Upsert keyed by id makes
a re-write replace, never duplicate.
"""
import time

from .common import defect

THROTTLED = 429


class ThrottledError(RuntimeError):
    pass


def _retry_after_seconds(error, rounds):
    headers = getattr(error, "headers", None) or getattr(getattr(error, "response", None), "headers", None) or {}
    ms = headers.get("x-ms-retry-after-ms")
    if ms:
        return min(float(ms) / 1000.0, 5.0)
    return min(0.05 * (2 ** rounds), 2.0)  # exponential backoff, capped


def write_items(container, items, sleep=time.sleep, max_rounds=8):
    """Upsert every item or raise. Returns the number of upsert calls made. Lost items: none, or an error."""
    from azure.cosmos.exceptions import CosmosHttpResponseError
    calls = 0
    for item in items:
        rounds = 0
        while True:
            try:
                calls += 1
                container.upsert_item(item)
                break
            except CosmosHttpResponseError as e:
                if e.status_code != THROTTLED:
                    raise
                if defect("D07"):
                    break  # D07: a throttled claim is skipped and silently lost
                rounds += 1
                if rounds > max_rounds:
                    raise ThrottledError("Cosmos DB still throttling after %d retries" % max_rounds)
                sleep(_retry_after_seconds(e, rounds))
    return calls
