"""End to end: a claims file lands in Blob Storage, and we check the data where it ends up (Cosmos DB), field by
field. The expected result comes from the generator, not from the code under test."""
import datetime as dt
from decimal import Decimal

FIELDS = ["member_id", "member_name", "member_dob", "provider_id", "service_date", "place_of_service", "procedure_code"]


def test_batch_record_counts_match_the_file(loaded):
    rec, exp = loaded.record, loaded.expected
    assert rec["received"] == len(exp["valid"]) + len(exp["invalid"])
    assert rec["loaded"] == len(exp["valid"])
    assert rec["rejected"] == len(exp["invalid"])
    assert rec["correlation_id"] == loaded.correlation_id


def test_every_valid_claim_is_in_cosmos_with_exact_values(lab, loaded):
    for want in loaded.expected["valid"]:
        got = lab.claims.get({"claim_id": want["claim_id"]})
        assert got is not None, "claim %s missing" % want["claim_id"]
        for f in FIELDS:
            assert got[f] == want[f], (want["claim_id"], f)
        assert Decimal(got["paid_amount"]) == Decimal(want["paid_amount"])
        assert got["batch_id"] == loaded.batch_id


def test_money_is_stored_as_an_exact_string_not_a_float(lab, loaded):
    """JSON numbers are doubles (0.1 + 0.2 is not 0.3 in a double), so money is stored as a decimal string."""
    for want in loaded.expected["valid"]:
        got = lab.claims.get({"claim_id": want["claim_id"]})
        assert isinstance(got["paid_amount"], str) and got["paid_amount"] == want["paid_amount"]


def test_no_invalid_claim_is_in_cosmos(lab, loaded):
    for bad in loaded.expected["invalid"]:
        assert lab.claims.get({"claim_id": bad["claim_id"]}) is None, bad


def test_claims_for_the_batch_equal_loaded_count(lab, loaded):
    items = lab.claims.query_index(None, "batch_id", loaded.batch_id)
    assert len(items) == loaded.record["loaded"] == len(loaded.expected["valid"])
    assert sum(Decimal(i["paid_amount"]) for i in items) == sum(Decimal(v["paid_amount"]) for v in loaded.expected["valid"])


def test_load_date_is_today_utc(lab, loaded):
    items = lab.claims.query_index(None, "batch_id", loaded.batch_id)
    assert {i["load_date"] for i in items} == {dt.datetime.now(dt.timezone.utc).date().isoformat()}
