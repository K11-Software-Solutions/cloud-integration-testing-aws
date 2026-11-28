#!/usr/bin/env python3
"""Draw docs/images/architecture.png and docs/images/defect_matrix.png (from results/sample/results.json).

    pip install matplotlib
    python scripts/make_images.py
"""
import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from infra.defects import DEFECTS  # noqa: E402

IMG = os.path.join(ROOT, "docs", "images")
NAVY, BLUE, LIGHT, PALE, INK, RED = "#1F2749", "#008ADD", "#7CC8F5", "#EAF6FD", "#1f2330", "#C0392B"


def box(ax, x, y, w, h, title, sub, color=NAVY, fg="white"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=color, ec=color))
    ax.text(x + w / 2, y + h * 0.64, title, ha="center", va="center", color=fg, fontsize=9, fontweight="bold")
    ax.text(x + w / 2, y + h * 0.3, sub, ha="center", va="center", color=fg, fontsize=7.6)


def arrow(ax, x1, y1, x2, y2, label=None, color=BLUE):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=color, lw=1.6))
    if label:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.12, label, ha="center", fontsize=7.2, color=INK)


def architecture():
    fig, ax = plt.subplots(figsize=(11, 5.6), dpi=200)
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 5.65)
    ax.axis("off")
    ax.text(5.5, 5.4, "Claims intake on AWS managed services (runs locally on LocalStack)", ha="center",
            fontsize=12.5, color=NAVY, fontweight="bold")
    w, h = 1.75, 0.85
    # main flow
    box(ax, 0.1, 3.7, w, h, "S3 inbound", "inbound/*.csv")
    box(ax, 2.35, 3.7, w, h, "SQS intake", "visibility 30 s, 3 tries")
    box(ax, 4.6, 3.7, w, h, "Lambda validator", "Python 3.12, 5 s")
    box(ax, 7.0, 4.4, w, 0.7, "DynamoDB", "claims + batches", color=BLUE)
    box(ax, 7.0, 3.2, w, 0.7, "SQS rejects", "invalid rows", color=BLUE)
    box(ax, 9.15, 3.8, w * 0.98, 0.75, "SNS", "load complete", color=BLUE)
    box(ax, 2.35, 2.45, w, 0.75, "SQS DLQ", "after 3 failures", color=RED)
    arrow(ax, 0.1 + w, 4.12, 2.35, 4.12, "event")
    arrow(ax, 2.35 + w, 4.12, 4.6, 4.12)
    arrow(ax, 4.6 + w, 4.3, 7.0, 4.7)
    arrow(ax, 4.6 + w, 3.95, 7.0, 3.55)
    arrow(ax, 4.6 + w, 4.12, 9.15, 4.17)
    arrow(ax, 2.35 + w / 2, 3.7, 2.35 + w / 2, 3.2, color=RED)
    # schedule and API
    box(ax, 0.1, 1.25, w, h, "EventBridge", "cron(0 6 * * ? *)")
    box(ax, 2.35, 1.25, w, h, "Lambda summary", "nightly")
    box(ax, 4.6, 1.25, w, h, "S3 reports", "summaries/<date>.json", color=BLUE)
    box(ax, 7.0, 1.25, w, h, "API Gateway", "GET /claims, /batches")
    box(ax, 9.15, 1.25, w * 0.98, h, "Lambda API", "x-api-key check")
    arrow(ax, 0.1 + w, 1.67, 2.35, 1.67)
    arrow(ax, 2.35 + w, 1.67, 4.6, 1.67)
    arrow(ax, 7.0 + w, 1.67, 9.15, 1.67)
    ax.annotate("", xy=(8.6, 4.4), xytext=(9.6, 2.1), arrowprops=dict(arrowstyle="-|>", color=LIGHT, lw=1.3, ls="--"))
    ax.annotate("", xy=(7.3, 4.4), xytext=(3.2, 2.1), arrowprops=dict(arrowstyle="-|>", color=LIGHT, lw=1.3, ls="--"))
    # cross-cutting
    ax.add_patch(FancyBboxPatch((0.1, 0.12), 10.8, 0.72, boxstyle="round,pad=0.02,rounding_size=0.08", fc=PALE, ec=LIGHT))
    ax.text(5.5, 0.48, "Secrets Manager (API key)   ·   CloudWatch Logs (JSON lines, correlation id)   ·   "
            "IAM role per function   ·   one CloudFormation template", ha="center", va="center", fontsize=8.6, color=NAVY)
    fig.savefig(os.path.join(IMG, "architecture.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


def matrix():
    path = os.path.join(ROOT, "results", "sample", "results.json")
    res = json.load(open(path, encoding="utf-8"))
    by = {m["defects"]: m for m in res.get("matrix", [])}
    if not by:
        print("no matrix in results.json; skipping defect_matrix.png")
        return
    ids = [d for d in DEFECTS if d in by]
    files = sorted({t.split("::")[0] for m in by.values() for t in m["failed"]})
    grid = [[sum(1 for t in by[d]["failed"] if t.startswith(f + "::")) for f in files] for d in ids]
    fig, ax = plt.subplots(figsize=(8.6, 4.6), dpi=200)
    ax.imshow([[1 if v else 0 for v in row] for row in grid], cmap=matplotlib.colors.ListedColormap(["#F4F6FA", BLUE]),
              aspect="auto")
    for i, row in enumerate(grid):
        for j, v in enumerate(row):
            if v:
                ax.text(j, i, str(v), ha="center", va="center", color="white", fontsize=8, fontweight="bold")
    ax.set_yticks(range(len(ids)), ["%s %s" % (d, DEFECTS[d][0]) for d in ids], fontsize=7.6)
    ax.set_xticks(range(len(files)), [f.replace("test_", "") for f in files], rotation=40, ha="right", fontsize=7.2)
    ax.set_title("Tests failed per test file, one defect at a time (LocalStack lab run)", fontsize=10, color=NAVY)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.savefig(os.path.join(IMG, "defect_matrix.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    os.makedirs(IMG, exist_ok=True)
    architecture()
    matrix()
    print("Wrote", IMG)
