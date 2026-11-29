#!/usr/bin/env python3
"""Deploy the Azure version of the lab to the local emulators (docker-compose.azure.yml).

    python infra/azure/deploy_local.py                    # clean
    python infra/azure/deploy_local.py --mode defects     # every planted defect on
    python infra/azure/deploy_local.py --defects D05      # one defect
    python infra/azure/deploy_local.py --down             # stop and remove the containers

What "deploy" means here. On Azure, main.bicep creates the resources and the function app gets its settings.
Locally the emulators cannot run Bicep, so this script renders the same parameters (infra/azure/defects.py)
into the emulators' own configuration:
  .azure-lab/servicebus-config.json   the Service Bus entities (queues, topic, subscription, MaxDeliveryCount...)
  .azure-lab/functions.env            the function app settings
  .azure-lab/secrets/host.json        a random Functions master key (for the admin API and the key-protected route)
  .azure-lab/sql.env                  a random SQL Server password for the Service Bus emulator's database
Then it resets the data (Cosmos DB database, blob containers, Service Bus by restarting the emulator), starts the
function app and waits until every function is loaded. Outputs go to .azure-stack.json.
"""
import argparse
import json
import os
import secrets
import subprocess
import sys
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from cloudtest.azure.emulators import (COSMOS_ENDPOINT, COSMOS_KEY, FUNCTIONS_URL,  # noqa: E402
                                       SERVICEBUS_HEALTH, STORAGE_CONNECTION, inside_network)
from infra.azure import defects as catalogue  # noqa: E402

LAB = os.path.join(ROOT, ".azure-lab")
OUTPUTS_FILE = os.path.join(ROOT, ".azure-stack.json")
COMPOSE = ["docker", "compose", "-f", os.path.join(ROOT, "docker-compose.azure.yml")]
NAMES = {"inbound_container": "inbound", "reports_container": "reports", "database": "claimslab",
         "claims_container": "claims", "batches_container": "batches", "intake_queue": "intake",
         "rejects_queue": "rejects", "load_complete_topic": "load-complete", "test_subscription": "lab-tests"}
FUNCTIONS = ["validator", "claims_api", "summary", "summary_rerun"]


def _queue(lock, max_delivery, ttl="PT1H"):
    return {"DeadLetteringOnMessageExpiration": False, "DefaultMessageTimeToLive": ttl,
            "DuplicateDetectionHistoryTimeWindow": "PT20S", "ForwardDeadLetteredMessagesTo": "", "ForwardTo": "",
            "LockDuration": lock, "MaxDeliveryCount": max_delivery, "RequiresDuplicateDetection": False,
            "RequiresSession": False}


def servicebus_config(p):
    """The Service Bus entities, from the same parameters main.bicep takes. (The emulator's message TTL is capped
    at 1 hour; on Azure the Bicep sets 14 days for the intake queue.)"""
    sub = _queue("PT30S", 10)
    sub.pop("DuplicateDetectionHistoryTimeWindow"), sub.pop("RequiresDuplicateDetection")
    return {"UserConfig": {"Namespaces": [{"Name": "sbemulatorns", "Queues": [
        {"Name": NAMES["intake_queue"], "Properties": _queue(p["lockDuration"], p["maxDeliveryCount"])},
        {"Name": NAMES["rejects_queue"], "Properties": _queue("PT30S", 10)}],
        "Topics": [{"Name": NAMES["load_complete_topic"],
                    "Properties": {"DefaultMessageTimeToLive": "PT1H", "DuplicateDetectionHistoryTimeWindow": "PT20S",
                                   "RequiresDuplicateDetection": False},
                    "Subscriptions": [{"Name": NAMES["test_subscription"], "Properties": sub}]}]}],
        "Logging": {"Type": "File"}}}


def app_settings(p, active, api_key):
    """The function app settings. On Azure the same names are set by main.bicep, with managed identity instead of
    the connection strings and keys, and API_KEY as a Key Vault reference."""
    net = inside_network()
    return {
        "FUNCTIONS_WORKER_RUNTIME": "python",
        "AzureWebJobsStorage": net["STORAGE_CONNECTION"],
        "ServiceBusConnection": net["SERVICEBUS_CONNECTION"],
        "SERVICEBUS_CONNECTION": net["SERVICEBUS_CONNECTION"],
        "STORAGE_CONNECTION": net["STORAGE_CONNECTION"],
        "COSMOS_ENDPOINT": net["COSMOS_ENDPOINT"], "COSMOS_KEY": COSMOS_KEY,
        "COSMOS_DATABASE": NAMES["database"], "CLAIMS_CONTAINER": NAMES["claims_container"],
        "BATCHES_CONTAINER": NAMES["batches_container"], "INBOUND_CONTAINER": NAMES["inbound_container"],
        "REPORTS_CONTAINER": NAMES["reports_container"], "INTAKE_QUEUE": NAMES["intake_queue"],
        "REJECTS_QUEUE": NAMES["rejects_queue"], "LOAD_COMPLETE_TOPIC": NAMES["load_complete_topic"],
        "API_KEY": api_key,
        "DEFECTS": ",".join(catalogue.code_defects(active)),
        "ALLOW_CHAOS": "true", "CHAOS_SLEEP_SECONDS": "40",
        "AzureFunctionsJobHost__functionTimeout": p["functionTimeout"],
        "AzureFunctionsJobHost__extensions__serviceBus__maxAutoLockRenewalDuration": p["maxAutoLockRenewalDuration"],
    }


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _run(cmd, log, check=True):
    log("$ " + " ".join(cmd[2:] if cmd[:2] == ["docker", "compose"] else cmd))
    return subprocess.run(cmd, cwd=ROOT, check=check, capture_output=True, text=True, encoding="utf-8", errors="replace")


