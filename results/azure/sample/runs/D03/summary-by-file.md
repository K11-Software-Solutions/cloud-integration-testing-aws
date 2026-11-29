## Run D03: results by test file

**68 tests: 66 passed, 2 failed, 0 skipped** (131 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_01_deployment` | 6 | 6 | 0 | 0 | 56 s |
| `test_02_e2e_load` | 6 | 6 | 0 | 0 | 4 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 0 s |
| `test_04_rejects_and_topic` | 6 | 6 | 0 | 0 | 16 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 1 s |
| `test_06_idempotency` | 3 | 3 | 0 | 0 | 26 s |
| `test_07_poison_and_dead_letter` | 5 | 5 | 0 | 0 | 13 s |
| `test_08_retry_and_timeout` | 6 | 6 | 0 | 0 | 4 s |
| `test_09_throttling` | 5 | 5 | 0 | 0 | 0 s |
| `test_10_secrets` | 6 | 6 | 0 | 0 | 0 s |
| `test_11_phi_in_logs` ❌ | 4 | 2 | 2 | 0 | 3 s |
| `test_12_rbac_least_privilege` | 6 | 6 | 0 | 0 | 0 s |
| `test_13_nightly_summary` | 3 | 3 | 0 | 0 | 8 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_11_phi_in_logs::test_no_member_name_or_date_of_birth_in_any_log` | AssertionError: 18 PHI value(s) found in logs, e.g. [('validator', '2016-06-29'), ('validator', 'Avery Testwell'), ('validator', 'Rowan Labfield')] |
| `test_11_phi_in_logs::test_rejected_rows_are_logged_without_phi` | AssertionError: {"ts": "2026-11-29T02:03:38.684+00:00", "level": "WARNING", "function": "validator", "message": "claim rejected", "correlation_id": "corr-e4bc8c |
