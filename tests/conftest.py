"""Deploys the stack once per test session, then hands tests a `lab` object built on the cloudtest ports.

    pytest                         clean mode on LocalStack: every test should pass
    pytest --mode defects          every planted defect on: many tests fail, on purpose
    pytest --defects D03           one defect on, to see which tests catch it
    pytest --no-deploy             reuse the stack from the last deploy (must have the same defects)
    pytest -m offline              only the tests that need no LocalStack (unit, throttling, static IAM)

Options can also be set with LAB_MODE, LAB_DEFECTS and LAB_TARGET.
"""
import csv
import io
import json
import os
import sys
import time
import uuid
from dataclasses import dataclass, field

import pytest
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "app"))

from cloudtest.aws import (AwsSession, CloudWatchLogSearch, DynamoTable, MessageCollector, S3Store,  # noqa: E402
                           SnsTestSubscription, SqsQueue, now_ms)
from cloudtest.reporting import allure_environment, cloud_context  # noqa: E402
from cloudtest.wait import wait_until  # noqa: E402
from data.generate_claims import make_batch, to_csv  # noqa: E402
from infra import defects as catalogue  # noqa: E402
from infra import deploy  # noqa: E402

FUNCTIONS = ["claims-lab-validator", "claims-lab-summary", "claims-lab-api"]
LOG_GROUPS = ["/aws/lambda/" + f for f in FUNCTIONS]
AGREED_MAX_RECEIVES = 3  # the retry policy the team agreed: 3 attempts, then the dead-letter queue


def pytest_addoption(parser):
    g = parser.getgroup("cloud lab")
    g.addoption("--mode", choices=["clean", "defects"], default=os.environ.get("LAB_MODE", "clean"))
    g.addoption("--defects", default=os.environ.get("LAB_DEFECTS"), help="e.g. D01,D07")
    g.addoption("--target", choices=["localstack", "aws"], default=os.environ.get("LAB_TARGET", "localstack"),
                help="aws = a real account (NOT RUN for this repo; see tutorial 11)")
    g.addoption("--no-deploy", action="store_true", help="reuse the deployed stack instead of redeploying")


def pytest_report_header(config):
    o = config.option
    return "cloud lab: target=%s mode=%s defects=%s" % (o.target, o.mode, ",".join(catalogue.parse(o.mode, o.defects)) or "none")


@pytest.fixture(scope="session")
def active_defects(request):
    o = request.config.option
    return catalogue.parse(o.mode, o.defects)


@pytest.fixture(scope="session")
def template(active_defects):
    """The template exactly as deployed (infrastructure defects applied)."""
    return deploy.rendered_template(active_defects)


@pytest.fixture(scope="session")
def stack(request, active_defects):
    o = request.config.option
    if o.no_deploy:
        with open(deploy.OUTPUTS_FILE, encoding="utf-8") as f:
            info = json.load(f)
        if info["defects"] != active_defects:
            pytest.exit("--no-deploy: the deployed stack has defects %s, but this run wants %s" % (info["defects"], active_defects))
        return info
    return deploy.deploy(target=o.target, defects=",".join(active_defects) or None, log=lambda *a: None)


@dataclass
class Batch:
    batch_id: str
    key: str
    correlation_id: str
    etag: str
    rows: list = field(default_factory=list)
    expected: dict = field(default_factory=dict)


