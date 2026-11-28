"""Claims API function. Trigger: API Gateway REST API, proxy integration ({proxy+}).

    GET /claims/{claim_id}     one claim (no member name or date of birth: data minimisation)
    GET /batches/{batch_id}    the batch record and how many claims it loaded

Every request needs the x-api-key header. The expected key is read from Secrets Manager at cold start and
kept in memory; it is never in code, in an environment variable or in a log line.
"""
import hmac
import json
import os
from decimal import Decimal

from ..common import Log, client, defect

LOG = Log("api")
PUBLIC_FIELDS = ["claim_id", "batch_id", "member_id", "provider_id", "service_date", "place_of_service",
                 "procedure_code", "paid_amount", "load_date"]
_api_key = None


def expected_api_key():
    global _api_key
    if _api_key is None:
        if defect("D06") and os.environ.get("API_KEY"):
            _api_key = os.environ["API_KEY"]  # D06: key taken from a plain environment variable
        else:
            secret = client("secretsmanager").get_secret_value(SecretId=os.environ["API_KEY_SECRET_ID"])
            _api_key = json.loads(secret["SecretString"])["api_key"]
    return _api_key


def _plain(attr):
    (kind, value), = attr.items()
    return str(Decimal(value)) if kind == "N" else value


def respond(status, body, correlation_id):
    return {"statusCode": status, "headers": {"Content-Type": "application/json", "X-Correlation-Id": correlation_id},
            "body": json.dumps(body)}


def handler(event, context):
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    correlation_id = headers.get("x-correlation-id") or (event.get("requestContext") or {}).get("requestId") or "none"
    log = LOG.bind(correlation_id)
    method = event.get("httpMethod", "GET")
    parts = [p for p in (event.get("path") or "").split("/") if p]
    # On LocalStack and AWS the stage is not part of "path" for REST APIs, but be tolerant of it.
    if parts and parts[0] == (event.get("requestContext") or {}).get("stage"):
        parts = parts[1:]

    supplied = headers.get("x-api-key") or ""
    if not hmac.compare_digest(supplied.encode(), expected_api_key().encode()):
        log.warning("request rejected: missing or wrong API key", path="/" + "/".join(parts))
        return respond(401, {"error": "unauthorized"}, correlation_id)
    if method != "GET" or len(parts) != 2 or parts[0] not in ("claims", "batches"):
        return respond(404, {"error": "not found"}, correlation_id)

    ddb = client("dynamodb")
    resource, ident = parts
    if resource == "claims":
        item = ddb.get_item(TableName=os.environ["CLAIMS_TABLE"], Key={"claim_id": {"S": ident}}).get("Item")
        if not item:
            log.info("claim not found", claim_id=ident)
            return respond(404, {"error": "claim not found"}, correlation_id)
        fields = list(item) if defect("D09") else PUBLIC_FIELDS  # D09: every attribute returned, PHI included
        log.info("claim returned", claim_id=ident)
        return respond(200, {f: _plain(item[f]) for f in fields if f in item}, correlation_id)

    batch = ddb.get_item(TableName=os.environ["BATCHES_TABLE"], Key={"batch_id": {"S": ident}}).get("Item")
    if not batch:
        return respond(404, {"error": "batch not found"}, correlation_id)
    count, kwargs = 0, {"TableName": os.environ["CLAIMS_TABLE"], "IndexName": "batch_id-index", "Select": "COUNT",
                        "KeyConditionExpression": "batch_id = :b", "ExpressionAttributeValues": {":b": {"S": ident}}}
    while True:
        page = ddb.query(**kwargs)
        count += page["Count"]
        if "LastEvaluatedKey" not in page:
            break
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    body = {k: _plain(v) for k, v in batch.items() if k not in ("lease_until",)}
    body["claims_in_table"] = count
    log.info("batch returned", batch_id=ident)
    return respond(200, body, correlation_id)
