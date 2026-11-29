# 10 · What only a real Azure subscription can tell you (outline, NOT RUN)

> **Goal:** know exactly which questions the emulators cannot answer, and have a concrete, safe plan for answering them in a sandbox subscription.
>
> **Status: NOT RUN.** Nothing in this chapter was executed for this repository. `main.bicep` is compiled by `bicep build` in CI and its compiled form is checked by static tests, but it has never been deployed. Treat the commands below as a plan, not as results.

## What the emulators cannot show

| Question | Why the emulators can't answer it |
|---|---|
| Does RBAC actually deny what it should? | No emulator enforces Azure RBAC |
| Does the Key Vault reference resolve? | No Key Vault emulator |
| Does Event Grid deliver, filter and retry as configured? | No Event Grid emulator; the lab uses a stand-in |
| Do logs reach Log Analytics, and how fast? | No local Application Insights |
| Do alerts fire (dead-letter count, function failures)? | No Azure Monitor locally |
| Throughput, Cosmos DB RU limits, 429 rates under load | The Cosmos emulator doesn't throttle like a real account |
| Cold starts, scale-out, concurrency on the chosen plan | The local host is one container |
| Network rules (private endpoints, firewalls) | Not part of the local setup |

## Deploy to a sandbox

Use a subscription with nothing else in it and a budget alert. Then:

```
az login
az group create -n claims-lab-rg -l westeurope
az deployment group what-if -g claims-lab-rg -f infra/azure/main.bicep      # review first
az deployment group create  -g claims-lab-rg -f infra/azure/main.bicep
cd app/azure_functions && func azure functionapp publish <functionAppName>   # needs Azure Functions Core Tools
```

Before publishing, copy `app/claims_app/validation.py` into `app/azure_functions/claims_app/` (the Dockerfile does that locally). The template uses Linux Consumption to stay short; Microsoft recommends Flex Consumption for new apps, and Linux Consumption is being retired, so switch the plan for anything long-lived.

## Point the tests at it

The adapters already take a credential. A real-Azure `Lab` would build them with `DefaultAzureCredential` and the template outputs instead of the emulator connection strings, and use `LogAnalyticsSearch(workspace_id, credential)` instead of `ContainerLogSearch`. The test identity needs: Storage Blob Data Contributor on `inbound` (to upload), Data Reader on `reports`; Service Bus Data Receiver on the rejects queue, the dead-letter sub-queue and a test subscription the test creates on the topic; Cosmos DB Built-in Data Reader; Log Analytics Reader. Chaos is off on Azure (`ALLOW_CHAOS=false`), so skip the fault-injection tests or deploy a separate test stage with it on.

## Tests to add on a real subscription

**RBAC enforcement.** With the function app's identity (or a test identity given the same roles), try something outside the grants, for example uploading to `inbound` with only Data Reader, and expect HTTP 403 `AuthorizationPermissionMismatch`. Then remove the Key Vault Secrets User assignment and check the API starts failing with a clear error, not silently accepting every key.

**Key Vault reference.** Check the app setting's resolved status (the portal and `az webapp config appsettings list` show whether each reference resolved). Rotate the secret and check the app picks up the new version within the documented refresh window.

**Event Grid.** Upload `x.txt` (must not trigger), `inbound/x.csv` in another container (must not trigger) and a `.csv` in `inbound` (must trigger). Disable the queue briefly and check Event Grid retries and then dead-letters per the subscription's retry policy.

**Observability.** Upload a file and wait until its correlation id appears in `AppTraces`; record the ingestion delay you see. Put an alert on the intake queue's dead-letter message count, send a poison file, and check the alert fires.

**Load.** Use a load tool (k6 or JMeter) against the API and a script that uploads N files per minute. Watch Cosmos DB normalized RU consumption and 429 counts, function execution counts and duration, and Service Bus active and dead-letter message counts. Agree pass criteria in advance (for example, "no dead-lettered good files, p95 file-to-COMPLETE time under X").

**Teardown.** `az group delete -n claims-lab-rg --yes` at the end, in CI in an `if: always()` step. Key Vault soft delete keeps the vault name reserved for 7 days (the template sets the minimum), so use the random suffix the template already adds.

## In CI

A real-Azure stage would log in with OpenID Connect (a federated credential on an app registration, no stored secret), deploy to a fresh resource group named after the run, run the suite with the real-Azure lab, and always delete the group. It would run on a schedule or by hand, not on every pull request, because it costs money and takes minutes.

**Next:** [11 · CI and reports](11-ci-and-reports.md)
