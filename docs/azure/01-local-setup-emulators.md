# 01 · Local setup: the Azure emulators

> **Goal:** run the Azure version of the lab on your laptop, know what each container is, and know the two traps that cost the most time when this lab was built.

## What you need

- Docker Desktop with about 6 GB of memory for Docker (SQL Server alone wants 2 GB).
- Python 3.11 or newer, and `pip install -r requirements.txt` (it includes the Azure SDK packages).
- No Azure subscription. Nothing here talks to Azure.

## Start it

```
python infra/azure/deploy_local.py          # renders the settings, starts and resets the emulators (about 2 minutes)
python -m pytest azure_tests --no-deploy    # run the tests against what is running
python infra/azure/deploy_local.py --down   # stop and remove the containers
```

`python -m pytest azure_tests` on its own deploys first, so a test run always starts from clean data. Use `--no-deploy` while you iterate on a test.

## The containers (docker-compose.azure.yml)

| Container | Image (pinned) | What it does |
|---|---|---|
| `claims-lab-azurite` | `azure-storage/azurite:3.38.0` | Blob Storage: `inbound` and `reports` containers. The Functions host also keeps timer locks here |
| `claims-lab-sqlserver` | `mssql/server:2022-CU28-ubuntu-22.04` | Storage for the Service Bus emulator (it needs a SQL Server) |
| `claims-lab-servicebus` | `azure-messaging/servicebus-emulator:2.0.1` | Queues `intake` and `rejects`, topic `load-complete` with subscription `lab-tests` |
| `claims-lab-cosmos` | `cosmosdb/linux/azure-cosmos-emulator:vnext-EN20261019` | Cosmos DB NoSQL API: database `claimslab`, containers `claims` and `batches` |
| `claims-lab-functions` | built from `azure-functions/python:4.1055.300-9-python3.12` | The **real** Azure Functions host running `app/azure_functions` |
| `claims-lab-eventgrid-shim` | built from `python:3.12-slim` | The Event Grid stand-in |

**Licence terms.** The Service Bus emulator and SQL Server start only with `ACCEPT_EULA=Y`, which accepts Microsoft's licence terms for those two images. The compose file sets it and says so at the top. Read the terms before you start them.

## What "deploy" means without Azure

On Azure, `main.bicep` creates resources and gives the function app its settings. The emulators can't run Bicep, so `infra/azure/deploy_local.py` takes the **same parameters** (`infra/azure/defects.py`, `CLEAN_PARAMETERS`) and writes them into each emulator's own format:

| Parameter | Azure (main.bicep) | Locally |
|---|---|---|
| `maxDeliveryCount`, `lockDuration` | Service Bus queue properties | `.azure-lab/servicebus-config.json` (the emulator reads it at start) |
| `functionTimeout`, `maxAutoLockRenewalDuration` | app settings that override host.json | `.azure-lab/functions.env` |
| `apiKeyLiteral` | Key Vault reference, or a literal (defect D06) | a random key, or the literal |
| `grantBroadAccess` | an extra role assignment (defect D04) | nothing: no emulator enforces RBAC |

Then it resets the data (deletes and recreates the Cosmos database, empties the blob containers, restarts the Service Bus emulator, whose data does not survive a restart) and waits until the Functions host reports all four functions loaded. The outputs go to `.azure-stack.json`. Everything under `.azure-lab/` and `.azure-stack.json` is git-ignored: they hold generated keys.

## The Event Grid stand-in

Event Grid has no emulator. On Azure, an Event Grid system topic on the storage account delivers `Microsoft.Storage.BlobCreated` events for `*.csv` blobs in `inbound` to the intake queue. Locally, `infra/azure/eventgrid_shim/shim.py` lists the container every second and sends the same event (Event Grid schema) for each new or changed blob. Its limits are written at the top of the file: it polls (up to a second of delay), and it sends each event once, while Event Grid is at-least-once. That's why the idempotency tests send duplicates on purpose.

## Trap 1: an image that is "latest" but old

The first image tried was `azure-functions/python:4.1036.0-python3.12`. Its Service Bus trigger failed with `Connection refused` over and over. The cause: that image ships extension bundle 4.12, whose Service Bus client is older than the emulator's `UseDevelopmentEmulator=true` connection-string option, so it tried a TLS connection the emulator doesn't offer. Installing a newer bundle on that old host failed differently (`Error binding gRPC service 'SettlementService'`). A host from the same month as the bundle (4.1055.300, which ships bundle 4.41.4) fixed both.

Lesson for testers: **pin exact versions, and when an emulator "doesn't work", check the client library version first.** The Dockerfile records this in a comment so the next person doesn't repeat it.

## Trap 2: metadata names and keys

- Azure blob metadata names must be valid C# identifiers. `correlation-id` (which works on S3) is rejected; this lab uses `correlation_id`.
- The emulators use **published development keys** (the Azurite account key and the Cosmos DB emulator key are the same on every machine). They are in `cloudtest/azure/emulators.py`, labelled as such. They are not secrets and they only work against emulators. The secret scanner in `azure_tests/test_10_secrets.py` scans the app and the template, not that file.

## Check it is up

```
curl http://localhost:5300/health                       # Service Bus emulator: 200
curl http://localhost:8081/                             # Cosmos DB emulator
docker logs claims-lab-functions | findstr "validator"  # Windows; use grep elsewhere
```

## Exercise

Run `python infra/azure/deploy_local.py --defects D05`, open `.azure-lab/servicebus-config.json` and `.azure-lab/functions.env`, and find the three values D05 changed. Then redeploy clean.

<details><summary>Answer</summary>

`MaxDeliveryCount` becomes 1 in the intake queue; `AzureFunctionsJobHost__functionTimeout` becomes `00:01:00`; `AzureFunctionsJobHost__extensions__serviceBus__maxAutoLockRenewalDuration` becomes `00:00:00`.

</details>

**Next:** [02 · Architecture and test design](02-architecture-and-test-design.md)
