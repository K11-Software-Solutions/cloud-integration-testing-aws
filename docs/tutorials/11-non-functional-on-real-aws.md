# 11 · Non-functional testing on real AWS (outline, NOT RUN)

> **Goal:** know what LocalStack cannot tell you, and have a concrete plan for testing it on a real AWS account.
>
> **Status: NOT RUN.** Nothing in this chapter was run for this repository. There are no AWS results in this repo, and none of the numbers below are measurements. The plan is written so that you can run it on your own account.

## What LocalStack can and cannot tell you

| Question | LocalStack 4.14 (this lab) | Needs real AWS |
|---|---|---|
| Is the wiring right (events, queues, permissions written, settings)? | Yes | |
| Does the data arrive correctly? Do retries, the DLQ and idempotency work? | Yes | |
| Are secrets and PHI kept out of code, env and logs? | Yes | |
| How fast is it? p95/p99 latency, cold starts | No (laptop timings) | Yes |
| What happens at 10× volume: concurrency, autoscaling, queue age | No | Yes |
| Real throttling: DynamoDB, Lambda concurrency, API Gateway stage limits | No (not enforced) | Yes |
| Does IAM actually **deny** what the policy does not allow? | No (not enforced in the free image) | Yes |
| X-Ray traces and the service map | No (not in the free image) | Yes |
| Do CloudWatch alarms fire and notify? | Not used in this lab | Yes |
| Cost per 1,000 claims | No | Yes |

## The functional smoke that *was* run: k6 against LocalStack

`perf/k6_smoke.js` sends 20 iterations from 2 virtual users to the local API and checks status codes, the claim id, the absence of PHI, and the 401/404 paths. It was run with k6 2.4.0 in Docker (`python scripts/k6_smoke.py`); the output is in `results/sample/k6_smoke.txt`.

It is **functional only**. It proves the script, the auth header and the checks are right, so the same script is ready for AWS. Its response times are laptop numbers for a local emulator and say nothing about API Gateway or Lambda performance.

## Plan: deploy to a sandbox account

1. Use a **dedicated sandbox account** (AWS Organizations) with a **budget alarm** (for example US$20) and a clear owner. Never test in a production account.
2. Deploy the same template:
   ```powershell
   aws s3 mb s3://<your-artifact-bucket>
   python infra/deploy.py --target aws --artifact-bucket <your-artifact-bucket> --region us-east-1
   ```
   Fault injection (`AllowChaos`) is off on AWS by default, so the retry and timeout behaviour tests will fail there. To run them in the sandbox only, set `$env:LAB_ALLOW_CHAOS="true"` before deploying.
3. Run the functional suite against it: `python -m pytest --target aws`. Expect to adjust waits (real cold starts) and to add a cleanup step.
4. **Tear down** when finished: `python infra/deploy.py --target aws --delete`.

## Plan: performance and scaling

| Test | How | Pass criteria (agree these with the team first) |
|---|---|---|
| Ingestion throughput | Upload N files of M rows in a burst (a script that uses `put_object` in parallel) | All files COMPLETE within the agreed window (for example the nightly batch window); no DLQ messages |
| Queue backlog | Watch `ApproximateAgeOfOldestMessage` and `ApproximateNumberOfMessagesVisible` during the burst | Oldest message age stays under the agreed limit |
| Lambda scaling | Watch `ConcurrentExecutions`, `Throttles`, `Duration` p99 | No throttles below the agreed peak; p99 duration well under the 5 s timeout |
| API latency | Run `perf/k6_smoke.js` with a load profile (ramping arrival rate) against the AWS URL | p95 under the agreed SLO at the agreed request rate; error rate under the agreed level |
| Cold starts | Compare `Init Duration` in REPORT lines after idle periods | Within the agreed budget; decide whether provisioned concurrency is worth the cost |
| API Gateway throttling | Exceed the stage limit (10 req/s, burst 20) on purpose | Clients get 429 with a clear message; nothing else breaks |
| DynamoDB throttling | Use a provisioned-capacity copy of the table with low capacity, push a burst | No claims lost (writer retries `UnprocessedItems`); throttling visible in metrics |

## Plan: IAM enforcement

For each role, call one action it should **not** have, from inside the function (a test-only invocation) or with `sts:AssumeRole` into the role from a test principal, and assert `AccessDenied`:

| Role | Try | Expect |
|---|---|---|
| Validator | `dynamodb:DeleteItem` on the claims table; `s3:PutObject` to the inbound bucket | `AccessDenied` |
| Summary | `dynamodb:Scan` on the claims table; `s3:GetObject` on the inbound bucket | `AccessDenied` |
| API | `dynamodb:PutItem`; `secretsmanager:GetSecretValue` on any other secret | `AccessDenied` |

Also run **IAM Access Analyzer** (policy validation and unused-access findings) and the IAM **policy simulator** (`aws iam simulate-principal-policy`) on each role.

## Plan: tracing, alarms and data protection

- Turn on **X-Ray active tracing** for the three functions and API Gateway tracing; check that one request produces one trace across API Gateway → Lambda → DynamoDB, and that the correlation id is added as an annotation.
- Create the alarms listed in tutorial 05 (DLQ depth > 0, oldest message age, Lambda errors and throttles). Test each: cause the condition (send a poison file), assert the alarm goes to `ALARM` and the SNS notification arrives, then clear it.
- Add a **CloudWatch Logs data protection policy** to the log groups and check a planted synthetic value is masked.

## What to report

For each run: date, region, account type (sandbox), template commit, data volume, results against the agreed criteria, cost from Cost Explorer, and what was **not** tested. Label the numbers with the environment; they are not production numbers unless they came from production.

## Self-check

1. Your k6 smoke run on LocalStack shows a p95 of a few milliseconds. What can you say about production latency?
2. Why use a separate sandbox account with a budget alarm?
3. How do you test that IAM *denies* an action?

<details><summary>Answers</summary>

1. Nothing. It is a laptop emulator. The run only shows the script and checks work.
2. To limit blast radius and cost: a mistake cannot touch production, and a runaway loop (for example a poison message with no DLQ) triggers the budget alarm.
3. Make the call as that role on real AWS (or a platform that enforces IAM) and assert `AccessDenied`; complement it with Access Analyzer and the policy simulator.

</details>

**Next:** [12 · CI with GitHub Actions](12-ci-github-actions.md)
