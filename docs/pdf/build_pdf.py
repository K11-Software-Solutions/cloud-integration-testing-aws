#!/usr/bin/env python3
"""Build docs/Cloud_Integration_Testing_AWS_Guide.pdf from the Markdown tutorials.

Needs: pip install markdown playwright pymupdf  &&  python -m playwright install chromium
Run:   python docs/pdf/build_pdf.py

How it works: Markdown -> one branded HTML file -> PDF with headless Chromium. It renders twice:
the first pass finds the page each chapter starts on, the second fills in the table of contents.
"""
import datetime
import html
import os
import re
import sys

import markdown
import pymupdf
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.dirname(HERE)
ROOT = os.path.dirname(DOCS)
TUT = os.path.join(DOCS, "tutorials")
OUT_PDF = os.path.join(DOCS, "Cloud_Integration_Testing_AWS_Guide.pdf")
OUT_HTML = os.path.join(HERE, "guide.html")



def _n_tests():
    """Number of tests in the last clean run (results/sample/results.json), so the text never goes stale."""
    import json
    try:
        res = json.load(open(os.path.join(ROOT, "results", "sample", "results.json"), encoding="utf-8"))
        return next(r["tests"] for r in res["runs"] if r["mode"] == "clean")
    except (OSError, ValueError, StopIteration, KeyError):
        return "the"


N_TESTS = _n_tests()
NAVY, BLUE, LIGHT = "#1F2749", "#008ADD", "#7CC8F5"

PARTS = [
    ("Part 1", "Fundamentals and setup", "What changes when you test an application built from managed services, running LocalStack, and reading the system as a tester.",
     ["00", "01", "02"]),
    ("Part 2", "End-to-end testing", "Waiting for asynchronous results without fixed sleeps, checking the data in DynamoDB and through the API, and troubleshooting with logs.",
     ["03", "04", "05"]),
    ("Part 3", "Failure, security and privacy", "Retries, dead-letter queues and idempotency; timeouts and throttling; IAM and secrets; PHI in logs; and the defect hunt.",
     ["06", "07", "08", "09", "10"]),
    ("Part 4", "Real AWS, CI and other clouds", "What only real AWS can tell you (outline, not run), CI and test reports on GitHub Actions, and the mapping to Azure and Google Cloud.",
     ["11", "12", "13"]),
    ("Part 5", "Interview Q&A", "Describing your cloud testing experience honestly, and sixteen questions with answers.", ["14"]),
]


def tutorial_files():
    files = {}
    for f in sorted(os.listdir(TUT)):
        m = re.match(r"(\d\d)-.*\.md$", f)
        if m:
            files[m.group(1)] = os.path.join(TUT, f)
    return files


def md_to_html(text, num):
    # Drop navigation lines; they make no sense on paper.
    text = re.sub(r"^\*\*(Next|Previous):\*\*.*$", "", text, flags=re.M)
    # <details> answer blocks -> styled boxes rendered as Markdown.
    text = re.sub(r"<details><summary>(.*?)</summary>",
                  lambda m: '<div class="answers" markdown="1">\n\n**%s**\n' % m.group(1), text)
    text = text.replace("</details>", "</div>")
    # Links to other tutorials or repo files become plain text with the path in code style.
    text = re.sub(r"(?<!!)\[([^\]]+)\]\((?!https?://)([^)]+)\)", lambda m: m.group(1), text)
    # Images in docs/images are referenced relative to the tutorials folder.
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "md_in_html", "sane_lists"])
    body = body.replace('src="../images/', 'src="../images/')
    # First H1 becomes the chapter title block.
    body = re.sub(r"<h1>(.*?)</h1>", lambda m: '<h1 class="chapter-title" id="ch-%s">%s</h1>' % (num, m.group(1)), body, count=1)
    # Blockquote right after the title = chapter goal box.
    body = body.replace("<blockquote>", '<div class="goal">', 1).replace("</blockquote>", "</div>", 1)
    return body


def chapter_title(path):
    with open(path, encoding="utf-8") as f:
        first = f.readline()
    return first.lstrip("# ").strip()


