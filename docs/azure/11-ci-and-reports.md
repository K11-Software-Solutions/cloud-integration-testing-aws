# 11 · CI and reports

> **Goal:** run the Azure suite on every pull request in GitHub Actions, prove the planted defects are caught, and give each reader the report they need.

## The jobs

`.github/workflows/cloud-integration-tests.yml` has three AWS jobs (offline, clean, defects-are-caught) and three Azure jobs:

| Job | What it does | Pass condition |
|---|---|---|
| `azure-offline` | builds `main.bicep` with the Bicep CLI, checks the committed `main.json` matches, runs `pytest azure_tests -m offline` | build succeeds, compiled template unchanged, tests pass |
| `azure-clean` | `deploy_local.py` starts the emulators on the runner, then the full Azure suite | every test passes |
| `azure-defects-are-caught` | the same with `--mode defects` | pytest **must exit 1** with at least 10 failures |

The emulators run with `docker compose` in a job step rather than as `services:`, because the Service Bus emulator needs its configuration file mounted and the Functions image is built from this repository. The runner already has Docker.

Why check that `main.json` matches `main.bicep`? The static tests read `main.json`. If someone edits the Bicep and forgets to rebuild, the tests would check an old template and pass. The job rebuilds and fails on any difference.

## Reports

The same reporting code as the AWS suite (`cloudtest/reporting.py`):

| Reader | Report |
|---|---|
| A reviewer on the pull request | per-file pass/fail table in the job summary |
| Whoever fixes a failure | `report-azure-clean.html` / Allure, where each failed test has a **Cloud context**: the files it touched, their batch records and every log line about them |
| Anyone investigating later | the evidence folder: function logs, topic, rejects and dead-letter messages, the batches container, the Service Bus entities, the function app settings (keys masked) and the deployment parameters |

All of it is uploaded as build artifacts (`test-results-azure-clean`, `test-results-azure-defects`).

## Running everything locally

```
python scripts/run_azure_modes.py          # clean, defects, and one run per defect -> results/azure/sample/
python scripts/run_azure_modes.py --quick  # clean and defects only
```

Each run writes its evidence into `results/azure/sample/runs/<run>/` and the script writes `summary.md`, `defect_matrix.md` and `results.json`.

**Next:** [12 · Interview Q&A for Azure](12-interview-qa-azure.md)
