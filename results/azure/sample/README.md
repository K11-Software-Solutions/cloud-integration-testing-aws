# Azure sample results and evidence

Everything in this folder was produced by real runs of `tests_azure/` on local emulators on a Windows 11 laptop, with `python scripts/run_azure_modes.py`. These are **lab results** with synthetic data. They are not measurements of Azure.

Emulators and host: Azurite 3.38.0, Service Bus emulator 2.0.1 (with SQL Server 2022 CU28), Cosmos DB emulator `vnext-EN20261019`, Azure Functions host `4.1055.300-9-python3.12`. Event Grid is replaced by the stand-in in `infra/azure/eventgrid_shim/`.

| File | What it is |
|---|---|
| [`summary.md`](summary.md) | Clean mode vs defects mode: tests, passed, failed, wall time, and the failing tests with every defect on |
| [`defect_matrix.md`](defect_matrix.md) | One run per defect (only that defect on): which tests caught it |
| [`results.json`](results.json) | The same data, machine-readable |
| [`runs/`](runs/) | The evidence for every run, one folder per run |

## What each `runs/<run>/` folder holds

`runs/clean`, `runs/defects` (all ten on) and `runs/D01` … `runs/D10` (one defect on each). Each run redeployed: fresh data, settings rendered for that run's defects.

| File | Source |
|---|---|
| `report.html` | The pytest-html report. Each failed test has a **Cloud context** attachment: each file it touched, its batch record and every log line about it |
| `summary-by-file.md` | Passed and failed per test file, and the first line of each failure |
| `pytest-output.txt` | Full pytest output (`-v -rfE --tb=short`) |
| `junit.xml` | The same results as JUnit XML |
| `function-logs/validator.log`, `api.log`, `summary.log` | Every structured log line the functions wrote during the session |
| `functions-host-console.log` | The Functions host's own console (trigger activity, timeouts, worker restarts) |
| `topic-load-complete-messages.json` | Every message the load-complete topic delivered to the test subscription, with subject and properties |
| `rejects-queue-messages.json` | Every message on the rejects queue |
| `dead-letter-messages.json` | Every message dead-lettered from the intake queue, with its dead-letter reason and delivery count |
| `batches-container.json` | The Cosmos DB batches container at the end (status, counts, content fingerprint, correlation id) |
| `uploaded-batches.json` | Every file the tests uploaded and how it settled (`complete`, `dlq` or `timeout`) |
| `servicebus-entities.json` | The Service Bus queues, topic and subscription exactly as configured for the run |
| `function-app-settings.json` | The function app settings for the run (connection strings and keys masked) |
| `deployment-parameters.json` | The parameters that would be given to `infra/azure/main.bicep` for this run |
| `functions.json` | What the Functions host reported about each function (bindings, trigger settings) |
| `stack.json` | Names, defects, parameters and deploy time |
| `servicebus-emulator.log`, `eventgrid-shim.log` | The Service Bus emulator's and the Event Grid stand-in's own logs |

Notes:

- The API key and the Functions master key are replaced with `<api-key>` and `<master-key>`. In `D06` the planted literal key is visible in the settings on purpose: that is the defect.
- In runs with `D03` the validator log contains **synthetic** member names and dates of birth. That leak is the defect the PHI tests catch. There is no real patient data anywhere.
- Timestamps in the logs are UTC.
