"""AWS adapters for the cloudtest ports, built on boto3. They work against LocalStack and real AWS alike;
only the endpoint and credentials differ (see AwsSession)."""
import json
import os
import time
from decimal import Decimal

import boto3
from boto3.dynamodb.types import TypeDeserializer

from ..ports import LogEvent, Message

LOCALSTACK_URL = "http://localhost:4566"


class AwsSession:
    def __init__(self, target="localstack", region="us-east-1"):
        self.target, self.region = target, region
        kw = {"region_name": region}
        if target == "localstack":
            kw.update(aws_access_key_id="test", aws_secret_access_key="test")
            self.endpoint = os.environ.get("AWS_ENDPOINT_URL", LOCALSTACK_URL)
        else:
            self.endpoint = None
        self._session = boto3.session.Session(**kw)
        self._clients = {}

    def client(self, name):
        if name not in self._clients:
            self._clients[name] = self._session.client(name, endpoint_url=self.endpoint)
        return self._clients[name]


class S3Store:
    def __init__(self, s3, bucket):
        self.s3, self.bucket = s3, bucket

    def put(self, key, body, metadata=None):
        return self.s3.put_object(Bucket=self.bucket, Key=key, Body=body, Metadata=metadata or {})["ETag"].strip('"')

    def get(self, key):
        return self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def exists(self, key):
        try:
            self.s3.head_object(Bucket=self.bucket, Key=key)
            return True
        except self.s3.exceptions.ClientError:
            return False


class SqsQueue:
    def __init__(self, sqs, url):
        self.sqs, self.url = sqs, url

    def send(self, body):
        return self.sqs.send_message(QueueUrl=self.url, MessageBody=body)["MessageId"]

    def receive(self, max_messages=10, wait_seconds=1):
        r = self.sqs.receive_message(QueueUrl=self.url, MaxNumberOfMessages=max_messages, WaitTimeSeconds=wait_seconds,
                                     MessageSystemAttributeNames=["All"], MessageAttributeNames=["All"])
        return [Message(m["MessageId"], m["Body"], {**m.get("Attributes", {}), "_receipt": m["ReceiptHandle"]})
                for m in r.get("Messages", [])]

    def delete(self, message):
        self.sqs.delete_message(QueueUrl=self.url, ReceiptHandle=message.attributes["_receipt"])

    def approximate_depth(self):
        a = self.sqs.get_queue_attributes(QueueUrl=self.url, AttributeNames=[
            "ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible"])["Attributes"]
        return {"visible": int(a["ApproximateNumberOfMessages"]), "in_flight": int(a["ApproximateNumberOfMessagesNotVisible"])}

    def attributes(self):
        return self.sqs.get_queue_attributes(QueueUrl=self.url, AttributeNames=["All"])["Attributes"]


class MessageCollector:
    """Drains a queue the tests own and keeps every message, so several tests can look at the same messages
    (receiving from SQS hides a message from everyone else, so tests must not each receive on their own)."""

    def __init__(self, queue, parse=json.loads):
        self.queue, self.parse, self.seen = queue, parse, []

    def drain(self):
        while True:
            batch = self.queue.receive(10, wait_seconds=1)
            if not batch:
                return self.seen
            for m in batch:
                self.seen.append({"id": m.id, "body": self.parse(m.body), "attributes": m.attributes})
                self.queue.delete(m)

    def matching(self, predicate):
        self.drain()
        return [m for m in self.seen if predicate(m)]


class SnsTestSubscription(MessageCollector):
    """Subscribe a test-owned SQS queue to an SNS topic. The production system is not changed; the test just
    becomes one more subscriber, the same way a downstream team would."""

    def __init__(self, session, topic_arn, name="claims-lab-test-sink"):
        sqs, sns = session.client("sqs"), session.client("sns")
        url = sqs.create_queue(QueueName=name)["QueueUrl"]
        arn = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
        policy = {"Version": "2012-10-17", "Statement": [{
            "Effect": "Allow", "Principal": {"Service": "sns.amazonaws.com"}, "Action": "sqs:SendMessage",
            "Resource": arn, "Condition": {"ArnEquals": {"aws:SourceArn": topic_arn}}}]}
        sqs.set_queue_attributes(QueueUrl=url, Attributes={"Policy": json.dumps(policy)})
        sqs.purge_queue(QueueUrl=url)
        self.subscription_arn = sns.subscribe(TopicArn=topic_arn, Protocol="sqs", Endpoint=arn,
                                              ReturnSubscriptionArn=True)["SubscriptionArn"]
        self._sns, self._sqs, self.url = sns, sqs, url
        super().__init__(SqsQueue(sqs, url), parse=self._unwrap)

    @staticmethod
    def _unwrap(body):
        envelope = json.loads(body)  # SNS -> SQS wraps the message in an envelope
        return {"subject": envelope.get("Subject"), "message": json.loads(envelope["Message"]),
                "message_attributes": {k: v.get("Value") for k, v in envelope.get("MessageAttributes", {}).items()},
                "raw": body}

    def messages(self):
        return self.drain()

    def close(self):
        self._sns.unsubscribe(SubscriptionArn=self.subscription_arn)
        self._sqs.delete_queue(QueueUrl=self.url)


_deser = TypeDeserializer()


def plain(item):
    return {k: _deser.deserialize(v) for k, v in item.items()} if item else None


class DynamoTable:
    def __init__(self, ddb, name):
        self.ddb, self.name = ddb, name

    def get(self, key):
        r = self.ddb.get_item(TableName=self.name, Key={k: {"S": v} for k, v in key.items()}, ConsistentRead=True)
        return plain(r.get("Item"))

    def query_index(self, index, attribute, value):
        items, kw = [], {"TableName": self.name, "IndexName": index, "KeyConditionExpression": "#a = :v",
                         "ExpressionAttributeNames": {"#a": attribute}, "ExpressionAttributeValues": {":v": {"S": value}}}
        while True:
            page = self.ddb.query(**kw)
            items += [plain(i) for i in page["Items"]]
            if "LastEvaluatedKey" not in page:
                return items
            kw["ExclusiveStartKey"] = page["LastEvaluatedKey"]


class CloudWatchLogSearch:
    """Search CloudWatch Logs. The server-side filter narrows the search; the exact match is done here,
    because filter-pattern support differs between LocalStack and AWS (and between pattern types)."""

    def __init__(self, logs):
        self.logs = logs

    def all_events(self, sources, since_ms=0):
        events = []
        for group in sources:
            kw = {"logGroupName": group, "startTime": since_ms}
            try:
                while True:
                    page = self.logs.filter_log_events(**kw)
                    events += [LogEvent(e["timestamp"], e["message"], group) for e in page["events"]]
                    if not page.get("nextToken"):
                        break
                    kw["nextToken"] = page["nextToken"]
            except self.logs.exceptions.ResourceNotFoundException:
                continue
        return sorted(events, key=lambda e: e.timestamp_ms)

    def search(self, text, sources, since_ms=0):
        return [e for e in self.all_events(sources, since_ms) if text in e.message]


def json_lines(events):
    """Parse the JSON log lines our functions write; skip runtime lines (START, END, REPORT)."""
    out = []
    for e in events:
        line = e.message.strip()
        if line.startswith("{"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def now_ms():
    return int(time.time() * 1000)


def to_decimal(v):
    return v if isinstance(v, Decimal) else Decimal(str(v))
