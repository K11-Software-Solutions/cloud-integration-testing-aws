#!/usr/bin/env python3
"""Synthetic claims files. Every name, id and date is made up from a seeded random generator; there is no
real patient data (PHI) anywhere in this repository.

    python data/generate_claims.py --valid 20 --invalid 5 --out data/sample_claims.csv
"""
import argparse
import csv
import datetime as dt
import io
import random

FIRST = ["Avery", "Jordan", "Riley", "Casey", "Morgan", "Quinn", "Rowan", "Sage", "Taylor", "Emerson", "Hayden",
         "Parker", "Reese", "Skyler", "Dakota", "Finley"]
LAST = ["Testwell", "Samplesson", "Fakeworth", "Mockridge", "Labfield", "Synthby", "Demoford", "Stubbins"]
COLUMNS = ["claim_id", "member_id", "member_name", "member_dob", "provider_id", "service_date", "place_of_service",
           "procedure_code", "paid_amount"]

# Each invalid row breaks exactly one rule, so tests know the expected reason code.
INVALID_KINDS = [
    ("INVALID_MEMBER_ID", lambda r, rng: r.update(member_id="X" + r["member_id"][1:])),
    ("UNKNOWN_PLACE_OF_SERVICE", lambda r, rng: r.update(place_of_service="99")),
    ("PAID_AMOUNT_OUT_OF_RANGE", lambda r, rng: r.update(paid_amount="-12.50")),
    ("SERVICE_DATE_IN_FUTURE", lambda r, rng: r.update(service_date=(dt.date.today() + dt.timedelta(days=30)).isoformat())),
    ("INVALID_PROVIDER_ID", lambda r, rng: r.update(provider_id="")),
    ("PAID_AMOUNT_MORE_THAN_2_DECIMALS", lambda r, rng: r.update(paid_amount="10.005")),
]


def valid_row(rng):
    service = dt.date.today() - dt.timedelta(days=rng.randint(1, 120))
    dob = dt.date(1950, 1, 1) + dt.timedelta(days=rng.randint(0, 25000))
    return {"claim_id": "CLM-%08d" % rng.randint(0, 99999999), "member_id": "M%07d" % rng.randint(0, 9999999),
            "member_name": "%s %s" % (rng.choice(FIRST), rng.choice(LAST)), "member_dob": dob.isoformat(),
            "provider_id": "P%05d" % rng.randint(0, 99999), "service_date": service.isoformat(),
            "place_of_service": rng.choice(["11", "21", "22", "23"]), "procedure_code": "%05d" % rng.randint(10000, 99999),
            "paid_amount": "%d.%02d" % (rng.randint(5, 4000), rng.randint(0, 99))}


def make_batch(n_valid=10, n_invalid=3, seed=None):
    """Return (rows, expected). expected has the valid rows and, per invalid row, its claim id and reason."""
    rng = random.Random(seed)
    rows, valid, invalid, used = [], [], [], set()
    for i in range(n_valid + n_invalid):
        r = valid_row(rng)
        while r["claim_id"] in used:
            r["claim_id"] = "CLM-%08d" % rng.randint(0, 99999999)
        used.add(r["claim_id"])
        if i >= n_valid:
            reason, breaker = INVALID_KINDS[(i - n_valid) % len(INVALID_KINDS)]
            breaker(r, rng)
            invalid.append({"claim_id": r["claim_id"], "reason": reason, "row_number": len(rows) + 2})
        else:
            valid.append(dict(r))
        rows.append(r)
    rng.shuffle(rows)
    # Row numbers change after the shuffle; recompute them for the invalid rows.
    position = {r["claim_id"]: n + 2 for n, r in enumerate(rows)}
    for item in invalid:
        item["row_number"] = position[item["claim_id"]]
    return rows, {"valid": valid, "invalid": invalid}


def to_csv(rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--valid", type=int, default=20)
    ap.add_argument("--invalid", type=int, default=5)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--out", default="data/sample_claims.csv")
    a = ap.parse_args()
    rows, _ = make_batch(a.valid, a.invalid, a.seed)
    with open(a.out, "wb") as f:
        f.write(to_csv(rows))
    print("Wrote %s (%d rows)" % (a.out, len(rows)))
