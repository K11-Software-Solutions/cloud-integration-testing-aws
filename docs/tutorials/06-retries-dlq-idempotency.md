# 06 · Retries, dead-letter queues and idempotency

> **Goal:** test what happens when processing fails (once, or every time) and when the same event arrives twice.

## How SQS retries, in one picture

```
receive #1 ──► function fails ──► message stays on the queue, hidden for the visibility timeout (30 s)
                                   │
receive #2 ◄───────────────────────┘ ... fails again ...
receive #3 ──► fails again
next receive ──► receive count would exceed maxReceiveCount (3) ──► SQS moves the message to the DLQ
```

With `ReportBatchItemFailures` on the event source mapping, the function returns
`{"batchItemFailures": [{"itemIdentifier": "<messageId>"}]}` for the messages that failed. Only those are retried; the successful ones are deleted. (Batch size is 1 here, but the code is written for bigger batches.)

## Poison messages (`tests/test_07_poison_and_dlq.py`)

The `fault_batches` fixture uploads two files that can never be processed: one that is not UTF-8 text and one with required columns missing. The tests check:

| Test | Check |
|---|---|
| `poison_file_lands_in_the_dlq` | The S3 event for the file is in the DLQ, once |
| `poison_file_was_tried_exactly_the_agreed_number_of_times` | The `file failed` log lines have `attempt` 1, 2, 3: the agreed policy |
| `file_missing_required_columns_lands_in_the_dlq` | The error says which columns are missing |
| `poison_file_leaves_no_partial_data` | No claims, no COMPLETE batch, no SNS message for it |
| `intake_queue_has_a_redrive_policy` | Configuration check: a DLQ exists at all |

Two planted defects break this. **D02** removes the redrive policy: the poison file is retried forever, every 30 seconds, and costs an invocation each time. **D05** sets `maxReceiveCount` to 1, so a file is dead-lettered after a single failure (see the transient test below).

The expected attempt count (3) is a constant in `conftest.py`, **not** read from the queue. If the test read `maxReceiveCount` from the deployed queue, it would agree with any value, including a wrong one. The test oracle is the agreed requirement.

## Transient failures

A transient failure is one that a retry fixes: a downstream timeout, a throttled call. The lab injects one with S3 metadata `chaos: fail-first-attempt` (honoured only when the stack is deployed with `AllowChaos=true`, which `deploy.py` does for LocalStack only):

```python
def test_transient_failure_is_retried_and_the_file_loads(lab, fault_batches):
    outcome = lab.settle(fault_batches["transient"], 150)
    assert outcome == "complete", "a file that fails once must not end up in the DLQ"
    # logs: 'file failed' with attempt 1, then 'load complete' with attempt 2
```

Under D05 this file goes to the DLQ after one failure. The poison tests would not catch D05 on their own (poison files end up in the DLQ either way); this test does.

## Idempotency (`tests/test_06_idempotency.py`)

S3 event notifications and SQS standard queues are **at-least-once**. Some day the same file event will be processed twice. Two levels of protection in this lab:

1. **Item level.** Claims are written with key `claim_id`. Writing the same claim again replaces it; it cannot create a duplicate row.
2. **File level.** Before doing any work, the validator makes a **conditional write** to the batches table:

```python
ConditionExpression="attribute_not_exists(batch_id) "
                    "OR (#s <> :complete AND lease_until < :now) "      # an earlier attempt crashed or timed out
                    "OR (#s = :complete AND etag <> :etag)"             # same key, new content: a correction
```

If the condition fails, the file was already loaded (same ETag) or another attempt holds the lease, and the event is logged as `duplicate event … skipping`. The 15-second lease lets a retry take over after a crash or timeout.

The tests:

| Test | What it does | Expected |
|---|---|---|
| `duplicate_s3_event_does_not_change_the_data` | Sends the **same S3 event** to the intake queue twice more | Same counts, same claims, **one** SNS message, rejects **not** doubled |
| `same_file_uploaded_twice_is_loaded_once` | Uploads identical bytes to the same key (same ETag) | One SNS message |
| `corrected_file_with_new_content_is_reloaded` | Same key, different amounts (new ETag) | Reloaded: idempotency must not block a real correction |

Planted **D01** skips the guard and adds to the counters. The interesting result: **the claims table still looks perfect**, because items are keyed by `claim_id`. What breaks is everything downstream: two SNS messages (two "load complete" emails to the client), the rejects queued twice, and batch counts doubled (which the nightly reconciliation in `test_13` also catches). A test that only checks the table would miss D01.

### Replaying an event yourself

The test builds the S3 event JSON and sends it to the intake queue. This is also how you **re-drive** a message by hand in an incident:

```python
lab.intake.send(json.dumps({"Records": [{"eventSource": "aws:s3", "eventName": "ObjectCreated:Put",
    "s3": {"bucket": {"name": bucket}, "object": {"key": key, "eTag": etag}}}]}))
```

## The honest limits of this design

The guard makes duplicates *after* a successful load harmless. A crash in the small window **after** sending the SNS message and **before** marking the batch COMPLETE means the retry sends the message again. That is at-least-once delivery end to end, and it is a deliberate choice: losing a notification is worse than sending two. Subscribers de-duplicate by `batch_id` (the SNS message carries it as a message attribute). Exactly-once processing needs more machinery (an outbox table, or SQS FIFO with deduplication ids), and it is worth saying so in an interview.

## Hands-on

```powershell
python -m pytest --defects D01 tests/test_06_idempotency.py tests/test_02_e2e_load.py
```

Note which file's tests fail and which still pass.

## Self-check

1. What is the difference between `maxReceiveCount` and the number of retries?
2. Why must the transient-failure test exist when the poison tests already check the DLQ?
3. Under D01, why do the claims-table tests still pass?

<details><summary>Answers</summary>

1. `maxReceiveCount` counts receives, including the first. `maxReceiveCount = 3` means one attempt plus two retries.
2. The poison tests prove bad files reach the DLQ; they cannot tell whether *good* files are dead-lettered too early. Only a file that fails once and then succeeds catches `maxReceiveCount = 1`.
3. The items are keyed by `claim_id`, so the second load overwrites the same items with the same values. The damage is in the side effects: notifications, reject messages and counters.

</details>

**Next:** [07 · Timeouts and throttling](07-timeouts-and-throttling.md)
