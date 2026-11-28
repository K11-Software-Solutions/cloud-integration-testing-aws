# 12 · CI with GitHub Actions

> **Goal:** run the whole suite on every pull request against LocalStack in a service container, prove in CI that the tests can fail, and produce reports that let someone understand a failure without re-running it.

## The workflow: `.github/workflows/cloud-integration-tests.yml`

| Job | Runs | Must |
|---|---|---|
| `offline` | `pytest -m offline` (unit, throttling, static IAM) | pass, in seconds, before anything else starts |
| `clean` | Full suite against LocalStack, clean mode | pass every test |
| `defects-are-caught` | Full suite with all ten defects on | **fail**, with pytest exit code 1 and at least 10 failed tests |

`clean` and `defects-are-caught` both wait for `offline` (`needs: offline`): a broken unit test stops the run before two LocalStack jobs spend minutes.

## LocalStack as a service container

```yaml
services:
  localstack:
    image: localstack/localstack:4.14.0          # pinned (see tutorial 01)
    ports: ["4566:4566"]
    env:
      SERVICES: s3,sqs,sns,dynamodb,lambda,logs,apigateway,events,scheduler,secretsmanager,iam,sts,cloudformation
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock   # LocalStack starts a container per Lambda function
    options: >-
      --health-cmd "curl -sf http://localhost:4566/_localstack/health"
      --health-interval 5s --health-timeout 5s --health-retries 30
```

Notes:

- The **health check** makes GitHub wait until LocalStack answers before the steps start.
- The **Docker socket** volume is what lets Lambda run. Without it the stack deploys but every invocation fails.
- The job **pre-pulls** `public.ecr.aws/lambda/python:3.12`, so the first test does not spend its wait budget on a 500 MB download.
- Credentials are the dummy `test`/`test` values set at the workflow level, with `AWS_ENDPOINT_URL=http://localhost:4566`. There are **no AWS secrets** in this workflow, and the workflow token is read-only (`permissions: contents: read`).

## Reports: who reads what

A test run has several readers, and each needs a different view:

| Reader | Question | Report |
|---|---|---|
| Reviewer of a pull request | "Did it pass, and if not, where?" | The **job summary** on the GitHub run page: a table per test file and the first line of each failure |
| Engineer fixing a failure | "What did the cloud actually do?" | The **HTML report**, with a *Cloud context* attachment on every failed test |
| QA lead | "Which areas are failing, is it the product or the environment?" | The **Allure report**: features, failure categories, environment |
| CI tools and dashboards | "Machine-readable results" | **JUnit XML** |
| Anyone, weeks later | "Show me the evidence" | The **evidence folder** (below) |

### Run them yourself

```powershell
# pytest-html and allure-pytest are in requirements.txt
pip install -r requirements.txt

# One HTML file; open it in a browser
python -m pytest --html=results/report.html --self-contained-html

# Raw Allure results, then the Allure report (needs Java 8+; checked with Java 21)
python -m pytest --alluredir=results/allure-results
npx -y allure-commandline@2.36.0 generate results/allure-results -o results/allure-report --clean
npx -y allure-commandline@2.36.0 open results/allure-report

# Per-file markdown summary from JUnit XML (what CI puts on the job page)
python -m pytest --junitxml=results/junit.xml
python -m cloudtest.reporting results/junit.xml
```

### The "Cloud context" attachment

A failed assertion tells you *what* is wrong. The cloud's logs tell you *why*. So `conftest.py` attaches, to every failed test (in both the HTML and the Allure report):

- each file the test uploaded or checked (through `wait_complete`, `settle`, `sns_for`, `rejects_for`, `dlq_for`, or the `loaded` fixture), with its batch record and **every** log line about it since the session started, matched by correlation id or batch id;
- any other log lines written while the test ran (the newest 200; runtime START/END lines left out).

Why every line about the file, not just the lines written during the test? Because the lines that explain a failure are often written long before the test that checks them. The fault files are uploaded by a session fixture at the start; the first version of this attachment only looked at the test's own time window and showed **0 lines** for exactly the failures that needed them. Tracking which files a test touches fixed that.

Real example from the D05 run (`results/sample/runs/D05/report.html`): the transient-failure test fails with `a file that fails once must not end up in the DLQ`, and its Cloud context shows the batch status `IN_PROGRESS`, then `file received … attempt 1`, `chaos: failing the first attempt on purpose`, `file failed, SQS will retry it … attempt 1`, and nothing after that. There was never an attempt 2, which points straight at `maxReceiveCount: 1`. The attachment is built in `cloudtest/reporting.py`; if building it fails, the test result is not changed.

