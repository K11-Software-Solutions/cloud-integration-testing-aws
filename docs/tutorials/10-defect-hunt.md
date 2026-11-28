# 10 · The defect hunt

> **Goal:** switch on realistic cloud bugs, read the failing tests, and find the cause, the way you would in a real incident.

## How the defects work

Ten defects are planted in the lab (`infra/defects.py`). Clean mode switches them all off. Each one is either in the **function code** (read from the `DEFECTS` environment variable the stack passes in) or in the **infrastructure** (applied to the template before it is deployed):

| Where | Defects |
|---|---|
| Function code | D01, D03, D06 (API side), D07, D08, D09, D10 |
| Template | D02, D04, D05, D06 (secret literal and env var) |

```powershell
python -m pytest --mode defects          # all ten at once
python -m pytest --defects D05           # one at a time (redeploys the stack)
python infra/deploy.py --print-template --defects D04    # see what a template defect changes
```

## The hunt

Try this before reading the answers. Switch on **one** defect you have not looked at, without reading its description:

```powershell
python -m pytest --defects D0X -q
```

For each one, write down: which tests failed, what the failure messages say, your guess at the cause, and where you would look (logs, queue attributes, IAM policy, function configuration). Then check the catalogue below.

Some questions to guide you:

- Did a **data** test fail, or only a **side-effect** test (messages, logs, counts)?
- Did a **configuration** test fail? Then the bug is in the template, not the code.
- Did an **offline** test fail? Then you can reproduce it without LocalStack.

## The catalogue

| Id | Defect | Category | Why it is realistic |
|---|---|---|---|
| D01 | Non-idempotent handler | Reliability | The guard is "an optimisation" until the first duplicate event; counters with `ADD` look harmless |
| D02 | Missing dead-letter queue | Reliability | Easy to forget in a template; the system works until the first corrupt file loops forever |
| D03 | PHI written to logs | Privacy | `log.warning("rejected", record=row)` added while debugging |
| D04 | Over-broad IAM policy | Security | The classic "quick fix for AccessDenied" that never gets removed |
| D05 | Wrong retry and timeout settings | Reliability | Someone raises the timeout for a slow file and forgets the queue; `maxReceiveCount: 1` to "fail fast" |
| D06 | Hard-coded secret | Security | A key pasted into the template and an env var "just for the demo" |
| D07 | Unhandled throttling | Data loss | Retries turned off to "fail fast"; `UnprocessedItems` never read |
| D08 | Wrong load-complete counts | Data quality | `loaded = len(rows)` instead of `len(valid)` |
| D09 | API returns PHI | Privacy | Returning the whole item is the shortest code |
| D10 | Correlation id missing from logs | Operability | A logging refactor drops a field; nothing breaks until an incident |

## Real results: which tests caught each defect

Each defect was switched on **alone** on a freshly deployed LocalStack stack (`python scripts/run_both_modes.py`). These are lab results.

