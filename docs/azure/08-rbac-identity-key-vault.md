# 08 · RBAC, managed identity and Key Vault

> **Goal:** test least privilege and secret handling on Azure, and be exact about what a static check proves and what it doesn't.

## No keys in the app

The Azure design has **no keys or connection strings in the function app at all**:

- The function app has a **system-assigned managed identity**.
- Every client in `claims_azure/common.py` connects with `DefaultAzureCredential` and an endpoint when no connection string is set. On Azure none is set.
- Storage (`allowSharedKeyAccess: false`), Service Bus (`disableLocalAuth: true`) and Cosmos DB (`disableLocalAuth: true`) have their keys switched off, so even a leaked key would not work.
- The Service Bus trigger uses `ServiceBusConnection__fullyQualifiedNamespace`, the identity-based form of the connection setting.

Locally the emulators only understand their development keys, so `deploy_local.py` passes connection strings. That is the one place where local and Azure differ on purpose, and it is in one function (`app_settings`) with a comment.

## Least privilege with built-in roles

Each permission is a role assignment: a **role** (what) given to a **principal** (who) at a **scope** (on what). `main.bicep` assigns only data-plane roles, each scoped to one resource:

| Role | Scope | Why |
|---|---|---|
| Storage Blob Data Reader | container `inbound` | read uploaded files |
| Storage Blob Data Contributor | container `reports` | write summaries |
| Storage Blob Data Contributor | the storage account | the Functions host's own state (timer locks); noted in the template as the one wider grant |
| Azure Service Bus Data Receiver | queue `intake` | the trigger |
| Azure Service Bus Data Sender | queue `rejects`, topic `load-complete` | publish |
| Key Vault Secrets User | the one secret | resolve the API key reference |
| Cosmos DB Built-in Data Contributor (a Cosmos `sqlRoleAssignment`) | database `claimslab` | read and write claims and batches |

Event Grid's system topic has its own identity with Azure Service Bus Data Sender on the intake queue only.

## The static RBAC tests

`azure_tests/test_12_rbac_least_privilege.py` reads the **compiled** template (`infra/azure/main.json`, built from `main.bicep` by `bicep build` in CI) together with the deployment parameters:

1. no Owner, Contributor or User Access Administrator assignment;
2. only roles from the allow list above;
3. every assignment has an explicit scope (an assignment without one applies to the whole resource group);
4. Cosmos data access is scoped to the one database;
5. local keys are off on storage, Service Bus and Cosmos DB;
6. the function app uses a managed identity and HTTPS only.

D04 turns on `grantBroadAccess`, which adds Contributor on the resource group: tests 1, 2 and 3 fail.

**Read the label.** These tests check what the template *grants*. None of the emulators enforce Azure RBAC, so nothing here proves Azure *denies* a call outside the grants. Enforcement needs a real subscription: deploy, then try an action the identity should not have (for example, write to `inbound`) and expect `AuthorizationFailed` / 403. Chapter 10 has that test written out. Saying this clearly in an interview is a strength, not a weakness.

## Key Vault references

The API key is a Key Vault secret. The function app setting is not the key but a reference:

```
API_KEY = @Microsoft.KeyVault(SecretUri=https://<vault>.vault.azure.net/secrets/claims-api-key/<version>)
```

The platform resolves it with the app's identity (Key Vault Secrets User on that secret) and passes the value to the process. Anyone who lists the app settings in the portal or with `az functionapp config appsettings list` sees the reference, not the key.

`test_10_secrets.py`:

- the template's `API_KEY` setting is a Key Vault reference, and the deployment passes no literal (D06 passes one);
- no other app setting looks like a key or connection string;
- Key Vault uses RBAC and soft delete;
- a small scanner finds no secret literals in the function code or the Bicep;
- the API key in use does not appear anywhere in the repository (under D06 it does: the literal in `infra/azure/defects.py`);
- the key never appears in any log line.

There is no Key Vault emulator. Locally the key is generated at deploy time and passed straight to the app, which stands in for the resolved reference. Testing the reference itself (wrong secret name, missing role, a disabled secret version) needs a real vault.

## Exercise

Remove the `scope:` line from the `readInbound` role assignment in `main.bicep`, rebuild with `az bicep build --file infra/azure/main.bicep`, and run `pytest azure_tests -m offline`. Which test fails, and what would that assignment grant on Azure?

<details><summary>Answer</summary>

`test_every_role_assignment_is_scoped_to_one_resource` fails. Without a scope, the role assignment applies at the deployment's scope, the resource group, so the identity could read every blob container in every storage account in that group.

</details>

**Next:** [09 · PHI in logs and the defect hunt](09-phi-and-defect-hunt.md)
