# 12 · CI with GitHub Actions

> **Goal:** run the whole suite on every pull request against LocalStack in a service container, and prove in CI that the tests can fail.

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

## Evidence from every CI run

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
