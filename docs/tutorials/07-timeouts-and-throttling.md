# 07 · Timeouts and throttling

> **Goal:** test that a timed-out attempt is retried safely, that the timeout and retry settings fit together, and that the code survives throttling without losing data.

## Timeouts

The validator has a **5-second** timeout. When a run takes longer, Lambda stops it. With an SQS trigger, the message is not deleted, so it reappears after the visibility timeout and is retried.

### Behaviour test

The `fault_batches` fixture uploads a valid file with `chaos: timeout-first-attempt`. On the first receive, the function sleeps past its own remaining time (`context.get_remaining_time_in_millis()`), so Lambda kills it:

```python
def test_timed_out_attempt_is_retried_and_the_file_loads(lab, fault_batches):
    outcome = lab.settle(fault_batches["timeout"], 150)
    assert outcome == "complete"
    assert lab.batches.get(...)["loaded"] == 4
    assert len(lab.sns_for(batch)) == 1        # exactly once, even though attempt 1 started the work
```

This is also an idempotency test: attempt 1 had already claimed the batch (`IN_PROGRESS` with a 15-second lease) when it was killed. Attempt 2 arrives 30 seconds later, sees the lease has expired, and takes over.

### Configuration tests

| Test | Rule | Why |
|---|---|---|
| `visibility_timeout_is_at_least_six_times_the_function_timeout` | 30 s ≥ 6 × 5 s | AWS's guidance for SQS event sources. If the message becomes visible while the first run is still working, a second run starts on the same file: duplicate work, and both may fail. |
| `max_receive_count_matches_the_agreed_retry_policy` | `maxReceiveCount` = 3 | Too low dead-letters good files; too high delays the alert for bad ones. |
| `dlq_keeps_messages_longer_than_the_source_queue` | DLQ retention 14 days > intake 4 days | A message's age carries over when it moves to the DLQ. If the DLQ keeps messages for less time, they can expire before anyone looks. |

Planted **D05** raises the function timeout to 25 s (visibility still 30 s, only 1.2×) and sets `maxReceiveCount` to 1. Note that real AWS rejects an event source mapping whose queue visibility timeout is **shorter** than the function timeout; it does not stop you from setting a ratio of 1.2×. That gap is why the 6× rule needs a test.

## Throttling

Under load, AWS services say "slow down" in two ways, and the code must handle both (`app/claims_app/writer.py`):

| Signal | What it looks like | Correct handling |
|---|---|---|
| Throttling **error** | `ProvisionedThroughputExceededException`, `ThrottlingException`, HTTP 400 | Retry with exponential backoff. botocore's standard retry mode does this; the writer also retries if it still comes through. |
| **Partial success** | `BatchWriteItem` returns HTTP 200 with `UnprocessedItems` | Re-send the unprocessed items, with backoff. Ignoring them loses data **silently**: the call "succeeded". |

### Why these tests are offline

LocalStack does not throttle DynamoDB. You cannot make it return `UnprocessedItems` by sending more load. So `tests/test_09_throttling.py` uses **botocore's `Stubber`**: it feeds the writer the exact responses AWS sends under load and checks what the writer does next.

```python
stub.add_response("batch_write_item", {"UnprocessedItems": put(batch[3:])}, {"RequestItems": put(batch)})
stub.add_response("batch_write_item", {"UnprocessedItems": {}},            {"RequestItems": put(batch[3:])})
w.write_items(c, TABLE, batch, sleep=lambda s: None)
stub.assert_no_pending_responses()   # the second call happened: the 2 unprocessed items were re-sent
```

| Test | Planted D07 breaks it because… |
|---|---|
| `unprocessed_items_are_sent_again` | D07 stops after the first call; 2 items are lost |
| `throttling_error_is_retried` | D07 re-raises the throttling error, failing the whole file |
| `writer_fails_loudly_when_throttling_never_stops` | D07 returns normally after losing items: no error at all |
| `backoff_grows_between_retries` | D07 never retries, so there is no backoff at all |
| `sdk_retries_are_switched_on` | D07 sets `total_max_attempts` to 1 |
| `more_than_25_items_are_split_into_batches` | (passes under D07: chunking is not affected; `BatchWriteItem` takes at most 25 items) |

The `sleep` function is passed in, so the tests run in milliseconds and can check the backoff values.

> **botocore detail worth knowing:** in a `Config(retries=…)`, `max_attempts` counts **retries** and `total_max_attempts` counts **all attempts** including the first. `{"max_attempts": 1}` means up to 2 calls. The lab uses `total_max_attempts` to avoid the confusion.

### What only real AWS can show

The real throttling limits, adaptive capacity, on-demand table scaling, Lambda concurrency limits and API Gateway's own throttling (the stage has `ThrottlingRateLimit: 10`, `ThrottlingBurstLimit: 20`; LocalStack does not enforce them). Tutorial 11 outlines a real-AWS load test for these.

## Hands-on

```powershell
python -m pytest -m offline tests/test_09_throttling.py -v
python -m pytest -m offline --defects D07 tests/test_09_throttling.py -v
```

The `--defects` option also works for offline tests: they set the `DEFECTS` environment variable the function code reads.

## Self-check

1. A `BatchWriteItem` call returns HTTP 200. Has every item been written?
2. Why does a visibility timeout shorter than the function's run time cause duplicates?
3. Why is `sleep` a parameter of `write_items`?

<details><summary>Answers</summary>

1. Not necessarily. Check `UnprocessedItems`; anything in it was not written and must be re-sent.
2. The message becomes visible again while the first run is still working on it, so SQS hands it to a second run.
3. So tests can replace it: no real waiting, and they can record and check the backoff delays.

</details>

**Next:** [08 · IAM and secrets](08-iam-and-secrets.md)
