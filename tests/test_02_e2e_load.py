"""End to end: a claims file lands in S3, and we check the data where it ends up (DynamoDB), field by field.
The expected result comes from the generator, not from the code under test."""
import datetime as dt
from decimal import Decimal

FIELDS = ["member_id", "member_name", "member_dob", "provider_id", "service_date", "place_of_service", "procedure_code"]


def test_batch_record_counts_match_the_file(loaded):
    rec, exp = loaded.record, loaded.expected
    assert rec["received"] == len(exp["valid"]) + len(exp["invalid"])
    assert rec["loaded"] == len(exp["valid"])
    assert rec["rejected"] == len(exp["invalid"])
    assert rec["correlation_id"] == loaded.correlation_id


def test_every_valid_claim_is_in_dynamodb_with_exact_values(lab, loaded):
    for want in loaded.expected["valid"]:
        got = lab.claims.get({"claim_id": want["claim_id"]})
        assert got is not None, "claim %s missing" % want["claim_id"]
        for f in FIELDS:
            assert got[f] == want[f], (want["claim_id"], f)
        assert got["paid_amount"] == Decimal(want["paid_amount"])  # exact decimal, no float rounding
        assert got["batch_id"] == loaded.batch_id


def test_no_invalid_claim_is_in_dynamodb(lab, loaded):
    for bad in loaded.expected["invalid"]:
        assert lab.claims.get({"claim_id": bad["claim_id"]}) is None, bad


def test_claims_in_table_for_the_batch_equal_loaded_count(lab, loaded):
    items = lab.claims.query_index("batch_id-index", "batch_id", loaded.batch_id)
    assert len(items) == loaded.record["loaded"] == len(loaded.expected["valid"])
    assert sum(i["paid_amount"] for i in items) == sum(Decimal(v["paid_amount"]) for v in loaded.expected["valid"])


def test_load_date_is_today_utc(lab, loaded):
    items = lab.claims.query_index("batch_id-index", "batch_id", loaded.batch_id)
    assert {i["load_date"] for i in items} == {dt.datetime.now(dt.timezone.utc).date().isoformat()}