class Lab:
    """Everything a test needs, behind the cloudtest ports."""

    def __init__(self, info):
        self.info, self.out = info, info["outputs"]
        self.session = AwsSession(info["target"], info["region"])
        c = self.session.client
        self.run_id = uuid.uuid4().hex[:6]
        self.started_ms = now_ms() - 5000
        self.sns = SnsTestSubscription(self.session, self.out["LoadCompleteTopicArn"])  # subscribe BEFORE uploading
        self.inbound = S3Store(c("s3"), self.out["InboundBucketName"])
        self.reports = S3Store(c("s3"), self.out["ReportsBucketName"])
        self.claims = DynamoTable(c("dynamodb"), self.out["ClaimsTableName"])
        self.batches = DynamoTable(c("dynamodb"), self.out["BatchesTableName"])
        self.intake = SqsQueue(c("sqs"), self.out["IntakeQueueUrl"])
        self.dlq = MessageCollector(SqsQueue(c("sqs"), self.out["IntakeDLQUrl"]))
        self.rejects = MessageCollector(SqsQueue(c("sqs"), self.out["RejectsQueueUrl"]))
        self.logs = CloudWatchLogSearch(c("logs"))
        secret = c("secretsmanager").get_secret_value(SecretId=self.out["ApiKeySecretArn"])["SecretString"]
        self.api_key = json.loads(secret)["api_key"]
        if info["target"] == "localstack":
            self.api_base = "%s/restapis/%s/%s/_user_request_" % (self.session.endpoint, self.out["ApiId"], self.out["ApiStage"])
        else:
            self.api_base = "https://%s.execute-api.%s.amazonaws.com/%s" % (self.out["ApiId"], info["region"], self.out["ApiStage"])
        self.uploaded = []
        self.touched = []  # files the current test uploaded or looked at (for the report's cloud context)

    def touch(self, batch):
        if batch not in self.touched:
            self.touched.append(batch)
        return batch

    # ---- actions
    def upload(self, name, rows=None, body=None, metadata=None, expected=None):
        batch_id = "%s-%s" % (self.run_id, name)
        key = "inbound/%s.csv" % batch_id
        correlation_id = "corr-" + uuid.uuid4().hex
        body = body if body is not None else to_csv(rows)
        etag = self.inbound.put(key, body, {"correlation-id": correlation_id, **(metadata or {})})
        b = Batch(batch_id, key, correlation_id, etag, rows or [], expected or {})
        self.uploaded.append(b)
        return self.touch(b)

    def upload_generated(self, name, n_valid=10, n_invalid=3, metadata=None):
        rows, expected = make_batch(n_valid, n_invalid, seed="%s-%s" % (self.run_id, name))
        return self.upload(name, rows=rows, metadata=metadata, expected=expected)

    def wait_complete(self, batch, timeout=90):
        self.touch(batch)
        return wait_until(lambda: (lambda b: b if b and b.get("status") == "COMPLETE" else None)(
            self.batches.get({"batch_id": batch.batch_id})), timeout=timeout, what="batch %s COMPLETE" % batch.batch_id)

    def api_get(self, path, api_key="__default__", headers=None):
        h = dict(headers or {})
        if api_key == "__default__":
            api_key = self.api_key
        if api_key is not None:
            h["x-api-key"] = api_key
        return requests.get(self.api_base + path, headers=h, timeout=30)

    def log_lines(self, text, groups=LOG_GROUPS):
        return self.logs.search(text, groups, since_ms=self.started_ms)

    def sns_for(self, batch):
        self.touch(batch)
        return [m for m in self.sns.messages() if m["body"]["message"].get("batch_id") == batch.batch_id]

    def rejects_for(self, batch):
        self.touch(batch)
        return self.rejects.matching(lambda m: m["body"].get("batch_id") == batch.batch_id)

    def dlq_for(self, batch):
        self.touch(batch)
        return self.dlq.matching(lambda m: batch.key in s3_keys(m["body"]))

    def settle(self, batch, timeout=200):
        """Wait (once per batch, shared by every test that asks) until the file is COMPLETE or in the DLQ.
        Returns "complete", "dlq" or "timeout". Sharing the wait keeps a broken run from waiting N times."""
        self.touch(batch)
        cache = self.__dict__.setdefault("_settled", {})
        if batch.batch_id not in cache:
            def probe():
                rec = self.batches.get({"batch_id": batch.batch_id})
                if rec and rec.get("status") == "COMPLETE":
                    return "complete"
                return "dlq" if self.dlq_for(batch) else None
            try:
                cache[batch.batch_id] = wait_until(probe, timeout=timeout, what="%s to settle" % batch.batch_id)
            except AssertionError:
                cache[batch.batch_id] = "timeout"
        return cache[batch.batch_id]


def s3_keys(s3_event):
    return [r["s3"]["object"]["key"] for r in s3_event.get("Records", [])] if isinstance(s3_event, dict) else []


