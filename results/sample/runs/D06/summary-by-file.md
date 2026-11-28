## Run D06: results by test file

**88 tests: 85 passed, 3 failed, 0 skipped** (171 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_00_unit_rules` | 11 | 11 | 0 | 0 | 0 s |
| `test_01_deployment` | 6 | 6 | 0 | 0 | 32 s |
| `test_02_e2e_load` | 5 | 5 | 0 | 0 | 16 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 16 s |
| `test_04_rejects_and_sns` | 5 | 5 | 0 | 0 | 6 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 4 s |
| `test_06_idempotency` | 3 | 3 | 0 | 0 | 16 s |
| `test_07_poison_and_dlq` | 5 | 5 | 0 | 0 | 57 s |
| `test_08_retry_and_timeout` | 5 | 5 | 0 | 0 | 3 s |
| `test_09_throttling` | 6 | 6 | 0 | 0 | 1 s |
| `test_10_secrets` ❌ | 6 | 3 | 3 | 0 | 4 s |
| `test_11_phi_in_logs` | 4 | 4 | 0 | 0 | 1 s |
| `test_12_iam_least_privilege` | 18 | 18 | 0 | 0 | 2 s |
| `test_13_nightly_summary` | 2 | 2 | 0 | 0 | 12 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_10_secrets::test_secret_value_is_generated_not_written_in_the_template` | AssertionError: the template contains a literal secret value |
| `test_10_secrets::test_no_function_environment_contains_the_secret_value` | AssertionError: claims-lab-api has the API key in env var(s) ['API_KEY'] |
| `test_10_secrets::test_no_environment_variable_looks_like_a_secret` | AssertionError: claims-lab-api: env vars that look like secrets: ['API_KEY'] (store an id/ARN, not the value) |
