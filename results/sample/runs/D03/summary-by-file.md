## Run D03: results by test file

**88 tests: 86 passed, 2 failed, 0 skipped** (190 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_00_unit_rules` | 11 | 11 | 0 | 0 | 0 s |
| `test_01_deployment` | 6 | 6 | 0 | 0 | 34 s |
| `test_02_e2e_load` | 5 | 5 | 0 | 0 | 16 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 17 s |
| `test_04_rejects_and_sns` | 5 | 5 | 0 | 0 | 5 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 4 s |
| `test_06_idempotency` | 3 | 3 | 0 | 0 | 19 s |
| `test_07_poison_and_dlq` | 5 | 5 | 0 | 0 | 71 s |
| `test_08_retry_and_timeout` | 5 | 5 | 0 | 0 | 3 s |
| `test_09_throttling` | 6 | 6 | 0 | 0 | 1 s |
| `test_10_secrets` | 6 | 6 | 0 | 0 | 4 s |
| `test_11_phi_in_logs` ❌ | 4 | 2 | 2 | 0 | 1 s |
| `test_12_iam_least_privilege` | 18 | 18 | 0 | 0 | 2 s |
| `test_13_nightly_summary` | 2 | 2 | 0 | 0 | 12 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_11_phi_in_logs::test_no_member_name_or_date_of_birth_in_any_log` | AssertionError: 18 PHI value(s) found in logs, e.g. [('/aws/lambda/claims-lab-validator', 'Reese Samplesson'), ('/aws/lambda/claims-lab-validator', '2004-11-24' |
| `test_11_phi_in_logs::test_rejected_rows_are_logged_without_phi` | AssertionError: {"ts": "2026-11-28T18:43:36.607+00:00", "level": "WARNING", "function": "validator", "message": "claim rejected", "correlation_id": "corr-bf1897 |
