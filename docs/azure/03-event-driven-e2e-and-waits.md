# 03 · Event-driven end-to-end tests and waits

> **Goal:** write tests for an asynchronous Azure pipeline that never use a fixed sleep and fail with a message that explains what didn't happen.

## Nothing happens when you upload

`upload_blob` returns as soon as the blob is stored. Event Grid, Service Bus and the function all run later. So after an upload the test **polls for the exact thing it will assert on**, with a timeout:

```python
def wait_complete(self, batch, timeout=90):
    return wait_until(lambda: (lambda b: b if b and b.get("status") == "COMPLETE" else None)(
        self.batches.get({"batch_id": batch.batch_id})), timeout=timeout, what="batch %s COMPLETE" % batch.batch_id)
```

`wait_until` (in `cloudtest/wait.py`, shared with the AWS lab) polls with backoff, returns the value it found, and on timeout raises with what it waited for and the last value it saw. Returning the value matters: the test asserts on the same record the wait found, so there is no race between "it's done" and "read it again".

## Settle once, share the answer

Several tests look at the same poison file. If each waited on its own and the file was stuck, a broken run would wait N times. `lab.settle(batch)` waits **once per file** until the batch is `COMPLETE` or the file's event is in the dead-letter queue, caches `"complete"`, `"dlq"` or `"timeout"`, and every later test gets the cached answer at once.

## Reading queues the tests own

Service Bus has two receive modes. Peek-lock hides a message until it is completed or abandoned; receive-and-delete removes it. The function uses peek-lock (so failures are retried). The **tests** read the queues they own (rejects, dead-letter, the test subscription) with receive-and-delete, keep every message in a `MessageCollector`, and filter that list. Two tests can then look at the same message without "stealing" it from each other.

## A test-owned subscription

To check what the topic published, the test is one more subscriber, the way a downstream team would be: subscription `lab-tests` on topic `load-complete`. On Azure a test would create it at session start with `ServiceBusAdministrationClient`. The emulator's management API is only supported from .NET, so locally the subscription is declared in the emulator configuration. Either way the production design does not change for the test.

## Event shapes are cloud-specific

The same fact, "file X arrived", looks like this on Azure:

```json
{"eventType": "Microsoft.Storage.BlobCreated",
 "subject": "/blobServices/default/containers/inbound/blobs/ab12cd-e2e.csv",
 "data": {"api": "PutBlob", "eTag": "0x8DD...", "contentLength": 1802, "url": "https://.../inbound/ab12cd-e2e.csv"}}
```

and the validator gets the container and blob name from `subject` (`claims_azure/validator.py`, `blob_from_event`). Tests that build an event (the duplicate-event tests) use the same shape (`blob_created_event` in `azure_tests/conftest.py`).

## Upload order matters

`fault_batches` (the poison, transient and timeout files) is a session fixture that runs first, so those files are retried while the other tests run. The main batch (`loaded`, 20 valid and 6 invalid rows, one per reject reason) is uploaded right after.

## Exercise

Make `wait_complete` use a 1-second timeout and run `pytest azure_tests/test_02_e2e_load.py --no-deploy`. Read the failure message. What does it tell you that a bare `assert record is not None` would not?

<details><summary>Answer</summary>

It names what it waited for (`batch <id> COMPLETE`), how long, and the last value it saw (for example `None`, or a record still `IN_PROGRESS`). That separates "the event never arrived" from "processing is still running" from "it finished with a different status".

</details>

**Next:** [04 · Data checks in Cosmos DB and the API](04-data-checks-cosmos-and-api.md)
