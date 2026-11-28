# 04 · Data checks: DynamoDB and the API

> **Goal:** prove that the right data arrived, exactly, by checking it in DynamoDB and through the API, and reconcile counts across sources.

## Check the data where it lands, field by field

`tests/test_02_e2e_load.py` compares every valid row of the file with the DynamoDB item:

```python
for want in loaded.expected["valid"]:
    got = lab.claims.get({"claim_id": want["claim_id"]})
    for f in FIELDS:
        assert got[f] == want[f], (want["claim_id"], f)
    assert got["paid_amount"] == Decimal(want["paid_amount"])   # exact decimal, no float rounding
```

Things to notice:

- **Money is a `Decimal`.** DynamoDB stores numbers as decimal strings (`{"N": "940.61"}`), and boto3's deserializer returns `Decimal`. If code anywhere turns an amount into a `float`, `19.99` can come back as `19.989999…`. The test compares decimals exactly.
- **Absence is a check too.** `test_no_invalid_claim_is_in_dynamodb` looks up every rejected claim id and expects nothing.
- **Count and total per batch.** `test_claims_in_table_for_the_batch_equal_loaded_count` queries the `batch_id-index` and checks both the item count and the sum of `paid_amount`. A missing row and a duplicate row can cancel out in a count; the total catches more.

## Reading DynamoDB correctly

| Need | Call | Watch out for |
|---|---|---|
| One item by key | `GetItem` (with `ConsistentRead=True` in tests) | Default reads are eventually consistent |
| Items by another attribute | `Query` on a GSI | GSIs are always eventually consistent; results come in pages |
| Everything | `Scan` | Slow and costly on big tables; fine for a small test table |

Results of `Query` and `Scan` come in pages of up to 1 MB. Code that reads only the first page passes every small test and silently undercounts in production. Both the summary function and the `DynamoTable` adapter loop on `LastEvaluatedKey`. In an interview this is a good example of a bug that only shows up at volume.

## The API: contract, auth and agreement with the table

`tests/test_03_api.py` calls the real API Gateway endpoint (on LocalStack: `http://localhost:4566/restapis/<api-id>/lab/_user_request_/claims/<id>`):

| Test | What it proves |
|---|---|
| `get_claim_returns_what_is_in_the_table` | 200, JSON, and the values equal the DynamoDB item |
| `returns_only_public_fields_no_phi` | Data minimisation: no `member_name` or `member_dob` in the response |
| `missing_api_key_is_401`, `wrong_api_key_is_401` | Auth is enforced by the function |
| `unknown_claim_is_404`, `rejected_claim_is_not_served` | Error paths |
| `get_batch_counts_agree_with_the_table` | The API's batch view matches a fresh index count |

The response-field test uses an **allow list** (`set(body) <= PUBLIC`), not a deny list. A deny list ("not `member_name`") misses the new PHI field someone adds next month; an allow list fails as soon as anything unexpected appears.

## Reconcile across sources

The nightly summary test (`test_13`) checks the same number three ways:

```
summary file (S3)  ==  query of load_date-index (DynamoDB)  ==  sum of "loaded" over COMPLETE batch records
```

They are written by different code at different times. In clean mode they agree. With D08 (rejected rows counted as loaded) the batch records disagree with the table; with D01 (non-idempotent) a duplicate event doubles a batch's counts. Reconciliation catches both, even though each record looks plausible on its own.

## Hands-on

```powershell
python -m pytest --no-deploy tests/test_02_e2e_load.py tests/test_03_api.py -v
python -m pytest --defects D09 -k api       # the API starts returning PHI: which test fails?
```

## Self-check

1. Why compare `paid_amount` as `Decimal` and not as `float`?
2. A count test and a sum test both exist for the same batch. Give a bug that only the sum catches.
3. Why does the API field test use an allow list?

<details><summary>Answers</summary>

1. Floats cannot store most cents exactly; converting can change the value, and a tolerance-based comparison would hide real rounding bugs.
2. One row dropped and another row duplicated: the count is unchanged but the total differs (unless the amounts happen to be equal). Or an amount truncated from 19.99 to 19.98.
3. So any new field fails the test until someone decides it is safe to expose; a deny list only blocks the fields you thought of.

</details>

**Next:** [05 · Logs, metrics and traces for troubleshooting](05-logs-metrics-traces.md)
