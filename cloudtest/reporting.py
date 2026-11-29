"""Reporting helpers: what to attach to a failed test, and a per-file summary of a JUnit XML file.

A failed cloud test is hard to read without context: the assertion says *what* was wrong, the cloud's own
logs say *why*. So every failed test gets a "cloud context" attachment in the HTML and Allure reports:
each file the test uploaded or checked, with its batch record and every log line about it, plus any other
log lines written while the test ran.

    python -m cloudtest.reporting results/junit.xml        # per-file markdown summary (used in CI)
"""
import json
import sys
import time
import xml.etree.ElementTree as ET
from collections import OrderedDict

MAX_LOG_LINES = 200


def _line(e):
    stamp = time.strftime("%H:%M:%S", time.gmtime(e.timestamp_ms / 1000))
    return "%s  %-20s %s" % (stamp, e.source.split("/")[-1], e.message.rstrip())


def cloud_context(lab, log_groups, test_started_ms, batches):
    """Plain text for one failed test.

    1. Each file the test uploaded or looked at: its batch record, and EVERY log line about it since the session
       started (matched by correlation id or batch id). The lines that explain a failure are often written long
       before the test that checks them, for example when a file was uploaded by a session fixture.
    2. Any other log lines written while the test ran.
    """
    events = [e for e in lab.logs.all_events(log_groups, since_ms=lab.started_ms)
              if not e.message.startswith(("START RequestId", "END RequestId"))]
    out, shown = [], set()
    for b in batches:
        rec = lab.batches.get({"batch_id": b.batch_id}) or {}
        out.append("File %s" % b.key)
        out.append("  correlation_id=%s  batch status=%s  received=%s loaded=%s rejected=%s" % (
            b.correlation_id, rec.get("status", "(no record)"), rec.get("received", "-"), rec.get("loaded", "-"),
            rec.get("rejected", "-")))
        mine = [i for i, e in enumerate(events) if b.correlation_id in e.message or b.batch_id in e.message]
        out.append("  log lines about this file (%d, newest %d shown):" % (len(mine), min(len(mine), MAX_LOG_LINES)))
        out += ["  " + _line(events[i]) for i in mine[-MAX_LOG_LINES:]]
        shown.update(mine)
        out.append("")
    during = [i for i, e in enumerate(events) if e.timestamp_ms >= test_started_ms and i not in shown]
    out.append("Other log lines written while this test ran (%d, newest %d shown):" % (len(during), min(len(during), MAX_LOG_LINES)))
    out += [_line(events[i]) for i in during[-MAX_LOG_LINES:]]
    return "\n".join(out).replace(lab.api_key, "<api-key>")


def summarise_junit(path):
    """Per test file: tests, passed, failed, skipped, seconds; plus each failure's first message line."""
    root = ET.parse(path).getroot()
    files, failures = OrderedDict(), []
    for case in root.iter("testcase"):
        f = case.get("classname", "").split(".")[-1]
        row = files.setdefault(f, {"tests": 0, "passed": 0, "failed": 0, "skipped": 0, "seconds": 0.0})
        row["tests"] += 1
        row["seconds"] += float(case.get("time") or 0)
        bad = case.find("failure")
        if bad is None:
            bad = case.find("error")
        if bad is not None:
            row["failed"] += 1
            first = (bad.get("message") or "").strip().splitlines()[0][:160] if bad.get("message") else ""
            failures.append((f, case.get("name"), first))
        elif case.find("skipped") is not None:
            row["skipped"] += 1
        else:
            row["passed"] += 1
    return files, failures


def markdown_summary(path, title="Test results by file"):
    files, failures = summarise_junit(path)
    total = {k: sum(r[k] for r in files.values()) for k in ("tests", "passed", "failed", "skipped", "seconds")}
    lines = ["## %s" % title, "",
             "**%d tests: %d passed, %d failed, %d skipped** (%.0f s of test time)" % (
                 total["tests"], total["passed"], total["failed"], total["skipped"], total["seconds"]), "",
             "| Test file | Tests | Passed | Failed | Skipped | Time |", "|---|---|---|---|---|---|"]
    for f, r in files.items():
        mark = " ❌" if r["failed"] else ""
        lines.append("| `%s`%s | %d | %d | %d | %d | %.0f s |" % (f, mark, r["tests"], r["passed"], r["failed"], r["skipped"], r["seconds"]))
    if failures:
        lines += ["", "### Failures", "", "| Test | First line of the message |", "|---|---|"]
        for f, name, msg in failures:
            lines.append("| `%s::%s` | %s |" % (f, name, msg.replace("|", "\\|") or "(no message)"))
    return "\n".join(lines) + "\n"


def allure_environment(folder, info):
    """environment.properties and categories.json for an Allure results folder."""
    with open(folder + "/environment.properties", "w", encoding="utf-8") as f:
        for k, v in info.items():
            f.write("%s=%s\n" % (k.replace(" ", "_"), str(v).replace("\n", " ")))  # no spaces in property keys
    categories = [
        {"name": "Timed out waiting for the cloud", "matchedStatuses": ["failed", "broken"], "traceRegex": "(?s).*WaitTimeout.*"},
        {"name": "PHI or secret exposure", "matchedStatuses": ["failed"], "messageRegex": "(?s).*(PHI|secret|API key|env var).*"},
        {"name": "Least-privilege violation (static check)", "matchedStatuses": ["failed"], "messageRegex": "(?s).*(wildcard|Resource \"\\*\"|unexpected actions|role\\(s\\) granted|allow list|resource-group scope).*"},
        {"name": "Data or contract mismatch", "matchedStatuses": ["failed"]},
        {"name": "Unexpected exception (product or environment)", "matchedStatuses": ["broken"]},
    ]
    with open(folder + "/categories.json", "w", encoding="utf-8") as f:
        json.dump(categories, f, indent=2)


def scrub_local_details(folder, root):
    """Remove this machine's details from a run's published outputs: the repository's local path, the user's home
    folder (pytest -v prints the interpreter path, tracebacks print site-packages paths) and the JUnit hostname."""
    import os
    import re
    home = os.path.expanduser("~")
    swaps = []
    for path, to in ((root, "."), (home, "~")):
        for variant in (path, path.replace("\\", "/"), path.replace("\\", "\\\\")):
            swaps += [("file:///" + variant + "/", ""), (variant, to)]
    for d, _, files in os.walk(folder):
        for f in files:
            if not f.endswith((".txt", ".xml", ".md", ".json", ".html", ".log")):
                continue
            p = os.path.join(d, f)
            with open(p, encoding="utf-8", errors="surrogateescape", newline="") as fh:
                text = fh.read()
            new = text
            for old, to in swaps:
                new = new.replace(old, to)
            new = re.sub(r'hostname="[^"]*"', 'hostname="lab-laptop"', new)
            # The Service Bus emulator logs its SQL connection string, password included; mask it. Lock tokens are
            # harmless, but they look like secrets to scanners, so they are masked as well.
            new = re.sub(r"(?i)(password=)[^;\"'\s]+", r"\1<masked>", new)
            new = re.sub(r"(?i)(LockToken: )[0-9a-f-]{36}", r"\1<lock-token>", new)
            if new != text:
                with open(p, "w", encoding="utf-8", errors="surrogateescape", newline="") as fh:
                    fh.write(new)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(markdown_summary(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "Test results by file"))
