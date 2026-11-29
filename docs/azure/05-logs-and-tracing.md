# 05 · Logs and tracing

> **Goal:** make one search by correlation id show a file's whole journey, and know where Azure Functions logs go locally and on Azure.

## Where the logs go

The functions write one JSON object per log line through Python's `logging` (`claims_azure/common.py`, class `Log`):

```json
{"ts": "2026-11-28T21:40:46.943+00:00", "level": "INFO", "function": "validator", "message": "claims written",
 "correlation_id": "corr-smoke1", "batch_id": "smoke1", "attempt": 1, "loaded": 5}
```

- **On Azure**, the Functions host sends these to Application Insights; in the Log Analytics workspace they are rows in the `AppTraces` table, and you search them with KQL:

  ```
  AppTraces
  | where TimeGenerated > ago(1h)
  | where Message has "corr-smoke1"
  | order by TimeGenerated asc
  ```

  `cloudtest/azure/LogAnalyticsSearch` does exactly that with `azure-monitor-query`. It is written but **not run**: there is no local Application Insights.
- **Locally**, the Functions host prints each line to its console. `ContainerLogSearch` reads `docker logs -t claims-lab-functions`, keeps the lines that start with `{"ts":`, and uses the `function` field as the source. Same interface, so the tests don't change between the two.

One real difference to plan for on Azure: telemetry reaches Log Analytics after an **ingestion delay**, often a minute or more. Every log assertion already uses `wait_until`, so it copes; just give log waits a longer timeout on a real subscription.

## What the tests check

`azure_tests/test_05_logs_and_tracing.py`:

1. One search by the file's correlation id returns "file received", "claims written", "claim rejected" and "load complete".
2. Every validator line for a batch carries the correlation id (this is what D10 breaks).
3. The API echoes the caller's `X-Correlation-Id` and logs it.
4. Every line is JSON with `ts`, `level`, `function` and `message`.
5. In the template: the Log Analytics workspace keeps data 30 days, and Application Insights is workspace-based.

## Correlation id end to end

The client sets blob metadata `correlation_id`. The validator reads it, binds it to every log line, puts it in the rejects and topic message bodies, **and** sets it as the Service Bus message's `correlation_id` property, so subscribers can filter or trace on it without parsing the body (`test_messages_carry_the_correlation_id_as_a_message_property`).

Application Insights also has its own distributed tracing (operation ids across services). The lab's own correlation id is deliberately simpler: it survives every hop, including the queue and the topic, and you can test it.

## Logs in failure reports

When a test fails, the HTML and Allure reports attach a **Cloud context**: for each file the test touched, its batch record and every log line about it since the session started, then any other lines written during the test. Same code as the AWS lab (`cloudtest/reporting.py`), fed by the Azure log adapter.

## Exercise

Switch on D10 only (`pytest azure_tests --defects D10`) and count how many tests fail outside `test_05`. Why do they fail?

<details><summary>Answer</summary>

Tests that find a file's log lines by correlation id (attempt counts in the poison and retry tests, PHI checks that first wait for the batch's logs) can no longer find them, so they fail even though the behaviour they check is fine. That cascade is realistic: without a correlation id you lose the ability to verify, not just to debug. The defect matrix in chapter 09 shows the exact number from the lab run.

</details>

**Next:** [06 · Retries, dead-lettering and idempotency](06-retries-dead-letter-idempotency.md)
