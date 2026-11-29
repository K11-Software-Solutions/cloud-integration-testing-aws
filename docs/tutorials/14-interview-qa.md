# 14 · Interview Q&A

> **Goal:** answer cloud testing questions clearly, with examples from this lab, and describe the lab honestly.
>
> **How to talk about this lab honestly:** it is a **lab**. You designed it, built it and ran it on LocalStack. Say that. Don't present it as production experience, don't say you "tested on AWS" if you mean LocalStack, and don't quote its timings as AWS numbers. Knowing exactly what an emulator can and cannot prove is itself a senior skill.

## The question you will be asked: "Describe your cloud testing experience."

Adapt this to your real history. The lab part below is accurate for this repository.

> "*[One or two sentences about your real work: the systems you test and how.]* To practise the cloud-native side properly, I built a lab that mirrors a healthcare claims intake on AWS managed services: a file lands in S3, an event goes through SQS to a Python Lambda that validates rows, valid claims go to DynamoDB, invalid rows to a rejects queue, a load-complete message goes to SNS, there's a nightly EventBridge schedule and an API Gateway API with the key in Secrets Manager. It's all one CloudFormation template.
>
> I run it locally on LocalStack in Docker, so there's no AWS bill, and the same template can deploy to a real account. The pytest suite, 88 tests, covers the end-to-end data, the API, SNS through a test subscription, CloudWatch logs by correlation id, idempotency when an event is delivered twice, poison files reaching the DLQ after three tries, timeouts and transient failures being retried, throttling handled offline with botocore's Stubber, secrets kept out of code and environment variables, and no PHI in logs. IAM is checked statically, because the free LocalStack image doesn't enforce IAM. I'm clear about that limit.
>
> I planted ten realistic defects, things like a non-idempotent handler, a missing DLQ, PHI in logs and an over-broad IAM policy, and every one is caught by at least one test. CI runs clean mode on a LocalStack service container and has a job that must fail with the defects on.
>
> What I haven't done in that lab is the non-functional side on real AWS: performance, autoscaling, real throttling limits, IAM enforcement, X-Ray and alarms. I have a written plan for those in a sandbox account."

Why this works: specific services, specific test types, a real finding, and an honest boundary. If they ask "on AWS or locally?", the answer is already there.

## Part 1: Concepts

**1. How is testing a serverless, event-driven app different from testing a web app?**
It's asynchronous and distributed. After an upload I can't assert immediately; I poll for the specific outcome with a timeout. Messages can be duplicated or retried, so I test idempotency and the DLQ. Much of the behaviour is configuration (timeouts, retries, permissions), so I test the deployed configuration too. And I can't debug production, so I test that logs and correlation ids are good enough to troubleshoot with.

**2. How do you wait for an asynchronous result without flaky tests?**
Poll for the exact thing I'll assert on, with backoff and a timeout, and return the value so there is no race. On timeout, report what I waited for and the last value seen. Never a fixed sleep. For "nothing else should happen", wait for evidence the event was processed, then assert.

**3. What is at-least-once delivery, and how do you test for it?**
The platform guarantees a message arrives, but maybe more than once. I replay the same event on purpose and check the result is unchanged. In my lab, a non-idempotent handler left the claims table looking perfect (items are keyed by claim id) but sent the load-complete notification twice and doubled the batch counts. Only tests on the side effects caught it.

**4. What's a dead-letter queue and how do you test it?**
Where SQS moves a message after `maxReceiveCount` failed receives. I send a poison file and check it reaches the DLQ after exactly the agreed number of attempts (I read the attempt count from the logs), that it left no partial data, and that the queue has a redrive policy at all. I also send a file that fails once and then succeeds, because that is the only way to catch a `maxReceiveCount` of 1.

**5. How do Lambda timeout and SQS visibility timeout interact?**
If a message becomes visible again while the first invocation is still running, a second invocation starts on it. AWS rejects a visibility timeout shorter than the function timeout when you create the trigger, and advises at least six times the timeout. I test the ratio on the deployed stack, and I test a timed-out attempt is retried and loads exactly once.

**6. How do you test throttling when the emulator doesn't throttle?**
Two levels. Offline, with botocore's Stubber, I feed the writer the exact responses AWS sends: a `ProvisionedThroughputExceededException`, and a 200 with `UnprocessedItems`. I check it retries with backoff and fails loudly when throttling doesn't stop. Real limits and scaling I'd test on a sandbox AWS account with a load test and the throttle metrics.

