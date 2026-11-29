## Run D07: results by test file

**68 tests: 64 passed, 4 failed, 0 skipped** (122 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_01_deployment` | 6 | 6 | 0 | 0 | 49 s |
| `test_02_e2e_load` | 6 | 6 | 0 | 0 | 4 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 0 s |
| `test_04_rejects_and_topic` | 6 | 6 | 0 | 0 | 16 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 1 s |
| `test_06_idempotency` | 3 | 3 | 0 | 0 | 24 s |
| `test_07_poison_and_dead_letter` | 5 | 5 | 0 | 0 | 12 s |
| `test_08_retry_and_timeout` | 6 | 6 | 0 | 0 | 4 s |
| `test_09_throttling` ❌ | 5 | 1 | 4 | 0 | 0 s |
| `test_10_secrets` | 6 | 6 | 0 | 0 | 0 s |
| `test_11_phi_in_logs` | 4 | 4 | 0 | 0 | 3 s |
| `test_12_rbac_least_privilege` | 6 | 6 | 0 | 0 | 0 s |
| `test_13_nightly_summary` | 3 | 3 | 0 | 0 | 8 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_09_throttling::test_throttled_write_is_retried_and_nothing_is_lost` | AssertionError: throttled claims were dropped |
| `test_09_throttling::test_writer_fails_loudly_when_throttling_never_stops` | Failed: DID NOT RAISE <class 'claims_azure.writer.ThrottledError'> |
| `test_09_throttling::test_writer_waits_as_long_as_cosmos_says` | assert [] == [0.25] |
| `test_09_throttling::test_sdk_throttle_retries_are_switched_on` | assert 1 >= 3 |
