## Run D08: results by test file

**88 tests: 83 passed, 5 failed, 0 skipped** (171 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_00_unit_rules` | 11 | 11 | 0 | 0 | 0 s |
| `test_01_deployment` | 6 | 6 | 0 | 0 | 34 s |
| `test_02_e2e_load` ❌ | 5 | 3 | 2 | 0 | 16 s |
| `test_03_api` ❌ | 7 | 6 | 1 | 0 | 17 s |
| `test_04_rejects_and_sns` ❌ | 5 | 4 | 1 | 0 | 5 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 2 s |
| `test_06_idempotency` | 3 | 3 | 0 | 0 | 18 s |
| `test_07_poison_and_dlq` | 5 | 5 | 0 | 0 | 57 s |
| `test_08_retry_and_timeout` | 5 | 5 | 0 | 0 | 3 s |
| `test_09_throttling` | 6 | 6 | 0 | 0 | 1 s |
| `test_10_secrets` | 6 | 6 | 0 | 0 | 4 s |
| `test_11_phi_in_logs` | 4 | 4 | 0 | 0 | 1 s |
| `test_12_iam_least_privilege` | 18 | 18 | 0 | 0 | 2 s |
| `test_13_nightly_summary` ❌ | 2 | 1 | 1 | 0 | 12 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_02_e2e_load::test_batch_record_counts_match_the_file` | AssertionError: assert Decimal('26') == 20 |
| `test_02_e2e_load::test_claims_in_table_for_the_batch_equal_loaded_count` | AssertionError: assert 20 == Decimal('26') |
| `test_03_api::test_get_batch_counts_agree_with_the_table` | AssertionError: assert 26 == 20 |
| `test_04_rejects_and_sns::test_load_complete_counts_are_right` | AssertionError: assert 26 == 20 |
| `test_13_nightly_summary::test_summary_reconciles_with_the_table_and_the_batch_records` | AssertionError: summary and batch records disagree on claims loaded |
