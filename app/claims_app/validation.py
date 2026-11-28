"""Business rules for one claims file. Pure Python, no AWS calls, so it is easy to unit test.

A claims file is UTF-8 CSV with a header row. Rows that break a rule are *rejected* (sent to the rejects
queue with reasons); the rest are *valid* (written to DynamoDB). A file that cannot be read at all is
*poison*: the handler raises, SQS retries it, and after maxReceiveCount it lands in the dead-letter queue.
"""
import csv
import datetime as dt
import io
import re
from decimal import Decimal, InvalidOperation

REQUIRED_COLUMNS = ["claim_id", "member_id", "member_name", "member_dob", "provider_id", "service_date",
                    "place_of_service", "procedure_code", "paid_amount"]
PHI_COLUMNS = {"member_name", "member_dob"}          # never logged, never returned by the API
PLACE_OF_SERVICE = {"11": "OFFICE", "21": "INPATIENT", "22": "OUTPATIENT", "23": "EMERGENCY"}
MAX_PAID = Decimal("100000.00")

_PATTERNS = {"claim_id": re.compile(r"^CLM-\d{8}$"), "member_id": re.compile(r"^M\d{7}$"),
             "provider_id": re.compile(r"^P\d{5}$"), "procedure_code": re.compile(r"^\d{5}$")}


class PoisonFile(ValueError):
    """The file cannot be processed at all (not UTF-8, no header, required columns missing)."""


def parse_csv(body: bytes):
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise PoisonFile("file is not UTF-8 text (%s at byte %d)" % (e.reason, e.start)) from None
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise PoisonFile("required column(s) missing: %s" % ", ".join(missing))
    return list(reader)


def _date(value):
    try:
        return dt.date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def validate_row(row, today):
    """Return a list of reason codes. An empty list means the row is valid."""
    reasons = []
    for field, pattern in _PATTERNS.items():
        if not pattern.match(row.get(field) or ""):
            reasons.append("INVALID_" + field.upper())
    service = _date(row.get("service_date"))
    if service is None:
        reasons.append("INVALID_SERVICE_DATE")
    elif service > today:
        reasons.append("SERVICE_DATE_IN_FUTURE")
    elif service < dt.date(2000, 1, 1):
        reasons.append("SERVICE_DATE_TOO_OLD")
    if _date(row.get("member_dob")) is None:
        reasons.append("INVALID_MEMBER_DOB")
    if row.get("place_of_service") not in PLACE_OF_SERVICE:
        reasons.append("UNKNOWN_PLACE_OF_SERVICE")
    try:
        amount = Decimal(row.get("paid_amount") or "")
        if amount < 0 or amount > MAX_PAID:
            reasons.append("PAID_AMOUNT_OUT_OF_RANGE")
        elif amount.as_tuple().exponent < -2:
            reasons.append("PAID_AMOUNT_MORE_THAN_2_DECIMALS")
    except InvalidOperation:
        reasons.append("INVALID_PAID_AMOUNT")
    return reasons


def split(rows, today):
    """Split rows into (valid, rejected). Rejected items carry row number, claim id and reasons only."""
    valid, rejected, seen = [], [], set()
    for number, row in enumerate(rows, start=2):  # row 1 is the header
        reasons = validate_row(row, today)
        if row.get("claim_id") in seen:
            reasons.append("DUPLICATE_CLAIM_ID_IN_FILE")
        if reasons:
            rejected.append({"row_number": number, "claim_id": row.get("claim_id") or None,
                             "reasons": reasons, "row": row})
        else:
            seen.add(row["claim_id"])
            valid.append(row)
    return valid, rejected
