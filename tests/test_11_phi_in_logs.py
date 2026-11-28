"""PHI must not leak into logs or messages. Logs are read by many more people than the claims table
(support, developers, log vendors), and they are often kept longer. We search every log line written during
this session for every member name and date of birth we uploaded."""
import re

from conftest import LOG_GROUPS
from cloudtest.wait import wait_until

SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")


def _phi_values(lab):
    values = set()
    for b in lab.uploaded:
        for r in b.rows:
            values.add(r["member_name"])
            values.add(r["member_dob"])
    return values


def test_no_member_name_or_date_of_birth_in_any_log(lab, loaded):
    wait_until(lambda: lab.log_lines(loaded.correlation_id), timeout=30, what="logs for the e2e batch")
    phi = _phi_values(lab)
    assert phi
    leaks = [(e.source, v) for e in lab.logs.all_events(LOG_GROUPS, since_ms=lab.started_ms) for v in phi if v in e.message]
    assert not leaks, "%d PHI value(s) found in logs, e.g. %s" % (len(leaks), leaks[:3])


def test_rejected_rows_are_logged_without_phi(lab, loaded):
    lines = [e.message for e in lab.log_lines("claim rejected", ["/aws/lambda/claims-lab-validator"])
             if loaded.correlation_id in e.message]
    assert len(lines) == len(loaded.expected["invalid"])
    for line in lines:
        assert "member_name" not in line and "member_dob" not in line, line


def test_no_ssn_like_pattern_in_logs(lab, loaded):
    events = lab.logs.all_events(LOG_GROUPS, since_ms=lab.started_ms)
    assert not [e.message[:120] for e in events if SSN.search(e.message)]


def test_load_complete_message_has_no_phi(lab, loaded):
    msg = wait_until(lambda: lab.sns_for(loaded), timeout=30, what="SNS message")[0]["body"]["raw"]
    assert not [v for v in _phi_values(lab) if v in msg]