def _wait(probe, what, timeout=240):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if probe():
                return
        except Exception:
            pass
        time.sleep(2)
    raise RuntimeError("timed out after %d s waiting for %s" % (timeout, what))


def reset_data(log):
    from azure.cosmos import CosmosClient, PartitionKey, exceptions
    from azure.storage.blob import BlobServiceClient
    blobs = BlobServiceClient.from_connection_string(STORAGE_CONNECTION)
    for name in (NAMES["inbound_container"], NAMES["reports_container"]):
        c = blobs.get_container_client(name)
        if c.exists():
            for b in c.list_blobs():
                c.delete_blob(b.name)
        else:
            c.create_container()
    cosmos = CosmosClient(COSMOS_ENDPOINT, COSMOS_KEY, enable_endpoint_discovery=False)
    try:
        cosmos.delete_database(NAMES["database"])
    except exceptions.CosmosResourceNotFoundError:
        pass
    db = cosmos.create_database(NAMES["database"])
    db.create_container(NAMES["claims_container"], PartitionKey("/claim_id"))
    db.create_container(NAMES["batches_container"], PartitionKey("/batch_id"))
    log("reset blob containers and Cosmos DB database %s" % NAMES["database"])


def write_sql_settings():
    """The SQL Server SA password (upper and lower case letters, digits and a symbol), generated once per machine
    into .azure-lab/sql.env, which git ignores. SQL Server keeps the password it was first started with, so an
    existing file is never replaced."""
    path = os.path.join(LAB, "sql.env")
    if not os.path.exists(path):
        generated = "Lab-" + secrets.token_hex(12) + "-Aa1"
        _write(path, "".join("%s=%s\n" % kv for kv in {"MSSQL_SA_PASSWORD": generated}.items()))


def deploy(mode="clean", defects=None, log=print):
    t0 = time.time()
    active = catalogue.parse(mode, defects)
    p = catalogue.parameters(active)
    api_key = p["apiKeyLiteral"] or secrets.token_urlsafe(32)
    master_key = secrets.token_urlsafe(32)
    write_sql_settings()
    _write(os.path.join(LAB, "servicebus-config.json"), json.dumps(servicebus_config(p), indent=2))
    _write(os.path.join(LAB, "functions.env"),
           "".join("%s=%s\n" % kv for kv in app_settings(p, active, api_key).items()))
    _write(os.path.join(LAB, "secrets", "host.json"), json.dumps(
        {"masterKey": {"name": "master", "value": master_key, "encrypted": False}, "functionKeys": []}))
    log("rendered .azure-lab/ for defects %s" % (",".join(active) or "none"))

    _run(COMPOSE + ["stop", "functions", "eventgrid"], log, check=False)
    _run(COMPOSE + ["up", "-d", "azurite", "cosmos", "sqlserver"], log)
    _wait(lambda: requests.get(COSMOS_ENDPOINT, timeout=5).status_code < 500, "Cosmos DB emulator")
    reset_data(log)
    _run(COMPOSE + ["up", "-d", "--force-recreate", "servicebus"], log)
    time.sleep(3)  # let the old emulator's health endpoint go away before polling the new one
    _wait(lambda: requests.get(SERVICEBUS_HEALTH, timeout=5).status_code == 200, "Service Bus emulator", 300)
    _run(COMPOSE + ["up", "-d", "--build", "--force-recreate", "functions", "eventgrid"], log)

    def functions_loaded():
        h = {"x-functions-key": master_key}
        if requests.get(FUNCTIONS_URL + "/admin/host/status", headers=h, timeout=5).json().get("state") != "Running":
            return False
        names = {f["name"] for f in requests.get(FUNCTIONS_URL + "/admin/functions", headers=h, timeout=5).json()}
        return set(FUNCTIONS) <= names
    _wait(functions_loaded, "the Functions host to load %s" % FUNCTIONS, 300)

    info = {"target": "azure-emulators", "mode": "defects" if active else "clean", "defects": active,
            "parameters": p, "names": NAMES, "functions": FUNCTIONS, "functions_url": FUNCTIONS_URL,
            "master_key": master_key, "api_key": api_key, "deploy_seconds": round(time.time() - t0, 1)}
    _write(OUTPUTS_FILE, json.dumps(info, indent=2))
    log("deployed in %.0f s" % info["deploy_seconds"])
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["clean", "defects"], default="clean")
    ap.add_argument("--defects")
    ap.add_argument("--down", action="store_true")
    a = ap.parse_args()
    if a.down:
        subprocess.run(COMPOSE + ["down", "-v"], cwd=ROOT, check=False)
        return
    deploy(a.mode, a.defects)


if __name__ == "__main__":
    main()
