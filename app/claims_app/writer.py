"""Write valid claims to DynamoDB with BatchWriteItem, handling throttling.

Two things can go wrong under load, and a correct writer handles both:
1. The whole call is throttled (ProvisionedThroughputExceededException, ThrottlingException,
   RequestLimitExceeded). botocore retries these itself (standard retry mode), and this writer
   retries again with backoff if they still come through.
2. The call "succeeds" but returns UnprocessedItems: DynamoDB wrote only part of the batch.
   The caller must re-send those items. Ignoring them silently loses data.
"""
import time

from botocore.exceptions import ClientError

from .common import defect

THROTTLING_CODES = {"ProvisionedThroughputExceededException", "ThrottlingException", "RequestLimitExceeded",
                    "Throttling", "TooManyRequestsException"}


class ThrottledError(RuntimeError):
    pass


def chunks(items, size=25):  # BatchWriteItem takes at most 25 items
    for i in range(0, len(items), size):
        yield items[i:i + size]


def write_items(ddb, table, items, sleep=time.sleep, max_rounds=8):
    """Write every item (DynamoDB JSON) or raise. Returns the number of BatchWriteItem calls made."""
    calls = 0
    for chunk in chunks(items):
        request = {table: [{"PutRequest": {"Item": item}} for item in chunk]}
        rounds = 0
        while request:
            try:
                calls += 1
                response = ddb.batch_write_item(RequestItems=request)
            except ClientError as e:
                if e.response["Error"]["Code"] not in THROTTLING_CODES or defect("D07"):
                    raise
                response = {"UnprocessedItems": request}  # nothing was written; try the same request again
            request = response.get("UnprocessedItems") or {}
            if request and defect("D07"):
                break  # D07: partial writes ignored, the rest of the batch is silently lost
            if request:
                rounds += 1
                if rounds > max_rounds:
                    raise ThrottledError("DynamoDB still throttling after %d retries" % max_rounds)
                sleep(min(0.05 * (2 ** rounds), 2.0))  # exponential backoff, capped
    return calls