**7. How do you test IAM least privilege?**
Statically: no wildcard actions or resources, an allow list of actions per function, no managed policies, trust policy only for Lambda, and the same checks on the policies IAM actually stored. Plus Access Analyzer and cfn-lint or Checkov in CI. Enforcement (that a call outside the policy is denied) needs real AWS; LocalStack's free image doesn't enforce IAM, so I don't claim it.

**8. How do you keep secrets out of code and configuration?**
Generate the secret in Secrets Manager, give the function only its ARN, read it at runtime. Tests check the template has no literal, no function environment variable contains the value or looks like a secret, a scanner finds no literals in the source, and the value never appears in logs.

**9. How do you test that PHI doesn't leak into logs?**
I generate the test data, so I know every name and date of birth I uploaded. After the run I search every log line for those exact values. I always include invalid rows, because the leak in my lab was in the "row rejected" log line, which only runs for invalid rows.

**10. What does LocalStack not tell you?**
Performance, cold starts, scaling and concurrency limits, real throttling, IAM enforcement in the free tier, X-Ray, and whether alarms fire. Also, its behaviour can differ in details: in my lab the log filter matched more lines than CloudWatch would, so my log adapter filters on the client side.

## Part 2: Scenarios

**11. A client says their file from this morning didn't load. Walk me through it.**
Batch record by id first. If there's none, check the object exists and matches the notification filter, then the intake queue and the DLQ. Then the logs by correlation id or batch id: three "file failed" lines with attempts 1–3 and a UTF-8 error means a corrupt file in the DLQ. After the fix, re-drive it. Then add whatever check would have caught it earlier, for example an alarm on DLQ depth.

**12. Duplicate emails went out to a client for one file. What do you look for?**
At-least-once delivery without an idempotency guard. Check the logs for two "load complete" lines with the same batch id, and whether the second came from a retry after a timeout or a duplicate event. Fix with a conditional write on a batch record keyed by the file and its ETag, and make subscribers de-duplicate by batch id.

**13. Everything is green but production lost claims under load. How could that happen?**
`BatchWriteItem` returning `UnprocessedItems` that the code ignores: the call "succeeded". Or a query that reads only the first page. Both pass small tests. I test them with Stubber and with paginated results, and I reconcile totals across sources after loads.

**14. How do you put this in CI?**
Offline tests first, then the full suite on a LocalStack service container, then a job that switches on the planted defects and must fail with exit code 1. A real-AWS stage would use OIDC to a sandbox account, with teardown in `if: always()`.

**15. How would this look on Azure or GCP?**
Blob Storage or Cloud Storage, Service Bus or Pub/Sub with their dead-letter features, Functions or Cloud Run functions, Cosmos DB or Firestore, Key Vault or Secret Manager, managed identities or service accounts, and Log Analytics with KQL or Cloud Logging. My tests talk to small interfaces, so the core is four adapter classes. When I actually built the Azure version, the waits, oracle and most assertions carried over, but event shapes, settings checks and IAM-to-RBAC needed per-cloud tests, and Azure's ETag behaviour changed my idempotency key. On GCP, Pub/Sub needs at least 5 delivery attempts before dead-lettering.

**16. How do you report results from these tests?**
Per audience. Reviewers get a per-file table on the CI job page. Whoever fixes a failure gets an HTML or Allure report where each failed test carries its "cloud context": the files it uploaded and the CloudWatch log lines written while it ran, so the failure explains itself. Allure sorts failures into categories like "timed out waiting for the cloud" versus "data mismatch", which separates environment trouble from product bugs. And every run keeps an evidence folder (logs, messages, tables, deployed template) as a build artifact, so nobody has to re-run to investigate.

## Part 3: Quick definitions

| Term | One-line answer |
|---|---|
| Idempotent | Doing it twice has the same effect as once |
| Visibility timeout | How long SQS hides a received message before it can be retried |
| `maxReceiveCount` | Receives (including the first) before SQS moves a message to the DLQ |
| Partial batch response | `batchItemFailures`: only the failed messages in a batch are retried |
| Eventual consistency | Readers may briefly see old data; GSIs are always eventually consistent |
| Correlation id | One id in every log line and message about one unit of work |
| Least privilege | Only the actions and resources a function needs |
| Cold start | The extra time when Lambda starts a new execution environment |

**Back to:** [README](../../README.md)
