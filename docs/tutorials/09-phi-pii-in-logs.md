# 09 · PHI and PII in logs

> **Goal:** test that protected health information never reaches logs, messages or API responses, using data you control.

## Why logs are the usual leak

The claims table is locked down: few people and one API can read it. Logs are different. Developers, support staff, monitoring tools and third-party log vendors read them; they are copied to other accounts and kept for months. One `log.info(row)` added during a late-night debug session can copy thousands of member names and dates of birth into all of those places. For US healthcare data, that can be a reportable HIPAA incident.

The rule in this codebase (`app/claims_app/common.py`): **never pass member names, dates of birth or whole rows to a log call.** Rejected rows are logged by row number, claim id and reason codes only.

## Test with known values, not patterns

Pattern matching ("does anything look like a name?") is unreliable. This lab can do better because the tests **generated** the data: they know every member name and date of birth they uploaded. So the test searches every log line written during the session for every one of those exact values:

```python
def test_no_member_name_or_date_of_birth_in_any_log(lab, loaded):
    phi = _phi_values(lab)        # every member_name and member_dob from every file this session uploaded
    leaks = [(e.source, v) for e in lab.logs.all_events(LOG_GROUPS, since_ms=lab.started_ms)
             for v in phi if v in e.message]
    assert not leaks
```

All the synthetic names use made-up surnames (`Testwell`, `Samplesson`, `Fakeworth` …), so there is no risk that a real person's data is in the repo, and no false positives from ordinary words.

| Test (`tests/test_11_phi_in_logs.py`) | Checks |
|---|---|
| `no_member_name_or_date_of_birth_in_any_log` | Exact uploaded PHI values, all three functions' logs |
| `rejected_rows_are_logged_without_phi` | Exactly one "claim rejected" line per invalid row, without `member_name`/`member_dob` keys |
| `no_ssn_like_pattern_in_logs` | A pattern check as a safety net (`123-45-6789` shape) |
| `load_complete_message_has_no_phi` | The raw SNS message contains none of the values |

Related checks elsewhere: reject messages have no PHI keys (`test_04`), the API returns only an allow list of fields (`test_03`, planted D09).

Planted **D03** logs the whole row when a row is rejected. It only affects *invalid* rows, so a test file with only valid rows would never catch it. That is why the end-to-end batch always includes invalid rows: **put the risky path into your test data**.

## On real AWS

- **CloudWatch Logs data protection policies** can detect and mask data identifiers (names, addresses, SSNs and more) in a log group, and audit findings. Test it by writing a known synthetic value and checking it appears masked to a user without the `logs:Unmask` permission.
- **Amazon Macie** finds sensitive data in S3 buckets (for example, the inbound bucket).
- Keep **retention** short (tutorial 05) and restrict who can read log groups with IAM.

Detection tools are a second line of defence; the first is code that never logs PHI, and a test that proves it.

## Synthetic data, always

This lab never uses real or production-copied claims. If a test environment truly needs production-like data, it must be de-identified by an approved process (HIPAA Safe Harbor or Expert Determination), with masking that keeps keys consistent so joins still work. The generator here (`data/generate_claims.py`) is seeded, so the same seed always produces the same file.

## Hands-on

```powershell
python -m pytest --defects D03 tests/test_11_phi_in_logs.py -v
```

Look at the failure message: it names the log group and a leaked value. Then fix it mentally: what would you change in `validator.py`?

## Self-check

1. Why does the main test batch always include invalid rows?
2. Why search for exact known values instead of a name pattern?
3. Name two places, other than logs, where PHI could leak in this system.

<details><summary>Answers</summary>

1. Some code paths, like logging a rejected row, only run for invalid rows. Without them the leak never happens in the test.
2. Exact values give no false positives or false negatives for the data the test controls. Patterns are a useful extra net but miss most names.
3. Any two: the SNS message, reject messages, API responses, error messages in exceptions, the summary file, S3 object metadata, the DLQ.

</details>

**Next:** [10 · The defect hunt](10-defect-hunt.md)
