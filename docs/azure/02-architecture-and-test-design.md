# 02 · Architecture and test design

> **Goal:** read the Azure design as a tester: where data flows, where it can go wrong, and which test checks each risk.

![Architecture](../images/architecture_azure.png)

## The flow

1. A client uploads `<batch>.csv` to the `inbound` container, with blob metadata `correlation_id`.
2. Event Grid sends a `BlobCreated` event to the Service Bus queue `intake`.
3. The `validator` function (Service Bus trigger) receives it in **peek-lock** mode. It reads the blob, claims the batch in Cosmos DB (the idempotency guard), validates every row, writes valid claims to the `claims` container, sends each invalid row to the `rejects` queue, publishes one message to the `load-complete` topic and marks the batch `COMPLETE`.
4. If the function returns normally, the host **completes** the message. If it raises, the host **abandons** it and Service Bus delivers it again. After `MaxDeliveryCount` (3) deliveries, Service Bus moves it to the queue's dead-letter sub-queue with reason `MaxDeliveryCountExceeded`.
5. A timer trigger runs `summary` at 06:00 UTC; it writes `summaries/<date>.json` to the `reports` container. A key-protected HTTP route runs the same code for a given date.
6. `claims_api` (HTTP trigger) serves `GET /api/claims/{id}` and `GET /api/batches/{id}`, checking an `x-api-key` header against a key that comes from Key Vault.

## Code layout

| Path | What it is |
|---|---|
| `app/azure_functions/function_app.py` | The four functions (Python v2 programming model: decorators, no function.json files) |
| `app/azure_functions/claims_azure/` | The logic: `validator.py`, `api.py`, `summary.py`, `writer.py`, `common.py` |
| `app/claims_app/validation.py` | Business rules, shared with the AWS version |
| `infra/azure/main.bicep` | Everything for a real subscription (compiled in CI, never deployed here) |
| `infra/azure/main.json` | The compiled ARM template the static tests read |
| `infra/azure/deploy_local.py` | "Deploy" to the emulators |
| `infra/azure/defects.py` | The planted defects and the parameters they change |
| `cloudtest/azure/` | The adapters the tests use |
| `azure_tests/` | 68 tests, one file per risk, numbered like `tests/` |

## Risks and the tests that cover them

| Risk | Test file |
|---|---|
| Something is not wired (trigger, event filter, partition key) | `test_01_deployment.py` |
| Data lost, changed or rounded on the way to Cosmos DB | `test_02_e2e_load.py` |
| API returns wrong data, PHI, or works without a key | `test_03_api.py` |
| Invalid rows not reported, or reported with PHI; wrong or duplicate load-complete message | `test_04_rejects_and_topic.py` |
| A failure can't be traced from the logs | `test_05_logs_and_tracing.py` |
| A duplicate event or re-upload loads twice; a real correction is blocked | `test_06_idempotency.py` |
| A broken file loops forever, vanishes, or leaves partial data | `test_07_poison_and_dead_letter.py` |
| A transient failure or timeout loses a good file; settings that don't fit together | `test_08_retry_and_timeout.py` |
| Throttling (HTTP 429) silently loses claims | `test_09_throttling.py` (offline) |
| A secret in code, settings or logs; keys instead of managed identity | `test_10_secrets.py` |
| PHI in logs or messages | `test_11_phi_in_logs.py` |
| Over-broad permissions | `test_12_rbac_least_privilege.py` (static) |
| The nightly summary disagrees with the data | `test_13_nightly_summary.py` |

## How a test talks to the system

Tests use a `lab` object (`azure_tests/conftest.py`) with the same verbs as the AWS lab: `upload`, `wait_complete`, `settle`, `api_get`, `log_lines`, `rejects_for`, `dlq_for`, and `topic_for` (the AWS lab calls it `sns_for`). Behind them are the port classes from `cloudtest/azure/`. A test reads like the requirement:

```python
def test_exactly_one_load_complete_message_per_batch(lab, loaded):
    msgs = wait_until(lambda: lab.topic_for(loaded), timeout=30, what="load-complete message on the topic")
    assert len(msgs) == 1
```

## Static checks versus behaviour checks

Some things can be checked against the running emulators (data, messages, retries, logs). Others can only be checked in the template, because no emulator implements them: Event Grid filters, RBAC, Key Vault references, Log Analytics retention, local-auth switches. Each static test says so in its docstring. Don't let a static check pass for a behaviour check: "the template grants only data-plane roles" is not "Azure denied the call".

**Next:** [03 · Event-driven end-to-end tests and waits](03-event-driven-e2e-and-waits.md)
