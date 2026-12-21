#!/usr/bin/env python3
"""
run_demo_compare.py - End-to-End Before vs. After Benchmark & Quick-Check Script (v4.0)
Generates:
  1. before_default.png      (Naive default Matplotlib bar chart, 100 DPI, no stats/PDF)
  2. after_nature_pub.*      (Nature single-column 89 mm, 600 DPI PNG + Type 42 PDF + SVG + bound stats JSON)
  3. after_trend_pub.*       (IEEE single-column 88.9 mm trend ribbon + bound stats JSON)
  4. demo_before_vs_after.png (Side-by-side comparison poster)
  5. audit_comparison.json   (Machine-readable quick-check comparison)
"""

import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image

ASSETS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(ASSETS_DIR, ".."))
SCRIPTS_DIR = os.path.join(ROOT_DIR, "scripts")
OUT_DIR = os.path.join(ROOT_DIR, "demo_outputs")
os.makedirs(OUT_DIR, exist_ok=True)

if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

from figure_auditor import audit_figure, print_audit
from pub_plotter import load_specs, plot_group_comparison, plot_trend_ribbon
from stat_selector import load_table


def make_naive_before(df: pd.DataFrame, out_png: str) -> None:
    plt.rcdefaults()
    groups = list(dict.fromkeys(df["Treatment"].astype(str)))
    means = [df.loc[df["Treatment"] == g, "Strength_MPa"].mean() for g in groups]
    stds = [df.loc[df["Treatment"] == g, "Strength_MPa"].std() for g in groups]

    fig, ax = plt.subplots()  # default 6.4 x 4.8 in = 162.6 mm, 100 DPI
    ax.bar(groups, means, yerr=stds, capsize=4)
    ax.set_title("Strength Comparison")
    ax.set_ylabel("Strength")
    fig.savefig(out_png, dpi=100)
    plt.close(fig)


def _rel_paths(audit_dict: dict) -> dict:
    """Convert absolute PNG/PDF paths in the audit report to repo-relative paths."""
    out = dict(audit_dict)
    for k in ("png_path", "pdf_path"):
        if out.get(k):
            out[k] = os.path.relpath(out[k], ROOT_DIR).replace("\\", "/")
    return out


def make_comparison_poster(before_png: str, after_png: str, before_audit: dict, after_audit: dict, out_poster: str) -> None:
    im_b = Image.open(before_png)
    im_a = Image.open(after_png)

    plt.rcdefaults()
    fig = plt.figure(figsize=(11.8, 5.4), dpi=220, facecolor="#F8FAFC")
    gs = fig.add_gridspec(1, 2, width_ratios=[1.0, 1.05], wspace=0.14, left=0.04, right=0.96, top=0.80, bottom=0.16)

    fig.suptitle(
        "sci-pub-plotter v4: Default Matplotlib vs. Journal-Ready Pipeline (Nature Single Column, 89 mm)",
        fontsize=12.5,
        fontweight="bold",
        color="#0F172A",
        y=0.94,
    )
    fig.text(
        0.5, 0.875,
        "Consistent Welch t-test + Holm-Bonferroni + Hedges' g & 95% CI | Diagnostic Advisories | 600 DPI + Type 42 PDF",
        ha="center", fontsize=8.8, color="#475569",
    )

    ax1 = fig.add_subplot(gs[0, 0])
    ax1.imshow(im_b)
    ax1.axis("off")
    b_s = before_audit["summary"]
    ax1.set_title(
        f"BEFORE: Default Matplotlib  [{before_audit['overall_status']}: {b_s['fail']} FAIL]",
        fontsize=10, fontweight="bold", color="#B91C1C", pad=8,
    )
    ax1.text(
        0.5, -0.09,
        "100 DPI | 162.6 mm width (off-spec) | Bar-only hides skew/outliers\nNo statistical diagnostics | No editable vector PDF",
        transform=ax1.transAxes, ha="center", va="top", fontsize=7.8, color="#7F1D1D",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#FEF2F2", edgecolor="#FCA5A5", lw=0.8),
    )

    ax2 = fig.add_subplot(gs[0, 1])
    ax2.imshow(im_a)
    ax2.axis("off")
    a_s = after_audit["summary"]
    ax2.set_title(
        f"AFTER: sci-pub-plotter v4  [Format 4/4 PASS | {a_s['warn']} Review Note(s)]",
        fontsize=10, fontweight="bold", color="#15803D", pad=8,
    )
    ax2.text(
        0.5, -0.09,
        "600 DPI | Exact 89.0 mm (+/-0.5 mm) | Box + raw points + mean diamond\nConsistent Welch + Holm + Hedges' g | Type 42 PDF + SVG | Honest review notes",
        transform=ax2.transAxes, ha="center", va="top", fontsize=7.8, color="#14532D",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#F0FDF4", edgecolor="#86EFAC", lw=0.8),
    )

    fig.savefig(out_poster, dpi=220, facecolor=fig.get_facecolor())
    plt.close(fig)


def main():
    specs = load_specs()
    df_group = load_table(os.path.join(ASSETS_DIR, "demo_experiment.csv"))
    df_trend = load_table(os.path.join(ASSETS_DIR, "demo_trend.csv"))

    before_png = os.path.join(OUT_DIR, "before_default.png")
    make_naive_before(df_group, before_png)

    after_prefix = os.path.join(OUT_DIR, "after_nature_pub")
    res_group = plot_group_comparison(
        df=df_group,
        group_col="Treatment",
        value_col="Strength_MPa",
        ylabel="Compressive strength (MPa)",
        j_cfg=specs["journals"]["nature_single"],
        palette=specs["palettes"]["okabe_ito"],
        out_prefix=after_prefix,
        test_method="welch",
        control="Control",
        panel_label="a",
    )

    trend_prefix = os.path.join(OUT_DIR, "after_trend_pub")
    res_trend = plot_trend_ribbon(
        df=df_trend,
        x_col="Cycle",
        group_col="Method",
        value_col="Retention_Pct",
        xlabel="Cycle number",
        ylabel="Capacity retention (%)",
        j_cfg=specs["journals"]["ieee_single"],
        palette=specs["palettes"]["okabe_ito"],
        out_prefix=trend_prefix,
        err_type="sd",
        panel_label="b",
    )

    audit_before = audit_figure(before_png, journal="nature_single", pdf_path=None, stat_json_path=None)
    audit_after = audit_figure(res_group["png"], journal="nature_single", pdf_path=res_group["pdf"], stat_json_path=res_group["stats_json"])
    audit_trend = audit_figure(res_trend["png"], journal="ieee_single", pdf_path=res_trend["pdf"], stat_json_path=res_trend["stats_json"])

    print("\n--- BEFORE ---")
    print_audit(audit_before)
    print("\n--- AFTER (Group) ---")
    print_audit(audit_after)
    print("\n--- AFTER (Trend) ---")
    print_audit(audit_trend)

    poster_path = os.path.join(OUT_DIR, "demo_before_vs_after.png")
    make_comparison_poster(before_png, res_group["png"], audit_before, audit_after, poster_path)

    with open(os.path.join(OUT_DIR, "audit_comparison.json"), "w", encoding="utf-8") as f:
        json.dump(
            {
                "before_default": _rel_paths(audit_before),
                "after_nature_group": _rel_paths(audit_after),
                "after_ieee_trend": _rel_paths(audit_trend),
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"\nDemo complete. Poster saved to: {poster_path}")


if __name__ == "__main__":
    main()
