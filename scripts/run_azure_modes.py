#!/usr/bin/env python3
"""Run the Azure suite on the local emulators in clean mode, in defects mode, and once per single defect.
Each run redeploys (fresh data and settings). Writes the real results to results/azure/sample/.

    python scripts/run_azure_modes.py            # everything (roughly an hour on a laptop)
    python scripts/run_azure_modes.py --quick    # clean + defects only, no per-defect matrix
    python scripts/run_azure_modes.py --only D02,D05   # matrix rows for some defects (merged into results.json)
"""
import argparse
import datetime as dt
import json
import os
import platform
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from infra.azure.defects import DEFECTS  # noqa: E402

OUT = os.path.join(ROOT, "results", "azure", "sample")
IMAGES = ["mcr.microsoft.com/azure-storage/azurite:3.38.0", "mcr.microsoft.com/azure-messaging/servicebus-emulator:2.0.1",
          "mcr.microsoft.com/cosmosdb/linux/azure-cosmos-emulator:vnext-EN20261019",
          "mcr.microsoft.com/mssql/server:2022-CU28-ubuntu-22.04",
          "mcr.microsoft.com/azure-functions/python:4.1055.300-9-python3.12"]


def empty_folder(folder):
    """Empty the folder but keep it. (On a OneDrive-synced folder Windows can refuse to delete a folder itself.)"""
    os.makedirs(folder, exist_ok=True)
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        if os.path.isdir(path):
            empty_folder(path)
            try:
                os.rmdir(path)
            except OSError:
                pass  # an empty folder left behind is harmless
        else:
            for attempt in range(5):
                try:
                    os.remove(path)
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(1)


