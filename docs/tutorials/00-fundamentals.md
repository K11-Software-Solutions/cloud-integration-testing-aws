# 00 · Fundamentals of cloud-native testing

> **Goal:** know what is different about testing an application built from AWS managed services, and the words you will hear in interviews: event-driven, eventual consistency, at-least-once, idempotency, dead-letter queue, least privilege.

## What "cloud-native" means here

A traditional application is one program with a database. You start it, call it, and read the database.

The claims application in this lab has **no server of its own**. It is built from managed services that AWS runs for you, wired together by events:

```
client file ──► S3 bucket ──(event)──► SQS intake queue ──► validation Lambda ──► DynamoDB (valid claims)
                                              │                     ├──────────► SQS rejects queue (invalid rows)
                                              ▼                     └──────────► SNS "load complete"
                                       SQS dead-letter queue
                                       (files that keep failing)

EventBridge schedule (06:00 UTC) ──► summary Lambda ──► S3 summaries/<date>.json
API Gateway ──► claims API Lambda ──► DynamoDB          (API key read from Secrets Manager)
```

Each arrow is a place where something can be lost, delayed, duplicated or misconfigured. Most cloud bugs are not in the code inside a function. They are **between** the services: a missing permission, a missing dead-letter queue, a timeout that does not fit the queue, an event delivered twice.

## Six things that change for a tester

| # | What changes | What it means for your tests |
|---|---|---|
| 1 | **Asynchronous.** Uploading a file returns at once; the work happens later. | You cannot assert right after the action. You **poll until** the result appears, with a timeout (tutorial 03). Never `sleep(30)`. |
| 2 | **Eventually consistent.** Different parts of the system see a change at different times. | Wait for the *specific* thing you check, and wait for in-flight work to settle before you reconcile totals. |
| 3 | **At-least-once delivery.** S3 events and SQS messages can arrive more than once. | Test that processing twice gives the same result (**idempotency**, tutorial 06). |
| 4 | **Failures are retried for you.** SQS makes a failed message visible again; after N tries it can move it to a dead-letter queue. | Test the unhappy paths on purpose: poison files, transient failures, timeouts (tutorials 06 and 07). |
| 5 | **Configuration is code.** Timeouts, retries, permissions and wiring live in the template, not in the function. | Test the configuration too: read it back from the deployed stack and check it (tutorials 01, 07, 08). |
| 6 | **You cannot attach a debugger to production.** | Logs, metrics and traces are your eyes. Test that they are good enough to troubleshoot with (tutorial 05). |

## The test pyramid for this lab

| Level | What | Needs | Where in the repo |
|---|---|---|---|
| Unit | Business rules, writer retry logic | Python only | `test_00`, `test_09` |
| Static | IAM policies, bucket settings, secrets in template | The template | `test_12` (and parts of 05, 10) |
| Configuration | The deployed stack is wired as designed | LocalStack | `test_01`, parts of 07, 08 |
| Integration / end to end | A file goes through every service; check the data, messages, logs and API | LocalStack | `test_02`–`test_08`, `test_10`, `test_11`, `test_13` |
| Non-functional | Performance, autoscaling, throttling limits, IAM enforcement, X-Ray, alarms | **Real AWS** | Tutorial 11 (outline, NOT RUN) |

The unit and static tests run in under a second. The end-to-end tests take about three minutes because they wait for real retries (the queue's 30-second visibility timeout). Put fast tests first in CI so a simple mistake fails in seconds.

## LocalStack in one paragraph

LocalStack is a Docker container that answers the AWS APIs on one local port (4566). boto3, the AWS CLI and CloudFormation talk to it as if it were AWS. Lambda functions really run (each in its own container). It is excellent for **functional** and **integration** tests. It is **not** AWS: it does not enforce IAM in the free image, has no real throttling or scaling, and its timings mean nothing for production. Tutorial 01 sets it up; tutorial 11 lists what only real AWS can tell you.

## Words to know

| Term | Meaning |
|---|---|
| Event-driven | Services react to events (an object was created, a message arrived) instead of being called directly. |
| Eventual consistency | After a change, readers may see old data for a short while; they all agree *eventually*. |
| At-least-once | A message is delivered one or more times; never zero (if things work), sometimes twice. |
| Idempotent | Doing it twice has the same effect as doing it once. |
| Visibility timeout | How long SQS hides a message after a consumer receives it. If it is not deleted in time, it reappears and is retried. |
| Dead-letter queue (DLQ) | Where SQS moves a message after `maxReceiveCount` failed receives, so it stops blocking the queue. |
| Poison message | A message that fails every time, whatever you do (for example, a corrupt file). |
| Correlation id | One id carried through every log line and message about one piece of work, so you can find all of it. |
| Least privilege | Each function gets only the permissions it needs, on only the resources it needs. |
| PHI | Protected health information: member names, dates of birth, and similar. Must not leak into logs. |

## Self-check

1. Why is `time.sleep(30)` a bad way to wait for a Lambda function to finish?
2. Name two things that can go wrong *between* services, with no bug in any function's code.
3. Which risks in this lab can LocalStack **not** test?

<details><summary>Answers</summary>

1. It is either too long (slow tests) or too short (flaky tests), and it fails with no useful message. Poll for the specific result with a timeout instead (tutorial 03).
2. Any two of: a missing or over-broad IAM permission; a queue with no dead-letter queue; a visibility timeout shorter than the function's run time (duplicates); an event delivered twice; an S3 notification filter that does not match the file names.
3. Real performance and cold starts, autoscaling and concurrency limits, real throttling, IAM enforcement (in the free image), X-Ray traces, and CloudWatch alarms. See tutorial 11.

</details>

**Next:** [01 · Set up LocalStack and run the lab](01-localstack-setup.md)
