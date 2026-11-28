# 01 · Set up LocalStack and run the lab

> **Goal:** start LocalStack in Docker, deploy the claims stack to it, push one file through by hand, and run the test suite in clean mode and defects mode.

## What you need

| Tool | Checked with | Notes |
|---|---|---|
| Docker Desktop (or Docker Engine) | Docker 28.1 | LocalStack runs each Lambda function in its own container, so it needs the Docker socket |
| Python | 3.11 | `pip install -r requirements.txt` (boto3, pytest, requests, PyYAML) |
| Disk | about 2 GB | LocalStack image plus the Lambda Python 3.12 runtime image |

You do **not** need an AWS account, the AWS CLI, AWS SAM or Terraform.

## About the LocalStack version (read this once)

LocalStack changed its licensing in 2026. From **23 March 2026** the `localstack/localstack:latest` image needs a `LOCALSTACK_AUTH_TOKEN`, and LocalStack's free plan is for **non-commercial** use only. Older tags still run without a token.

This lab pins **`localstack/localstack:4.14.0`**, the last community image that starts without a token (Apache-2.0 licence). Two consequences:

- It gets **no more updates or security patches**. Run it on your own machine or a throwaway CI runner, never exposed to a network.
- What it covers is what this lab uses: S3, SQS, SNS, DynamoDB, Lambda, CloudWatch Logs, API Gateway (REST), EventBridge, Secrets Manager, IAM and STS (APIs only), and CloudFormation. It does **not** include X-Ray, and it does **not enforce** IAM policies. That is why the IAM tests in this lab are labelled *static policy checks* (tutorial 08).

If you prefer a current image, create a LocalStack account, set `LOCALSTACK_AUTH_TOKEN` in your shell (never in a file you commit), change the tag in `docker-compose.yml`, and check that your use fits their plan's terms. The lab was only run on 4.14.0.

## Step 1 · Start LocalStack

```powershell
docker compose up -d
curl http://localhost:4566/_localstack/health
```

The health output lists each service as `available` and shows `"edition": "community", "version": "4.14.0"`.

## Step 2 · Deploy the stack

```powershell
pip install -r requirements.txt
python infra/deploy.py
```

What `deploy.py` does, in order:

1. Deletes any old `claims-lab` stack (emptying its buckets first), so every run starts clean.
2. Zips `app/claims_app/` and uploads it to an artifacts bucket.
3. Loads `infra/template.yaml`, applies any planted *infrastructure* defects (none in clean mode), and creates the CloudFormation stack.
4. Waits for `CREATE_COMPLETE` and writes the outputs (bucket names, queue URLs, API id) to `.stack-outputs.json`.

On the lab laptop the first deploy took about 45 seconds; later deploys took 17 to 20 seconds (`deploy_seconds` in `results/sample/results.json`). The same script and template deploy to real AWS with `--target aws` (tutorial 11, not run).

## Step 3 · Push one file through by hand

PowerShell:

```powershell
$env:AWS_ACCESS_KEY_ID="test"; $env:AWS_SECRET_ACCESS_KEY="test"; $env:AWS_DEFAULT_REGION="us-east-1"
$env:AWS_ENDPOINT_URL="http://localhost:4566"
python data/generate_claims.py --valid 20 --invalid 5
python -c "import boto3; boto3.client('s3').upload_file('data/sample_claims.csv','claims-lab-inbound-000000000000-us-east-1','inbound/hand-001.csv', ExtraArgs={'Metadata':{'correlation-id':'corr-hand-001'}})"
```

Then look at each place the file goes (boto3 sends every call to LocalStack because `AWS_ENDPOINT_URL` is set):

```powershell
python -c "import boto3; print(boto3.client('dynamodb').get_item(TableName='claims-lab-batches', Key={'batch_id':{'S':'hand-001'}})['Item'])"
python -c "import boto3; print(boto3.client('dynamodb').scan(TableName='claims-lab-claims', Select='COUNT')['Count'])"
```

What we saw on the lab run with the 25-row sample file: the batch record showed `received 25, loaded 20, rejected 5, status COMPLETE` about **8 seconds** after the upload (the first run also starts the Lambda container). The rejects queue held 5 messages. CloudWatch Logs had three log groups, one per function.

> **LocalStack quirk found while building this lab:** a `filter_log_events` call with the pattern `"corr-smoke-001"` also returned the `START`, `END` and `REPORT` lines of the same invocation. Real CloudWatch Logs would not. The log adapter (`cloudtest/aws`) therefore filters on the client side too, so the tests behave the same on both.

## Step 4 · Run the tests

```powershell
python -m pytest -m offline          # 32 tests, no LocalStack needed, under a second
python -m pytest                     # clean mode: deploys, then every test should pass (about 3 minutes)
python -m pytest --mode defects      # all ten planted defects: many tests fail, on purpose
python -m pytest --defects D03       # one defect: which tests catch it?
python -m pytest --no-deploy -k api  # reuse the deployed stack, run only the API tests
```

The full comparison is in `results/sample/` (made by `python scripts/run_both_modes.py`).

To keep evidence of a run (CloudWatch logs, SNS, rejects and DLQ messages, the batches table, queue settings, function configuration and the deployed template), set a folder before running pytest:

```powershell
$env:LAB_EVIDENCE_DIR="results/my-run"; python -m pytest; Remove-Item Env:LAB_EVIDENCE_DIR
```

`results/sample/runs/` holds this evidence for every run behind the published results.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `Could not connect to the endpoint URL: http://localhost:4566` | LocalStack is not running | `docker compose up -d`, check `docker compose logs` |
| Stack fails at a Lambda resource | LocalStack cannot reach Docker | Check the `/var/run/docker.sock` volume in `docker-compose.yml` |
| First test run is slow | The Lambda runtime image is being pulled | Wait once; later runs reuse it |
| Docker Desktop on Windows stops with "initializing Inference manager … The file cannot be accessed by the system" | A stale socket file in `%LOCALAPPDATA%\Docker\run` (this happened while building the lab) | Quit Docker Desktop, rename that `run` folder, start Docker Desktop again |

## Self-check

1. Why does the deploy script delete and re-create the stack every time?
2. Which environment variable makes boto3 talk to LocalStack instead of AWS?
3. Why is the LocalStack image pinned to a version instead of `latest`?

<details><summary>Answers</summary>

1. So every test session starts from a known, empty state. Old items or queue messages from a previous run cannot make a test pass or fail by accident.
2. `AWS_ENDPOINT_URL` (supported by boto3 since 2023). Inside Lambda on LocalStack, the runtime sets it for you.
3. Reproducible tests (a new version can change behaviour), and because `latest` now needs an auth token. Pinning is good practice for any test dependency.

</details>

**Next:** [02 · Architecture and test design](02-architecture-and-test-design.md)
