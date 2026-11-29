"""Claims API function. Trigger: HTTP (the Functions host serves it under /api).

    GET /api/claims/{claim_id}     one claim (no member name or date of birth: data minimisation)
    GET /api/batches/{batch_id}    the batch record and how many claims it loaded

Every request needs the x-api-key header. Where the expected key comes from:
  - On Azure, the app setting API_KEY is a Key Vault reference, @Microsoft.KeyVault(SecretUri=...). The platform
    resolves it with the app's managed identity. Anyone who lists the app settings sees the reference, not the key.
  - Locally there is no Key Vault emulator, so deploy_local.py generates a random key and passes it in directly.
    That is the stand-in for the resolved reference (tutorial azure/08).
It is never in code and never in a log line.
"""
import hmac
import json
import os

from .common import Log, container, defect

LOG = Log("api")
PUBLIC_FIELDS = ["claim_id", "batch_id", "member_id", "provider_id", "service_date", "place_of_service",
                 "procedure_code", "paid_amount", "load_date"]


def respond(status, body, correlation_id):
    return status, json.dumps(body), {"Content-Type": "application/json", "X-Correlation-Id": correlation_id}


def handle(method, route_parts, headers, invocation_id):
    headers = {k.lower(): v for k, v in headers.items()}
    correlation_id = headers.get("x-correlation-id") or invocation_id or "none"
    log = LOG.bind(correlation_id)
    supplied = headers.get("x-api-key") or ""
    expected = os.environ.get("API_KEY", "")
    if not expected or not hmac.compare_digest(supplied.encode(), expected.encode()):
        log.warning("request rejected: missing or wrong API key", path="/" + "/".join(route_parts))
        return respond(401, {"error": "unauthorized"}, correlation_id)
    if method != "GET" or len(route_parts) != 2 or route_parts[0] not in ("claims", "batches"):
        return respond(404, {"error": "not found"}, correlation_id)

    from azure.cosmos import exceptions
    resource, ident = route_parts
    claims = container("CLAIMS_CONTAINER")
    if resource == "claims":
        try:
            item = claims.read_item(ident, partition_key=ident)
        except exceptions.CosmosResourceNotFoundError:
            log.info("claim not found", claim_id=ident)
            return respond(404, {"error": "claim not found"}, correlation_id)
        fields = [k for k in item if not k.startswith("_") and k != "id"] if defect("D09") else PUBLIC_FIELDS
        log.info("claim returned", claim_id=ident)  # D09 above: every stored field returned, PHI included
        return respond(200, {f: item[f] for f in fields if f in item}, correlation_id)

    try:
        batch = container("BATCHES_CONTAINER").read_item(ident, partition_key=ident)
    except exceptions.CosmosResourceNotFoundError:
        return respond(404, {"error": "batch not found"}, correlation_id)
    count = list(claims.query_items("SELECT VALUE COUNT(1) FROM c WHERE c.batch_id = @b",
                                    parameters=[{"name": "@b", "value": ident}], enable_cross_partition_query=True))[0]
    body = {k: v for k, v in batch.items() if not k.startswith("_") and k not in ("id", "lease_until", "owner")}
    body["claims_in_table"] = count
    log.info("batch returned", batch_id=ident)
    return respond(200, body, correlation_id)
