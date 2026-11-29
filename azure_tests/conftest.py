"""The Azure version of the suite. Deploys the app to the local emulators once per session, then hands tests a
`lab` object built on the cloudtest ports (cloudtest/azure).

    pytest azure_tests                      clean mode: every test should pass
    pytest azure_tests --mode defects       every planted defect on: many tests fail, on purpose
    pytest azure_tests --defects D05        one defect on
    pytest azure_tests --no-deploy          reuse the last local deployment (must have the same defects)
    pytest azure_tests -m offline           only the tests that need no emulators (throttling, static Bicep checks)

The test files mirror tests/ (the AWS suite) one for one. What carried over unchanged: the generator and its
expected results, the waits, the business rules, the assertions about data, counts, idempotency, retries and PHI.
What had to change: the shape of events and messages, where settings live, and the IAM checks (now RBAC).
"""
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
sys.path.insert(0, os.path.join(ROOT, "app", "azure_functions"))

from cloudtest.azure import (BlobStore, ContainerLogSearch, CosmosTable, MessageCollector, ServiceBusQueue,  # noqa: E402
                             TopicTestSubscription, now_ms)
from cloudtest.azure.emulators import COSMOS_ENDPOINT, COSMOS_KEY, SERVICEBUS_CONNECTION, STORAGE_CONNECTION  # noqa: E402
from cloudtest.reporting import allure_environment, cloud_context  # noqa: E402
from cloudtest.wait import wait_until  # noqa: E402
from data.generate_claims import make_batch, to_csv  # noqa: E402
from infra.azure import defects as catalogue  # noqa: E402

LOG_SOURCES = ["validator", "api", "summary"]  # the "function" field of our log lines
AGREED_MAX_DELIVERIES = 3  # the retry policy the team agreed: 3 deliveries, then the dead-letter queue
ARM_TEMPLATE = os.path.join(ROOT, "infra", "azure", "main.json")  # compiled from main.bicep by `bicep build`


def pytest_addoption(parser):
    g = parser.getgroup("cloud lab (azure)")
    g.addoption("--mode", choices=["clean", "defects"], default=os.environ.get("LAB_MODE", "clean"))
    g.addoption("--defects", default=os.environ.get("LAB_DEFECTS"), help="e.g. D01,D07")
    g.addoption("--no-deploy", action="store_true", help="reuse the deployed emulators instead of redeploying")


def pytest_report_header(config):
    o = config.option
    return "cloud lab: target=azure-emulators mode=%s defects=%s" % (
        o.mode, ",".join(catalogue.parse(o.mode, o.defects)) or "none")


@pytest.fixture(scope="session")
def active_defects(request):
    o = request.config.option
    return catalogue.parse(o.mode, o.defects)


@pytest.fixture(scope="session")
def parameters(active_defects):
    """The deployment parameters (what main.bicep would be given), with the infrastructure defects applied."""
    return catalogue.parameters(active_defects)


@pytest.fixture(scope="session")
def arm():
    with open(ARM_TEMPLATE, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="session")
def stack(request, active_defects):
    from infra.azure import deploy_local
    if request.config.option.no_deploy:
        with open(deploy_local.OUTPUTS_FILE, encoding="utf-8") as f:
            info = json.load(f)
        if info["defects"] != active_defects:
            pytest.exit("--no-deploy: the deployment has defects %s, but this run wants %s" % (info["defects"], active_defects))
        return info
    return deploy_local.deploy(defects=",".join(active_defects) or None, log=lambda *a: None)


@dataclass
class Batch:
    batch_id: str
    key: str
    correlation_id: str
    etag: str
    rows: list = field(default_factory=list)
    expected: dict = field(default_factory=dict)


def blob_created_event(container, blob_name, etag):
    """A BlobCreated event in the Event Grid schema, as Event Grid delivers it to a Service Bus queue."""
    return {"id": str(uuid.uuid4()), "eventType": "Microsoft.Storage.BlobCreated",
            "subject": "/blobServices/default/containers/%s/blobs/%s" % (container, blob_name),
            "eventTime": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "dataVersion": "", "metadataVersion": "1",
            "data": {"api": "PutBlob", "eTag": etag, "blobType": "BlockBlob"}}