def export_evidence(lab, template, folder):
    """Save what the cloud did during this session, so a run can be reviewed afterwards (LAB_EVIDENCE_DIR).
    The API key is replaced with <api-key>. Member names in the logs, if any, are synthetic test data."""
    os.makedirs(os.path.join(folder, "cloudwatch-logs"), exist_ok=True)

    def dump(name, obj):
        text = json.dumps(obj, indent=2, default=str).replace(lab.api_key, "<api-key>")
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(text + "\n")

    info = dict(lab.info, outputs=dict(lab.out))
    dump("stack.json", info)
    dump("deployed-template.json", template)
    for group in LOG_GROUPS:
        events = lab.logs.all_events([group], since_ms=lab.started_ms)
        with open(os.path.join(folder, "cloudwatch-logs", group.split("/")[-1] + ".log"), "w", encoding="utf-8") as f:
            for e in events:
                stamp = time.strftime("%H:%M:%S", time.gmtime(e.timestamp_ms / 1000))
                f.write("%s  %s\n" % (stamp, e.message.rstrip().replace(lab.api_key, "<api-key>")))
    strip = lambda msgs: [{k: v for k, v in m.items() if k != "attributes"} for m in msgs]  # noqa: E731
    dump("sns-load-complete-messages.json", [m["body"]["message"] for m in lab.sns.messages()])
    dump("rejects-queue-messages.json", strip(lab.rejects.drain()))
    dump("dlq-messages.json", strip(lab.dlq.drain()))
    scan = lab.session.client("dynamodb").get_paginator("scan")
    batches = [i for p in scan.paginate(TableName=lab.out["BatchesTableName"]) for i in p["Items"]]
    dump("batches-table.json", sorted(({k: list(v.values())[0] for k, v in i.items()} for i in batches),
                                      key=lambda b: b["batch_id"]))
    dump("uploaded-batches.json", [{"batch_id": b.batch_id, "key": b.key, "correlation_id": b.correlation_id,
                                    "rows": len(b.rows), "settled": lab.__dict__.get("_settled", {}).get(b.batch_id)}
                                   for b in lab.uploaded])
    sqs = lab.session.client("sqs")
    dump("queue-attributes.json", {name: sqs.get_queue_attributes(QueueUrl=lab.out[key], AttributeNames=["All"])["Attributes"]
                                   for name, key in [("intake", "IntakeQueueUrl"), ("dlq", "IntakeDLQUrl"),
                                                     ("rejects", "RejectsQueueUrl")]})
    lam = lab.session.client("lambda")
    dump("function-configuration.json", [{k: v for k, v in lam.get_function_configuration(FunctionName=f).items()
                                          if k != "ResponseMetadata"} for f in FUNCTIONS])


@pytest.fixture(scope="session")
def lab(stack, template):
    lab = Lab(stack)
    _ACTIVE["lab"] = lab
    yield lab
    _ACTIVE["lab"] = None
    folder = os.environ.get("LAB_EVIDENCE_DIR")
    if folder:
        try:
            export_evidence(lab, template, folder)
        except Exception as e:  # evidence is a bonus; never turn a test result into an error
            print("evidence export failed: %r" % e)
    lab.sns.close()


@pytest.fixture(scope="session")
def fault_batches(lab):
    """Files that take a while (retries wait for the 30 s visibility timeout), uploaded first so the waits
    overlap with the other tests."""
    poison = lab.upload("poison-not-utf8", body=b"\xff\xfe\x00\x81 this is not a claims file \x00\xff")
    header_only = "member_id,paid_amount\nM0000001,10.00\n".encode()
    missing = lab.upload("poison-missing-columns", body=header_only)
    transient = lab.upload_generated("transient-failure", 4, 0, metadata={"chaos": "fail-first-attempt"})
    timeout = lab.upload_generated("timeout-first-attempt", 4, 0, metadata={"chaos": "timeout-first-attempt"})
    return {"poison": poison, "missing_columns": missing, "transient": transient, "timeout": timeout}


