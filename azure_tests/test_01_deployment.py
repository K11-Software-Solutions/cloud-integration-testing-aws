"""Smoke tests on the deployment: is everything wired the way the design says, before we push data through it?
The function checks ask the real Functions host (its admin API). Event Grid has no emulator, so its wiring is
checked in the compiled template (infra/azure/main.json), which is what Azure would deploy."""
from conftest import arm_resources

FUNCTIONS = {"validator": "serviceBusTrigger", "claims_api": "httpTrigger", "summary": "timerTrigger",
             "summary_rerun": "httpTrigger"}


def _bindings(lab, name):
    r = lab.admin("/admin/functions/" + name)
    assert r.status_code == 200, (name, r.status_code)
    return r.json()["config"]["bindings"]


def test_every_function_is_loaded_by_the_host(lab):
    assert lab.admin("/admin/host/status").json()["state"] == "Running"
    loaded = {f["name"]: f for f in lab.admin("/admin/functions").json()}
    assert set(FUNCTIONS) <= set(loaded)
    for name in FUNCTIONS:
        assert loaded[name]["language"] == "python", name
        assert not loaded[name].get("isDisabled"), name


def test_each_function_has_the_expected_trigger(lab):
    for name, trigger in FUNCTIONS.items():
        types = [b["type"] for b in _bindings(lab, name)]
        assert trigger in types, (name, types)


def test_validator_is_triggered_by_the_intake_queue(lab):
    trigger, = [b for b in _bindings(lab, "validator") if b["type"] == "serviceBusTrigger"]
    assert trigger["queueName"] in ("%INTAKE_QUEUE%", lab.names["intake_queue"])
    assert trigger["connection"] == "ServiceBusConnection"


def test_event_grid_sends_only_inbound_csv_blob_created_events_to_intake(arm):
    sub, = arm_resources(arm, "Microsoft.EventGrid/systemTopics/eventSubscriptions")
    p = sub["properties"]
    assert p["filter"]["includedEventTypes"] == ["Microsoft.Storage.BlobCreated"]
    assert p["filter"]["subjectBeginsWith"] == "/blobServices/default/containers/inbound/blobs/"
    assert p["filter"]["subjectEndsWith"] == ".csv"
    dest = p["deliveryWithResourceIdentity"]["destination"]
    assert dest["endpointType"] == "ServiceBusQueue"
    assert "'intake')" in dest["properties"]["resourceId"]


def test_cosmos_containers_have_the_partition_keys_the_code_reads_by(lab):
    for name, path in [(lab.names["claims_container"], "/claim_id"), (lab.names["batches_container"], "/batch_id")]:
        props = lab.cosmos.get_container_client(name).read()
        assert props["partitionKey"]["paths"] == [path], name


def test_api_key_is_configured_and_long(lab):
    assert len(lab.api_key) >= 32
