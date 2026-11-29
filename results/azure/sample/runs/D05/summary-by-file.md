## Run D05: results by test file

**68 tests: 63 passed, 5 failed, 0 skipped** (130 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_01_deployment` | 6 | 6 | 0 | 0 | 51 s |
| `test_02_e2e_load` | 6 | 6 | 0 | 0 | 4 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 0 s |
| `test_04_rejects_and_topic` | 6 | 6 | 0 | 0 | 16 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 1 s |
| `test_06_idempotency` | 3 | 3 | 0 | 0 | 28 s |
| `test_07_poison_and_dead_letter` ❌ | 5 | 4 | 1 | 0 | 13 s |
| `test_08_retry_and_timeout` ❌ | 6 | 2 | 4 | 0 | 6 s |
| `test_09_throttling` | 5 | 5 | 0 | 0 | 0 s |
| `test_10_secrets` | 6 | 6 | 0 | 0 | 0 s |
| `test_11_phi_in_logs` | 4 | 4 | 0 | 0 | 3 s |
| `test_12_rbac_least_privilege` | 6 | 6 | 0 | 0 | 0 s |
| `test_13_nightly_summary` | 3 | 3 | 0 | 0 | 8 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_07_poison_and_dead_letter::test_poison_file_was_tried_exactly_the_agreed_number_of_times` | assert [1] == [1, 2, 3] |
| `test_08_retry_and_timeout::test_transient_failure_is_retried_and_the_file_loads` | AssertionError: a file that fails once must not end up in the dead-letter queue |
| `test_08_retry_and_timeout::test_a_slow_file_that_loaded_was_not_also_dead_lettered` | AssertionError: the file loaded, but its message was also dead-lettered (the lock expired mid-attempt) |
| `test_08_retry_and_timeout::test_max_delivery_count_matches_the_agreed_retry_policy` | AssertionError: deployed intake queue (emulator config) |
| `test_08_retry_and_timeout::test_the_message_lock_outlives_a_running_attempt` | AssertionError: lock 30 s, function timeout 60 s, auto-renewal 0 s: a slow attempt loses its lock |
