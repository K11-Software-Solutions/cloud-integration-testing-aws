# 12 · Interview Q&A for Azure

> **Goal:** answer Azure cloud-testing questions clearly, with examples from this lab, and describe the lab honestly.
>
> **How to describe this lab honestly:** it is a **lab** that you built and ran on local emulators. Say "on the Azure emulators", not "on Azure". Don't quote its timings as Azure numbers. Being exact about what an emulator proves is a senior skill.

## "Have you tested on Azure?"

Adapt the first sentence to your real history; the rest is accurate for this repository.

> "*[Your real Azure experience, if any.]* To practise, I took my AWS claims-intake lab and built the Azure version: Blob Storage, an Event Grid BlobCreated event into a Service Bus queue, a Python Azure Function that validates rows into Cosmos DB, rejects to another queue, a load-complete message on a Service Bus topic, a timer trigger for a nightly summary and an HTTP-triggered API with its key behind a Key Vault reference. The infrastructure is one Bicep file with a managed identity and only data-plane RBAC roles.
>
> It runs locally on Microsoft's emulators: Azurite, the Service Bus emulator, the Cosmos DB emulator and the real Functions host in Docker. Event Grid has no emulator, so a small stand-in sends the same event. The pytest suite has 68 tests and covers the end-to-end data, the API, the topic through a test subscription, logs by correlation id, idempotency, poison files dead-lettered after three deliveries, retries and timeouts, throttling offline, secrets, PHI in logs and RBAC as static checks. Every one of ten planted defects is caught.
>
> The most useful thing I learned was what didn't port: Azure blob ETags change on every write, so my S3-style idempotency guard would have reloaded re-uploaded files; Service Bus retries immediately instead of after a visibility timeout; and RBAC checks are nothing like IAM policy checks. I haven't deployed it to a subscription; I have a written plan for RBAC enforcement, Key Vault, Event Grid, alerts and load tests there."

## Concepts

**1. Peek-lock versus receive-and-delete?**
Peek-lock locks the message for `LockDuration`; the receiver completes it (gone), abandons it (available again, delivery count +1), dead-letters it, or lets the lock expire. Receive-and-delete removes it on receipt: lose the process, lose the message. Functions triggers use peek-lock. My tests use receive-and-delete only on queues the tests own.

**2. How does dead-lettering work on Service Bus?**
Every queue and subscription has a `$DeadLetterQueue` sub-queue. A message goes there when its delivery count exceeds `MaxDeliveryCount` (reason `MaxDeliveryCountExceeded`), when its TTL expires with dead-lettering on expiry enabled, or when code dead-letters it explicitly. I test the reason, the attempt count and that nothing partial was left.

**3. How is a Functions retry on Service Bus different from Lambda on SQS?**
SQS waits for the visibility timeout before a retry; Service Bus makes an abandoned message available at once, so retries are seconds apart. And the Functions host renews the message lock, so the rule is "lock duration or auto-renewal must cover the function timeout", where on AWS it is "visibility timeout at least six times the function timeout".

**4. What breaks if you copy an S3 idempotency design to Azure?**
S3's ETag is the content MD5; Azure's ETag changes on every write. A guard keyed on the ETag reloads a file uploaded twice with the same bytes. Key on a content hash.

**5. How do you test least privilege on Azure?**
Statically: only data-plane built-in roles from an allow list, each assignment scoped to one resource, no Owner/Contributor/User Access Administrator, local keys off. Enforcement only in a subscription: act outside the grants and expect 403. The emulators accept their development keys and don't enforce RBAC, so I don't claim enforcement from them.

**6. How do secrets reach a function app safely?**
Key Vault reference in the app setting, resolved by the platform with the app's managed identity. People who list app settings see the reference. Everything else uses managed identity, so there is no connection string to leak.

**7. How do you search logs for one file?**
Structured JSON log lines with a correlation id, which on Azure land in Application Insights (AppTraces). KQL: `AppTraces | where Message has "<id>"`. Allow for ingestion delay: wait with a timeout, never assert immediately.

**8. Why store money as a string in Cosmos DB?**
Cosmos stores JSON, and JSON numbers are doubles. Rounding money is a data defect. Store a decimal string and sum with a decimal type.

**9. What do the Azure emulators not tell you?**
RBAC enforcement, Key Vault, Event Grid, Application Insights and alerts, real RU throttling, cold starts and scale-out. Also: emulator and SDK versions matter. An old Functions image couldn't connect to the Service Bus emulator at all, because its client predated the emulator's connection-string option.

**10. How would you test throttling on Cosmos DB?**
Offline: a fake container raising 429 with `x-ms-retry-after-ms`, checking the writer waits as told, retries, never drops data and fails loudly in the end. On a subscription: load test and watch normalized RU consumption and 429 counts. And read the SDK: in azure-cosmos 4.17, `retry_throttle_total=0` silently means the default.

## Scenarios

**11. A file uploaded this morning never loaded. Where do you look?**
Batch record in Cosmos by batch id. None: did Event Grid fire (subscription metrics, filters: container, `.csv` suffix), is the message in the intake queue or its dead-letter sub-queue (dead-letter reason, delivery count)? Then logs by correlation id in AppTraces. After the fix, resubmit from the dead-letter queue and add the alert that would have caught it.

**12. Downstream received the same load-complete message twice.**
At-least-once delivery without a working idempotency guard, or a guard keyed on the ETag and a re-upload. Check the logs for two "load complete" lines with the same batch id and different message ids. Fix the guard; make subscribers de-duplicate by batch id.

**13. A slow file was processed twice in parallel.**
The lock expired during the attempt: auto lock renewal off or shorter than the function timeout. Service Bus delivered it again while the first attempt was running. Check host.json and the queue's lock duration together.

**14. How do you run this in CI?**
Offline and static first (including `bicep build` and a check that the compiled template is current), then the emulators on the runner with docker compose and the full suite, then a job that switches on the planted defects and must fail. A real-Azure stage uses OIDC, a fresh resource group per run, and deletes it in `if: always()`.

## Quick definitions

| Term | One-line answer |
|---|---|
| Delivery count | How many times Service Bus has delivered a message (1 on the first delivery) |
| Lock duration | How long a peek-locked message stays hidden before it can be delivered again |
| `$DeadLetterQueue` | The dead-letter sub-queue every queue and subscription has |
| Managed identity | An identity Azure gives a resource, so its code needs no credentials |
| Data plane vs control plane | Reading/writing data (Blob Data Reader) vs managing resources (Contributor) |
| Key Vault reference | `@Microsoft.KeyVault(SecretUri=...)` in an app setting, resolved by the platform |
| RU | Request unit: Cosmos DB's measure of throughput |
| NCRONTAB | The six-field cron format of timer triggers: second minute hour day month weekday |

**Back to:** [README](../../README.md)
