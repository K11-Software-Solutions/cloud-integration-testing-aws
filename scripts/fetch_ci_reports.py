#!/usr/bin/env python3
"""Download the reports of a GitHub Actions run into results/ci/latest/ so they can be committed as evidence.

    python scripts/fetch_ci_reports.py                 # latest completed run on main
    python scripts/fetch_ci_reports.py --run 123456    # a specific run

Needs the GitHub CLI (`gh`), signed in. Artifacts are kept by GitHub for 14 days, so fetch them before then.
What is kept: the HTML reports, JUnit XML, the built Allure report and the evidence folders. The raw Allure
results and the copy of results/sample that older runs uploaded are left out.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from cloudtest.reporting import markdown_summary, scrub_local_details  # noqa: E402

DEST = os.path.join(ROOT, "results", "ci", "latest")
KEEP = {  # artifact -> [(path inside the artifact, path under DEST)]
    "test-results-clean": [("report-clean.html", "clean/report.html"), ("junit-clean.xml", "clean/junit.xml"),
                           ("allure-report", "clean/allure-report"), ("evidence-clean", "clean/evidence")],
    "test-results-defects": [("results/report-defects.html", "defects/report.html"),
                             ("results/junit-defects.xml", "defects/junit.xml"),
                             ("results/evidence-defects", "defects/evidence"), ("defects.txt", "defects/pytest-output.txt"),
                             ("report-defects.html", "defects/report.html"), ("junit-defects.xml", "defects/junit.xml"),
                             ("evidence-defects", "defects/evidence")],
}


def gh(*args):
    return subprocess.run(["gh", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", help="run id (default: latest completed run on main)")
    a = ap.parse_args()
    run_id = a.run or json.loads(gh("run", "list", "--branch", "main", "--status", "completed", "-L", "1",
                                    "--json", "databaseId"))[0]["databaseId"]
    run = json.loads(gh("run", "view", str(run_id), "--json",
                        "databaseId,url,headSha,headBranch,event,conclusion,createdAt,updatedAt,jobs,workflowName"))
    if os.path.isdir(DEST):
        shutil.rmtree(DEST)
    os.makedirs(DEST)
    with tempfile.TemporaryDirectory() as tmp:
        for artifact, items in KEEP.items():
            target = os.path.join(tmp, artifact)
            try:
                gh("run", "download", str(run_id), "-n", artifact, "-D", target)
            except subprocess.CalledProcessError:
                print("artifact %s not found in run %s" % (artifact, run_id))
                continue
            for src, dst in items:
                s, d = os.path.join(target, src), os.path.join(DEST, dst)
                if os.path.exists(s) and not os.path.exists(d):
                    os.makedirs(os.path.dirname(d), exist_ok=True)
                    (shutil.copytree if os.path.isdir(s) else shutil.copy2)(s, d)

    scrub_local_details(DEST, ROOT)  # masks passwords the emulators print, lock tokens and local paths

    lines = ["# CI reports: run %s" % run["databaseId"], "",
             "Downloaded from GitHub Actions with `python scripts/fetch_ci_reports.py`. These are the real outputs of "
             "that CI run (LocalStack 4.14.0 in a GitHub-hosted service container, synthetic data). They are lab "
             "results, not measurements of AWS.", "",
             "| | |", "|---|---|",
             "| Workflow | %s |" % run["workflowName"], "| Run | [%s](%s) |" % (run["databaseId"], run["url"]),
             "| Trigger | %s on `%s` |" % (run["event"], run["headBranch"]), "| Commit | `%s` |" % run["headSha"][:7],
             "| Started | %s |" % run["createdAt"], "| Result | **%s** |" % run["conclusion"], "",
             "| Job | Result |", "|---|---|"]
    lines += ["| %s | %s |" % (j["name"], j["conclusion"]) for j in run["jobs"]]
    lines += ["", "## Files", "",
              "| Path | What it is |", "|---|---|",
              "| `clean/report.html` | pytest-html report, clean mode (download and open in a browser) |",
              "| `clean/allure-report/` | Allure report, clean mode. It must be served, not opened as a file: `npx allure-commandline@2.36.0 open results/ci/latest/clean/allure-report` |",
              "| `clean/junit.xml`, `defects/junit.xml` | JUnit XML |",
              "| `clean/evidence/`, `defects/evidence/` | CloudWatch logs, SNS, rejects and DLQ messages, tables, settings and the deployed template ([file list](../../sample/README.md)) |",
              "| `defects/report.html` | pytest-html report with every defect on; each failed test has its Cloud context |",
              "| `defects/pytest-output.txt` | Console output of the defects job |", ""]
    for mode in ("clean", "defects"):
        x = os.path.join(DEST, mode, "junit.xml")
        if os.path.exists(x):
            lines.append(markdown_summary(x, "%s mode: results by test file" % mode.capitalize()).replace("## ", "## ", 1))
    with open(os.path.join(DEST, "README.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("Wrote", DEST)


if __name__ == "__main__":
    main()
