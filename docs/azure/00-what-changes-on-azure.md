# 00 · What changes on Azure, and what doesn't

> **Goal:** know which parts of the AWS lab carried over to Azure unchanged, which had to be rewritten, and why. By the end you can explain "how portable is a cloud test suite?" with real examples instead of a slogan.

This manual is the Azure companion to the AWS guide in the same repository. The application is the same healthcare claims intake, with the same synthetic data and the same ten kinds of planted bugs. It is built from Azure managed services, deployed to **local emulators** in Docker, and tested with a second pytest suite in `azure_tests/`.

## The same system, two clouds

| Job in the design | AWS lab | Azure lab |
|---|---|---|
| A client drops a claims file | S3 bucket | Blob Storage container `inbound` |
| "A file arrived" event | S3 event notification | Event Grid `BlobCreated` event |
| Buffer and retry | SQS queue, `maxReceiveCount` 3 | Service Bus queue, `MaxDeliveryCount` 3 |
| Park files that keep failing | SQS dead-letter queue | the queue's `$DeadLetterQueue` sub-queue |
| Validate rows | Lambda (Python 3.12) | Azure Functions (Python 3.12) |
| Store valid claims | DynamoDB | Cosmos DB (NoSQL API) |
| Invalid rows | SQS rejects queue | Service Bus rejects queue |
| "Load complete" announcement | SNS topic | Service Bus topic |
| Nightly summary | EventBridge schedule | Timer trigger (NCRONTAB) |
| Claims API | API Gateway + Lambda | HTTP-triggered function |
| API key | Secrets Manager | Key Vault (Key Vault reference) |
| Permissions | IAM role per function | managed identity + RBAC role assignments |
| Logs | CloudWatch Logs | Application Insights / Log Analytics |
| Infrastructure as code | CloudFormation | Bicep |
| Local stand-in | LocalStack (one container) | Azurite, Service Bus emulator, Cosmos DB emulator, the real Functions host, and a small Event Grid stand-in |

## What carried over unchanged

- **The business rules.** `app/claims_app/validation.py` is copied into the Azure function as is. No cloud calls, so it doesn't care.
- **The test data and the oracle.** `data/generate_claims.py` makes the same seeded rows and the same "expected" answer. Tests compare the cloud's result with the generator's answer, never with the code under test.
- **The waits.** `cloudtest/wait.py` (`wait_until`) and the "settle once per file" pattern work the same.
- **The assertions.** Counts match the file; every valid claim is stored with exact values; invalid ones are not; one load-complete message per file; a duplicate event changes nothing; a poison file is tried exactly three times and parked; no PHI in logs. Read `tests/test_02_e2e_load.py` and `azure_tests/test_02_e2e_load.py` side by side: the checks are the same lines.
- **The reports.** HTML, Allure, per-file summary and the "cloud context" attached to every failed test (`cloudtest/reporting.py`) work unchanged.

## What had to be rewritten

1. **The adapters** (`cloudtest/azure/`). Four port classes, as planned: `BlobStore`, `ServiceBusQueue`, `CosmosTable` and a log search. That part went as designed.
2. **The shape of events and messages.** An S3 event and an Event Grid event carry the same fact in different JSON. An SNS message wrapped in an SQS envelope and a Service Bus message with `subject` and application properties are different too. Every test that looks *inside* a message changed a little.
3. **Wiring and settings tests.** "Is the queue's redrive policy right?" becomes "is `MaxDeliveryCount` right and does the lock outlast the attempt?". These tests are specific to each cloud by nature.
4. **IAM became RBAC.** AWS policies list actions; Azure assigns built-in roles at a scope. The question is the same (least privilege), but the checks are completely different (chapter 08).
5. **Three real behaviour differences** that changed the code, not just the tests:
   - An Azure blob's **ETag changes on every write**, even with identical bytes. S3's ETag is the content's MD5. The idempotency guard had to key on a content hash (chapter 06).
   - When a function fails, Service Bus redelivers **immediately**. SQS waits for the visibility timeout. Retries take seconds, not minutes (chapter 06).
   - Cosmos DB has **no cross-partition batch write**, and JSON numbers are doubles, so money is stored as a decimal string (chapter 04).

So the honest answer to "how portable is the suite?" is: the *test design* is fully portable, most *assertions* are portable, and the *adapters, event shapes and configuration checks* are per cloud. Plan for that, and keep tests talking to small interfaces so the per-cloud part stays small.

## What is real here and what is a stand-in

| Piece | Real or stand-in |
|---|---|
| Azure Functions host | **Real** (Microsoft's image, pinned to host 4.1055.300) |
| Blob Storage | Azurite emulator (Microsoft) |
| Service Bus | Service Bus emulator (Microsoft). Dead-lettering and delivery counts behave as on Azure in these tests |
| Cosmos DB | Cosmos DB emulator, Linux "vnext" image (Microsoft, preview) |
| Event Grid | **Stand-in**: a 60-line script (`infra/azure/eventgrid_shim/shim.py`) that polls the container and sends the same event. There is no Event Grid emulator |
| Key Vault | **Not emulated**. The template uses a Key Vault reference; locally the key is passed in directly |
| Application Insights | **Not emulated**. Logs are read from the Functions host's console; the KQL adapter is written but not run |
| RBAC | **Not enforced** by any emulator. Checked statically in the compiled template |

Nothing in this manual was run on a real Azure subscription. Chapter 10 is the plan for that.

## Try it

```
python -m pytest azure_tests -m offline     # no Docker needed: throttling and static template checks
python -m pytest azure_tests                # deploys to the emulators, then every test
```

**Next:** [01 · Local setup](01-local-setup-emulators.md)
