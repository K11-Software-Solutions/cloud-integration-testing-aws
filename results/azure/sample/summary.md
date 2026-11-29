# Real results on the Azure emulators: clean mode vs defects mode

Produced by `python scripts/run_azure_modes.py` on 2026-11-28 (Python 3.11.0, azure-storage-blob 12.31.1, azure-servicebus 7.15.0, azure-cosmos 4.17.1, Windows-10-10.0.26300-SP0).

Images: `mcr.microsoft.com/azure-storage/azurite:3.38.0`, `mcr.microsoft.com/azure-messaging/servicebus-emulator:2.0.1`, `mcr.microsoft.com/cosmosdb/linux/azure-cosmos-emulator:vnext-EN20261019`, `mcr.microsoft.com/mssql/server:2022-CU28-ubuntu-22.04`, `mcr.microsoft.com/azure-functions/python:4.1055.300-9-python3.12`.

These are **lab results** on local emulators with synthetic data. They show which tests catch which bugs. They are not measurements of Azure, and the timings are laptop timings.

| Mode | Tests | Passed | Failed | Wall time (incl. deploy) |
|---|---|---|---|---|
| clean | 68 | 68 | 0 | 147 s |
| defects | 68 | 38 | 30 | 635 s |

## Failing tests with every defect on

- `test_02_e2e_load::test_batch_record_counts_match_the_file`
- `test_02_e2e_load::test_claims_for_the_batch_equal_loaded_count`
- `test_03_api::test_get_claim_returns_only_public_fields_no_phi`
- `test_03_api::test_get_batch_counts_agree_with_cosmos`
- `test_04_rejects_and_topic::test_load_complete_counts_are_right`
- `test_05_logs_and_tracing::test_one_search_by_correlation_id_shows_the_whole_journey`
- `test_05_logs_and_tracing::test_every_validator_log_line_for_a_batch_has_the_correlation_id`
- `test_05_logs_and_tracing::test_api_logs_the_callers_correlation_id`
- `test_06_idempotency::test_duplicate_event_does_not_change_the_data`
- `test_06_idempotency::test_same_file_uploaded_twice_is_loaded_once_although_the_etag_changed`
- `test_07_poison_and_dead_letter::test_poison_file_lands_in_the_dead_letter_queue`
- `test_07_poison_and_dead_letter::test_dead_letter_reason_is_max_delivery_count_exceeded`
- `test_07_poison_and_dead_letter::test_poison_file_was_tried_exactly_the_agreed_number_of_times`
- `test_07_poison_and_dead_letter::test_file_missing_required_columns_lands_in_the_dead_letter_queue`
- `test_08_retry_and_timeout::test_transient_failure_is_retried_and_the_file_loads`
- `test_08_retry_and_timeout::test_a_slow_file_that_loaded_was_not_also_dead_lettered`
- `test_08_retry_and_timeout::test_max_delivery_count_matches_the_agreed_retry_policy`
- `test_08_retry_and_timeout::test_the_message_lock_outlives_a_running_attempt`
- `test_09_throttling::test_throttled_write_is_retried_and_nothing_is_lost`
- `test_09_throttling::test_writer_fails_loudly_when_throttling_never_stops`
- `test_09_throttling::test_writer_waits_as_long_as_cosmos_says`
- `test_09_throttling::test_sdk_throttle_retries_are_switched_on`
- `test_10_secrets::test_api_key_app_setting_is_a_key_vault_reference`
- `test_10_secrets::test_the_deployed_api_key_is_not_written_anywhere_in_the_repository`
- `test_11_phi_in_logs::test_no_member_name_or_date_of_birth_in_any_log`
- `test_11_phi_in_logs::test_rejected_rows_are_logged_without_phi`
- `test_12_rbac_least_privilege::test_no_owner_contributor_or_user_access_admin`
- `test_12_rbac_least_privilege::test_only_data_plane_roles_from_the_allow_list`
- `test_12_rbac_least_privilege::test_every_role_assignment_is_scoped_to_one_resource`
- `test_13_nightly_summary::test_summary_reconciles_with_cosmos_and_the_batch_records`
