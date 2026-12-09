"""P39 — build the 3 charts for the run-history report.

  outputs/defects_by_type.png     — defects by grouped class, per run
  outputs/dq_trend.png            — DQ score before vs after, per run
  outputs/revenue_before_after.png — revenue before vs after, per run

All three read outputs/run_history.json + outputs/defects.csv, so
they always show the pipeline's own numbers, never typed ones.
Run:  python3 src/build_charts.py   (after src/run_pipeline.py)
"""
import csv
import json
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})

# Defect classes grouped the way a client reads them: what was
# counted twice, what was spelled differently, what was typed in
# the wrong form, what was missing or invalid, what was a return.
GROUPS = [
    ("Duplicates", {"exact_duplicate", "fuzzy_duplicate"}, "#b3261e"),
    ("Spelling variants", {"product_variant", "category_variant",
                           "city_variant"}, "#e07b00"),
    ("Wrong format", {"date_format", "amount_as_text", "qty_as_text",
                      "phone_format"}, "#2f6db3"),
    ("Missing / invalid", {"email_invalid", "whitespace",
                           "missing_qty_price"}, "#6a4c93"),
    ("Returns kept", {"negative_qty_return"}, "#2e7d32"),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "run_history.json") as f:
        history = json.load(f)
    runs = history["runs"]
    run_ids = [r["run_id"] for r in runs]

    with open(OUT / "defects.csv", newline="") as f:
        defects = list(csv.DictReader(f))
    counts = defaultdict(lambda: defaultdict(int))
    for d in defects:
        counts[d["run_id"]][d["defect_type"]] += 1

    # ---- 1. defects by grouped class, per run (stacked bars) ----
    fig, ax = plt.subplots(figsize=(9, 4.6))
    bottom = [0] * len(run_ids)
    for label, classes, colour in GROUPS:
        vals = [sum(counts[r][c] for c in classes) for r in run_ids]
        ax.bar(run_ids, vals, bottom=bottom, label=f"{label} "
               f"({sum(vals)})", color=colour)
        for x, (v, b) in enumerate(zip(vals, bottom)):
            if v:
                ax.text(x, b + v / 2, str(v), ha="center", va="center",
                        color="white", fontsize=9, fontweight="bold")
        bottom = [b + v for b, v in zip(bottom, vals)]
    for x, total in enumerate(bottom):
        ax.text(x, total + 3, str(total), ha="center", va="bottom",
                fontsize=10, fontweight="bold")
    ax.set_title("Defects found per weekly run, by class "
                 f"(total {history['totals']['total_defects']})")
    ax.set_ylabel("Defects")
    ax.set_ylim(0, max(bottom) * 1.15)
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT / "defects_by_type.png", dpi=150)
    plt.close(fig)

    # ---- 2. DQ score trend (before vs after, per run) ----
    fig, ax = plt.subplots(figsize=(9, 4.2))
    before = [r["dq_before_pct"] for r in runs]
    after = [r["dq_after_pct"] for r in runs]
    ax.plot(run_ids, before, marker="o", label="Before cleaning",
            color="#b3261e", linewidth=2)
    ax.plot(run_ids, after, marker="s", label="After cleaning",
            color="#2e7d32", linewidth=2)
    for x, (b, a) in enumerate(zip(before, after)):
        ax.annotate(f"{b}%", (x, b), textcoords="offset points",
                    xytext=(0, -16), ha="center", fontsize=9,
                    color="#b3261e")
        ax.annotate(f"{a}%", (x, a), textcoords="offset points",
                    xytext=(0, 10), ha="center", fontsize=9,
                    fontweight="bold", color="#2e7d32")
    ax.set_title("Data-quality score: the files arrive cleaner every week")
    ax.set_ylabel("DQ score (%)")
    ax.set_ylim(min(before) - 1.5, 100.4)
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT / "dq_trend.png", dpi=150)
    plt.close(fig)

    # ---- 3. revenue before vs after, per run ----
    fig, ax = plt.subplots(figsize=(9, 4.2))
    x = range(len(run_ids))
    w = 0.36
    rev_b = [r["revenue_before_pkr"] / 1e6 for r in runs]
    rev_a = [r["revenue_after_pkr"] / 1e6 for r in runs]
    ax.bar([i - w / 2 for i in x], rev_b, w, label="As received",
           color="#2f6db3")
    ax.bar([i + w / 2 for i in x], rev_a, w, label="After cleaning",
           color="#2e7d32")
    for i, r in enumerate(runs):
        ax.text(i - w / 2, rev_b[i] + 0.08, f"{rev_b[i]:.2f}", ha="center",
                fontsize=9)
        ax.text(i + w / 2, rev_a[i] + 0.08, f"{rev_a[i]:.2f}", ha="center",
                fontsize=9, fontweight="bold")
        ax.text(i, max(rev_b[i], rev_a[i]) + 0.32,
                f"−PKR {r['duplicate_revenue_pkr']:,.0f} duplicates",
                ha="center", fontsize=8, color="#b3261e")
    ax.set_xticks(list(x))
    ax.set_xticklabels(run_ids)
    ax.set_title("Revenue before vs after cleaning, per run (PKR millions)")
    ax.set_ylabel("PKR millions")
    ax.set_ylim(0, max(rev_b) * 1.18)
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT / "revenue_before_after.png", dpi=150)
    plt.close(fig)

    print("wrote outputs/defects_by_type.png, dq_trend.png, "
          "revenue_before_after.png")


if __name__ == "__main__":
    main()