class Lab:
    """Everything a test needs, behind the cloudtest ports."""

    def __init__(self, info):
        from azure.cosmos import CosmosClient
        from azure.servicebus import ServiceBusClient
        from azure.storage.blob import BlobServiceClient
        self.info, self.names = info, info["names"]
        n = self.names
        self.run_id = uuid.uuid4().hex[:6]
        self.started_ms = now_ms() - 5000
        self.blob_service = BlobServiceClient.from_connection_string(STORAGE_CONNECTION)
        self.bus = ServiceBusClient.from_connection_string(SERVICEBUS_CONNECTION)
        self.cosmos = CosmosClient(COSMOS_ENDPOINT, COSMOS_KEY, enable_endpoint_discovery=False).get_database_client(n["database"])
        self.topic = TopicTestSubscription(self.bus, n["load_complete_topic"], n["test_subscription"])
        self.inbound = BlobStore(self.blob_service, n["inbound_container"])
        self.reports = BlobStore(self.blob_service, n["reports_container"])
        self.claims = CosmosTable(self.cosmos, n["claims_container"])
        self.batches = CosmosTable(self.cosmos, n["batches_container"])
        self.intake = ServiceBusQueue(self.bus, queue=n["intake_queue"])
        self.dlq = MessageCollector(ServiceBusQueue(self.bus, queue=n["intake_queue"], dead_letter=True))
        self.rejects = MessageCollector(ServiceBusQueue(self.bus, queue=n["rejects_queue"]))
        self.logs = ContainerLogSearch()
        self.api_key, self.master_key = info["api_key"], info["master_key"]
        self.functions_url = info["functions_url"]
        self.api_base = self.functions_url + "/api"
        self.uploaded = []
        self.touched = []

    def touch(self, batch):
        if batch not in self.touched:
            self.touched.append(batch)
        return batch

    # ---- actions
    def upload(self, name, rows=None, body=None, metadata=None, expected=None):
        batch_id = "%s-%s" % (self.run_id, name)
        key = "%s.csv" % batch_id
        correlation_id = "corr-" + uuid.uuid4().hex
        body = body if body is not None else to_csv(rows)
        etag = self.inbound.put(key, body, {"correlation_id": correlation_id, **(metadata or {})})
        b = Batch(batch_id, key, correlation_id, etag, rows or [], expected or {})
        self.uploaded.append(b)
        return self.touch(b)

    def upload_generated(self, name, n_valid=10, n_invalid=3, metadata=None):
        rows, expected = make_batch(n_valid, n_invalid, seed="%s-%s" % (self.run_id, name))
        return self.upload(name, rows=rows, metadata=metadata, expected=expected)

    def replay_event(self, batch):
        """Send a duplicate BlobCreated event for the batch, the way an at-least-once redelivery would look."""
        event = blob_created_event(self.names["inbound_container"], batch.key, batch.etag)
        return self.intake.send(json.dumps(event), content_type="application/json")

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

    def admin(self, path, method="GET", **kw):
        return requests.request(method, self.functions_url + path, headers={"x-functions-key": self.master_key},
                                timeout=60, **kw)

    def log_lines(self, text, sources=LOG_SOURCES):
        return self.logs.search(text, sources, since_ms=self.started_ms)

    def topic_for(self, batch):
        self.touch(batch)
        return [m for m in self.topic.messages()
                if m["attributes"]["application_properties"].get("batch_id") == batch.batch_id]

    def rejects_for(self, batch):
        self.touch(batch)
        return self.rejects.matching(lambda m: m["body"].get("batch_id") == batch.batch_id)

    def dlq_for(self, batch):
        self.touch(batch)
        return self.dlq.matching(lambda m: str(m["body"].get("subject", "")).endswith("/blobs/" + batch.key))

    def settle(self, batch, timeout=150):
        """Wait (once per batch, shared by every test that asks) until the file is COMPLETE or dead-lettered.
        Returns "complete", "dlq" or "timeout"."""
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

    def close(self):
        self.bus.close()


