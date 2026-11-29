# 06 · Retries, dead-lettering and idempotency

> **Goal:** test what happens when processing fails, when it fails forever, and when the same event arrives twice, on Service Bus and Azure Functions.

## How a Service Bus trigger retries

1. The host receives the message in peek-lock mode. Service Bus increments its **delivery count** (1 on the first delivery).
2. The function runs. Returns normally: the host **completes** the message. Raises: the host **abandons** it.
3. An abandoned message is available again **at once**. (On SQS a failed message waits for the visibility timeout, 30 s in the AWS lab. Here the three attempts of a poison file take a few seconds.)
4. When the delivery count would pass `MaxDeliveryCount`, Service Bus moves the message to the queue's **dead-letter sub-queue** (`intake/$DeadLetterQueue`) with `DeadLetterReason = MaxDeliveryCountExceeded`.

The function logs `attempt` from the trigger's delivery count. The poison test reads those log lines and expects exactly `[1, 2, 3]`.

## Poison files

`azure_tests/test_07_poison_and_dead_letter.py` uploads two files that can never load (bytes that are not UTF-8, and a CSV missing required columns) and checks:

- the event ends up in the dead-letter queue, once;
- the dead-letter reason is `MaxDeliveryCountExceeded` (not, say, a TTL expiry);
- it was tried exactly the agreed number of times;
- the missing-columns file failed for the right reason (the log names the missing columns);
- nothing was left behind: no `COMPLETE` batch, no claims, no load-complete message.

The dead-letter queue keeps the original message, so after a fix someone can resubmit it. On Azure, also put an alert on the dead-letter message count (an Azure Monitor metric alert); that can only be tested on a real subscription.

## Transient failures and timeouts

`test_08_retry_and_timeout.py` uses lab-only fault injection: blob metadata `chaos=fail-first-attempt` makes the first attempt raise; `chaos=timeout-first-attempt` makes it sleep past `functionTimeout` (10 s). It is honoured only when the app setting `ALLOW_CHAOS` is `true`, which `deploy_local.py` sets and `main.bicep` never does (a static test checks the template says `false`).

The checks: the file still loads, attempt 1 failed and attempt 2 loaded, and a timed-out attempt does not cause a double load.

## The idempotency guard

At-least-once delivery means the same event can arrive twice: Event Grid retries, a function times out after doing its work, or a client uploads the same file again. The guard (`_claim_batch` in `claims_azure/validator.py`) is a conditional write on the batch record in Cosmos DB:

| State of the batch record | What a new delivery does |
|---|---|
| none | create it `IN_PROGRESS` (409 Conflict if another attempt just did → skip) |
| `COMPLETE`, same content fingerprint | skip ("duplicate event") |
| `COMPLETE`, different fingerprint | a genuine correction: take it over and reload |
| `IN_PROGRESS`, live lease held by a **different** message | skip |
| `IN_PROGRESS`, lease expired, or held by **this same** message | take it over (replace with an `If-Match` on the record's `_etag`; 412 means another attempt won) |

Two details are Azure-specific and worth explaining in an interview:

**The ETag trap.** Azure gives a blob a new ETag on **every write, even with identical bytes**. S3's ETag is the MD5 of the content, so the AWS lab keys the guard on it. Copying that design to Azure would reload every re-uploaded file. The Azure guard keys on a SHA-256 of the content instead. `test_same_file_uploaded_twice_is_loaded_once_although_the_etag_changed` asserts both halves: the ETag did change, and the file was still loaded once.

**The lease owner.** Because Service Bus redelivers a failed message immediately, the retry of a timed-out attempt arrives while that attempt's 15 s lease is still live. If the guard skipped it as "in progress", the file would be lost. So the lease records the Service Bus message id, and a redelivery of the *same* message may take over its own lease. A duplicate event is a *different* message, so it is still skipped.

## The idempotency tests

`test_06_idempotency.py`:

1. **Duplicate event**: replay the BlobCreated event twice; counts, claims, the topic message and the rejects are unchanged.
2. **Same file uploaded twice**: new ETag, same content, loaded once.
3. **Corrected file**: same name, new content, reloaded with the new values.

Under D01 (guard skipped, counters added) the claims container still looks perfect, because claims are keyed by id. Only the side effects show the bug: a second load-complete message, the rejects queued again, doubled counts. **Test the side effects, not just the table.**

## Exercise

Why does the guard compare a content fingerprint and not the blob's `Content-MD5` property?

<details><summary>Answer</summary>

`Content-MD5` is only set when the uploader sends it or for single-shot uploads where the service computes it; for large block uploads it can be missing. Hashing the bytes the function actually read is always available and is exactly the content that was processed.

</details>

**Next:** [07 · Timeouts, locks and throttling](07-timeouts-locks-throttling.md)
