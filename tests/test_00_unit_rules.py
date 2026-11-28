"""Unit tests for the business rules (no cloud at all). The bottom of the test pyramid: fast, and they pin
down every reject reason before any end-to-end test runs."""
import datetime as dt

import pytest

from claims_app import validation
from data.generate_claims import INVALID_KINDS, make_batch, to_csv

pytestmark = pytest.mark.offline
TODAY = dt.date.today()


def test_generated_valid_rows_pass_every_rule():
    rows, expected = make_batch(50, 0, seed=1)
    assert all(validation.validate_row(r, TODAY) == [] for r in rows)


@pytest.mark.parametrize("reason", [k for k, _ in INVALID_KINDS])
def test_each_invalid_kind_gives_its_reason(reason):
    rows, expected = make_batch(0, len(INVALID_KINDS), seed=2)
    wanted = [i["claim_id"] for i in expected["invalid"] if i["reason"] == reason]
    row = next(r for r in rows if r["claim_id"] in wanted)
    assert reason in validation.validate_row(row, TODAY)


def test_duplicate_claim_in_one_file_is_rejected():
    rows, _ = make_batch(3, 0, seed=3)
    valid, rejected = validation.split(rows + [dict(rows[0])], TODAY)
    assert len(valid) == 3 and len(rejected) == 1
    assert rejected[0]["reasons"] == ["DUPLICATE_CLAIM_ID_IN_FILE"]


@pytest.mark.parametrize("body", [b"\xff\xfe\x00\x81 not text", b"member_id,paid_amount\nM0000001,1.00\n"])
def test_unreadable_files_are_poison(body):
    with pytest.raises(validation.PoisonFile):
        validation.parse_csv(body)


def test_csv_round_trip_keeps_every_field():
    rows, _ = make_batch(5, 2, seed=4)
    assert validation.parse_csv(to_csv(rows)) == rows
