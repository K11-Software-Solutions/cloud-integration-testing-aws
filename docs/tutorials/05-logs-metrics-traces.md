# 05 · Logs, metrics and traces for troubleshooting

> **Goal:** make one search answer "what happened to this file?", test that the logs are good enough to troubleshoot with, and know what metrics and traces add on real AWS.

## Structured logs with a correlation id

Every log line the functions write is one JSON object (`app/claims_app/common.py`):

```json
{"ts": "2026-11-28T15:23:44.120+00:00", "level": "INFO", "function": "validator",
 "message": "load complete", "correlation_id": "corr-8c1d…", "batch_id": "a3f9c1-e2e",
 "attempt": 1, "received": 26, "loaded": 20, "rejected": 6}
```

- The **correlation id** comes from the uploader (S3 object metadata `correlation-id`); if it is missing, the validator makes one. It is copied into every log line, every reject message and the SNS message.
- The API takes the caller's `X-Correlation-Id` header (or API Gateway's request id), logs it, and returns it in the response.
- JSON means CloudWatch Logs Insights can filter on fields: `filter correlation_id = "corr-8c1d…"`.

## Tests on the logs themselves (`tests/test_05_logs_and_tracing.py`)

| Test | Why it matters in an incident |
|---|---|
| `one_search_by_correlation_id_shows_the_whole_journey` | One search shows `file received` → `claims written` → `claim rejected` → `load complete` |
| `every_validator_log_line_for_a_batch_has_the_correlation_id` | A line without the id is invisible to that search (planted defect D10) |
| `api_logs_the_callers_correlation_id` | A support ticket's request id leads straight to the API log line |
| `log_lines_are_json_with_level_and_function` | Logs Insights queries and metric filters depend on the fields |
| `log_groups_keep_logs_30_days_in_the_template` | Without a retention setting, CloudWatch keeps logs forever (cost, and PHI risk) |

The last test reads the **template**, because LocalStack 4.14 accepted `RetentionInDays` but returned no retention when we read the log groups back. That is an example of a check you would run against the deployed resource on real AWS.

## A troubleshooting walk-through

A client says: "we sent `inbound/acme-0412.csv` this morning and nothing loaded".

1. **Batch record:** `GET /batches/acme-0412` (or `GetItem` on `claims-lab-batches`). No item at all? The validator never got far: go to step 2. `IN_PROGRESS`? It started and did not finish: step 3.
2. **Did the event arrive?** S3 object exists? Notification filter (`inbound/`, `.csv`) matches the key? Messages on the intake queue or the **DLQ**?
3. **Logs by correlation id or batch id:**
   ```
   fields @timestamp, level, message, attempt, error
   | filter batch_id = "acme-0412"
   | sort @timestamp asc
   ```
   Three `file failed` lines with `attempt` 1, 2, 3 and `error: file is not UTF-8 text` = a poison file now in the DLQ. Tell the client the file is corrupt; after a fix, re-drive it from the DLQ.
4. **Runtime lines:** on AWS, the Lambda runtime writes a line ending in `Task timed out after 5.00 seconds` when a function runs out of time, and the `REPORT` line shows the duration. (LocalStack 4.14 did **not** write the "Task timed out" line in the lab runs: the timed-out attempt simply has a `file received` line and nothing after it. That is why the lab's timeout test checks the retry outcome, not that line.)

The lab's poison test checks exactly this trail: `test_poison_file_was_tried_exactly_the_agreed_number_of_times` reads the `attempt` field of the `file failed` lines.

## Metrics and traces: what real AWS adds (not run here)

LocalStack 4.14 community has no X-Ray, and the lab does not use CloudWatch metrics or alarms. On real AWS these are the signals to test and to alarm on:

| Signal | Source | Alarm when |
|---|---|---|
| `ApproximateNumberOfMessagesVisible` on the DLQ | SQS metric | > 0: something failed three times |
| `ApproximateAgeOfOldestMessage` on the intake queue | SQS metric | Above a few minutes: the consumer is stuck or throttled |
| `Errors`, `Throttles`, `Duration` (p99 vs timeout) | Lambda metrics | Errors > 0; duration near the timeout |
| `ThrottledRequests` / `WriteThrottleEvents` | DynamoDB metrics | > 0 |
| `5XXError`, `Latency` | API Gateway metrics | Above the agreed level |
| Custom `ClaimsRejected` | Metric filter or Embedded Metric Format on the JSON logs | A jump against the usual rate |
| X-Ray service map and traces | Lambda active tracing, API Gateway tracing | Find which hop is slow or failing |

Testing these on real AWS means: deploy, cause the condition (send a poison file, inject latency), and assert that the alarm goes to `ALARM` and the notification arrives. Tutorial 11 has the outline.

## Hands-on

```powershell
python -m pytest --defects D10 tests/test_05_logs_and_tracing.py
```

Read which tests fail and why. Then search a log group yourself:

```powershell
python -c "import boto3; [print(e['message'][:150]) for e in boto3.client('logs').filter_log_events(logGroupName='/aws/lambda/claims-lab-validator', limit=20)['events']]"
```

## Self-check

1. Why does every log line carry the correlation id instead of only the first one?
2. Why is a missing retention setting a privacy risk, not only a cost?
3. Which metric tells you a file has failed three times?

<details><summary>Answers</summary>

1. Searches match lines, not invocations. A line without the id is not found, and it is usually the important error line.
2. Logs that are kept forever keep any PHI that leaked into them forever, and more people can read logs than the claims table.
3. The DLQ's `ApproximateNumberOfMessagesVisible` going above zero.

</details>

**Next:** [06 · Retries, dead-letter queues and idempotency](06-retries-dlq-idempotency.md)
