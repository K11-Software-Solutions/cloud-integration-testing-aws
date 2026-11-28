## Run D01: results by test file

**88 tests: 85 passed, 3 failed, 0 skipped** (174 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_00_unit_rules` | 11 | 11 | 0 | 0 | 0 s |
| `test_01_deployment` | 6 | 6 | 0 | 0 | 34 s |
| `test_02_e2e_load` | 5 | 5 | 0 | 0 | 16 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 18 s |
| `test_04_rejects_and_sns` | 5 | 5 | 0 | 0 | 5 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 4 s |
| `test_06_idempotency` ❌ | 3 | 1 | 2 | 0 | 16 s |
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
| `test_06_idempotency::test_duplicate_s3_event_does_not_change_the_data` | AssertionError: assert (Decimal('16'... Decimal('4')) == (Decimal('8')... Decimal('2')) |
| `test_06_idempotency::test_same_file_uploaded_twice_is_loaded_once` | assert 3 == 1 |
| `test_13_nightly_summary::test_summary_reconciles_with_the_table_and_the_batch_records` | AssertionError: summary and batch records disagree on claims loaded |
