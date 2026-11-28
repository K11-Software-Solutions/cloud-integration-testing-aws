# 03 · Event-driven end-to-end tests and waits

> **Goal:** write an end-to-end test for an asynchronous system that is fast when things work, fails with a clear message when they don't, and never uses a fixed sleep.

## The shape of every event-driven test

```
Arrange   subscribe your observers first (test queue on the SNS topic), build the input and its expected result
Act       put the event in (upload the file)
Wait      poll until the specific outcome appears, with a timeout
Assert    check the data, the messages and the logs against the expected result
```

The order of *Arrange* matters. The SNS test subscription is created when the `lab` fixture starts, **before** any file is uploaded. SNS does not store messages for subscribers that join later; a test that subscribes after the upload misses the message and fails for the wrong reason.

## Why not `time.sleep(30)`?

| | Fixed sleep | Poll until, with timeout |
|---|---|---|
| Works fast | Always waits the full 30 s | Returns the moment the result is there (about 8 s here) |
| Slow day | Too short: the test fails although nothing is wrong (flaky) | Waits up to the timeout |
| Real failure | `AssertionError` with no context | `WaitTimeout: Timed out after 90 s waiting for batch e2e COMPLETE (last value: {'status': 'IN_PROGRESS', ...})` |

## The helper: `cloudtest/wait.py`

```python
def wait_until(probe, timeout=60.0, interval=0.5, max_interval=5.0, what="condition"):
    deadline = time.monotonic() + timeout
    while True:
        last = probe()              # exceptions (resource not there yet) are caught and retried
        if last:
            return last             # return the value, so the test can assert on it
        if time.monotonic() >= deadline:
            raise WaitTimeout("Timed out after %.0f s waiting for %s (last value: %r)" % (timeout, what, last))
        time.sleep(interval)
        interval = min(interval * 1.5, max_interval)   # back off: less load on the service
```

Four rules it follows:

1. **Wait for the specific thing you will assert on.** "Batch record says COMPLETE", not "some time has passed".
2. **Return the value.** The test asserts on what the probe found, so there is no race between waiting and reading.
3. **Back off.** Start at 0.5 s and grow to 5 s; it is gentle on the API (on real AWS, polling too hard can get you throttled).
4. **Say what you waited for and what you last saw.** That one line saves an hour in a failed CI run.

## How the lab uses it

The main end-to-end batch (`loaded` fixture in `tests/conftest.py`):

```python
batch = lab.upload_generated("e2e", 20, 6)         # 20 valid rows, 6 invalid (one per reject reason)
batch.record = lab.wait_complete(batch)             # poll the batches table until status == COMPLETE
```

`wait_complete` polls `claims-lab-batches` with a **strongly consistent read** (`ConsistentRead=True`). DynamoDB reads are eventually consistent by default; a consistent read on the base table returns the latest committed write. Global secondary indexes (like `batch_id-index`) are **always** eventually consistent, which is why the tests wait on the base table first and only then query the index.

## Waiting for "nothing should happen"

Some checks are negative: "a duplicate event must **not** send a second SNS message". You cannot wait for something not to happen. Wait instead for evidence that the event **was processed**, then assert that nothing else happened:

```python
def settled():  # clean: the duplicate is logged and skipped; broken: a second SNS message arrives
    skipped = [l for l in json_lines(lab.log_lines(batch.correlation_id, [...validator...]))
               if l["message"].startswith("duplicate event")]
    return len(skipped) >= replays or len(lab.sns_for(batch)) > 1
wait_until(settled, timeout=60, what="duplicate event to be processed")
assert len(lab.sns_for(batch)) == 1
```

The probe stops on **either** outcome, so a broken build fails fast instead of waiting out the timeout.

> **A flaky wait this lab really had.** An early version of the duplicate-event test also waited for "the intake queue is empty" after replaying the event. It passed in the first clean run and failed in the next one: the poison files uploaded by *other* tests were still being retried, so the queue was not empty for minutes. The `WaitTimeout` message ("waiting for intake queue empty") and the saved CloudWatch logs showed why, and the fix was to wait only for evidence about *this* batch. Rule: never wait on a shared, global condition when you can wait on your own data.

## Waiting for slow outcomes once

Poison files take a while: three attempts, 30 s apart (the visibility timeout). Several tests look at the same poison file. If each one waited separately, a broken run would wait 200 s *per test*. The `lab.settle(batch)` helper waits **once per file** and caches the outcome (`complete`, `dlq` or `timeout`). The slow files are also uploaded first (the `fault_batches` fixture), so their retries run while the fast tests run.

## Reading messages: collect, don't compete

Receiving a message from SQS hides it from every other reader for the visibility timeout. If two tests each call `receive_message` on the rejects queue, each sees only some of the messages. `MessageCollector` drains the queue into a list once and lets every test filter that list:

```python
def rejects_for(self, batch):
    return self.rejects.matching(lambda m: m["body"].get("batch_id") == batch.batch_id)
```

## Isolation between tests

- Every batch id starts with a random run id (`a3f9c1-e2e`), and claim ids come from a seeded generator, so tests never collide.
- Each session deploys a **fresh stack**, so leftovers from an earlier run cannot leak in.
- Tests filter by batch id or correlation id; none of them assumes it is alone in the system, except the summary test, which says so and waits for every file to settle first.

## Hands-on

1. Run `python -m pytest --no-deploy tests/test_02_e2e_load.py -v`. Note the time: it is mostly the wait for the batch.
2. In `conftest.py`, change `wait_complete`'s timeout to 1 second and run it again. Read the `WaitTimeout` message.
3. Put the timeout back.

## Self-check

1. Why must the SNS test subscription exist before the upload?
2. Why does the test wait on the base table and not on `batch_id-index`?
3. How do you test that something does *not* happen, without a fixed sleep?

<details><summary>Answers</summary>

1. SNS pushes messages to the subscribers it has at that moment; it does not keep them for later subscribers.
2. The base table supports strongly consistent reads; a GSI is always eventually consistent, so it can lag behind the base table.
3. Wait for positive evidence that the event was processed (a log line, a status change), then assert that the unwanted effect is absent. Make the probe also stop if the unwanted effect appears, so failures are fast.

</details>

**Next:** [04 · Data checks: DynamoDB and the API](04-data-checks-dynamodb-and-api.md)
