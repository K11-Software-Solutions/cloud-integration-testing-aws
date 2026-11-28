## Run D04: results by test file

**88 tests: 84 passed, 4 failed, 0 skipped** (167 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_00_unit_rules` | 11 | 11 | 0 | 0 | 0 s |
| `test_01_deployment` | 6 | 6 | 0 | 0 | 32 s |
| `test_02_e2e_load` | 5 | 5 | 0 | 0 | 16 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 17 s |
| `test_04_rejects_and_sns` | 5 | 5 | 0 | 0 | 5 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 4 s |
| `test_06_idempotency` | 3 | 3 | 0 | 0 | 12 s |
| `test_07_poison_and_dlq` | 5 | 5 | 0 | 0 | 57 s |
| `test_08_retry_and_timeout` | 5 | 5 | 0 | 0 | 3 s |
| `test_09_throttling` | 6 | 6 | 0 | 0 | 1 s |
| `test_10_secrets` | 6 | 6 | 0 | 0 | 4 s |
| `test_11_phi_in_logs` | 4 | 4 | 0 | 0 | 1 s |
| `test_12_iam_least_privilege` ❌ | 18 | 14 | 4 | 0 | 2 s |
| `test_13_nightly_summary` | 2 | 2 | 0 | 0 | 12 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_12_iam_least_privilege::test_no_wildcard_actions[ValidatorRole]` | AssertionError: ValidatorRole allows wildcard actions ['dynamodb:*', 's3:*'] |
| `test_12_iam_least_privilege::test_no_wildcard_resources[ValidatorRole]` | AssertionError: ValidatorRole has Resource "*" in statement(s) ['QuickFixForAccessDenied'] |
| `test_12_iam_least_privilege::test_only_the_actions_the_function_needs[ValidatorRole]` | AssertionError: ValidatorRole: unexpected actions ['dynamodb:*', 's3:*'] |
| `test_12_iam_least_privilege::test_deployed_policy_has_no_wildcards_either[ValidatorRole]` | AssertionError: assert not ['dynamodb:*', 's3:*'] |
