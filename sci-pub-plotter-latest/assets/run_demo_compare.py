#!/usr/bin/env python3
"""
run_demo_compare.py - One-command Before vs After Benchmark & Visual Proof Generator
"""

import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.image as mpimg
import pandas as pd

ASSETS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(ASSETS_DIR, ".."))
SCRIPTS_DIR = os.path.join(ROOT_DIR, "scripts")
OUT_DIR = os.path.join(ROOT_DIR, "demo_outputs")
os.makedirs(OUT_DIR, exist_ok=True)

if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

from stat_selector import print_summary
from pub_plotter import load_specs, plot_group_comparison, plot_trend_ribbon
from figure_auditor import audit_figure, print_audit


def make_naive_default_chart(df: pd.DataFrame, out_png: str) -> None:
    plt.rcdefaults()
    summary = df.groupby("Treatment", sort=False)["Strength_MPa"].agg(["mean", "std"]).reset_index()
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.bar(summary["Treatment"], summary["mean"], yerr=summary["std"], capsize=4)
    ax.set_title("Compressive Strength Comparison")
    ax.set_xlabel("Treatment")
    ax.set_ylabel("Strength_MPa")
    ax.grid(True)
    fig.savefig(out_png, dpi=100)
    plt.close(fig)


def make_comparison_poster(before_png: str, after_png: str, audit_before: dict, audit_after: dict, out_poster: str) -> None:
    plt.rcdefaults()
    plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]

    img_before = mpimg.imread(before_png)
    img_after = mpimg.imread(after_png)

    fig = plt.figure(figsize=(12.2, 5.8), dpi=300, facecolor="#F8F9FA")
    gs = fig.add_gridspec(1, 2, width_ratios=[1, 1.05], wspace=0.14, left=0.04, right=0.96, top=0.81, bottom=0.17)

    fig.suptitle(
        "sci-pub-plotter Benchmark: Default Matplotlib vs. Publication-Ready Output",
        fontsize=14, fontweight="bold", color="#1A1A1A", y=0.95
    )
    fig.text(
        0.5, 0.89,
        "Same dataset (n=14/group, containing non-normal skewed group)  |  Target: Nature Single Column (89 mm, 600 DPI, Vector PDF)",
        ha="center", va="center", fontsize=9.5, color="#4A5568"
    )

    ax1 = fig.add_subplot(gs[0, 0])
    ax1.imshow(img_before)
    ax1.axis("off")
    ax1.set_title(
        f"BEFORE: Default Matplotlib  [Audit: {audit_before['overall_status']} | {audit_before['summary']['fail']} FAIL]",
        fontsize=10.5, fontweight="bold", color="#C53030", pad=10
    )

    ax2 = fig.add_subplot(gs[0, 1])
    ax2.imshow(img_after)
    ax2.axis("off")
    ax2.set_title(
        f"AFTER: sci-pub-plotter  [Audit: {audit_after['overall_status']} | {audit_after['summary']['pass']}/{len(audit_after['checks'])} PASS]",
        fontsize=10.5, fontweight="bold", color="#2F855A", pad=10
    )

    before_notes = (
        "Issues caught: 100 DPI blurry | Wrong width (162.6 mm vs 89 mm)\n"
        "Bars hide raw distribution & outliers | No statistical verification | No vector PDF"
    )
    after_notes = (
        "Upgrades verified: Exact 89 mm x 74 mm @ 600 DPI + TrueType PDF/SVG\n"
        "Box + raw scatter + mean diamond | Auto Shapiro-Wilk -> Mann-Whitney U + Holm-Bonferroni"
    )
    fig.text(
        0.265, 0.075, before_notes, ha="center", va="center", fontsize=8.0, color="#9B2C2C",
        bbox=dict(boxstyle="round,pad=0.5", facecolor="#FFF5F5", edgecolor="#FEB2B2", linewidth=0.8)
    )
    fig.text(
        0.735, 0.075, after_notes, ha="center", va="center", fontsize=8.0, color="#22543D",
        bbox=dict(boxstyle="round,pad=0.5", facecolor="#F0FFF4", edgecolor="#9AE6B4", linewidth=0.8)
    )

    fig.savefig(out_poster, dpi=300, facecolor=fig.get_facecolor())
    plt.close(fig)


def _rel_paths(audit_dict: dict) -> dict:
    out = dict(audit_dict)
    for k in ("png_path", "pdf_path"):
        if out.get(k):
            out[k] = os.path.relpath(out[k], ROOT_DIR).replace("\\", "/")
    return out


def main():
    csv_path = os.path.join(ASSETS_DIR, "demo_experiment.csv")
    trend_csv = os.path.join(ASSETS_DIR, "demo_trend.csv")
    df = pd.read_csv(csv_path)
    trend_df = pd.read_csv(trend_csv)
    specs = load_specs()

    before_png = os.path.join(OUT_DIR, "before_default.png")
    make_naive_default_chart(df, before_png)

    after_prefix = os.path.join(OUT_DIR, "after_nature_pub")
    res_group = plot_group_comparison(
        df=df,
        group_col="Treatment",
        value_col="Strength_MPa",
        ylabel="Compressive strength (MPa)",
        journal_cfg=specs["journals"]["nature_single"],
        palette=specs["palettes"]["okabe_ito"],
        out_prefix=after_prefix,
        control="Control",
        panel_label="a",
        height_mm=74.0,
    )

    trend_prefix = os.path.join(OUT_DIR, "after_trend_pub")
    res_trend = plot_trend_ribbon(
        df=trend_df,
        x_col="Cycle",
        y_col="Retention_Pct",
        group_col="Method",
        xlabel="Cycle number",
        ylabel="Capacity retention (%)",
        journal_cfg=specs["journals"]["ieee_single"],
        palette=specs["palettes"]["okabe_ito"],
        out_prefix=trend_prefix,
        err_type="sd",
        panel_label="b",
    )

    with open(res_group["stat_json"], "r", encoding="utf-8") as f:
        stat_report = json.load(f)
    print_summary(stat_report)

    print("\n--- Auditing BEFORE Figure (vs Nature Single) ---")
    audit_before = audit_figure(before_png, journal="nature_single")
    print_audit(audit_before)

    print("\n--- Auditing AFTER Group Figure (vs Nature Single) ---")
    audit_after = audit_figure(
        res_group["png"],
        journal="nature_single",
        pdf_path=res_group["pdf"],
        stat_json_path=res_group["stat_json"],
    )
    print_audit(audit_after)

    print("\n--- Auditing AFTER Trend Figure (vs IEEE Single) ---")
    audit_trend = audit_figure(
        res_trend["png"],
        journal="ieee_single",
        pdf_path=res_trend["pdf"],
    )
    print_audit(audit_trend)

    with open(os.path.join(OUT_DIR, "audit_comparison.json"), "w", encoding="utf-8") as f:
        json.dump(
            {
                "before": _rel_paths(audit_before),
                "after": _rel_paths(audit_after),
                "after_trend": _rel_paths(audit_trend),
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    poster_path = os.path.join(OUT_DIR, "demo_before_vs_after.png")
    make_comparison_poster(before_png, res_group["png"], audit_before, audit_after, poster_path)
    print(f"\nDemo complete! Showcase poster saved to: {poster_path}")


if __name__ == "__main__":
    main()
