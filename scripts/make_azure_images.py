#!/usr/bin/env python3
"""Draw docs/images/architecture_azure.png and docs/images/defect_matrix_azure.png
(from results/azure/sample/results.json).

    pip install matplotlib
    python scripts/make_azure_images.py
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
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from infra.azure.defects import DEFECTS  # noqa: E402
from make_images import BLUE, IMG, LIGHT, NAVY, PALE, RED, arrow, box  # noqa: E402

GREY = "#6B7280"


def architecture():
    fig, ax = plt.subplots(figsize=(11, 5.9), dpi=200)
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 5.95)
    ax.axis("off")
    ax.text(5.5, 5.7, "Claims intake on Azure managed services (runs locally on emulators)", ha="center",
            fontsize=12.5, color=NAVY, fontweight="bold")
    w, h = 1.75, 0.85
    box(ax, 0.1, 3.9, w, h, "Blob Storage", "container inbound, *.csv")
    box(ax, 0.1, 2.75, w, 0.7, "Event Grid", "BlobCreated (local: shim)", color=GREY)
    box(ax, 2.35, 3.9, w, h, "Service Bus queue", "intake, lock 30 s, 3 tries")
    box(ax, 4.6, 3.9, w, h, "Function validator", "Python 3.12, 10 s")
    box(ax, 7.0, 4.6, w, 0.7, "Cosmos DB", "claims + batches", color=BLUE)
    box(ax, 7.0, 3.4, w, 0.7, "SB queue rejects", "invalid rows", color=BLUE)
    box(ax, 9.15, 4.0, w * 0.98, 0.75, "SB topic", "load-complete", color=BLUE)
    box(ax, 2.35, 2.65, w, 0.75, "$DeadLetterQueue", "after 3 deliveries", color=RED)
    arrow(ax, 0.1 + w / 2, 3.9, 0.1 + w / 2, 3.45)
    arrow(ax, 0.1 + w, 3.1, 2.35, 4.1, "event")
    arrow(ax, 2.35 + w, 4.32, 4.6, 4.32)
    arrow(ax, 4.6 + w, 4.5, 7.0, 4.9)
    arrow(ax, 4.6 + w, 4.15, 7.0, 3.75)
    arrow(ax, 4.6 + w, 4.32, 9.15, 4.37)
    arrow(ax, 2.35 + w / 2, 3.9, 2.35 + w / 2, 3.4, color=RED)
    box(ax, 0.1, 1.25, w, h, "Timer trigger", "0 0 6 * * *")
    box(ax, 2.35, 1.25, w, h, "Function summary", "nightly + re-run route")
    box(ax, 4.6, 1.25, w, h, "Blob reports", "summaries/<date>.json", color=BLUE)
    box(ax, 7.0, 1.25, w, h, "HTTP trigger", "GET /api/claims, /batches")
    box(ax, 9.15, 1.25, w * 0.98, h, "Function API", "x-api-key check")
    arrow(ax, 0.1 + w, 1.67, 2.35, 1.67)
    arrow(ax, 2.35 + w, 1.67, 4.6, 1.67)
    arrow(ax, 7.0 + w, 1.67, 9.15, 1.67)
    ax.annotate("", xy=(8.6, 4.6), xytext=(9.6, 2.1), arrowprops=dict(arrowstyle="-|>", color=LIGHT, lw=1.3, ls="--"))
    ax.annotate("", xy=(7.3, 4.6), xytext=(3.2, 2.1), arrowprops=dict(arrowstyle="-|>", color=LIGHT, lw=1.3, ls="--"))
    ax.add_patch(FancyBboxPatch((0.1, 0.12), 10.8, 0.72, boxstyle="round,pad=0.02,rounding_size=0.08", fc=PALE, ec=LIGHT))
    ax.text(5.5, 0.48, "Key Vault (API key reference)   ·   Application Insights / Log Analytics (JSON lines, correlation id)"
            "   ·   managed identity + RBAC   ·   one Bicep template", ha="center", va="center", fontsize=7.9, color=NAVY)
    fig.savefig(os.path.join(IMG, "architecture_azure.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


def matrix():
    path = os.path.join(ROOT, "results", "azure", "sample", "results.json")
    if not os.path.exists(path):
        print("no %s; skipping defect_matrix_azure.png" % path)
        return
    res = json.load(open(path, encoding="utf-8"))
    by = {m["defects"]: m for m in res.get("matrix", [])}
    if not by:
        print("no matrix in results.json; skipping defect_matrix_azure.png")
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
    ax.set_title("Tests failed per test file, one defect at a time (Azure emulators lab run)", fontsize=10, color=NAVY)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.savefig(os.path.join(IMG, "defect_matrix_azure.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    os.makedirs(IMG, exist_ok=True)
    architecture()
    matrix()
    print("Wrote", IMG)
