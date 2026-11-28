"""The claims API (API Gateway + Lambda): contract, auth, and that it agrees with the table."""
from decimal import Decimal

from claims_app.validation import PHI_COLUMNS

PUBLIC = {"claim_id", "batch_id", "member_id", "provider_id", "service_date", "place_of_service", "procedure_code",
          "paid_amount", "load_date"}


def test_get_claim_returns_what_is_in_the_table(lab, loaded):
    want = loaded.expected["valid"][0]
    r = lab.api_get("/claims/" + want["claim_id"])
    assert r.status_code == 200, r.text
    assert r.headers["Content-Type"].startswith("application/json")
    body = r.json()
    assert body["claim_id"] == want["claim_id"]
    assert Decimal(body["paid_amount"]) == Decimal(want["paid_amount"])
    assert body["batch_id"] == loaded.batch_id


def test_get_claim_returns_only_public_fields_no_phi(lab, loaded):
    body = lab.api_get("/claims/" + loaded.expected["valid"][1]["claim_id"]).json()
    assert not (PHI_COLUMNS & set(body)), "PHI fields returned: %s" % sorted(PHI_COLUMNS & set(body))
    assert set(body) <= PUBLIC, "unexpected fields: %s" % sorted(set(body) - PUBLIC)


def test_missing_api_key_is_401(lab, loaded):
    assert lab.api_get("/claims/" + loaded.expected["valid"][0]["claim_id"], api_key=None).status_code == 401


def test_wrong_api_key_is_401(lab, loaded):
    assert lab.api_get("/claims/" + loaded.expected["valid"][0]["claim_id"], api_key="wrong-key").status_code == 401


def test_unknown_claim_is_404(lab, loaded):
    assert lab.api_get("/claims/CLM-00000000").status_code == 404


def test_rejected_claim_is_not_served(lab, loaded):
    assert lab.api_get("/claims/" + loaded.expected["invalid"][0]["claim_id"]).status_code == 404


def test_get_batch_counts_agree_with_the_table(lab, loaded):
    r = lab.api_get("/batches/" + loaded.batch_id)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "COMPLETE"
    assert int(body["loaded"]) == body["claims_in_table"] == len(loaded.expected["valid"])
    assert int(body["rejected"]) == len(loaded.expected["invalid"])