def build_html(page_numbers=None):
    n_tests = N_TESTS
    files = tutorial_files()
    logo = os.path.join(DOCS, "images", "k11_logo.png").replace("\\", "/")
    today = datetime.date.today().strftime("%B %Y")

    toc_rows = []
    for part, title, _, nums in PARTS:
        pn = (page_numbers or {}).get("part-" + part, "")
        toc_rows.append('<tr class="toc-part"><td><a href="#part-%s">%s · %s</a></td><td>%s</td></tr>'
                        % (part.replace(" ", ""), part, html.escape(title), pn))
        for n in nums:
            t = chapter_title(files[n])
            pn = (page_numbers or {}).get(n, "")
            toc_rows.append('<tr><td class="toc-ch"><a href="#ch-%s">%s</a></td><td>%s</td></tr>' % (n, html.escape(t), pn))

    chapters = []
    for part, title, blurb, nums in PARTS:
        chapters.append(
            '<section class="part-page" id="part-%s"><div class="part-label">%s</div><div class="part-title">%s</div>'
            '<div class="part-blurb">%s</div><div class="part-list">%s</div></section>'
            % (part.replace(" ", ""), part, html.escape(title), html.escape(blurb),
               "".join("<div>%s</div>" % html.escape(chapter_title(files[n])) for n in nums)))
        for n in nums:
            with open(files[n], encoding="utf-8") as f:
                chapters.append('<section class="chapter">%s</section>' % md_to_html(f.read(), n))

    with open(os.path.join(HERE, "guide.css"), encoding="utf-8") as f:
        css = f.read()

    return """<!doctype html><html><head><meta charset="utf-8"><title>Cloud Integration Testing on AWS Guide</title>
<style>{css}</style></head><body>
<section class="cover">
  <div class="cover-top"><img src="file:///{logo}" class="cover-logo"><div class="cover-brand">K11 TECH LAB</div></div>
  <div class="cover-main">
    <div class="cover-kicker">Beginner to advanced</div>
    <div class="cover-title">Cloud Integration<br>Testing on AWS</div>
    <div class="cover-sub">Event-driven end-to-end tests · S3, SQS, Lambda, DynamoDB, SNS, EventBridge, API Gateway · Retries, DLQ and idempotency · IAM, secrets and PHI · LocalStack, CI, Azure and GCP mapping · Interview Q&amp;A</div>
    <div class="cover-bar"></div>
  </div>
  <div class="cover-bottom">
    <div>Hands-on companion to the GitHub repository<br><b>K11-Software-Solutions/<br>cloud-integration-testing-aws</b></div>
    <div class="cover-meta">Kavita Jadhav · K11 Software Solutions<br>{today} · Python 3.11 · pytest · LocalStack 4.14.0</div>
  </div>
</section>

<section class="front">
  <h1 class="front-title">How to use this guide</h1>
  <p>This guide takes you from "what is different about testing in the cloud?" to finding ten planted bugs in an application built from AWS managed services, with tests you can read and run. Every chapter has matching code in the repository: one CloudFormation template, three Python Lambda functions, and {n_tests} pytest tests. It runs on a laptop with LocalStack in Docker: <b>no AWS account, no bill</b>.</p>
  <div class="callout"><b>The scenario used throughout.</b> A client's healthcare claims file lands in S3. An event goes through an SQS queue to a validation Lambda. Valid claims go to DynamoDB, invalid rows to a rejects queue, and SNS announces "load complete". Files that keep failing end up in a dead-letter queue. An EventBridge schedule runs a nightly summary, and an API Gateway API serves claims, with its key in Secrets Manager. All data is synthetic.</div>
  <h2>Set up once</h2>
<pre><code>git clone https://github.com/K11-Software-Solutions/cloud-integration-testing-aws
cd cloud-integration-testing-aws
docker compose up -d                  # LocalStack 4.14.0
pip install -r requirements.txt       # boto3, pytest, requests, PyYAML
python -m pytest                      # deploys the stack, clean mode: every test passes
python -m pytest --mode defects       # ten planted defects: tests fail on purpose</code></pre>
  <h2>Suggested pace</h2>
  <table><tr><th>Week</th><th>Chapters</th><th>Outcome</th></tr>
  <tr><td>1</td><td>00–05</td><td>You can run the lab, explain the architecture, write event-driven tests with proper waits, and troubleshoot with logs.</td></tr>
  <tr><td>2</td><td>06–10</td><td>You can test retries, the DLQ, idempotency, timeouts, throttling, IAM, secrets and PHI, and find the planted defects.</td></tr>
  <tr><td>3</td><td>11–14</td><td>You can plan real-AWS non-functional tests, run the suite in CI, map it to Azure and GCP, and answer interview questions.</td></tr></table>
  <h2>A note on numbers and on what was run</h2>
  <p>All results in this guide are <b>lab results</b> on LocalStack 4.14.0 (community image) with synthetic data, on a Windows 11 laptop with Python 3.11. They are real outputs of this repository and show which tests catch which bugs. They are <b>not</b> measurements of AWS, and the timings are laptop timings. There is no real patient data anywhere in the repository.</p>
  <p>Run and checked: the full suite in clean mode and in defects mode, each defect on its own, and a k6 functional smoke test against the local API. <b>Not run:</b> anything on a real AWS account (chapter 11 is an outline), IAM enforcement and X-Ray (not available in the free LocalStack image), and anything on a real Azure subscription or on Google Cloud (chapter 13 is a mapping; the Azure version of the lab runs on local emulators and has its own manual).</p>
</section>

<section class="toc"><h1 class="front-title">Contents</h1><table class="toc-table">{toc}</table></section>
{chapters}
<section class="back-cover"><img src="file:///{logo}" class="back-logo"><div class="back-text">K11 Software Solutions · K11 Tech Lab<br>github.com/K11-Software-Solutions</div></section>
</body></html>""".format(css=css, logo=logo, today=today, n_tests=n_tests, toc="\n".join(toc_rows), chapters="\n".join(chapters))


