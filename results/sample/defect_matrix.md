# Defect matrix: which tests catch which defect

Each row is one run with **only that defect switched on** (`pytest --defects Dxx`), on a freshly deployed LocalStack stack. Run on 2026-11-28 (Python 3.11.0, boto3 1.44.13, LocalStack 4.14.0 (community), Windows-10-10.0.26300-SP0).

Every defect is caught by at least one test.

| Defect | What it is | Tests failed | Of |
|---|---|---|---|
| D01 | Non-idempotent handler | 3 | 88 |
| D02 | Missing dead-letter queue | 5 | 88 |
| D03 | PHI written to logs | 2 | 88 |
| D04 | Over-broad IAM policy | 4 | 88 |
| D05 | Wrong retry and timeout settings | 5 | 88 |
| D06 | Hard-coded secret | 3 | 88 |
| D07 | Unhandled throttling | 5 | 88 |
| D08 | Wrong load-complete counts | 5 | 88 |
| D09 | API returns PHI | 1 | 88 |
| D10 | Correlation id missing from logs | 10 | 88 |

## D01 · Non-idempotent handler

The batch idempotency guard is skipped and batch counters are added to, so a duplicate S3 event reloads the file: the load-complete message is sent twice, rejects are queued twice and the batch counts double. (The claims table itself looks fine, because items are keyed by claim_id.)

- `test_06_idempotency::test_duplicate_s3_event_does_not_change_the_data`
- `test_06_idempotency::test_same_file_uploaded_twice_is_loaded_once`
- `test_13_nightly_summary::test_summary_reconciles_with_the_table_and_the_batch_records`

## D02 · Missing dead-letter queue

The intake queue has no redrive policy, so a poison file is retried forever and never reaches the DLQ.

- `test_07_poison_and_dlq::test_poison_file_lands_in_the_dlq`
- `test_07_poison_and_dlq::test_poison_file_was_tried_exactly_the_agreed_number_of_times`
- `test_07_poison_and_dlq::test_file_missing_required_columns_lands_in_the_dlq`
- `test_07_poison_and_dlq::test_intake_queue_has_a_redrive_policy`
- `test_08_retry_and_timeout::test_max_receive_count_matches_the_agreed_retry_policy`

## D03 · PHI written to logs

When a row is rejected the whole CSV row is logged, including member name and date of birth.

- `test_11_phi_in_logs::test_no_member_name_or_date_of_birth_in_any_log`
- `test_11_phi_in_logs::test_rejected_rows_are_logged_without_phi`

## D04 · Over-broad IAM policy

The validator role gets dynamodb:* and s3:* on every resource (Resource "*").

- `test_12_iam_least_privilege::test_no_wildcard_actions[ValidatorRole]`
- `test_12_iam_least_privilege::test_no_wildcard_resources[ValidatorRole]`
- `test_12_iam_least_privilege::test_only_the_actions_the_function_needs[ValidatorRole]`
- `test_12_iam_least_privilege::test_deployed_policy_has_no_wildcards_either[ValidatorRole]`

## D05 · Wrong retry and timeout settings

maxReceiveCount is 1, so one transient failure sends a good file to the DLQ, and the function timeout is raised to 25 s while the queue visibility timeout stays 30 s (AWS advises at least 6x).

- `test_07_poison_and_dlq::test_poison_file_was_tried_exactly_the_agreed_number_of_times`
- `test_08_retry_and_timeout::test_transient_failure_is_retried_and_the_file_loads`
- `test_08_retry_and_timeout::test_timed_out_attempt_is_retried_and_the_file_loads`
- `test_08_retry_and_timeout::test_visibility_timeout_is_at_least_six_times_the_function_timeout`
- `test_08_retry_and_timeout::test_max_receive_count_matches_the_agreed_retry_policy`

## D06 · Hard-coded secret

The API key is written into the template as a literal and passed to the API function as a plain environment variable instead of being read from Secrets Manager.

- `test_10_secrets::test_secret_value_is_generated_not_written_in_the_template`
- `test_10_secrets::test_no_function_environment_contains_the_secret_value`
- `test_10_secrets::test_no_environment_variable_looks_like_a_secret`

## D07 · Unhandled throttling

SDK retries are switched off and BatchWriteItem UnprocessedItems are ignored, so throttled writes are silently lost or fail the whole file.

- `test_09_throttling::test_unprocessed_items_are_sent_again`
- `test_09_throttling::test_throttling_error_is_retried`
- `test_09_throttling::test_writer_fails_loudly_when_throttling_never_stops`
- `test_09_throttling::test_backoff_grows_between_retries`
- `test_09_throttling::test_sdk_retries_are_switched_on`

## D08 · Wrong load-complete counts

The SNS message and batch record count rejected rows as loaded.

- `test_02_e2e_load::test_batch_record_counts_match_the_file`
- `test_02_e2e_load::test_claims_in_table_for_the_batch_equal_loaded_count`
- `test_03_api::test_get_batch_counts_agree_with_the_table`
- `test_04_rejects_and_sns::test_load_complete_counts_are_right`
- `test_13_nightly_summary::test_summary_reconciles_with_the_table_and_the_batch_records`

## D09 · API returns PHI

GET /claims/{id} returns every stored attribute, including member name and date of birth.

- `test_03_api::test_get_claim_returns_only_public_fields_no_phi`

## D10 · Correlation id missing from logs

Log lines no longer carry the correlation id, so one file's journey cannot be found in CloudWatch Logs.

- `test_05_logs_and_tracing::test_one_search_by_correlation_id_shows_the_whole_journey`
- `test_05_logs_and_tracing::test_every_validator_log_line_for_a_batch_has_the_correlation_id`
- `test_05_logs_and_tracing::test_api_logs_the_callers_correlation_id`
- `test_06_idempotency::test_duplicate_s3_event_does_not_change_the_data`
- `test_06_idempotency::test_same_file_uploaded_twice_is_loaded_once`
- `test_07_poison_and_dlq::test_poison_file_was_tried_exactly_the_agreed_number_of_times`
- `test_07_poison_and_dlq::test_file_missing_required_columns_lands_in_the_dlq`
- `test_08_retry_and_timeout::test_transient_failure_is_retried_and_the_file_loads`
- `test_11_phi_in_logs::test_no_member_name_or_date_of_birth_in_any_log`
- `test_11_phi_in_logs::test_rejected_rows_are_logged_without_phi`
