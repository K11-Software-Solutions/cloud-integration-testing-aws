## Run D08: results by test file

**68 tests: 63 passed, 5 failed, 0 skipped** (123 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_01_deployment` | 6 | 6 | 0 | 0 | 49 s |
| `test_02_e2e_load` ❌ | 6 | 4 | 2 | 0 | 4 s |
| `test_03_api` ❌ | 7 | 6 | 1 | 0 | 0 s |
| `test_04_rejects_and_topic` ❌ | 6 | 5 | 1 | 0 | 16 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 1 s |
| `test_06_idempotency` | 3 | 3 | 0 | 0 | 25 s |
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
| `test_02_e2e_load::test_batch_record_counts_match_the_file` | AssertionError: assert 26 == 20 |
| `test_02_e2e_load::test_claims_for_the_batch_equal_loaded_count` | assert 20 == 26 |
| `test_03_api::test_get_batch_counts_agree_with_cosmos` | assert 26 == 20 |
| `test_04_rejects_and_topic::test_load_complete_counts_are_right` | AssertionError: assert 26 == 20 |
| `test_13_nightly_summary::test_summary_reconciles_with_cosmos_and_the_batch_records` | AssertionError: summary and batch records disagree on claims loaded |
