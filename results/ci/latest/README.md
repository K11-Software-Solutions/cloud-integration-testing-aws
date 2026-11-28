# CI reports: run 46180877431

Downloaded from GitHub Actions with `python scripts/fetch_ci_reports.py`. These are the real outputs of that CI run (LocalStack 4.14.0 in a GitHub-hosted service container, synthetic data). They are lab results, not measurements of AWS.

| | |
|---|---|
| Workflow | Cloud integration tests |
| Run | [46180877431](https://github.com/K11-Software-Solutions/cloud-integration-testing-aws/actions/runs/46180877431) |
| Trigger | push on `main` |
| Commit | `f809744` |
| Started | 2026-11-28T19:22:56Z |
| Result | **success** |

| Job | Result |
|---|---|
| Offline tests (no LocalStack) | success |
| Clean mode on LocalStack | success |
| Defects mode must fail | success |

## Files

| Path | What it is |
|---|---|
| `clean/report.html` | pytest-html report, clean mode (download and open in a browser) |
| `clean/allure-report/` | Allure report, clean mode. It must be served, not opened as a file: `npx allure-commandline@2.36.0 open results/ci/latest/clean/allure-report` |
| `clean/junit.xml`, `defects/junit.xml` | JUnit XML |
| `clean/evidence/`, `defects/evidence/` | CloudWatch logs, SNS, rejects and DLQ messages, tables, settings and the deployed template ([file list](../../sample/README.md)) |
| `defects/report.html` | pytest-html report with every defect on; each failed test has its Cloud context |
| `defects/pytest-output.txt` | Console output of the defects job |

## Clean mode: results by test file

**88 tests: 88 passed, 0 failed, 0 skipped** (124 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_00_unit_rules` | 11 | 11 | 0 | 0 | 0 s |
| `test_01_deployment` | 6 | 6 | 0 | 0 | 7 s |
| `test_02_e2e_load` | 5 | 5 | 0 | 0 | 16 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 0 s |
| `test_04_rejects_and_sns` | 5 | 5 | 0 | 0 | 5 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 0 s |
| `test_06_idempotency` | 3 | 3 | 0 | 0 | 20 s |
| `test_07_poison_and_dlq` | 5 | 5 | 0 | 0 | 69 s |
| `test_08_retry_and_timeout` | 5 | 5 | 0 | 0 | 1 s |
| `test_09_throttling` | 6 | 6 | 0 | 0 | 0 s |
| `test_10_secrets` | 6 | 6 | 0 | 0 | 0 s |
| `test_11_phi_in_logs` | 4 | 4 | 0 | 0 | 1 s |
| `test_12_iam_least_privilege` | 18 | 18 | 0 | 0 | 0 s |
| `test_13_nightly_summary` | 2 | 2 | 0 | 0 | 4 s |

## Defects mode: results by test file

**88 tests: 56 passed, 32 failed, 0 skipped** (572 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_00_unit_rules` | 11 | 11 | 0 | 0 | 0 s |
| `test_01_deployment` | 6 | 6 | 0 | 0 | 7 s |
| `test_02_e2e_load` ❌ | 5 | 3 | 2 | 0 | 36 s |
| `test_03_api` ❌ | 7 | 5 | 2 | 0 | 1 s |
| `test_04_rejects_and_sns` ❌ | 5 | 4 | 1 | 0 | 6 s |
| `test_05_logs_and_tracing` ❌ | 5 | 2 | 3 | 0 | 75 s |
| `test_06_idempotency` ❌ | 3 | 1 | 2 | 0 | 9 s |
| `test_07_poison_and_dlq` ❌ | 5 | 1 | 4 | 0 | 403 s |
| `test_08_retry_and_timeout` ❌ | 5 | 2 | 3 | 0 | 1 s |
| `test_09_throttling` ❌ | 6 | 1 | 5 | 0 | 0 s |
| `test_10_secrets` ❌ | 6 | 3 | 3 | 0 | 0 s |
| `test_11_phi_in_logs` ❌ | 4 | 2 | 2 | 0 | 31 s |
| `test_12_iam_least_privilege` ❌ | 18 | 14 | 4 | 0 | 0 s |
| `test_13_nightly_summary` ❌ | 2 | 1 | 1 | 0 | 4 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_02_e2e_load::test_batch_record_counts_match_the_file` | AssertionError: assert Decimal('26') == 20 |
| `test_02_e2e_load::test_claims_in_table_for_the_batch_equal_loaded_count` | AssertionError: assert 20 == Decimal('26') |
| `test_03_api::test_get_claim_returns_only_public_fields_no_phi` | AssertionError: PHI fields returned: ['member_dob', 'member_name'] |
| `test_03_api::test_get_batch_counts_agree_with_the_table` | AssertionError: assert 26 == 20 |
| `test_04_rejects_and_sns::test_load_complete_counts_are_right` | AssertionError: assert 26 == 20 |
| `test_05_logs_and_tracing::test_one_search_by_correlation_id_shows_the_whole_journey` | cloudtest.wait.WaitTimeout: Timed out after 45 s waiting for log lines for corr-1edce316b85943daa1673737e3ea3a8d (last value: None) |
| `test_05_logs_and_tracing::test_every_validator_log_line_for_a_batch_has_the_correlation_id` | AssertionError: 9 line(s) without the correlation id, e.g. ['file received', 'claims written', 'claim rejected'] |
| `test_05_logs_and_tracing::test_api_logs_the_callers_correlation_id` | cloudtest.wait.WaitTimeout: Timed out after 30 s waiting for API log line with api-77a7994f4d1a41a998dc4065dcd03a76 (last value: []) |
| `test_06_idempotency::test_duplicate_s3_event_does_not_change_the_data` | AssertionError: assert (Decimal('16'... Decimal('4')) == (Decimal('8')... Decimal('2')) |
| `test_06_idempotency::test_same_file_uploaded_twice_is_loaded_once` | AssertionError: assert 3 == 1 |
| `test_07_poison_and_dlq::test_poison_file_lands_in_the_dlq` | AssertionError: poison file did not reach the DLQ within 200 s |
| `test_07_poison_and_dlq::test_poison_file_was_tried_exactly_the_agreed_number_of_times` | AssertionError: assert 'timeout' == 'dlq' |
| `test_07_poison_and_dlq::test_file_missing_required_columns_lands_in_the_dlq` | AssertionError: assert 'timeout' == 'dlq' |
| `test_07_poison_and_dlq::test_intake_queue_has_a_redrive_policy` | AssertionError: intake queue has no dead-letter queue |
| `test_08_retry_and_timeout::test_transient_failure_is_retried_and_the_file_loads` | assert False |
| `test_08_retry_and_timeout::test_visibility_timeout_is_at_least_six_times_the_function_timeout` | AssertionError: visibility 30 s < 6 x function timeout 25 s |
| `test_08_retry_and_timeout::test_max_receive_count_matches_the_agreed_retry_policy` | AssertionError: no redrive policy |
| `test_09_throttling::test_unprocessed_items_are_sent_again` | AssertionError: 1 responses remaining in queue. |
| `test_09_throttling::test_throttling_error_is_retried` | botocore.errorfactory.ProvisionedThroughputExceededException: An error occurred (ProvisionedThroughputExceededException) when calling the BatchWriteItem operati |
| `test_09_throttling::test_writer_fails_loudly_when_throttling_never_stops` | Failed: DID NOT RAISE ThrottledError |
| `test_09_throttling::test_backoff_grows_between_retries` | assert (0 == 3) |
| `test_09_throttling::test_sdk_retries_are_switched_on` | AssertionError: assert 1 >= 3 |
| `test_10_secrets::test_secret_value_is_generated_not_written_in_the_template` | AssertionError: the template contains a literal secret value |
| `test_10_secrets::test_no_function_environment_contains_the_secret_value` | AssertionError: claims-lab-api has the API key in env var(s) ['API_KEY'] |
| `test_10_secrets::test_no_environment_variable_looks_like_a_secret` | AssertionError: claims-lab-api: env vars that look like secrets: ['API_KEY'] (store an id/ARN, not the value) |
| `test_11_phi_in_logs::test_no_member_name_or_date_of_birth_in_any_log` | cloudtest.wait.WaitTimeout: Timed out after 30 s waiting for logs for the e2e batch (last value: []) |
| `test_11_phi_in_logs::test_rejected_rows_are_logged_without_phi` | AssertionError: assert 0 == 6 |
| `test_12_iam_least_privilege::test_no_wildcard_actions[ValidatorRole]` | AssertionError: ValidatorRole allows wildcard actions ['dynamodb:*', 's3:*'] |
| `test_12_iam_least_privilege::test_no_wildcard_resources[ValidatorRole]` | AssertionError: ValidatorRole has Resource "*" in statement(s) ['QuickFixForAccessDenied'] |
| `test_12_iam_least_privilege::test_only_the_actions_the_function_needs[ValidatorRole]` | AssertionError: ValidatorRole: unexpected actions ['dynamodb:*', 's3:*'] |
| `test_12_iam_least_privilege::test_deployed_policy_has_no_wildcards_either[ValidatorRole]` | AssertionError: assert not ['dynamodb:*', 's3:*'] |
| `test_13_nightly_summary::test_summary_reconciles_with_the_table_and_the_batch_records` | AssertionError: summary and batch records disagree on claims loaded |

