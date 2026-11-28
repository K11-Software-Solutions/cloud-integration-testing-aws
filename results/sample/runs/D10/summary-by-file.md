## Run D10: results by test file

**88 tests: 78 passed, 10 failed, 0 skipped** (354 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_00_unit_rules` | 11 | 11 | 0 | 0 | 0 s |
| `test_01_deployment` | 6 | 6 | 0 | 0 | 32 s |
| `test_02_e2e_load` | 5 | 5 | 0 | 0 | 16 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 17 s |
| `test_04_rejects_and_sns` | 5 | 5 | 0 | 0 | 5 s |
| `test_05_logs_and_tracing` ❌ | 5 | 2 | 3 | 0 | 77 s |
| `test_06_idempotency` ❌ | 3 | 1 | 2 | 0 | 149 s |
| `test_07_poison_and_dlq` ❌ | 5 | 3 | 2 | 0 | 4 s |
| `test_08_retry_and_timeout` ❌ | 5 | 4 | 1 | 0 | 3 s |
| `test_09_throttling` | 6 | 6 | 0 | 0 | 1 s |
| `test_10_secrets` | 6 | 6 | 0 | 0 | 4 s |
| `test_11_phi_in_logs` ❌ | 4 | 2 | 2 | 0 | 31 s |
| `test_12_iam_least_privilege` | 18 | 18 | 0 | 0 | 2 s |
| `test_13_nightly_summary` | 2 | 2 | 0 | 0 | 11 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_05_logs_and_tracing::test_one_search_by_correlation_id_shows_the_whole_journey` | cloudtest.wait.WaitTimeout: Timed out after 45 s waiting for log lines for corr-81f52aa02c2f4538830369e01194de24 (last value: None) |
| `test_05_logs_and_tracing::test_every_validator_log_line_for_a_batch_has_the_correlation_id` | AssertionError: 9 line(s) without the correlation id, e.g. ['file received', 'claims written', 'claim rejected'] |
| `test_05_logs_and_tracing::test_api_logs_the_callers_correlation_id` | cloudtest.wait.WaitTimeout: Timed out after 30 s waiting for API log line with api-a0f5b700920341c2a1d77b4a85b53787 (last value: []) |
| `test_06_idempotency::test_duplicate_s3_event_does_not_change_the_data` | cloudtest.wait.WaitTimeout: Timed out after 60 s waiting for duplicate event for bc7e51-duplicate-event to be processed (last value: False) |
| `test_06_idempotency::test_same_file_uploaded_twice_is_loaded_once` | cloudtest.wait.WaitTimeout: Timed out after 60 s waiting for duplicate event for bc7e51-same-file-twice to be processed (last value: False) |
| `test_07_poison_and_dlq::test_poison_file_was_tried_exactly_the_agreed_number_of_times` | AssertionError: assert [] == [1, 2, 3] |
| `test_07_poison_and_dlq::test_file_missing_required_columns_lands_in_the_dlq` | assert False |
| `test_08_retry_and_timeout::test_transient_failure_is_retried_and_the_file_loads` | assert False |
| `test_11_phi_in_logs::test_no_member_name_or_date_of_birth_in_any_log` | cloudtest.wait.WaitTimeout: Timed out after 30 s waiting for logs for the e2e batch (last value: []) |
| `test_11_phi_in_logs::test_rejected_rows_are_logged_without_phi` | AssertionError: assert 0 == 6 |
