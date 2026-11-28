# Sample results and evidence

Everything in this folder was produced by real runs of this repository on LocalStack 4.14.0 (community image) on a Windows 11 laptop, with `python scripts/run_both_modes.py` and `python scripts/k6_smoke.py`. These are **lab results** with synthetic data. They are not measurements of AWS.

| File | What it is |
|---|---|
| [`summary.md`](summary.md) | Clean mode vs defects mode: tests, passed, failed, wall time, and the failing tests with every defect on |
| [`defect_matrix.md`](defect_matrix.md) | One run per defect (only that defect on): which tests caught it |
| [`results.json`](results.json) | The same data, machine-readable |
| [`k6_smoke.txt`](k6_smoke.txt) | k6 functional smoke against the local API (functional checks only, not performance) |
| [`runs/`](runs/) | The evidence for every run, one folder per run (see below) |

## What each `runs/<run>/` folder holds

`runs/clean`, `runs/defects` (all ten on) and `runs/D01` … `runs/D10` (one defect on each). Each run deployed a fresh stack.

| File | Source |
|---|---|
| `report.html` | The pytest-html report for the run (open it in a browser). Each failed test has a **Cloud context** attachment: each file it uploaded or checked, with its batch record and every CloudWatch log line about it |
| `summary-by-file.md` | Passed and failed per test file, and the first line of each failure message |
| `pytest-output.txt` | The full pytest output (`-v -rfE --tb=short`): every test's result and, for failures, the assertion message |
| `junit.xml` | The same results as JUnit XML (what CI tools read) |
| `cloudwatch-logs/claims-lab-*.log` | Every CloudWatch Logs event the three Lambda functions wrote during the session, including the runtime's START/END/REPORT lines |
| `sns-load-complete-messages.json` | Every message the SNS topic delivered to the test subscription |
| `rejects-queue-messages.json` | Every message on the rejects queue (invalid rows with reasons) |
| `dlq-messages.json` | Every message that reached the dead-letter queue (the S3 events of files that failed too often) |
| `batches-table.json` | The batches table at the end of the session (status, counts, ETag, correlation id per file) |
| `uploaded-batches.json` | Every file the tests uploaded, its correlation id and how it settled (`complete`, `dlq` or `timeout`) |
| `queue-attributes.json` | Intake, DLQ and rejects queue settings and depths at the end |
| `function-configuration.json` | The three functions' deployed configuration (runtime, timeout, environment variables) |
| `deployed-template.json` | The CloudFormation template exactly as deployed, with that run's infrastructure defects applied |
| `stack.json` | Stack outputs, active defects and deploy time |
| `localstack-container.log` | The LocalStack container's own log for the session |

Notes for reading them:

- The API key is replaced with `<api-key>` everywhere. (In `D06`, the planted literal key is visible in the template and environment on purpose: that is the defect.)
- In runs with `D03` the validator log contains **synthetic** member names and dates of birth (made-up names such as "Avery Testwell"). That leak is the defect the PHI tests catch. There is no real patient data anywhere.
- Timestamps in the CloudWatch log files are UTC.
