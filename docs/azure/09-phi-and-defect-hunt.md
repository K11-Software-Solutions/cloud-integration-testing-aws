# 09 · PHI in logs and the defect hunt

> **Goal:** check that no protected health information leaks into logs or messages, then find ten planted Azure defects from test failures alone.

## PHI in logs

The rule and the method are the same as in the AWS lab, because they don't depend on the cloud:

- **Know your values.** The tests generated every member name and date of birth they uploaded, so they can search every log line for those exact values (`azure_tests/test_11_phi_in_logs.py`).
- **Exercise the risky path.** The leak in this lab is in the "claim rejected" log line, which only runs for invalid rows. A test batch with only valid rows would never find it, so the main batch has six invalid rows, one per reject reason.
- **Check the messages too.** The rejects queue and the load-complete topic must carry ids and reasons, never the row.
- **On Azure**, the same search runs over Application Insights. Remember that logs often have wider access and longer retention than the database, and that Application Insights data can be exported to other stores. Keeping PHI out at the source is the only control that covers every copy.

## The ten Azure defects

Same ids and ideas as the AWS lab, each written the way it would really look on Azure (`infra/azure/defects.py`):

| Id | Defect | Where it lives |
|---|---|---|
| D01 | Non-idempotent handler: guard skipped, counters added | function code |
| D02 | Errors swallowed: the function returns normally, so the host completes the message and nothing is ever dead-lettered or retried | function code |
| D03 | The whole rejected row (with PHI) is logged | function code |
| D04 | Contributor on the whole resource group for the function app's identity | Bicep parameter |
| D05 | `MaxDeliveryCount` 1, function timeout 60 s, lock auto-renewal off while the lock is 30 s | Service Bus and host settings |
| D06 | The API key is a literal app setting instead of a Key Vault reference | Bicep parameter |
| D07 | Cosmos DB throttle retries cut to 1 and throttled claims skipped | function code |
| D08 | Rejected rows counted as loaded | function code |
| D09 | The API returns every stored field, PHI included | function code |
| D10 | Correlation id dropped from every log line | function code |

D02 is the one that differs most from AWS. On AWS, the planted bug was a missing dead-letter queue. On Service Bus every queue has a dead-letter sub-queue, so that bug can't exist in the same form. The realistic Azure equivalent is code that catches every exception "to keep the function green": the host then completes the message and the file disappears without a trace.

## How to hunt

```
python -m pytest azure_tests --defects D02      # one defect on
python -m pytest azure_tests --mode defects     # all ten on
```

Read the failure messages and the Cloud context in the HTML report before you read the defect catalogue. For each failure, write down: which promise was broken, which hop broke it, and what you would change.

## Lab results

These are lab results on the emulators (`results/azure/sample/`), with each defect switched on **alone** on a fresh deployment:

| Defect | What it is | Tests failed (of 68) | Test files |
|---|---|---|---|
| D01 | Non-idempotent handler | 3 | `06_idempotency`, `13_nightly_summary` |
| D02 | Errors swallowed, nothing dead-lettered | 5 | `07_poison_and_dead_letter`, `08_retry_and_timeout` |
| D03 | PHI written to logs | 2 | `11_phi_in_logs` |
| D04 | Over-broad RBAC role | 3 | `12_rbac_least_privilege` |
| D05 | Wrong retry and lock settings | 5 | `07_poison_and_dead_letter`, `08_retry_and_timeout` |
| D06 | Hard-coded secret | 2 | `10_secrets` |
| D07 | Unhandled throttling | 4 | `09_throttling` |
| D08 | Wrong load-complete counts | 5 | `02_e2e_load`, `03_api`, `04_rejects_and_topic`, `13_nightly_summary` |
| D09 | API returns PHI | 1 | `03_api` |
| D10 | Correlation id missing from logs | 9 | `05_logs_and_tracing`, `06_idempotency`, `07_poison_and_dead_letter`, `08_retry_and_timeout`, `11_phi_in_logs` |

![Azure defect matrix](../images/defect_matrix_azure.png)

Every defect was caught by at least one test. Things worth noticing:

- **D01** leaves the claims container looking perfect; only the side effects (a second load-complete message, rejects queued again, doubled counts) and the nightly reconciliation show it.
- **D02** is caught only by tests that make a file fail on purpose. With nothing failing, swallowing errors looks exactly like working code.
- **D04** is caught only by the static RBAC checks, because no emulator enforces RBAC. **D06** is caught by the template check (no Key Vault reference) and by the check that the key in use is written in the repository. On a subscription you would add the enforcement tests from chapter 10.
- **D05** is caught by five tests. One of them, `test_a_slow_file_that_loaded_was_not_also_dead_lettered`, was added after an earlier run showed the slow file loading *and* being dead-lettered while every behaviour test passed (chapter 07).
- **D07** is caught only offline. The emulator does not throttle, so a client that gives up on HTTP 429 works fine locally. That is exactly why the throttling tests exist.
- **D09** is caught by one test. One is enough when it checks the right thing: the API returns only an allow list of fields.
- **D10** fails the most tests (9), mostly outside the logging file: every test that finds a file's log lines by correlation id loses its evidence. Without a correlation id you lose the ability to verify, not only to debug.

**Next:** [10 · What only a real Azure subscription can tell you](10-real-azure-not-run.md)
