## Run D10: results by test file

**68 tests: 59 passed, 9 failed, 0 skipped** (343 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_01_deployment` | 6 | 6 | 0 | 0 | 51 s |
| `test_02_e2e_load` | 6 | 6 | 0 | 0 | 4 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 0 s |
| `test_04_rejects_and_topic` | 6 | 6 | 0 | 0 | 16 s |
| `test_05_logs_and_tracing` ❌ | 5 | 2 | 3 | 0 | 76 s |
| `test_06_idempotency` ❌ | 3 | 1 | 2 | 0 | 138 s |
| `test_07_poison_and_dead_letter` ❌ | 5 | 3 | 2 | 0 | 12 s |
| `test_08_retry_and_timeout` ❌ | 6 | 5 | 1 | 0 | 4 s |
| `test_09_throttling` | 5 | 5 | 0 | 0 | 0 s |
| `test_10_secrets` | 6 | 6 | 0 | 0 | 0 s |
| `test_11_phi_in_logs` ❌ | 4 | 3 | 1 | 0 | 33 s |
| `test_12_rbac_least_privilege` | 6 | 6 | 0 | 0 | 0 s |
| `test_13_nightly_summary` | 3 | 3 | 0 | 0 | 8 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_05_logs_and_tracing::test_one_search_by_correlation_id_shows_the_whole_journey` | cloudtest.wait.WaitTimeout: Timed out after 45 s waiting for log lines for corr-42693d73fd7d4f8b8fa8b4cebc891727 (last value: None) |
| `test_05_logs_and_tracing::test_every_validator_log_line_for_a_batch_has_the_correlation_id` | AssertionError: 9 line(s) without the correlation id, e.g. ['file received', 'claims written', 'claim rejected'] |
| `test_05_logs_and_tracing::test_api_logs_the_callers_correlation_id` | cloudtest.wait.WaitTimeout: Timed out after 30 s waiting for API log line with api-8be33ca0aff147158e47c8808bf54e9a (last value: []) |
| `test_06_idempotency::test_duplicate_event_does_not_change_the_data` | cloudtest.wait.WaitTimeout: Timed out after 60 s waiting for duplicate event for 8eee3b-duplicate-event to be processed (last value: False) |
| `test_06_idempotency::test_same_file_uploaded_twice_is_loaded_once_although_the_etag_changed` | cloudtest.wait.WaitTimeout: Timed out after 60 s waiting for second upload of 8eee3b-same-file-twice to be processed (last value: False) |
| `test_07_poison_and_dead_letter::test_poison_file_was_tried_exactly_the_agreed_number_of_times` | AssertionError: assert [] == [1, 2, 3] |
| `test_07_poison_and_dead_letter::test_file_missing_required_columns_lands_in_the_dead_letter_queue` | assert False |
| `test_08_retry_and_timeout::test_transient_failure_is_retried_and_the_file_loads` | assert False |
| `test_11_phi_in_logs::test_no_member_name_or_date_of_birth_in_any_log` | cloudtest.wait.WaitTimeout: Timed out after 30 s waiting for logs for the e2e batch (last value: []) |