HEADER = '<div></div>'
FOOTER = ('<div style="width:100%;font-family:Segoe UI,Arial,sans-serif;font-size:8px;color:#6b7280;padding:0 18mm;'
          'display:flex;justify-content:space-between"><span>K11 Tech Lab · Cloud Integration Testing on AWS</span>'
          '<span><span class="pageNumber"></span></span></div>')


def render(page_numbers=None):
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(build_html(page_numbers))
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 794, "height": 1123})  # A4 at 96 dpi
        pg.goto("file:///" + OUT_HTML.replace("\\", "/"))
        pg.wait_for_load_state("networkidle")
        pg.emulate_media(media="print")
        too_wide = pg.evaluate("""() => [...document.querySelectorAll('table, pre, img')]
            .filter(e => e.getBoundingClientRect().right > 794).map(e => e.innerText.slice(0, 60))""")
        if too_wide:
            # Chromium would shrink EVERY page to fit the widest element, so stop here.
            raise SystemExit("Elements wider than A4: %s" % too_wide)
        pg.pdf(path=OUT_PDF, format="A4", print_background=True, display_header_footer=True,
               header_template=HEADER, footer_template=FOOTER, prefer_css_page_size=True)
        b.close()


def find_pages():
    """Chromium stores each id= anchor as a named destination; map them to 1-based page numbers."""
    doc = pymupdf.open(OUT_PDF)
    found = {}
    for name, dest in doc.resolve_names().items():
        if name.startswith("ch-"):
            found[name[3:]] = dest["page"] + 1
        elif name.startswith("part-Part"):
            found["part-Part " + name[len("part-Part"):]] = dest["page"] + 1
    doc.close()
    return found


def _part_of(n):
    for part, _, _, nums in PARTS:
        if n in nums:
            return part
    return ""


def mask_footer_on_full_bleed_pages(pages):
    """Chromium prints the footer on every page; hide it on the navy cover, part and back pages."""
    doc = pymupdf.open(OUT_PDF)
    navy = tuple(int(NAVY[i:i + 2], 16) / 255 for i in (1, 3, 5))
    full_bleed = {1, len(doc)} | {v for k, v in pages.items() if k.startswith("part-")}
    for n in full_bleed:
        page = doc[n - 1]
        r = page.rect
        page.add_redact_annot(pymupdf.Rect(0, r.height - 50, r.width, r.height), fill=navy)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
    doc.save(OUT_PDF + ".tmp", garbage=3, deflate=True)
    doc.close()
    os.replace(OUT_PDF + ".tmp", OUT_PDF)


if __name__ == "__main__":
    render()
    pages = find_pages()
    render(pages)
    mask_footer_on_full_bleed_pages(pages)
    doc = pymupdf.open(OUT_PDF)
    print("Wrote %s (%d pages). TOC entries found: %d" % (OUT_PDF, len(doc), len(pages)))
    missing = [n for n in tutorial_files() if n not in pages]
    if missing:
        print("WARNING: no page found for chapters", missing, file=sys.stderr)
