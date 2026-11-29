## Run D04: results by test file

**68 tests: 65 passed, 3 failed, 0 skipped** (126 s of test time)

| Test file | Tests | Passed | Failed | Skipped | Time |
|---|---|---|---|---|---|
| `test_01_deployment` | 6 | 6 | 0 | 0 | 52 s |
| `test_02_e2e_load` | 6 | 6 | 0 | 0 | 4 s |
| `test_03_api` | 7 | 7 | 0 | 0 | 0 s |
| `test_04_rejects_and_topic` | 6 | 6 | 0 | 0 | 16 s |
| `test_05_logs_and_tracing` | 5 | 5 | 0 | 0 | 1 s |
| `test_06_idempotency` | 3 | 3 | 0 | 0 | 26 s |
| `test_07_poison_and_dead_letter` | 5 | 5 | 0 | 0 | 12 s |
| `test_08_retry_and_timeout` | 6 | 6 | 0 | 0 | 4 s |
| `test_09_throttling` | 5 | 5 | 0 | 0 | 0 s |
| `test_10_secrets` | 6 | 6 | 0 | 0 | 0 s |
| `test_11_phi_in_logs` | 4 | 4 | 0 | 0 | 3 s |
| `test_12_rbac_least_privilege` ❌ | 6 | 3 | 3 | 0 | 0 s |
| `test_13_nightly_summary` | 3 | 3 | 0 | 0 | 8 s |

### Failures

| Test | First line of the message |
|---|---|
| `test_12_rbac_least_privilege::test_no_owner_contributor_or_user_access_admin` | AssertionError: broad management-plane role(s) granted: ['Contributor'] |
| `test_12_rbac_least_privilege::test_only_data_plane_roles_from_the_allow_list` | AssertionError: roles outside the allow list: ['b24988ac-6180-42a0-ab88-20f7382dd24c'] |
| `test_12_rbac_least_privilege::test_every_role_assignment_is_scoped_to_one_resource` | AssertionError: role assignment(s) at resource-group scope: ["[guid(resourceGroup().id, resourceId('Microsoft.Web/sites', variables('appName')), variables('role |
