<p align="center">
  <img src="docs/images/k11_logo.png" alt="K11 Software Solutions" width="120">
</p>

<h1 align="center">Cloud Integration Testing on AWS: Beginner to Advanced</h1>

<p align="center">
  A hands-on learning path from K11 Tech Lab for end-to-end testing of an application built from AWS managed services: a healthcare <b>claims intake</b> (S3 → SQS → Lambda → DynamoDB, rejects queue, SNS, dead-letter queue, EventBridge schedule, API Gateway, Secrets Manager), ten planted defects, 88 pytest tests and a mapping to Azure and Google Cloud.
  <br>Runs on a laptop with <b>LocalStack in Docker: no AWS account, no bill</b>. An optional real-AWS path is described and clearly marked <b>NOT RUN</b>.
</p>

<p align="center">
  <a href="docs/Cloud_Integration_Testing_AWS_Guide.pdf"><b>📘 Download the PDF guide</b></a> ·
  <a href="#learning-path">Learning path</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="results/sample/defect_matrix.md">Defect matrix</a> ·
  <a href="docs/tutorials/14-interview-qa.md">Interview Q&amp;A</a>
  <br><a href="docs/Cloud_Integration_Testing_Azure_Manual.pdf"><b>📗 Azure manual (PDF)</b></a> ·
  <a href="#azure-version">Azure version</a> ·
  <a href="results/azure/sample/defect_matrix.md">Azure defect matrix</a>
</p>

---

![Claims intake on AWS managed services](docs/images/architecture.png)

## What's inside

| Folder | Contents |
|---|---|
| [`docs/tutorials/`](docs/tutorials/) | 15 Markdown tutorials (00–14) with hands-on steps, self-checks and answers |
| [`infra/`](infra/) | One CloudFormation template for the whole stack, the deploy script (LocalStack or AWS), the defect catalogue |
| [`app/claims_app/`](app/claims_app/) | The three Python 3.12 Lambda functions (validator, nightly summary, claims API) and their shared code |
| [`cloudtest/`](cloudtest/) | The test layer: small interfaces (storage, queue, table, logs, notifications), AWS and Azure adapters, `wait_until`; a GCP sketch |
| [`tests/`](tests/) | 88 pytest tests in 14 files, one per test type |
| [`data/`](data/) | Synthetic claims generator (seeded; no real patient data) |
| [`perf/`](perf/) | k6 functional smoke script for the API |
| [`scripts/`](scripts/) | Run clean + defects modes and the per-defect matrix, k6 smoke, draw the images |
| [`results/sample/`](results/sample/) | Real outputs: clean vs defects summary, defect matrix, k6 smoke log, and per run an HTML report and the evidence |
| [`results/ci/latest/`](results/ci/latest/README.md) | Reports from the latest GitHub Actions run on `main`: HTML, Allure, JUnit and evidence |
| [`.github/workflows/`](.github/workflows/) | CI: offline tests, clean mode on a LocalStack service container, and a job where defects mode must fail |
| [`docs/Cloud_Integration_Testing_AWS_Guide.pdf`](docs/Cloud_Integration_Testing_AWS_Guide.pdf) | The whole path as a designed PDF guide |
| **Azure version** | |
| [`docs/azure/`](docs/azure/) | 13 Markdown chapters (00–12) for the Azure version |
| [`app/azure_functions/`](app/azure_functions/) | Four Python 3.12 Azure Functions (Service Bus, HTTP and timer triggers) and their Dockerfile |
| [`infra/azure/`](infra/azure/) | `main.bicep` (and its compiled `main.json`), the local deploy to the emulators, the Azure defect catalogue, the Event Grid stand-in |
| [`azure_tests/`](azure_tests/) | 68 pytest tests in 13 files, mirroring `tests/` |
| [`results/azure/sample/`](results/azure/sample/) | Real outputs on the emulators: summary, defect matrix, and per run an HTML report and the evidence |
| [`docs/Cloud_Integration_Testing_Azure_Manual.pdf`](docs/Cloud_Integration_Testing_Azure_Manual.pdf) | The Azure manual as a designed PDF |

## Quick start

You need **Docker** and **Python 3.10+** (checked with Docker 28.1 and Python 3.11). See [Tutorial 01](docs/tutorials/01-localstack-setup.md).

