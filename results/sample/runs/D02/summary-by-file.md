## Run D02: results by test file

**88 tests: 83 passed, 5 failed, 0 skipped** (516 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_00_unit_rules` | 11 | 11 | 0 | 0 | 0 s |
| `test_01_deployment` | 6 | 6 | 0 | 0 | 32 s |
| `test_02_e2e_load` | 5 | 5 | 0 | 0 | 16 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 17 s |
| `test_04_rejects_and_sns` | 5 | 5 | 0 | 0 | 6 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 4 s |
| `test_06_idempotency` | 3 | 3 | 0 | 0 | 12 s |
| `test_07_poison_and_dlq` ❌ | 5 | 1 | 4 | 0 | 403 s |
| `test_08_retry_and_timeout` ❌ | 5 | 4 | 1 | 0 | 3 s |
| `test_09_throttling` | 6 | 6 | 0 | 0 | 2 s |
| `test_10_secrets` | 6 | 6 | 0 | 0 | 4 s |
| `test_11_phi_in_logs` | 4 | 4 | 0 | 0 | 1 s |
| `test_12_iam_least_privilege` | 18 | 18 | 0 | 0 | 2 s |
| `test_13_nightly_summary` | 2 | 2 | 0 | 0 | 14 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_07_poison_and_dlq::test_poison_file_lands_in_the_dlq` | AssertionError: poison file did not reach the DLQ within 200 s |
| `test_07_poison_and_dlq::test_poison_file_was_tried_exactly_the_agreed_number_of_times` | AssertionError: assert 'timeout' == 'dlq' |
| `test_07_poison_and_dlq::test_file_missing_required_columns_lands_in_the_dlq` | AssertionError: assert 'timeout' == 'dlq' |
| `test_07_poison_and_dlq::test_intake_queue_has_a_redrive_policy` | AssertionError: intake queue has no dead-letter queue |
| `test_08_retry_and_timeout::test_max_receive_count_matches_the_agreed_retry_policy` | AssertionError: no redrive policy |