@pytest.fixture(scope="session")
def loaded(lab, fault_batches):
    """The main end-to-end batch: 20 valid claims and 6 invalid ones (one per reject reason)."""
    batch = lab.upload_generated("e2e", 20, 6)
    batch.record = lab.wait_complete(batch)
    return batch


def rows_from_csv(body):
    return list(csv.DictReader(io.StringIO(body.decode())))


@pytest.fixture
def unique():
    return "%d-%s" % (int(time.time()), uuid.uuid4().hex[:4])


# ------------------------------------------------------------------------------------------- reporting
# HTML:   pytest --html=results/report.html --self-contained-html
# Allure: pytest --alluredir=results/allure-results   then   allure generate results/allure-results -o results/allure-report
# Both get the run's target, mode and defects, and every failed test gets a "cloud context" attachment.

FEATURES = {
    "test_00_unit_rules": "Business rules (unit)", "test_01_deployment": "Deployment and wiring",
    "test_02_e2e_load": "End-to-end data", "test_03_api": "Claims API", "test_04_rejects_and_sns": "Rejects and SNS",
    "test_05_logs_and_tracing": "Logs and tracing", "test_06_idempotency": "Idempotency",
    "test_07_poison_and_dlq": "Poison messages and DLQ", "test_08_retry_and_timeout": "Retries and timeouts",
    "test_09_throttling": "Throttling (offline)", "test_10_secrets": "Secrets", "test_11_phi_in_logs": "PHI in logs",
    "test_12_iam_least_privilege": "IAM least privilege (static)", "test_13_nightly_summary": "Nightly summary",
}
_ACTIVE = {"lab": None}

try:
    import allure  # allure-pytest; optional
except ImportError:  # pragma: no cover
    allure = None


def _run_info(config):
    o = config.option
    active = catalogue.parse(o.mode, o.defects)
    return {"Target": o.target, "Mode": "defects" if active else "clean", "Defects": ",".join(active) or "none",
            "LocalStack image": "localstack/localstack:4.14.0" if o.target == "localstack" else "n/a (real AWS)",
            "Python": sys.version.split()[0]}


def pytest_configure(config):
    try:  # pytest-html shows this table under "Environment"
        from pytest_metadata.plugin import metadata_key
        md = config.stash[metadata_key]
        for noise in ("JAVA_HOME", "Base URL"):  # added by other plugins; not useful here
            md.pop(noise, None)
        md.update(_run_info(config))
    except Exception:
        pass


def pytest_html_report_title(report):
    report.title = "Cloud integration tests: claims lab"


@pytest.fixture(autouse=True)
def _report_labels(request):
    lab = _ACTIVE["lab"]
    request.node.lab_started_ms = now_ms() - 2000
    if lab:
        lab.touched = []
    if allure is not None:
        module = request.node.module.__name__.split(".")[-1]
        allure.dynamic.epic("Cloud integration testing")
        allure.dynamic.feature(FEATURES.get(module, module))
        info = _run_info(request.config)
        allure.dynamic.tag("mode:" + info["Mode"])
        if info["Defects"] != "none":
            allure.dynamic.tag("defects:" + info["Defects"])
    yield


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    lab = _ACTIVE["lab"]
    if report.when != "call" or not report.failed or lab is None:
        return
    try:
        batches = list(lab.touched)
        if isinstance(item.funcargs.get("loaded"), Batch) and item.funcargs["loaded"] not in batches:
            batches.insert(0, item.funcargs["loaded"])
        text = cloud_context(lab, LOG_GROUPS, getattr(item, "lab_started_ms", 0), batches)
    except Exception as e:  # context is a bonus; never change the test result
        text = "cloud context unavailable: %r" % e
    html = item.config.pluginmanager.getplugin("html")
    if html is not None:
        report.extras = getattr(report, "extras", []) + [html.extras.text(text, name="Cloud context")]
    if allure is not None:
        allure.attach(text, name="Cloud context", attachment_type=allure.attachment_type.TEXT)


def pytest_sessionfinish(session):
    folder = getattr(session.config.option, "allure_report_dir", None)
    if folder and os.path.isdir(folder):
        allure_environment(folder, _run_info(session.config))