### What the Allure report adds

- **Features**: one per test file ("Idempotency", "Poison messages and DLQ", "IAM least privilege (static)" …), under the epic "Cloud integration testing".
- **Environment**: target, mode, active defects, LocalStack image and Python version (`environment.properties`).
- **Categories** (`categories.json`) sort failures by kind: *Timed out waiting for the cloud* (a `WaitTimeout`), *PHI or secret exposure*, *Least-privilege violation (static check)*, *Data or contract mismatch*, and *Unexpected exception* (Allure's "broken": the code raised something that is not an assertion, as the throttling tests do under D07).
- **Tags** `mode:clean` or `mode:defects` and `defects:D05`, so runs can be told apart.

Allure can also show **history and trends** across runs, if each new report is generated with the previous report's `history` folder copied into the results first. This repository does not publish a report site, so that part is not set up here.

### In CI

The `clean` job writes JUnit XML, an HTML report and Allure results, builds the Allure report, and adds the per-file table to the job summary. The `defects-are-caught` job writes JUnit XML and an HTML report and adds its own table, so you can see *which* tests failed with the defects on. Everything is uploaded as build artifacts (`test-results-clean`, `test-results-defects`), kept for 14 days. Download an artifact, unzip it, and open `report-clean.html` or `allure-report/index.html` (the Allure report needs to be served: `npx allure-commandline@2.36.0 open allure-report`).

Artifacts expire after 14 days. To keep a run's reports as permanent evidence, `python scripts/fetch_ci_reports.py` downloads them (latest completed run on `main` by default, or `--run <id>`) into `results/ci/latest/`, with a README that names the run, commit and job results and adds the per-file tables. The repository holds the reports of the latest `main` run this way; on that run GitHub's runner reproduced the laptop numbers exactly (clean 88/88; all defects 56 passed, 32 failed).

### Evidence from every CI run

Both LocalStack jobs set `LAB_EVIDENCE_DIR`, so the test session saves the CloudWatch logs, the SNS, rejects and DLQ messages, the batches table, queue settings, function configuration and the deployed template. The jobs upload them (with the JUnit XML) as build artifacts kept for 14 days. When a CI run fails, download the artifact and read the logs for the failing batch's correlation id, instead of re-running and hoping.

## Why a job that must fail

A test suite that never fails proves nothing. If someone weakens a test (`assert True`, a wait that swallows errors, a skipped file), clean mode still passes. The `defects-are-caught` job turns every planted defect back on and fails the build if the suite does **not** fail:

```bash
set +e
python -m pytest --mode defects -q -p no:cacheprovider | tee defects.txt
code=${PIPESTATUS[0]}
if [ "$code" -eq 0 ]; then echo "Defects mode passed, so the tests did NOT catch the planted defects."; exit 1; fi
if [ "$code" -ne 1 ]; then echo "pytest exit code $code means an error, not test failures."; exit 1; fi
```

Exit code 1 means "tests failed"; 2–5 mean pytest itself had a problem (bad option, collection error). Only 1 counts as success here. The job also requires at least 10 failed tests, so a run where only one unrelated test fails does not count.

## Making it faster

- Put the slow fault files first (already done: `fault_batches`), so their 30-second retries overlap with the other tests.
- Use `pytest -m offline` as a pre-commit hook or a first job.
- Run the per-defect matrix (`scripts/run_both_modes.py`) nightly or on demand, not on every PR: it deploys the stack eleven times.

## A real-AWS stage (outline, not set up here)

For a deploy to a sandbox account, use **GitHub OIDC** (`aws-actions/configure-aws-credentials` with `role-to-assume`) instead of long-lived access keys; scope the role's trust policy to this repository and branch; run `python infra/deploy.py --target aws`, the functional suite, and a teardown step that runs even on failure (`if: always()`). Tutorial 11 covers what to test there.

## Self-check

1. Why does the defects job check for exit code exactly 1?
2. What goes wrong if the Docker socket is not mounted into LocalStack?
3. Why use OIDC instead of an access key secret for a real-AWS stage?

<details><summary>Answers</summary>

1. Exit code 1 means tests ran and some failed (what we want). Other non-zero codes mean pytest could not run properly, which would wrongly look like "defects caught".
2. CloudFormation creates the functions, but LocalStack cannot start a container to run them, so every invocation fails and the end-to-end tests time out.
3. OIDC gives short-lived credentials per run, tied to the repository and branch; there is no long-lived key to leak or rotate.

</details>

**Next:** [13 · Mapping to Azure and Google Cloud](13-azure-gcp-mapping.md)
