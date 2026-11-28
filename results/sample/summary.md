# Real results: clean mode vs defects mode

Produced by `python scripts/run_both_modes.py` on 2026-11-28 (Python 3.11.0, boto3 1.44.13, LocalStack 4.14.0 (community), Windows-10-10.0.26300-SP0).

These are **lab results** on LocalStack with synthetic data. They show which tests catch which bugs. They are not measurements of AWS, and the timings are laptop timings.

| Mode | Tests | Passed | Failed | Wall time (incl. deploy) |
|---|---|---|---|---|
| clean | 88 | 88 | 0 | 176 s |
| defects | 88 | 56 | 32 | 664 s |

## Failing tests with every defect on

- `test_02_e2e_load::test_batch_record_counts_match_the_file`
- `test_02_e2e_load::test_claims_in_table_for_the_batch_equal_loaded_count`
- `test_03_api::test_get_claim_returns_only_public_fields_no_phi`
- `test_03_api::test_get_batch_counts_agree_with_the_table`
- `test_04_rejects_and_sns::test_load_complete_counts_are_right`
- `test_05_logs_and_tracing::test_one_search_by_correlation_id_shows_the_whole_journey`
- `test_05_logs_and_tracing::test_every_validator_log_line_for_a_batch_has_the_correlation_id`
- `test_05_logs_and_tracing::test_api_logs_the_callers_correlation_id`
- `test_06_idempotency::test_duplicate_s3_event_does_not_change_the_data`
- `test_06_idempotency::test_same_file_uploaded_twice_is_loaded_once`
- `test_07_poison_and_dlq::test_poison_file_lands_in_the_dlq`
- `test_07_poison_and_dlq::test_poison_file_was_tried_exactly_the_agreed_number_of_times`
- `test_07_poison_and_dlq::test_file_missing_required_columns_lands_in_the_dlq`
- `test_07_poison_and_dlq::test_intake_queue_has_a_redrive_policy`
- `test_08_retry_and_timeout::test_transient_failure_is_retried_and_the_file_loads`
- `test_08_retry_and_timeout::test_visibility_timeout_is_at_least_six_times_the_function_timeout`
- `test_08_retry_and_timeout::test_max_receive_count_matches_the_agreed_retry_policy`
- `test_09_throttling::test_unprocessed_items_are_sent_again`
- `test_09_throttling::test_throttling_error_is_retried`
- `test_09_throttling::test_writer_fails_loudly_when_throttling_never_stops`
- `test_09_throttling::test_backoff_grows_between_retries`
- `test_09_throttling::test_sdk_retries_are_switched_on`
- `test_10_secrets::test_secret_value_is_generated_not_written_in_the_template`
- `test_10_secrets::test_no_function_environment_contains_the_secret_value`
- `test_10_secrets::test_no_environment_variable_looks_like_a_secret`
- `test_11_phi_in_logs::test_no_member_name_or_date_of_birth_in_any_log`
- `test_11_phi_in_logs::test_rejected_rows_are_logged_without_phi`
- `test_12_iam_least_privilege::test_no_wildcard_actions[ValidatorRole]`
- `test_12_iam_least_privilege::test_no_wildcard_resources[ValidatorRole]`
- `test_12_iam_least_privilege::test_only_the_actions_the_function_needs[ValidatorRole]`
- `test_12_iam_least_privilege::test_deployed_policy_has_no_wildcards_either[ValidatorRole]`
- `test_13_nightly_summary::test_summary_reconciles_with_the_table_and_the_batch_records`