| Defect | Tests failed (of 88) | Failing tests |
|---|---|---|
| D01 Non-idempotent handler | 3 | `test_duplicate_s3_event_does_not_change_the_data`<br>`test_same_file_uploaded_twice_is_loaded_once`<br>`test_summary_reconciles_with_the_table_and_the_batch_records` |
| D02 Missing dead-letter queue | 5 | `test_poison_file_lands_in_the_dlq`<br>`test_poison_file_was_tried_exactly_the_agreed_number_of_times`<br>`test_file_missing_required_columns_lands_in_the_dlq`<br>`test_intake_queue_has_a_redrive_policy`<br>`test_max_receive_count_matches_the_agreed_retry_policy` |
| D03 PHI written to logs | 2 | `test_no_member_name_or_date_of_birth_in_any_log`<br>`test_rejected_rows_are_logged_without_phi` |
| D04 Over-broad IAM policy | 4 | `test_no_wildcard_actions[ValidatorRole]`<br>`test_no_wildcard_resources[ValidatorRole]`<br>`test_only_the_actions_the_function_needs[ValidatorRole]`<br>`test_deployed_policy_has_no_wildcards_either[ValidatorRole]` |
| D05 Wrong retry and timeout settings | 5 | `test_poison_file_was_tried_exactly_the_agreed_number_of_times`<br>`test_transient_failure_is_retried_and_the_file_loads`<br>`test_timed_out_attempt_is_retried_and_the_file_loads`<br>`test_visibility_timeout_is_at_least_six_times_the_function_timeout`<br>`test_max_receive_count_matches_the_agreed_retry_policy` |
| D06 Hard-coded secret | 3 | `test_secret_value_is_generated_not_written_in_the_template`<br>`test_no_function_environment_contains_the_secret_value`<br>`test_no_environment_variable_looks_like_a_secret` |
| D07 Unhandled throttling | 5 | `test_unprocessed_items_are_sent_again`<br>`test_throttling_error_is_retried`<br>`test_writer_fails_loudly_when_throttling_never_stops`<br>`test_backoff_grows_between_retries`<br>`test_sdk_retries_are_switched_on` |
| D08 Wrong load-complete counts | 5 | `test_batch_record_counts_match_the_file`<br>`test_claims_in_table_for_the_batch_equal_loaded_count`<br>`test_get_batch_counts_agree_with_the_table`<br>`test_load_complete_counts_are_right`<br>`test_summary_reconciles_with_the_table_and_the_batch_records` |
| D09 API returns PHI | 1 | `test_get_claim_returns_only_public_fields_no_phi` |
| D10 Correlation id missing from logs | 10 | `test_one_search_by_correlation_id_shows_the_whole_journey`<br>`test_every_validator_log_line_for_a_batch_has_the_correlation_id`<br>`test_api_logs_the_callers_correlation_id`<br>`test_duplicate_s3_event_does_not_change_the_data`<br>`test_same_file_uploaded_twice_is_loaded_once`<br>`test_poison_file_was_tried_exactly_the_agreed_number_of_times`<br>`test_file_missing_required_columns_lands_in_the_dlq`<br>`test_transient_failure_is_retried_and_the_file_loads`<br>`test_no_member_name_or_date_of_birth_in_any_log`<br>`test_rejected_rows_are_logged_without_phi` |

![Tests failed per test file, one defect at a time](../images/defect_matrix.png)

Things worth noticing in these results:

- **D01 leaves the data intact.** No test in `test_02` (the claims table) fails. Only the side effects give it away: the duplicate-event tests and the nightly reconciliation in `test_13`.
- **D05 is caught by behaviour and by configuration.** The transient-failure and timed-out files end up in the DLQ after one try, and the poison file is tried once instead of three times. The configuration tests on `maxReceiveCount` and the 6× rule fail as well.
- **D02 is the slowest run** (about 9 minutes against about 3 for most). The poison files never reach a DLQ, so those tests wait out their full timeout. A missing DLQ costs time in tests just as it costs invocations in production.
- **D10 fails 10 tests, and only 3 of them are about logging.** The other 7 (idempotency, poison attempts, transient failure, PHI) observe the system *through* the correlation id in the logs. Without it they cannot find their evidence, so they time out or find nothing. Two lessons: losing the correlation id blinds your troubleshooting as much as your tests; and a test should say clearly when it fails because it could not *observe*, not because the behaviour was wrong. The PHI test under D10, for example, fails on "Timed out … waiting for logs for the e2e batch", not on a leak.
- **D04, D06 and D09 change no data.** The system works perfectly with each of them. Only the policy, secret and API-contract checks see them.
- **D07 is only caught offline.** LocalStack never throttles, so every end-to-end test passes; the Stubber tests in `test_09` fail.

## Self-check

1. Which defects can no end-to-end data test catch, and why?
2. D05 sets `maxReceiveCount` to 1. Why don't the poison-file tests catch that?
3. You see a test fail in `test_13` (summary reconciliation) and nowhere else in the data tests. Which defects are likely?

<details><summary>Answers</summary>

1. D04 (IAM), D06 (secret), D10 (correlation id), D03 (PHI in logs) and D07 (throttling, since LocalStack never throttles): the data is correct, so only checks on configuration, logs or offline behaviour find them.
2. A poison file ends up in the DLQ either way. Only a file that fails once and then succeeds shows that good files are dead-lettered too early (the transient-failure test), plus the configuration test on `maxReceiveCount`.
3. Something that makes the batch records disagree with the claims table: D08 (rejected rows counted as loaded) or D01 (a duplicate event doubled a batch's counts).

</details>

**Next:** [11 · Non-functional testing on real AWS](11-non-functional-on-real-aws.md)