def pytest_run(mode, defects=None):
    label = defects or mode
    folder = os.path.join(OUT, "runs", label)
    empty_folder(folder)
    xml = os.path.join(folder, "junit.xml")
    rel = os.path.relpath(folder, ROOT)  # relative paths keep the local folder name out of the published outputs
    cmd = [sys.executable, "-m", "pytest", "azure_tests", "-p", "no:cacheprovider", "-rfE", "--tb=short", "-v",
           "--mode", mode, "--junitxml", os.path.join(rel, "junit.xml"), "--html", os.path.join(rel, "report.html"),
           "--self-contained-html"]
    if defects:
        cmd += ["--defects", defects]
    started = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=dict(os.environ, LAB_EVIDENCE_DIR=folder))
    seconds = time.perf_counter() - t0
    with open(os.path.join(folder, "pytest-output.txt"), "w", encoding="utf-8") as f:
        f.write("$ python %s\n# started %s, exit code %d, %.0f s\n\n" % (" ".join(cmd[1:]), started, proc.returncode, seconds))
        f.write((proc.stdout + proc.stderr).replace(os.path.expanduser("~"), "~"))  # no local user folder in outputs
    for name, container in [("servicebus-emulator.log", "claims-lab-servicebus"), ("eventgrid-shim.log", "claims-lab-eventgrid-shim")]:
        log = subprocess.run(["docker", "logs", "--since", started, container], capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(log.stdout + log.stderr)
    from cloudtest.reporting import scrub_local_details
    scrub_local_details(folder, ROOT)  # no local paths, home folder or machine name in published outputs
    tests, failed = [], []
    if os.path.exists(xml):
        from cloudtest.reporting import markdown_summary
        with open(os.path.join(folder, "summary-by-file.md"), "w", encoding="utf-8") as f:
            f.write(markdown_summary(xml, "Run %s: results by test file" % label))
        for case in ET.parse(xml).getroot().iter("testcase"):
            name = "%s::%s" % (case.get("classname").split(".")[-1], case.get("name"))
            tests.append(name)
            if case.find("failure") is not None or case.find("error") is not None:
                failed.append(name)
    deploy_s = None
    try:
        deploy_s = json.load(open(os.path.join(ROOT, ".azure-stack.json"), encoding="utf-8"))["deploy_seconds"]
    except (OSError, ValueError, KeyError):
        pass
    return {"mode": mode, "defects": defects, "exit_code": proc.returncode, "tests": len(tests), "failed": failed,
            "passed": len(tests) - len(failed), "seconds": round(seconds, 1), "deploy_seconds": deploy_s,
            "evidence": os.path.relpath(folder, ROOT).replace("\\", "/")}


def versions():
    import azure.cosmos
    import azure.servicebus
    import azure.storage.blob
    return {"python": platform.python_version(), "platform": platform.platform(), "images": IMAGES,
            "sdk": "azure-storage-blob %s, azure-servicebus %s, azure-cosmos %s" % (
                azure.storage.blob.__version__, azure.servicebus.__version__, azure.cosmos.__version__)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--only", help="comma-separated defect ids for the matrix")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "results.json")
    results = {"run_at": dt.datetime.now().isoformat(timespec="seconds"), **versions(), "runs": [], "matrix": []}
    if a.only and os.path.exists(path):
        results = json.load(open(path, encoding="utf-8"))
    else:
        for mode in ("clean", "defects"):
            r = pytest_run(mode)
            print("%-7s  %d passed, %d failed  (%.0f s)" % (mode, r["passed"], len(r["failed"]), r["seconds"]), flush=True)
            results["runs"].append(r)
    if not a.quick:
        ids = [d.strip().upper() for d in a.only.split(",")] if a.only else list(DEFECTS)
        results["matrix"] = [m for m in results.get("matrix", []) if m["defects"] not in ids]
        for d in ids:
            r = pytest_run("defects", defects=d)
            print("%s  caught by %d test(s)  (%.0f s)" % (d, len(r["failed"]), r["seconds"]), flush=True)
            results["matrix"].append(r)
        results["matrix"].sort(key=lambda m: m["defects"])
    with open(path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    write_markdown(results)
    print("Wrote", OUT)


def write_markdown(res):
    env = "Python %s, %s, %s" % (res["python"], res["sdk"], res["platform"])
    lines = ["# Real results on the Azure emulators: clean mode vs defects mode", "",
             "Produced by `python scripts/run_azure_modes.py` on %s (%s)." % (res["run_at"][:10], env), "",
             "Images: " + ", ".join("`%s`" % i for i in res["images"]) + ".", "",
             "These are **lab results** on local emulators with synthetic data. They show which tests catch which bugs. "
             "They are not measurements of Azure, and the timings are laptop timings.", "",
             "| Mode | Tests | Passed | Failed | Wall time (incl. deploy) |", "|---|---|---|---|---|"]
    for r in res["runs"]:
        lines.append("| %s | %d | %d | %d | %.0f s |" % (r["mode"], r["tests"], r["passed"], len(r["failed"]), r["seconds"]))
    for r in res["runs"]:
        if r["mode"] == "defects":
            lines += ["", "## Failing tests with every defect on", ""] + ["- `%s`" % t for t in r["failed"]]
    with open(os.path.join(OUT, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    if not res.get("matrix"):
        return
    by = {m["defects"]: m for m in res["matrix"]}
    caught_all = all(by.get(d) and by[d]["failed"] for d in DEFECTS)
    m = ["# Azure defect matrix: which tests catch which defect", "",
         "Each row is one run with **only that defect switched on** (`pytest azure_tests --defects Dxx`), on a freshly "
         "deployed set of emulators. Run on %s (%s)." % (res["run_at"][:10], env), "",
         "Every defect is caught by at least one test." if caught_all else "WARNING: at least one defect was not caught.",
         "", "| Defect | What it is | Tests failed | Of |", "|---|---|---|---|"]
    for d, (title, _) in DEFECTS.items():
        r = by.get(d)
        m.append("| %s | %s | %s | %s |" % (d, title, len(r["failed"]) if r else "not run", r["tests"] if r else ""))
    for d, (title, text) in DEFECTS.items():
        r = by.get(d)
        m += ["", "## %s · %s" % (d, title), "", text, ""]
        m += ["- `%s`" % t for t in (r["failed"] if r else [])] or ["- (not run)"]
    with open(os.path.join(OUT, "defect_matrix.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(m) + "\n")


if __name__ == "__main__":
    main()
