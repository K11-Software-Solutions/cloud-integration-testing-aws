# 13 · Mapping to Azure and Google Cloud

> **Goal:** explain the same system and the same tests on Azure and on Google Cloud, so the skills transfer and an interviewer on a different cloud hears that you know the equivalents.
>
> **Status:** this chapter is a mapping. **Azure has since been built**: the Azure version of the lab runs on local emulators with its own suite (`azure_tests/`) and its own manual (`docs/azure/`, and the PDF `docs/Cloud_Integration_Testing_Azure_Manual.pdf`). The GCP adapters in `cloudtest/gcp` are still sketches that raise `NotImplementedError`. Nothing in this repository was run on a real Azure or Google Cloud account.

## Services

| Role in this lab | AWS (this lab) | Azure | Google Cloud |
|---|---|---|---|
| Landing zone for files | S3 | Blob Storage | Cloud Storage |
| "File arrived" event | S3 event notification → SQS | Event Grid (Blob Created) → Service Bus queue or Storage queue | Eventarc or Pub/Sub notifications for Cloud Storage |
| Work queue with retries and DLQ | SQS + redrive policy (`maxReceiveCount`) | Service Bus queue (`MaxDeliveryCount`, built-in `$DeadLetterQueue`) | Pub/Sub subscription with a dead-letter topic (`max_delivery_attempts`) |
| Functions | Lambda | Azure Functions | Cloud Run functions (formerly Cloud Functions) |
| Key-value / document store | DynamoDB | Cosmos DB (NoSQL API) or Table storage | Firestore (or Bigtable for very large scale) |
| Fan-out notification | SNS | Event Grid topic or Service Bus topic | Pub/Sub topic |
| Schedule | EventBridge schedule rule (or EventBridge Scheduler) | Functions timer trigger, or Logic Apps | Cloud Scheduler |
| HTTP API | API Gateway + Lambda | API Management + Functions (or Functions HTTP trigger) | API Gateway or Cloud Endpoints + Cloud Run functions |
| Secrets | Secrets Manager | Key Vault | Secret Manager |
| Identity for functions | IAM execution role per function | Managed identity + Azure RBAC role assignments (Entra ID) | Service account per function + IAM roles |
| Logs | CloudWatch Logs (+ Logs Insights) | Azure Monitor Logs / Log Analytics (KQL) | Cloud Logging (Logging query language) |
| Metrics and alarms | CloudWatch metrics and alarms | Azure Monitor metrics and alerts | Cloud Monitoring metrics and alerting policies |
| Traces | X-Ray | Application Insights (distributed tracing) | Cloud Trace |
| Infrastructure as code | CloudFormation (or SAM, CDK, Terraform) | Bicep / ARM (or Terraform) | Terraform (or Deployment Manager, now being retired in favour of Infrastructure Manager) |
| Local emulator | LocalStack | Azurite (Blob, Queue, Table), Cosmos DB emulator, Service Bus emulator, Functions Core Tools | Pub/Sub and Firestore emulators (`gcloud emulators`), Functions Framework; no official Cloud Storage emulator (fake-gcs-server is a community option) |

## The tests, cloud by cloud

| Test in this lab | Azure version | GCP version |
|---|---|---|
| Upload a file, wait for the record (tutorial 03) | Upload a blob; poll Cosmos DB `read_item` | Upload an object; poll Firestore `document.get()` |
| SNS test subscription | Add a test subscription to the Service Bus topic, or an Event Grid subscription to a test queue | Create a test pull subscription on the Pub/Sub topic |
| Logs by correlation id | KQL: `AppTraces \| where Message has "corr-…"` or `customDimensions.correlation_id` | `jsonPayload.correlation_id="corr-…"` in Cloud Logging |
| Poison → DLQ after N tries | Service Bus `MaxDeliveryCount`, read `<queue>/$DeadLetterQueue` | Pub/Sub dead-letter topic, `max_delivery_attempts` (minimum 5) |
| Idempotency on duplicates | Service Bus duplicate detection (by MessageId, in a time window) helps; still make the handler idempotent | Pub/Sub exactly-once delivery (pull subscriptions, one region) helps; still make the handler idempotent |
| Timeout vs. lock | Function timeout vs. Service Bus **lock duration** (renew locks for long work) | Function timeout vs. subscription **ack deadline** |
| Throttling | Cosmos DB HTTP 429 with `x-ms-retry-after-ms`; Functions scale limits | Firestore and Pub/Sub quota errors (`RESOURCE_EXHAUSTED`, HTTP 429) |
| Static least-privilege checks | Check role assignments: no `Owner`/`Contributor` at subscription scope; scope to the resource | No basic roles (`roles/owner`, `roles/editor`); predefined or custom roles on the resource |
| Secrets not in env | App settings should be Key Vault references (`@Microsoft.KeyVault(...)`), not values | Mount from Secret Manager or read at runtime, not plain env vars |
| PHI in logs | Same exact-value search, over Log Analytics | Same exact-value search, over Cloud Logging; Sensitive Data Protection can inspect |

## How the test layer carries over

Because the tests use the five ports from `cloudtest/ports.py`, an Azure run needs four adapter classes. They are now implemented in `cloudtest/azure/__init__.py`:

```python
class BlobStore:            # ObjectStore    -> azure-storage-blob: upload_blob / download_blob
class ServiceBusQueue:      # MessageQueue   -> azure-servicebus: send_messages / receive_messages / complete_message
class CosmosTable:          # KeyValueTable  -> azure-cosmos: read_item / query_items
class LogAnalyticsSearch:   # LogSearch      -> azure-monitor-query: LogsQueryClient.query_workspace (KQL)
```

and the same for GCP (`GcsStore`, `PubSubSubscription`, `FirestoreTable`, `CloudLoggingSearch`). The deployment (Bicep or Terraform) and the function code are new.

What building the Azure version actually showed: the waits, the oracle and most assertions carried over unchanged, but the test files did not carry over untouched. Event and message shapes differ (an Event Grid event is not an S3 event; a Service Bus message is not an SNS envelope), settings tests are per cloud, and IAM checks became RBAC checks. Three behaviour differences even changed the application code: Azure blob ETags change on every write, Service Bus redelivers at once instead of after a visibility timeout, and Cosmos DB has no cross-partition batch write. The Azure manual's chapter 00 has the full list.

Two cloud differences that change test **design**, not just adapters:

- **Log ingestion delay.** Log Analytics and Cloud Logging can take longer than CloudWatch to make a line searchable. Give log waits a longer timeout on those clouds.
- **DLQ semantics.** Pub/Sub's minimum `max_delivery_attempts` is 5, so the agreed retry policy (3 in this lab) would have to change, and with it the test's expected attempt count.

## Self-check

1. What is the Azure equivalent of an SQS visibility timeout, and what is the GCP one?
2. Which part of the lab would you rewrite to run the tests on Azure, and which would you keep?
3. Name the local emulators you would use for Azure.

<details><summary>Answers</summary>

1. Azure Service Bus: the message **lock duration** (peek-lock). Google Pub/Sub: the subscription's **ack deadline**.
2. Rewrite: the adapters (four classes), the infrastructure (Bicep or Terraform) and the function bindings. Keep: the test files, the waits, the data generator and the oracle.
3. Azurite for Blob, Queue and Table storage; the Cosmos DB emulator; the Service Bus emulator; Azure Functions Core Tools to run functions locally.

</details>

**Next:** [14 · Interview Q&A](14-interview-qa.md)