def export_evidence(lab, parameters, folder):
    """Save what the emulators did during this session (LAB_EVIDENCE_DIR). Keys are replaced with placeholders.
    Member names in the logs, if any, are synthetic test data."""
    os.makedirs(os.path.join(folder, "function-logs"), exist_ok=True)
    secrets_ = [(lab.api_key, "<api-key>"), (lab.master_key, "<master-key>")]

    def mask(text):
        for value, placeholder in secrets_:
            text = text.replace(value, placeholder)
        return text

    def dump(name, obj):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(mask(json.dumps(obj, indent=2, default=str)) + "\n")

    dump("stack.json", {k: v for k, v in lab.info.items() if k not in ("api_key", "master_key")})
    dump("deployment-parameters.json", parameters)
    for source in LOG_SOURCES:
        with open(os.path.join(folder, "function-logs", source + ".log"), "w", encoding="utf-8") as f:
            for e in lab.logs.all_events([source], since_ms=lab.started_ms):
                f.write(mask(e.message) + "\n")
    import subprocess
    host = subprocess.run(["docker", "logs", "--since", "2h", "claims-lab-functions"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    with open(os.path.join(folder, "functions-host-console.log"), "w", encoding="utf-8") as f:
        f.write(mask(host.stdout + host.stderr))
    strip = lambda msgs: [{"body": m["body"], "attributes": m["attributes"]} for m in msgs]  # noqa: E731
    dump("topic-load-complete-messages.json", strip(lab.topic.messages()))
    dump("rejects-queue-messages.json", strip(lab.rejects.drain()))
    dump("dead-letter-messages.json", strip(lab.dlq.drain()))
    clean = lambda d: {k: v for k, v in d.items() if not k.startswith("_")}  # noqa: E731
    dump("batches-container.json", sorted((clean(b) for b in lab.batches.all()), key=lambda b: b["batch_id"]))
    dump("uploaded-batches.json", [{"batch_id": b.batch_id, "blob": b.key, "correlation_id": b.correlation_id,
                                    "rows": len(b.rows), "settled": lab.__dict__.get("_settled", {}).get(b.batch_id)}
                                   for b in lab.uploaded])
    from infra.azure.deploy_local import LAB
    with open(os.path.join(LAB, "servicebus-config.json"), encoding="utf-8") as f:
        dump("servicebus-entities.json", json.load(f))
    settings = {}
    with open(os.path.join(LAB, "functions.env"), encoding="utf-8") as f:
        for line in f:
            k, _, v = line.rstrip("\n").partition("=")
            settings[k] = "<emulator connection string>" if "Key=" in v or k == "COSMOS_KEY" else v
    dump("function-app-settings.json", settings)
    dump("functions.json", lab.admin("/admin/functions").json())


@pytest.fixture(scope="session")
def lab(stack, parameters):
    lab = Lab(stack)
    _ACTIVE["lab"] = lab
    yield lab
    _ACTIVE["lab"] = None
    folder = os.environ.get("LAB_EVIDENCE_DIR")
    if folder:
        try:
            export_evidence(lab, parameters, folder)
        except Exception as e:  # evidence is a bonus; never turn a test result into an error
            print("evidence export failed: %r" % e)
    lab.close()


@pytest.fixture(scope="session")
def fault_batches(lab):
    """Files that are retried, uploaded first so their waits overlap with the other tests."""
    poison = lab.upload("poison-not-utf8", body=b"\xff\xfe\x00\x81 this is not a claims file \x00\xff")
    missing = lab.upload("poison-missing-columns", body="member_id,paid_amount\nM0000001,10.00\n".encode())
    transient = lab.upload_generated("transient-failure", 4, 0, metadata={"chaos": "fail-first-attempt"})
    timeout = lab.upload_generated("timeout-first-attempt", 4, 0, metadata={"chaos": "timeout-first-attempt"})
    return {"poison": poison, "missing_columns": missing, "transient": transient, "timeout": timeout}


@pytest.fixture(scope="session")
def loaded(lab, fault_batches):
    """The main end-to-end batch: 20 valid claims and 6 invalid ones (one per reject reason)."""
    batch = lab.upload_generated("e2e", 20, 6)
    batch.record = lab.wait_complete(batch)
    return batch


def arm_resources(arm, type_):
    res = arm["resources"]
    res = res.values() if isinstance(res, dict) else res
    return [r for r in res if r["type"].lower() == type_.lower()]


def app_settings_in_template(arm):
    site, = arm_resources(arm, "Microsoft.Web/sites")
    return {s["name"]: s["value"] for s in site["properties"]["siteConfig"]["appSettings"]}


# ------------------------------------------------------------------------------------------- reporting
FEATURES = {
    "test_01_deployment": "Deployment and wiring", "test_02_e2e_load": "End-to-end data", "test_03_api": "Claims API",
    "test_04_rejects_and_topic": "Rejects and topic", "test_05_logs_and_tracing": "Logs and tracing",
    "test_06_idempotency": "Idempotency", "test_07_poison_and_dead_letter": "Poison messages and dead-lettering",
    "test_08_retry_and_timeout": "Retries and timeouts", "test_09_throttling": "Throttling (offline)",
    "test_10_secrets": "Secrets", "test_11_phi_in_logs": "PHI in logs", "test_12_rbac_least_privilege": "RBAC (static)",
    "test_13_nightly_summary": "Nightly summary",
}
_ACTIVE = {"lab": None}

try:
    import allure
except ImportError:  # pragma: no cover
    allure = None


def _run_info(config):
    o = config.option
    active = catalogue.parse(o.mode, o.defects)
    return {"Target": "azure-emulators", "Mode": "defects" if active else "clean", "Defects": ",".join(active) or "none",
            "Emulators": "Azurite 3.38.0, Service Bus emulator 2.0.1, Cosmos DB emulator vnext-EN20261019",
            "Functions host": "azure-functions/python:4.1055.300-9-python3.12", "Python": sys.version.split()[0]}


def pytest_configure(config):
    try:
        from pytest_metadata.plugin import metadata_key
        md = config.stash[metadata_key]
        for noise in ("JAVA_HOME", "Base URL"):
            md.pop(noise, None)
        md.update(_run_info(config))
    except Exception:
        pass


def pytest_html_report_title(report):
    report.title = "Cloud integration tests: claims lab on Azure (emulators)"


@pytest.fixture(autouse=True)
def _report_labels(request):
    lab = _ACTIVE["lab"]
    request.node.lab_started_ms = now_ms() - 2000
    if lab:
        lab.touched = []
    if allure is not None:
        module = request.node.module.__name__.split(".")[-1]
        allure.dynamic.epic("Cloud integration testing (Azure)")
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
        text = cloud_context(lab, LOG_SOURCES, getattr(item, "lab_started_ms", 0), batches)
    except Exception as e:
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
