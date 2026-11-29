## Run defects: results by test file

**68 tests: 38 passed, 30 failed, 0 skipped** (616 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_01_deployment` | 6 | 6 | 0 | 0 | 51 s |
| `test_02_e2e_load` ❌ | 6 | 4 | 2 | 0 | 4 s |
| `test_03_api` ❌ | 7 | 5 | 2 | 0 | 0 s |
| `test_04_rejects_and_topic` ❌ | 6 | 5 | 1 | 0 | 16 s |
| `test_05_logs_and_tracing` ❌ | 5 | 2 | 3 | 0 | 76 s |
| `test_06_idempotency` ❌ | 3 | 1 | 2 | 0 | 25 s |
| `test_07_poison_and_dead_letter` ❌ | 5 | 1 | 4 | 0 | 247 s |
| `test_08_retry_and_timeout` ❌ | 6 | 2 | 4 | 0 | 155 s |
| `test_09_throttling` ❌ | 5 | 1 | 4 | 0 | 0 s |
| `test_10_secrets` ❌ | 6 | 4 | 2 | 0 | 0 s |
| `test_11_phi_in_logs` ❌ | 4 | 2 | 2 | 0 | 33 s |
| `test_12_rbac_least_privilege` ❌ | 6 | 3 | 3 | 0 | 0 s |
| `test_13_nightly_summary` ❌ | 3 | 2 | 1 | 0 | 8 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_02_e2e_load::test_batch_record_counts_match_the_file` | AssertionError: assert 26 == 20 |
| `test_02_e2e_load::test_claims_for_the_batch_equal_loaded_count` | assert 20 == 26 |
| `test_03_api::test_get_claim_returns_only_public_fields_no_phi` | AssertionError: PHI fields returned: ['member_dob', 'member_name'] |
| `test_03_api::test_get_batch_counts_agree_with_cosmos` | assert 26 == 20 |
| `test_04_rejects_and_topic::test_load_complete_counts_are_right` | AssertionError: assert 26 == 20 |
| `test_05_logs_and_tracing::test_one_search_by_correlation_id_shows_the_whole_journey` | cloudtest.wait.WaitTimeout: Timed out after 45 s waiting for log lines for corr-1bfd3f1d61684690b6b1c9c58326a760 (last value: None) |
| `test_05_logs_and_tracing::test_every_validator_log_line_for_a_batch_has_the_correlation_id` | AssertionError: 9 line(s) without the correlation id, e.g. ['file received', 'claims written', 'claim rejected'] |
| `test_05_logs_and_tracing::test_api_logs_the_callers_correlation_id` | cloudtest.wait.WaitTimeout: Timed out after 30 s waiting for API log line with api-217f95ceea1f4ced895b4b8206a2f171 (last value: []) |
| `test_06_idempotency::test_duplicate_event_does_not_change_the_data` | AssertionError: assert (24, 24, 6) == (8, 8, 2) |
| `test_06_idempotency::test_same_file_uploaded_twice_is_loaded_once_although_the_etag_changed` | assert 2 == 1 |
| `test_07_poison_and_dead_letter::test_poison_file_lands_in_the_dead_letter_queue` | AssertionError: poison file was not dead-lettered within 120 s |
| `test_07_poison_and_dead_letter::test_dead_letter_reason_is_max_delivery_count_exceeded` | AssertionError: assert 'timeout' == 'dlq' |
| `test_07_poison_and_dead_letter::test_poison_file_was_tried_exactly_the_agreed_number_of_times` | AssertionError: assert 'timeout' == 'dlq' |
| `test_07_poison_and_dead_letter::test_file_missing_required_columns_lands_in_the_dead_letter_queue` | AssertionError: assert 'timeout' == 'dlq' |
| `test_08_retry_and_timeout::test_transient_failure_is_retried_and_the_file_loads` | AssertionError: a file that fails once must not end up in the dead-letter queue |
| `test_08_retry_and_timeout::test_a_slow_file_that_loaded_was_not_also_dead_lettered` | AssertionError: the file loaded, but its message was also dead-lettered (the lock expired mid-attempt) |
| `test_08_retry_and_timeout::test_max_delivery_count_matches_the_agreed_retry_policy` | AssertionError: deployed intake queue (emulator config) |
| `test_08_retry_and_timeout::test_the_message_lock_outlives_a_running_attempt` | AssertionError: lock 30 s, function timeout 60 s, auto-renewal 0 s: a slow attempt loses its lock |
| `test_09_throttling::test_throttled_write_is_retried_and_nothing_is_lost` | AssertionError: throttled claims were dropped |
| `test_09_throttling::test_writer_fails_loudly_when_throttling_never_stops` | Failed: DID NOT RAISE <class 'claims_azure.writer.ThrottledError'> |
| `test_09_throttling::test_writer_waits_as_long_as_cosmos_says` | assert [] == [0.25] |
| `test_09_throttling::test_sdk_throttle_retries_are_switched_on` | assert 1 >= 3 |
| `test_10_secrets::test_api_key_app_setting_is_a_key_vault_reference` | AssertionError: the deployment passes a literal API key instead of the reference |
| `test_10_secrets::test_the_deployed_api_key_is_not_written_anywhere_in_the_repository` | AssertionError: the API key in use is a literal in ['infra\\azure\\defects.py'] |
| `test_11_phi_in_logs::test_no_member_name_or_date_of_birth_in_any_log` | cloudtest.wait.WaitTimeout: Timed out after 30 s waiting for logs for the e2e batch (last value: []) |
| `test_11_phi_in_logs::test_rejected_rows_are_logged_without_phi` | AssertionError: {"ts": "2026-11-29T01:41:49.471+00:00", "level": "WARNING", "function": "validator", "message": "claim rejected", "batch_id": "e22977-e2e", "att |
| `test_12_rbac_least_privilege::test_no_owner_contributor_or_user_access_admin` | AssertionError: broad management-plane role(s) granted: ['Contributor'] |
| `test_12_rbac_least_privilege::test_only_data_plane_roles_from_the_allow_list` | AssertionError: roles outside the allow list: ['b24988ac-6180-42a0-ab88-20f7382dd24c'] |
| `test_12_rbac_least_privilege::test_every_role_assignment_is_scoped_to_one_resource` | AssertionError: role assignment(s) at resource-group scope: ["[guid(resourceGroup().id, resourceId('Microsoft.Web/sites', variables('appName')), variables('role |
| `test_13_nightly_summary::test_summary_reconciles_with_cosmos_and_the_batch_records` | AssertionError: summary and batch records disagree on claims loaded |
