#!/usr/bin/env python3
"""Build docs/Cloud_Integration_Testing_Azure_Manual.pdf from the Markdown chapters in docs/azure/.

Needs: pip install markdown playwright pymupdf  &&  python -m playwright install chromium
Run:   python docs/pdf/build_azure_pdf.py

It reuses the AWS guide's pipeline (build_pdf.py: Markdown -> branded HTML -> PDF with headless Chromium, two passes
for the table of contents, and a check that nothing is wider than an A4 page), with its own cover, front matter and
parts.
"""
import datetime
import html
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_pdf as base  # noqa: E402

DOCS, ROOT = base.DOCS, base.ROOT
base.TUT = os.path.join(DOCS, "azure")
base.OUT_PDF = os.path.join(DOCS, "Cloud_Integration_Testing_Azure_Manual.pdf")
base.OUT_HTML = os.path.join(HERE, "azure_manual.html")


def _results():
    try:
        return json.load(open(os.path.join(ROOT, "results", "azure", "sample", "results.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


RES = _results()
N_TESTS = next((r["tests"] for r in RES.get("runs", []) if r["mode"] == "clean"), "the")

base.PARTS = [
    ("Part 1", "From AWS to Azure, and the local setup",
     "What carries over from the AWS lab and what doesn't, running the Azure emulators, and reading the design as a tester.",
     ["00", "01", "02"]),
    ("Part 2", "End-to-end testing on Azure",
     "Waiting for asynchronous results, checking the data in Cosmos DB and through the API, and troubleshooting with logs.",
     ["03", "04", "05"]),
    ("Part 3", "Failure, security and privacy",
     "Service Bus retries, dead-lettering and idempotency; timeouts, locks and throttling; RBAC, managed identity and "
     "Key Vault; PHI and the defect hunt.",
     ["06", "07", "08", "09"]),
    ("Part 4", "Real Azure, CI and interviews",
     "What only a subscription can tell you (outline, not run), CI and reports on GitHub Actions, and interview questions "
     "with answers.",
     ["10", "11", "12"]),
]
base.FOOTER = base.FOOTER.replace("Cloud Integration Testing on AWS", "Cloud Integration Testing on Azure")


def _result_rows():
    rows = []
    for r in RES.get("runs", []):
        rows.append("<tr><td>%s</td><td>%d</td><td>%d</td><td>%d</td></tr>" % (r["mode"], r["tests"], r["passed"], len(r["failed"])))
    return "".join(rows)


def build_html(page_numbers=None):
    files = base.tutorial_files()
    logo = os.path.join(DOCS, "images", "k11_logo.png").replace("\\", "/")
    today = datetime.date.today().strftime("%B %Y")
    toc_rows, chapters = [], []
    for part, title, blurb, nums in base.PARTS:
        pn = (page_numbers or {}).get("part-" + part, "")
        toc_rows.append('<tr class="toc-part"><td><a href="#part-%s">%s · %s</a></td><td>%s</td></tr>'
                        % (part.replace(" ", ""), part, html.escape(title), pn))
        for n in nums:
            pn = (page_numbers or {}).get(n, "")
            toc_rows.append('<tr><td class="toc-ch"><a href="#ch-%s">%s</a></td><td>%s</td></tr>'
                            % (n, html.escape(base.chapter_title(files[n])), pn))
        chapters.append(
            '<section class="part-page" id="part-%s"><div class="part-label">%s</div><div class="part-title">%s</div>'
            '<div class="part-blurb">%s</div><div class="part-list">%s</div></section>'
            % (part.replace(" ", ""), part, html.escape(title), html.escape(blurb),
               "".join("<div>%s</div>" % html.escape(base.chapter_title(files[n])) for n in nums)))
        for n in nums:
            with open(files[n], encoding="utf-8") as f:
                chapters.append('<section class="chapter">%s</section>' % base.md_to_html(f.read(), n))
    with open(os.path.join(HERE, "guide.css"), encoding="utf-8") as f:
        css = f.read()
    results_table = ""
    if RES.get("runs"):
        results_table = ('<table><tr><th>Mode</th><th>Tests</th><th>Passed</th><th>Failed</th></tr>%s</table>'
                         % _result_rows())

    return """<!doctype html><html><head><meta charset="utf-8"><title>Cloud Integration Testing on Azure Manual</title>
<style>{css}</style></head><body>
<section class="cover">
  <div class="cover-top"><img src="file:///{logo}" class="cover-logo"><div class="cover-brand">K11 TECH LAB</div></div>
  <div class="cover-main">
    <div class="cover-kicker">Hands-on manual</div>
    <div class="cover-title">Cloud Integration<br>Testing on Azure</div>
    <div class="cover-sub">Blob Storage, Event Grid, Service Bus, Azure Functions, Cosmos DB, Key Vault · Dead-lettering, locks and idempotency · RBAC and managed identity · Local emulators, Bicep and CI · Interview Q&amp;A</div>
    <div class="cover-bar"></div>
  </div>
  <div class="cover-bottom">
    <div>Companion to the GitHub repository<br><b>K11-Software-Solutions/<br>cloud-integration-testing-aws</b></div>
    <div class="cover-meta">Kavita Jadhav · K11 Software Solutions<br>{today} · Python 3.11 · pytest · Azure emulators</div>
  </div>
</section>

<section class="front">
  <h1 class="front-title">How to use this manual</h1>
  <p>This manual is the Azure companion to the AWS guide. It takes the same healthcare claims intake, rebuilt from Azure managed services, and shows how to test it end to end: data, messages, retries, dead-lettering, idempotency, timeouts, throttling, secrets, PHI and permissions. Every chapter has matching code in the repository: one Bicep template, four Python Azure Functions, and {n_tests} pytest tests in <code>azure_tests/</code>. It runs on a laptop with Microsoft's emulators in Docker: <b>no Azure subscription, no bill</b>.</p>
  <div class="callout"><b>The scenario.</b> A client's claims file lands in Blob Storage. Event Grid sends a BlobCreated event to a Service Bus queue. A Python Azure Function validates the rows: valid claims go to Cosmos DB, invalid rows to a rejects queue, and a Service Bus topic announces "load complete". Files that keep failing are dead-lettered after three deliveries. A timer trigger writes a nightly summary, and an HTTP-triggered API serves claims, with its key behind a Key Vault reference. All data is synthetic.</div>
  <h2>Set up once</h2>
<pre><code>git clone https://github.com/K11-Software-Solutions/cloud-integration-testing-aws
cd cloud-integration-testing-aws
pip install -r requirements.txt
python -m pytest azure_tests -m offline   # no Docker: throttling and static template checks
python -m pytest azure_tests              # deploys to the emulators, clean mode: every test passes
python -m pytest azure_tests --mode defects   # ten planted defects: tests fail on purpose</code></pre>
  <p>Starting the emulators accepts Microsoft's licence terms for the Service Bus emulator and SQL Server (<code>ACCEPT_EULA=Y</code>, see chapter 01).</p>
  <h2>Lab results in this manual</h2>
  {results_table}
  <p>These are <b>lab results</b> on local emulators (Azurite 3.38.0, Service Bus emulator 2.0.1, Cosmos DB emulator vnext-EN20261019, Azure Functions host 4.1055.300) with synthetic data, on a Windows 11 laptop with Python 3.11. They show which tests catch which bugs. They are <b>not</b> measurements of Azure, and the timings are laptop timings. There is no real patient data anywhere in the repository.</p>
  <h2>What was run and what was not</h2>
  <p><b>Run and checked:</b> the full Azure suite in clean mode and in defects mode, each defect on its own, and the Bicep template compiled with the Bicep CLI. <b>Not run:</b> anything on a real Azure subscription (chapter 10 is an outline). Event Grid, Key Vault and Application Insights have no emulators: Event Grid is replaced by a small stand-in, and Key Vault references, RBAC and log retention are checked statically in the compiled template. No emulator enforces RBAC.</p>
</section>

<section class="toc"><h1 class="front-title">Contents</h1><table class="toc-table">{toc}</table></section>
{chapters}
<section class="back-cover"><img src="file:///{logo}" class="back-logo"><div class="back-text">K11 Software Solutions · K11 Tech Lab<br>github.com/K11-Software-Solutions</div></section>
</body></html>""".format(css=css, logo=logo, today=today, n_tests=N_TESTS, results_table=results_table,
                         toc="\n".join(toc_rows), chapters="\n".join(chapters))


base.build_html = build_html

if __name__ == "__main__":
    import pymupdf
    base.render()
    pages = base.find_pages()
    base.render(pages)
    base.mask_footer_on_full_bleed_pages(pages)
    doc = pymupdf.open(base.OUT_PDF)
    print("Wrote %s (%d pages). TOC entries found: %d" % (base.OUT_PDF, len(doc), len(pages)))
    missing = [n for n in base.tutorial_files() if n not in pages]
    if missing:
        print("WARNING: no page found for chapters", missing, file=sys.stderr)
