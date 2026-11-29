"""Throttling, tested offline. The Cosmos DB emulator does not throttle the way a busy Azure account does, so these
tests give the writer a fake container that answers HTTP 429 (request rate too large) with the retry-after header
Cosmos DB sends. Real limits (RU/s, partition hot spots) need a real account: tutorial azure/10."""
import pytest
from azure.cosmos.exceptions import CosmosHttpResponseError

pytestmark = pytest.mark.offline


class Response:
    def __init__(self, status, headers=None):
        self.status_code, self.status, self.headers, self.reason = status, status, headers or {}, "throttled"

    def text(self):
        return ""


def throttled(retry_after_ms="20"):
    e = CosmosHttpResponseError(status_code=429, message="Request rate is large",
                                response=Response(429, {"x-ms-retry-after-ms": retry_after_ms}))
    e.headers = {"x-ms-retry-after-ms": retry_after_ms}
    return e


class FakeContainer:
    def __init__(self, fail_times=0, error=throttled):
        self.fail_times, self.error, self.calls, self.stored = fail_times, error, 0, {}

    def upsert_item(self, item):
        self.calls += 1
        if self.fail_times > 0:
            self.fail_times -= 1
            raise self.error()
        self.stored[item["id"]] = item


@pytest.fixture
def writer(monkeypatch, active_defects):
    monkeypatch.setenv("DEFECTS", ",".join(active_defects))
    from claims_azure import common, writer
    return writer, common


def items(n):
    return [{"id": "CLM-%08d" % i, "claim_id": "CLM-%08d" % i} for i in range(n)]


def test_throttled_write_is_retried_and_nothing_is_lost(writer):
    w, _ = writer
    c = FakeContainer(fail_times=2)
    w.write_items(c, items(3), sleep=lambda s: None)
    assert len(c.stored) == 3, "throttled claims were dropped"


def test_writer_fails_loudly_when_throttling_never_stops(writer):
    w, _ = writer
    c = FakeContainer(fail_times=100)
    with pytest.raises(w.ThrottledError):
        w.write_items(c, items(1), sleep=lambda s: None, max_rounds=3)


def test_writer_waits_as_long_as_cosmos_says(writer):
    w, _ = writer
    c = FakeContainer(fail_times=1, error=lambda: throttled("250"))
    sleeps = []
    w.write_items(c, items(1), sleep=sleeps.append)
    assert sleeps == [0.25]


def test_other_errors_are_not_retried(writer):
    w, _ = writer
    c = FakeContainer(fail_times=1, error=lambda: CosmosHttpResponseError(status_code=400, message="bad request"))
    with pytest.raises(CosmosHttpResponseError):
        w.write_items(c, items(1), sleep=lambda s: None)
    assert c.calls == 1


def test_sdk_throttle_retries_are_switched_on(writer):
    _, common = writer
    settings = common.cosmos_retry_settings()
    assert settings["retry_throttle_total"] >= 3
    assert settings["retry_throttle_backoff_max"] >= 10
