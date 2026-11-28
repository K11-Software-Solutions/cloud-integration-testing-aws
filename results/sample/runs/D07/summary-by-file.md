## Run D07: results by test file

**88 tests: 83 passed, 5 failed, 0 skipped** (167 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_00_unit_rules` | 11 | 11 | 0 | 0 | 0 s |
| `test_01_deployment` | 6 | 6 | 0 | 0 | 31 s |
| `test_02_e2e_load` | 5 | 5 | 0 | 0 | 16 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 17 s |
| `test_04_rejects_and_sns` | 5 | 5 | 0 | 0 | 5 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 4 s |
| `test_06_idempotency` | 3 | 3 | 0 | 0 | 13 s |
| `test_07_poison_and_dlq` | 5 | 5 | 0 | 0 | 57 s |
| `test_08_retry_and_timeout` | 5 | 5 | 0 | 0 | 3 s |
| `test_09_throttling` ❌ | 6 | 1 | 5 | 0 | 1 s |
| `test_10_secrets` | 6 | 6 | 0 | 0 | 4 s |
| `test_11_phi_in_logs` | 4 | 4 | 0 | 0 | 1 s |
| `test_12_iam_least_privilege` | 18 | 18 | 0 | 0 | 2 s |
| `test_13_nightly_summary` | 2 | 2 | 0 | 0 | 12 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_09_throttling::test_unprocessed_items_are_sent_again` | AssertionError: 1 responses remaining in queue. |
| `test_09_throttling::test_throttling_error_is_retried` | botocore.errorfactory.ProvisionedThroughputExceededException: An error occurred (ProvisionedThroughputExceededException) when calling the BatchWriteItem operati |
| `test_09_throttling::test_writer_fails_loudly_when_throttling_never_stops` | Failed: DID NOT RAISE <class 'claims_app.writer.ThrottledError'> |
| `test_09_throttling::test_backoff_grows_between_retries` | assert (0 == 3) |
| `test_09_throttling::test_sdk_retries_are_switched_on` | AssertionError: assert 1 >= 3 |