```powershell
docker compose up -d                     # LocalStack 4.14.0 on http://localhost:4566
pip install -r requirements.txt          # boto3, pytest, requests, PyYAML

python -m pytest -m offline              # unit, throttling and static IAM tests: no LocalStack needed
python -m pytest                         # deploys the stack; clean mode: every test passes
python -m pytest --mode defects          # all 10 defects on: many tests fail, on purpose
python -m pytest --defects D03           # one defect: which tests catch it?
python infra/deploy.py                   # just deploy, then explore with boto3 or the AWS CLI
```

> **About the LocalStack version.** Since 23 March 2026 the `latest` LocalStack image needs an auth token, and LocalStack's free plan is for non-commercial use. This lab pins `localstack/localstack:4.14.0`, the last community image that runs without a token. It gets no security updates, so run it only locally or on throwaway CI runners. It does not enforce IAM and has no X-Ray, which is why those topics are covered as static checks and a real-AWS outline. Details in [Tutorial 01](docs/tutorials/01-localstack-setup.md).

## Reports

Every run can produce four reports (details in [Tutorial 12](docs/tutorials/12-ci-github-actions.md#reports-who-reads-what)):

| Report | How | What it is for |
|---|---|---|
| **HTML** (pytest-html) | `python -m pytest --html=results/report.html --self-contained-html` | One file to open in a browser. Every failed test has a **Cloud context** attachment: each file it uploaded or checked, with its batch record and every CloudWatch log line about it |
| **Allure** | `--alluredir=results/allure-results`, then `npx -y allure-commandline@2.36.0 generate …` | Features per test file, failure categories (timed out waiting for the cloud, PHI or secret exposure, least-privilege violation, data mismatch), environment, the same Cloud context |
| **Per-file summary** | `python -m cloudtest.reporting results/junit.xml` | A markdown table by test file plus the first line of each failure; CI puts it on the job page |
| **Evidence folder** | `LAB_EVIDENCE_DIR=results/my-run` | CloudWatch logs, SNS, rejects and DLQ messages, tables, settings and the deployed template ([what's in it](results/sample/README.md)) |

CI uploads the HTML report, the Allure report and the evidence as build artifacts. The published runs in [`results/sample/runs/`](results/sample/runs/) each include `report.html` and `summary-by-file.md`.

## The scenario

A client sends a daily **claims file**. It lands in an S3 bucket; an S3 event goes to an SQS queue; a Python Lambda validates each row. Valid claims go to **DynamoDB**, invalid rows to an SQS **rejects queue** with reason codes, and an **SNS** topic announces "load complete" with the counts. Files that fail three times go to a **dead-letter queue**. An **EventBridge** schedule runs a nightly summary Lambda, and an **API Gateway** REST API serves claims and batches, with its API key in **Secrets Manager**. Every function logs JSON lines with a correlation id to **CloudWatch Logs**.

All data is **synthetic** (generated with a seed; made-up names such as "Avery Testwell"). There is no real patient data (PHI) in this repository.

## What the tests cover

| Area | Tests |
|---|---|
| End to end | Upload → batch record, every claim field by field (exact decimals), API responses |
| Messages | Rejects queue reasons; one SNS message with the right counts (via a test SQS subscription) |
| Logs | One CloudWatch Logs search by correlation id shows the whole journey; every line carries the id |
| Idempotency | The same S3 event replayed twice, the same file uploaded twice, a genuine correction reloaded |
| Poison and DLQ | Corrupt files reach the DLQ after exactly 3 attempts and leave no partial data |
| Retries and timeouts | A transient failure and a timed-out attempt are retried and load once; visibility ≥ 6 × timeout |
| Throttling | `UnprocessedItems` and throttling errors handled, tested offline with botocore's Stubber |
| Secrets | Not in the template, code, environment variables or logs |
| PHI | No member name or date of birth in any log line, message or API response |
| IAM | Least privilege as **static policy checks** (template and deployed policies), clearly labelled: not enforcement |
| Schedule | Nightly rule wiring; the summary reconciled against the table and the batch records |

## The planted defects

| Id | Defect | Tests failed (of 88) | Caught in |
|---|---|---|---|
| D01 | Non-idempotent handler | 3 | `06_idempotency`, `13_nightly_summary` |
| D02 | Missing dead-letter queue | 5 | `07_poison_and_dlq`, `08_retry_and_timeout` |
| D03 | PHI written to logs | 2 | `11_phi_in_logs` |
| D04 | Over-broad IAM policy | 4 | `12_iam_least_privilege` |
| D05 | Wrong retry and timeout settings | 5 | `07_poison_and_dlq`, `08_retry_and_timeout` |
| D06 | Hard-coded secret | 3 | `10_secrets` |
| D07 | Unhandled throttling | 5 | `09_throttling` |
| D08 | Wrong load-complete counts | 5 | `02_e2e_load`, `03_api`, `04_rejects_and_sns`, `13_nightly_summary` |
| D09 | API returns PHI | 1 | `03_api` |
| D10 | Correlation id missing from logs | 10 | `05_logs_and_tracing`, `06_idempotency`, `07_poison_and_dlq`, `08_retry_and_timeout`, `11_phi_in_logs` |

Each defect was switched on **alone** on a freshly deployed stack ([`results/sample/defect_matrix.md`](results/sample/defect_matrix.md)). Every defect is caught by at least one test.

## Learning path

| # | Tutorial | Code | You will learn |
|---|---|---|---|
| **Part 1 · Fundamentals and setup** ||||
| 00 | [Fundamentals of cloud-native testing](docs/tutorials/00-fundamentals.md) | – | What changes: async, eventual consistency, at-least-once, config as code; the test pyramid |
| 01 | [Set up LocalStack and run the lab](docs/tutorials/01-localstack-setup.md) | `docker-compose.yml`, `infra/deploy.py` | Start LocalStack, deploy, push a file by hand, run both modes |
| 02 | [Architecture and test design](docs/tutorials/02-architecture-and-test-design.md) | `infra/template.yaml`, `cloudtest/ports.py` | Risks per hop, rejects vs DLQ, the oracle, tests on small interfaces |
| **Part 2 · End-to-end testing** ||||
| 03 | [Event-driven end-to-end tests and waits](docs/tutorials/03-event-driven-e2e-and-waits.md) | `cloudtest/wait.py`, `conftest.py` | Poll-until with backoff, never sleep; testing that nothing happens; collectors |
| 04 | [Data checks: DynamoDB and the API](docs/tutorials/04-data-checks-dynamodb-and-api.md) | `test_02`, `test_03` | Field-by-field checks, exact decimals, pagination, API contract, reconciliation |
| 05 | [Logs, metrics and traces](docs/tutorials/05-logs-metrics-traces.md) | `test_05` | Correlation ids, structured logs, a troubleshooting walk-through, what metrics and X-Ray add |
| **Part 3 · Failure, security and privacy** ||||
| 06 | [Retries, DLQ and idempotency](docs/tutorials/06-retries-dlq-idempotency.md) | `test_06`, `test_07` | Poison files, `maxReceiveCount`, transient failures, duplicate events, conditional writes |
| 07 | [Timeouts and throttling](docs/tutorials/07-timeouts-and-throttling.md) | `test_08`, `test_09` | Timed-out attempts, visibility vs timeout, `UnprocessedItems`, Stubber |
| 08 | [IAM and secrets](docs/tutorials/08-iam-and-secrets.md) | `test_10`, `test_12` | Least-privilege static checks (not enforcement), secrets in env vars and logs |
| 09 | [PHI and PII in logs](docs/tutorials/09-phi-pii-in-logs.md) | `test_11` | Exact-value search for leaks, risky paths in test data, data protection on AWS |
| 10 | [The defect hunt](docs/tutorials/10-defect-hunt.md) | `--mode defects` | Find ten planted cloud bugs from test failures |
| **Part 4 · Real AWS, CI and other clouds** ||||
| 11 | [Non-functional testing on real AWS](docs/tutorials/11-non-functional-on-real-aws.md) | `perf/k6_smoke.js` | What LocalStack cannot tell you; performance, scaling, throttling, IAM enforcement, X-Ray, alarms (**outline, NOT RUN**) |
| 12 | [CI with GitHub Actions](docs/tutorials/12-ci-github-actions.md) | `.github/workflows/` | LocalStack service container; HTML, Allure and per-file reports with cloud context; a job where defects mode must fail; OIDC for real AWS |
| 13 | [Mapping to Azure and Google Cloud](docs/tutorials/13-azure-gcp-mapping.md) | `cloudtest/azure`, `cloudtest/gcp` | Every service and test mapped; emulators; what changes in the adapters |
| **Part 5 · Interview** ||||
| 14 | [Interview Q&A](docs/tutorials/14-interview-qa.md) | – | "Describe your cloud testing experience" with an honest lab framing; 16 questions with answers |

## Azure version

The same claims intake rebuilt from Azure managed services, with its own suite and its own manual ([PDF](docs/Cloud_Integration_Testing_Azure_Manual.pdf), [chapters](docs/azure/)). It runs on **Microsoft's local emulators in Docker: no Azure subscription, no bill**.

![Claims intake on Azure managed services](docs/images/architecture_azure.png)

Blob Storage → Event Grid `BlobCreated` → Service Bus queue (3 deliveries, then `$DeadLetterQueue`) → Python Azure Function → Cosmos DB, a rejects queue and a Service Bus topic; a timer trigger for the nightly summary; an HTTP-triggered API with its key behind a Key Vault reference; managed identity and data-plane RBAC roles, all in one Bicep file.

```powershell
pip install -r requirements.txt
python -m pytest azure_tests -m offline       # throttling and static Bicep/RBAC checks: no Docker needed
python -m pytest azure_tests                  # deploys to the emulators, then every test (clean mode)
python -m pytest azure_tests --mode defects   # all ten Azure defects on: tests fail on purpose
python infra/azure/deploy_local.py --down     # stop the emulators
```

| Emulated locally | Stand-in or static check only |
|---|---|
| Blob Storage (Azurite 3.38.0), Service Bus (emulator 2.0.1), Cosmos DB (emulator vnext-EN20261019), the **real** Azure Functions host (4.1055.300) | Event Grid (a 60-line stand-in that sends the same event), Key Vault and RBAC (checked in the compiled template; no emulator enforces RBAC), Application Insights (logs read from the host console; the KQL adapter is written but not run) |

> **Licence terms.** Starting the Service Bus emulator and SQL Server accepts Microsoft's licence terms for those images (`ACCEPT_EULA=Y` in [`docker-compose.azure.yml`](docker-compose.azure.yml)). Read them first.

What did not port from AWS, and why it matters, is the subject of [chapter 00](docs/azure/00-what-changes-on-azure.md): event and message shapes, settings checks, IAM becoming RBAC, and three behaviour differences that changed the code (Azure blob ETags change on every write, Service Bus redelivers at once, Cosmos DB has no cross-partition batch write).

Real runs on the emulators ([`results/azure/sample/summary.md`](results/azure/sample/summary.md), evidence for every run in [`results/azure/sample/runs/`](results/azure/sample/runs/)). Lab results with synthetic data, not measurements of Azure:

| Mode | Tests | Passed | Failed | Wall time (incl. deploy) |
|---|---|---|---|---|
| clean | 68 | 68 | 0 | 147 s |
| defects (all ten on) | 68 | 38 | 30 | 635 s |
| each defect alone | 10 runs | | 1 to 9 failed per defect | see the [Azure matrix](results/azure/sample/defect_matrix.md) |

Every Azure defect is caught by at least one test. GitHub Actions runs the same suite on every pull request.

| # | Chapter | You will learn |
|---|---|---|
| 00 | [What changes on Azure, and what doesn't](docs/azure/00-what-changes-on-azure.md) | Service mapping; what carried over; what had to be rewritten; real vs stand-in |
| 01 | [Local setup: the Azure emulators](docs/azure/01-local-setup-emulators.md) | The containers, "deploy" without Azure, the Event Grid stand-in, version traps |
| 02 | [Architecture and test design](docs/azure/02-architecture-and-test-design.md) | The flow, risks per hop, static vs behaviour checks |
| 03 | [Event-driven end-to-end tests and waits](docs/azure/03-event-driven-e2e-and-waits.md) | Polling, settle once, test-owned subscriptions, Event Grid event shape |
| 04 | [Data checks in Cosmos DB and the API](docs/azure/04-data-checks-cosmos-and-api.md) | Partition keys, cross-partition queries, money as strings, the API contract |
| 05 | [Logs and tracing](docs/azure/05-logs-and-tracing.md) | Application Insights and KQL, the local log stand-in, correlation ids |
| 06 | [Retries, dead-lettering and idempotency](docs/azure/06-retries-dead-letter-idempotency.md) | Delivery count, `$DeadLetterQueue`, the ETag trap, lease owners |
| 07 | [Timeouts, locks and throttling](docs/azure/07-timeouts-locks-throttling.md) | Lock vs function timeout, worker restarts, HTTP 429, an SDK trap |
| 08 | [RBAC, managed identity and Key Vault](docs/azure/08-rbac-identity-key-vault.md) | Data-plane roles, scopes, Key Vault references, static vs enforced |
| 09 | [PHI in logs and the defect hunt](docs/azure/09-phi-and-defect-hunt.md) | Ten planted Azure defects and the tests that catch them |
| 10 | [Real Azure (outline, NOT RUN)](docs/azure/10-real-azure-not-run.md) | What only a subscription shows; a safe plan to test it |
| 11 | [CI and reports](docs/azure/11-ci-and-reports.md) | Emulators in GitHub Actions, the Bicep build check, reports |
| 12 | [Interview Q&A for Azure](docs/azure/12-interview-qa-azure.md) | An honest lab framing and 14 questions with answers |

## How it was checked

Real runs on Windows 11, Docker 28.1, Python 3.11, boto3 1.44.13, LocalStack 4.14.0 community image ([`results/sample/summary.md`](results/sample/summary.md)):

| Mode | Tests | Passed | Failed | Wall time (incl. deploy) |
|---|---|---|---|---|
| clean | 88 | 88 | 0 | 196 s |
| defects (all ten on) | 88 | 56 | 32 | 670 s |
| each defect alone | 10 runs | | 1 to 10 failed per defect | see the [matrix](results/sample/defect_matrix.md) |

- **Evidence for every run** is in [`results/sample/runs/`](results/sample/runs/): full pytest output, JUnit XML, every CloudWatch log line the functions wrote, the SNS, rejects and DLQ messages, the batches table, queue and function settings, the deployed template and the LocalStack container log ([what each file is](results/sample/README.md)).
- **GitHub Actions** reproduces the same numbers on a GitHub-hosted runner (clean 88/88; all defects 56 passed, 32 failed). The reports of the latest `main` run (HTML, Allure, JUnit and evidence) are committed in [`results/ci/latest/`](results/ci/latest/README.md); refresh them with `python scripts/fetch_ci_reports.py`.
- k6 2.4.0 functional smoke against the local API: [`results/sample/k6_smoke.txt`](results/sample/k6_smoke.txt). Functional checks only; LocalStack timings are not AWS performance numbers.
- Wall times are laptop timings, dominated by deliberate waits (the 30-second SQS visibility timeout between retries).
- **Not run:** anything on a real AWS account ([tutorial 11](docs/tutorials/11-non-functional-on-real-aws.md) is an outline): performance, autoscaling, real throttling, IAM enforcement, X-Ray, CloudWatch alarms. IAM is covered by static policy checks only, because the free LocalStack image does not enforce IAM. Nothing was run on a real Azure subscription or on Google Cloud: the Azure version runs on local emulators ([Azure version](#azure-version)), its real-Azure chapter is an outline, and the GCP adapters are sketches.

## Pro edition

This repository is free (MIT) and stays that way. A paid **Pro edition** adds:

- the **Google Cloud** version of the claims lab (Pub/Sub push and dead-letter topics, Cloud Run functions, Firestore, Secret Manager, Terraform), on local emulators, with 70 tests and its own PDF manual;
- a **graded hidden-defect challenge**: you get a feature as a written spec, write the tests, and a grader runs them against ten builds that each hide a defect. Catch 7 of 10 with no false alarms to earn a certificate with a verification id.

Coming next: a Kubernetes edition (Kafka or Redpanda, MinIO and Postgres, fully local). To get access, or for team workshops, contact [K11 Software Solutions](https://github.com/K11-Software-Solutions).

## About

Created by **Kavita Jadhav**, Founder & CEO of [K11 Software Solutions](https://github.com/K11-Software-Solutions) (K11 Tech Lab). Companion repos: [etl-elt-data-pipeline-testing](https://github.com/K11-Software-Solutions/etl-elt-data-pipeline-testing), [responsible-ai-bedrock-testing](https://github.com/K11-Software-Solutions/responsible-ai-bedrock-testing), [jmeter-performance-and-load-testing](https://github.com/K11-Software-Solutions/jmeter-performance-and-load-testing) and [k6-performance-and-load-testing](https://github.com/K11-Software-Solutions/k6-performance-and-load-testing).

## License

[MIT](LICENSE) © 2026 K11 Software Solutions. The code, tutorials and PDF guide may be used, copied and changed freely, including commercially, as long as the copyright notice is kept. The licence does not cover the K11 name or logo. LocalStack, k6 and the AWS, Azure and Google Cloud names belong to their owners; this repository is not affiliated with them.
