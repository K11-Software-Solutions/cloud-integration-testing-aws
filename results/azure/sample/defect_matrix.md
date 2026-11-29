# Azure defect matrix: which tests catch which defect

Each row is one run with **only that defect switched on** (`pytest azure_tests --defects Dxx`), on a freshly deployed set of emulators. Run on 2026-11-28 (Python 3.11.0, azure-storage-blob 12.31.1, azure-servicebus 7.15.0, azure-cosmos 4.17.1, Windows-10-10.0.26300-SP0).

Every defect is caught by at least one test.

| Defect | What it is | Tests failed | Of |
|---|---|---|---|
| D01 | Non-idempotent handler | 3 | 68 |
| D02 | Errors swallowed, nothing dead-lettered | 5 | 68 |
| D03 | PHI written to logs | 2 | 68 |
| D04 | Over-broad RBAC role | 3 | 68 |
| D05 | Wrong retry and lock settings | 5 | 68 |
| D06 | Hard-coded secret | 2 | 68 |
| D07 | Unhandled throttling | 4 | 68 |
| D08 | Wrong load-complete counts | 5 | 68 |
| D09 | API returns PHI | 1 | 68 |
| D10 | Correlation id missing from logs | 9 | 68 |

## D01 · Non-idempotent handler

The batch idempotency guard is skipped and batch counters are added to, so a duplicate BlobCreated event reloads the file: the load-complete message is sent twice, rejects are queued twice and the batch counts double. (The claims container looks fine, because items are keyed by claim id.)

- `test_06_idempotency::test_duplicate_event_does_not_change_the_data`
- `test_06_idempotency::test_same_file_uploaded_twice_is_loaded_once_although_the_etag_changed`
- `test_13_nightly_summary::test_summary_reconciles_with_cosmos_and_the_batch_records`

## D02 · Errors swallowed, nothing dead-lettered

The validator catches every exception and returns normally, so the Functions host completes the message. A poison file is dropped silently instead of reaching the dead-letter queue, and a file whose first attempt fails is never retried.

- `test_07_poison_and_dead_letter::test_poison_file_lands_in_the_dead_letter_queue`
- `test_07_poison_and_dead_letter::test_dead_letter_reason_is_max_delivery_count_exceeded`
- `test_07_poison_and_dead_letter::test_poison_file_was_tried_exactly_the_agreed_number_of_times`
- `test_07_poison_and_dead_letter::test_file_missing_required_columns_lands_in_the_dead_letter_queue`
- `test_08_retry_and_timeout::test_transient_failure_is_retried_and_the_file_loads`

## D03 · PHI written to logs

When a row is rejected the whole CSV row is logged, including member name and date of birth.

- `test_11_phi_in_logs::test_no_member_name_or_date_of_birth_in_any_log`
- `test_11_phi_in_logs::test_rejected_rows_are_logged_without_phi`

## D04 · Over-broad RBAC role

The function app's managed identity is given the Contributor role on the whole resource group instead of only the data-plane roles it needs.

- `test_12_rbac_least_privilege::test_no_owner_contributor_or_user_access_admin`
- `test_12_rbac_least_privilege::test_only_data_plane_roles_from_the_allow_list`
- `test_12_rbac_least_privilege::test_every_role_assignment_is_scoped_to_one_resource`

## D05 · Wrong retry and lock settings

MaxDeliveryCount is 1, so one transient failure sends a good file to the dead-letter queue; and the function timeout is raised to 60 s with automatic lock renewal switched off while the queue lock is 30 s, so a slow attempt loses its lock and the message is delivered again while still running.

- `test_07_poison_and_dead_letter::test_poison_file_was_tried_exactly_the_agreed_number_of_times`
- `test_08_retry_and_timeout::test_transient_failure_is_retried_and_the_file_loads`
- `test_08_retry_and_timeout::test_a_slow_file_that_loaded_was_not_also_dead_lettered`
- `test_08_retry_and_timeout::test_max_delivery_count_matches_the_agreed_retry_policy`
- `test_08_retry_and_timeout::test_the_message_lock_outlives_a_running_attempt`

## D06 · Hard-coded secret

The API key is written into the deployment as a literal app setting instead of a Key Vault reference.

- `test_10_secrets::test_api_key_app_setting_is_a_key_vault_reference`
- `test_10_secrets::test_the_deployed_api_key_is_not_written_anywhere_in_the_repository`

## D07 · Unhandled throttling

The Cosmos DB client gives up on HTTP 429 almost at once and the writer skips claims that are still throttled, so claims are silently lost under load.

- `test_09_throttling::test_throttled_write_is_retried_and_nothing_is_lost`
- `test_09_throttling::test_writer_fails_loudly_when_throttling_never_stops`
- `test_09_throttling::test_writer_waits_as_long_as_cosmos_says`
- `test_09_throttling::test_sdk_throttle_retries_are_switched_on`

## D08 · Wrong load-complete counts

The load-complete message and batch record count rejected rows as loaded.

- `test_02_e2e_load::test_batch_record_counts_match_the_file`
- `test_02_e2e_load::test_claims_for_the_batch_equal_loaded_count`
- `test_03_api::test_get_batch_counts_agree_with_cosmos`
- `test_04_rejects_and_topic::test_load_complete_counts_are_right`
- `test_13_nightly_summary::test_summary_reconciles_with_cosmos_and_the_batch_records`

## D09 · API returns PHI

GET /api/claims/{id} returns every stored field, including member name and date of birth.

- `test_03_api::test_get_claim_returns_only_public_fields_no_phi`

## D10 · Correlation id missing from logs

Log lines no longer carry the correlation id, so one file's journey cannot be found in the logs.

- `test_05_logs_and_tracing::test_one_search_by_correlation_id_shows_the_whole_journey`
- `test_05_logs_and_tracing::test_every_validator_log_line_for_a_batch_has_the_correlation_id`
- `test_05_logs_and_tracing::test_api_logs_the_callers_correlation_id`
- `test_06_idempotency::test_duplicate_event_does_not_change_the_data`
- `test_06_idempotency::test_same_file_uploaded_twice_is_loaded_once_although_the_etag_changed`
- `test_07_poison_and_dead_letter::test_poison_file_was_tried_exactly_the_agreed_number_of_times`
- `test_07_poison_and_dead_letter::test_file_missing_required_columns_lands_in_the_dead_letter_queue`
- `test_08_retry_and_timeout::test_transient_failure_is_retried_and_the_file_loads`
- `test_11_phi_in_logs::test_no_member_name_or_date_of_birth_in_any_log`
