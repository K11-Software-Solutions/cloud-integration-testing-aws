## Run D01: results by test file

**68 tests: 65 passed, 3 failed, 0 skipped** (128 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_01_deployment` | 6 | 6 | 0 | 0 | 54 s |
| `test_02_e2e_load` | 6 | 6 | 0 | 0 | 4 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 0 s |
| `test_04_rejects_and_topic` | 6 | 6 | 0 | 0 | 16 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 1 s |
| `test_06_idempotency` ❌ | 3 | 1 | 2 | 0 | 25 s |
| `test_07_poison_and_dead_letter` | 5 | 5 | 0 | 0 | 12 s |
| `test_08_retry_and_timeout` | 6 | 6 | 0 | 0 | 4 s |
| `test_09_throttling` | 5 | 5 | 0 | 0 | 0 s |
| `test_10_secrets` | 6 | 6 | 0 | 0 | 0 s |
| `test_11_phi_in_logs` | 4 | 4 | 0 | 0 | 3 s |
| `test_12_rbac_least_privilege` | 6 | 6 | 0 | 0 | 0 s |
| `test_13_nightly_summary` ❌ | 3 | 2 | 1 | 0 | 8 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_06_idempotency::test_duplicate_event_does_not_change_the_data` | AssertionError: assert (24, 18, 6) == (8, 6, 2) |
| `test_06_idempotency::test_same_file_uploaded_twice_is_loaded_once_although_the_etag_changed` | assert 2 == 1 |
| `test_13_nightly_summary::test_summary_reconciles_with_cosmos_and_the_batch_records` | AssertionError: summary and batch records disagree on claims loaded |
