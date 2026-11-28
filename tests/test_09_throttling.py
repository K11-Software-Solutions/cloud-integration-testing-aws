"""Throttling, tested offline with botocore's Stubber. LocalStack does not throttle DynamoDB, so these tests
feed the writer the exact responses AWS sends under load: a throttling error, and a "successful" call that
returns UnprocessedItems. Real throttling behaviour (limits, adaptive capacity) needs real AWS: tutorial 11."""
import boto3
import pytest
from botocore.stub import Stubber

pytestmark = pytest.mark.offline
TABLE = "claims-lab-claims"


@pytest.fixture
def writer(monkeypatch, active_defects):
    monkeypatch.setenv("DEFECTS", ",".join(active_defects))
    from claims_app import common, writer
    return writer, common


@pytest.fixture
def ddb():
    c = boto3.client("dynamodb", region_name="us-east-1", aws_access_key_id="x", aws_secret_access_key="x")
    with Stubber(c) as stub:
        yield c, stub


def items(n):
    return [{"claim_id": {"S": "CLM-%08d" % i}} for i in range(n)]


def put(its):
    return {TABLE: [{"PutRequest": {"Item": i}} for i in its]}


def test_unprocessed_items_are_sent_again(writer, ddb):
    w, _ = writer
    c, stub = ddb
    batch = items(5)
    stub.add_response("batch_write_item", {"UnprocessedItems": put(batch[3:])}, {"RequestItems": put(batch)})
    stub.add_response("batch_write_item", {"UnprocessedItems": {}}, {"RequestItems": put(batch[3:])})
    w.write_items(c, TABLE, batch, sleep=lambda s: None)
    stub.assert_no_pending_responses()  # both calls were made: nothing was dropped


def test_throttling_error_is_retried(writer, ddb):
    w, _ = writer
    c, stub = ddb
    batch = items(2)
    stub.add_client_error("batch_write_item", "ProvisionedThroughputExceededException", http_status_code=400)
    stub.add_response("batch_write_item", {"UnprocessedItems": {}}, {"RequestItems": put(batch)})
    w.write_items(c, TABLE, batch, sleep=lambda s: None)
    stub.assert_no_pending_responses()


def test_writer_fails_loudly_when_throttling_never_stops(writer, ddb):
    w, _ = writer
    c, stub = ddb
    batch = items(1)
    for _ in range(10):
        stub.add_response("batch_write_item", {"UnprocessedItems": put(batch)})
    with pytest.raises(w.ThrottledError):
        w.write_items(c, TABLE, batch, sleep=lambda s: None, max_rounds=3)


def test_backoff_grows_between_retries(writer, ddb):
    w, _ = writer
    c, stub = ddb
    batch = items(1)
    for _ in range(3):
        stub.add_response("batch_write_item", {"UnprocessedItems": put(batch)})
    stub.add_response("batch_write_item", {"UnprocessedItems": {}})
    sleeps = []
    w.write_items(c, TABLE, batch, sleep=sleeps.append)
    assert len(sleeps) == 3 and sleeps == sorted(sleeps) and sleeps[0] < sleeps[-1]


def test_sdk_retries_are_switched_on(writer):
    _, common = writer
    retries = common.boto_config().retries
    assert retries.get("mode") in ("standard", "adaptive")
    assert retries.get("total_max_attempts", 0) >= 3


def test_more_than_25_items_are_split_into_batches(writer, ddb):
    w, _ = writer
    c, stub = ddb
    batch = items(30)
    stub.add_response("batch_write_item", {"UnprocessedItems": {}}, {"RequestItems": put(batch[:25])})
    stub.add_response("batch_write_item", {"UnprocessedItems": {}}, {"RequestItems": put(batch[25:])})
    assert w.write_items(c, TABLE, batch, sleep=lambda s: None) == 2
