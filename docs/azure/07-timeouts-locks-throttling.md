# 07 · Timeouts, locks and throttling

> **Goal:** check that the timeout, lock and retry settings fit together, and test throttling without a throttling cloud.

## Three settings that must agree

| Setting | Where | Lab value |
|---|---|---|
| `MaxDeliveryCount` | Service Bus queue | 3 (the agreed retry policy) |
| `LockDuration` | Service Bus queue | 30 s |
| `functionTimeout` | host.json, overridable by the app setting `AzureFunctionsJobHost__functionTimeout` | 10 s |
| `maxAutoLockRenewalDuration` | host.json (`extensions.serviceBus`) | 5 minutes |

The rule: **a message's lock must not expire while an attempt is still running.** If it does, Service Bus delivers the message again and a second attempt runs in parallel with the first. The Functions host renews the lock automatically for up to `maxAutoLockRenewalDuration`, so the safe condition is: lock duration ≥ function timeout, **or** auto-renewal ≥ function timeout.

`test_the_message_lock_outlives_a_running_attempt` checks exactly that, on the deployed queue settings and the deployment parameters. D05 breaks it: function timeout 60 s, auto-renewal switched off, lock 30 s. (It also sets `MaxDeliveryCount` to 1, so one transient failure dead-letters a good file.)

### What D05 actually did, and the test that was missing

The first matrix run showed something worth a whole lesson. With D05 on, the slow file (`timeout-first-attempt`) did this, according to its evidence folder:

```
22:39:53  delivery 1 received, LockedUntilUtc 22:40:23 (30 s lock, no renewal)
22:39:54  attempt 1  chaos: sleeping past the function timeout on purpose   (timeout is now 60 s, so no cancel)
22:40:23  lock expires -> Service Bus counts a failed delivery; MaxDeliveryCount is 1 -> dead-lettered
22:40:34  attempt 1  claims written
22:40:35  attempt 1  load complete
```

So the file **loaded and was dead-lettered**. Every behaviour test passed: the batch was `COMPLETE`, one load-complete message, four claims. Only the static settings test caught D05's lock problem. In production this is nasty: an operator sees a "failed" file in the dead-letter queue, resubmits it, and (with a higher `MaxDeliveryCount`) a lost lock means two attempts run at once.

The fix to the suite was one more behaviour test, `test_a_slow_file_that_loaded_was_not_also_dead_lettered`: a file that settled as loaded must not also be in the dead-letter queue. The lesson is general: **check the end state of every place a message can go**, not just the place it was supposed to go.

Compare with AWS: there, the equivalent rule is "SQS visibility timeout at least six times the Lambda timeout", because Lambda does not extend visibility for you. Same risk, different mechanism. That's why settings tests don't port between clouds.

## Testing the timeout behaviour

`test_timed_out_attempt_is_retried_and_the_file_loads_once`: the first attempt sleeps past the 10 s timeout. The retry finds the lease held by its own message id, takes it over, loads the file, and exactly one load-complete message goes out.

What the host actually did in the lab run (from the Functions host console, in the evidence folder):

```
21:56:03  attempt 1  file received
21:56:03  attempt 1  chaos: sleeping past the function timeout on purpose
21:56:14  Timeout value of 00:00:10 exceeded by function 'Functions.validator' ... Initiating cancellation.
21:56:14  A function timeout has occurred. Restarting worker process executing invocationId '...'
21:56:25  Attempt to restart language worker process(es) completed.
21:56:25  attempt 2  file received
21:56:27  attempt 2  load complete
```

Two things to notice. First, for Python the host does not just cancel the invocation: it **restarts the language worker process**, so every other invocation running in that worker is lost too and will be retried. Second, attempt 1 never logged again: it did not wake up and finish later, because its process was gone. Both are reasons to keep `functionTimeout` well above the normal run time, and to make every step safe to repeat.

## Throttling without a throttling cloud

A busy Cosmos DB account answers HTTP **429** (request rate too large) with a `x-ms-retry-after-ms` header. The emulator doesn't throttle like a real account, so `test_09_throttling.py` runs **offline** with a fake container that raises the same error:

```python
def throttled(retry_after_ms="20"):
    e = CosmosHttpResponseError(status_code=429, message="Request rate is large", response=...)
    e.headers = {"x-ms-retry-after-ms": retry_after_ms}
    return e
```

The tests check that the writer retries and loses nothing, waits as long as Cosmos DB asks, fails loudly when throttling never stops, does not retry other errors, and that the SDK's own throttle retries are switched on.

### A real SDK trap, found while building this

The Cosmos DB Python SDK retries 429s itself. You set how many times with `retry_throttle_total`. In `azure-cosmos` 4.17 the client reads it like this:

```python
retry_options._max_retry_attempt_count = total_throttle_retries or total_retries or retry_options._max_retry_attempt_count
```

So `retry_throttle_total=0` does **not** switch retries off: `0` is falsy and the default (9) wins. If a test relied on "set it to 0 to see the failure", it would quietly test the default instead. The lab's D07 uses `1` for that reason, and `common.cosmos_retry_settings()` has a comment saying so. Read the library source when a setting behaves "impossibly".

## What only a real account can tell you

Real RU limits, hot partitions, how 429 rates change with load, autoscale behaviour, Functions scale-out and cold starts. Chapter 10 outlines how to test them in a sandbox subscription.

**Next:** [08 · RBAC, managed identity and Key Vault](08-rbac-identity-key-vault.md)
