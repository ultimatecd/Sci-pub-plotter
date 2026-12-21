#!/usr/bin/env python3
"""
pub_plotter.py - Deterministic Publication-Grade Scientific Figure Engine
Generates Nature/Science/Cell/IEEE/ACS compliant figures with colorblind-safe palettes,
exact physical dimensions (mm), editable TrueType vector fonts (PDF/SVG), and 600 DPI PNG.
Supports CSV, TSV/TXT, and Excel (.xlsx/.xls) inputs.
"""

import argparse
import json
import os
import sys
from typing import Dict, List, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SPECS_PATH = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "references", "journal_specs.json"))

if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
from stat_selector import analyze_groups, load_table


def load_specs(specs_path: str = DEFAULT_SPECS_PATH) -> Dict:
    with open(specs_path, "r", encoding="utf-8") as f:
        return json.load(f)


def apply_journal_rcparams(journal_cfg: Dict) -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": journal_cfg["font_family"],
        "axes.unicode_minus": False,
        "font.size": journal_cfg["label_pt"],
        "axes.titlesize": journal_cfg["title_pt"],
        "axes.labelsize": journal_cfg["label_pt"],
        "xtick.labelsize": journal_cfg["tick_pt"],
        "ytick.labelsize": journal_cfg["tick_pt"],
        "legend.fontsize": journal_cfg["legend_pt"],
        "axes.linewidth": journal_cfg["spine_lw"],
        "xtick.major.width": journal_cfg["spine_lw"],
        "ytick.major.width": journal_cfg["spine_lw"],
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.major.size": 3.0,
        "ytick.major.size": 3.0,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "savefig.dpi": journal_cfg["dpi"],
    })


def plot_group_comparison(
    df: pd.DataFrame,
    group_col: str,
    value_col: str,
    ylabel: str,
    journal_cfg: Dict,
    palette: List[str],
    out_prefix: str,
    control: Optional[str] = None,
    panel_label: Optional[str] = None,
    title: Optional[str] = None,
    height_mm: Optional[float] = None,
    show_ns: bool = False,
    seed: int = 42,
) -> Dict:
    apply_journal_rcparams(journal_cfg)
    stat_report = analyze_groups(df, group_col, value_col, control=control)
    groups = stat_report["groups"]

    w_in = journal_cfg["width_mm"] / 25.4
    h_in = (height_mm if height_mm else journal_cfg["default_height_mm"]) / 25.4

    fig, ax = plt.subplots(figsize=(w_in, h_in), constrained_layout=True)

    rng = np.random.default_rng(seed)
    positions = np.arange(len(groups))
    all_vals = []

    for idx, g in enumerate(groups):
        vals = (
            pd.to_numeric(df.loc[df[group_col].astype(str) == g, value_col], errors="coerce")
            .dropna()
            .to_numpy(dtype=float)
        )
        all_vals.extend(vals.tolist())
        color = palette[idx % len(palette)]

        ax.boxplot(
            vals,
            positions=[idx],
            widths=0.46,
            patch_artist=True,
            showfliers=False,
            zorder=2,
            boxprops=dict(facecolor=color, alpha=0.25, edgecolor=color, linewidth=journal_cfg["data_lw"]),
            whiskerprops=dict(color=color, linewidth=journal_cfg["data_lw"]),
            capprops=dict(color=color, linewidth=journal_cfg["data_lw"]),
            medianprops=dict(color="#1A1A1A", linewidth=journal_cfg["data_lw"] * 1.2),
        )

        jitter = rng.uniform(-0.14, 0.14, size=len(vals))
        ax.scatter(
            np.full_like(vals, idx, dtype=float) + jitter,
            vals,
            s=14,
            facecolor=color,
            edgecolor="white",
            linewidth=0.45,
            alpha=0.92,
            zorder=3,
        )

        mean_val = float(np.mean(vals))
        ax.scatter(
            [idx],
            [mean_val],
            marker="D",
            s=20,
            facecolor="#1A1A1A",
            edgecolor="white",
            linewidth=0.6,
            zorder=4,
            label="Mean" if idx == 0 else None,
        )

    ax.yaxis.grid(True, linestyle="--", linewidth=0.45, alpha=0.28, color="#888888", zorder=0)
    ax.set_axisbelow(True)

    y_min = float(np.min(all_vals))
    y_max = float(np.max(all_vals))
    y_span = max(y_max - y_min, 1e-6)

    sig_pairs = [r for r in stat_report["pairwise"] if (show_ns or r["stars"] != "ns")]
    g_to_idx = {g: i for i, g in enumerate(groups)}
    sig_pairs.sort(key=lambda r: (abs(g_to_idx[r["group2"]] - g_to_idx[r["group1"]]), g_to_idx[r["group1"]]))

    current_y = y_max + 0.08 * y_span
    step_y = 0.13 * y_span
    bar_h = 0.025 * y_span

    for r in sig_pairs:
        x1 = g_to_idx[r["group1"]]
        x2 = g_to_idx[r["group2"]]
        if x1 > x2:
            x1, x2 = x2, x1
        ax.plot(
            [x1, x1, x2, x2],
            [current_y, current_y + bar_h, current_y + bar_h, current_y],
            color="#222222",
            linewidth=0.75,
        )
        short_m = "MWU" if "Mann" in r["method"] else ("Welch" if "Welch" in r["method"] else "t")
        p_txt = (
            f"{r['stars']} ({short_m}, p={r['p_adj']:.3g})"
            if r["p_adj"] >= 0.001
            else f"{r['stars']} ({short_m}, p<0.001)"
        )
        ax.text(
            (x1 + x2) / 2.0,
            current_y + bar_h + 0.015 * y_span,
            p_txt,
            ha="center",
            va="bottom",
            fontsize=max(journal_cfg["tick_pt"] - 0.8, 5.8),
            color="#1A1A1A",
        )
        current_y += step_y

    top_lim = (current_y + 0.08 * y_span) if sig_pairs else (y_max + 0.12 * y_span)
    bottom_lim = y_min - 0.10 * y_span
    ax.set_ylim(bottom_lim, top_lim)

    xtick_labels = [f"{g}\n(n={stat_report['group_stats'][g]['n']})" for g in groups]
    ax.set_xticks(positions)
    ax.set_xticklabels(xtick_labels)
    ax.set_ylabel(ylabel)

    if title:
        ax.set_title(title, pad=6, fontweight="bold")
    if panel_label:
        ax.text(
            -0.16, 1.05, panel_label,
            transform=ax.transAxes,
            fontsize=journal_cfg["panel_pt"],
            fontweight="bold",
            va="top",
            ha="left",
        )

    ax.legend(frameon=False, loc="lower right", handletextpad=0.3)

    png_path = f"{out_prefix}.png"
    pdf_path = f"{out_prefix}.pdf"
    svg_path = f"{out_prefix}.svg"
    stat_path = f"{out_prefix}_stats.json"

    fig.savefig(png_path, dpi=journal_cfg["dpi"])
    fig.savefig(pdf_path)
    fig.savefig(svg_path)
    plt.close(fig)

    with open(stat_path, "w", encoding="utf-8") as f:
        json.dump(stat_report, f, ensure_ascii=False, indent=2)

    return {
        "png": png_path,
        "pdf": pdf_path,
        "svg": svg_path,
        "stat_json": stat_path,
        "journal": journal_cfg["label"],
        "width_mm": journal_cfg["width_mm"],
        "height_mm": height_mm if height_mm else journal_cfg["default_height_mm"],
    }


def plot_trend_ribbon(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    group_col: str,
    xlabel: str,
    ylabel: str,
    journal_cfg: Dict,
    palette: List[str],
    out_prefix: str,
    err_type: str = "sd",
    panel_label: Optional[str] = None,
    title: Optional[str] = None,
    height_mm: Optional[float] = None,
) -> Dict:
    for col in (x_col, y_col, group_col):
        if col not in df.columns:
            raise ValueError(f"Column '{col}' not found. Available columns: {list(df.columns)}")

    apply_journal_rcparams(journal_cfg)
    w_in = journal_cfg["width_mm"] / 25.4
    h_in = (height_mm if height_mm else journal_cfg["default_height_mm"]) / 25.4

    fig, ax = plt.subplots(figsize=(w_in, h_in), constrained_layout=True)
    groups = list(dict.fromkeys(df[group_col].astype(str)))
    markers = ["o", "s", "^", "D", "v", "P"]

    for idx, g in enumerate(groups):
        sub = df[df[group_col].astype(str) == g]
        agg = sub.groupby(x_col)[y_col].agg(["mean", "std", "count"]).reset_index().sort_values(x_col)
        err = agg["std"].fillna(0.0) if err_type == "sd" else (agg["std"].fillna(0.0) / np.sqrt(agg["count"]))
        color = palette[idx % len(palette)]
        ax.plot(
            agg[x_col],
            agg["mean"],
            color=color,
            linewidth=journal_cfg["data_lw"] * 1.15,
            marker=markers[idx % len(markers)],
            markersize=3.4,
            markeredgecolor="white",
            markeredgewidth=0.4,
            label=f"{g} (mean +/- {err_type.upper()})",
            zorder=3,
        )
        ax.fill_between(
            agg[x_col],
            agg["mean"] - err,
            agg["mean"] + err,
            color=color,
            alpha=0.18,
            linewidth=0,
            zorder=2,
        )

    ax.yaxis.grid(True, linestyle="--", linewidth=0.45, alpha=0.28, color="#888888", zorder=0)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if title:
        ax.set_title(title, pad=6, fontweight="bold")
    if panel_label:
        ax.text(
            -0.16, 1.05, panel_label,
            transform=ax.transAxes,
            fontsize=journal_cfg["panel_pt"],
            fontweight="bold",
            va="top",
            ha="left",
        )
    ax.legend(frameon=False, loc="best")

    png_path = f"{out_prefix}.png"
    pdf_path = f"{out_prefix}.pdf"
    svg_path = f"{out_prefix}.svg"
    fig.savefig(png_path, dpi=journal_cfg["dpi"])
    fig.savefig(pdf_path)
    fig.savefig(svg_path)
    plt.close(fig)

    return {
        "png": png_path,
        "pdf": pdf_path,
        "svg": svg_path,
        "journal": journal_cfg["label"],
        "width_mm": journal_cfg["width_mm"],
        "height_mm": height_mm if height_mm else journal_cfg["default_height_mm"],
    }


def main():
    parser = argparse.ArgumentParser(description="Publication-grade scientific figure generator")
    parser.add_argument("--input", required=True, help="Input CSV, TSV, or Excel (.xlsx/.xls) path")
    parser.add_argument("--sheet", default=None, help="Sheet name for Excel input (default: first sheet)")
    parser.add_argument("--mode", choices=["group", "trend"], default="group", help="Plot mode")
    parser.add_argument("--group-col", required=True, help="Group column name")
    parser.add_argument("--value-col", required=True, help="Y value column name")
    parser.add_argument("--x-col", default=None, help="X column name (required for trend mode)")
    parser.add_argument("--xlabel", default="", help="X-axis label with units")
    parser.add_argument("--ylabel", required=True, help="Y-axis label with units")
    parser.add_argument("--journal", default="nature_single", help="Journal preset key in journal_specs.json")
    parser.add_argument("--palette", default="okabe_ito", help="Palette key in journal_specs.json")
    parser.add_argument("--control", default=None, help="Control group for vs-control significance brackets")
    parser.add_argument("--panel-label", default=None, help="Optional panel tag like 'a'")
    parser.add_argument("--title", default=None, help="Optional title")
    parser.add_argument("--height-mm", type=float, default=None, help="Override height in mm")
    parser.add_argument("--show-ns", action="store_true", help="Also draw non-significant brackets")
    parser.add_argument("--err-type", choices=["sd", "sem"], default="sd", help="Error ribbon type for trend mode")
    parser.add_argument("--out-prefix", default="pub_figure", help="Output filename prefix")
    args = parser.parse_args()

    specs = load_specs()
    if args.journal not in specs["journals"]:
        raise ValueError(f"Unknown journal '{args.journal}'. Available: {list(specs['journals'].keys())}")
    if args.palette not in specs["palettes"]:
        raise ValueError(f"Unknown palette '{args.palette}'. Available: {list(specs['palettes'].keys())}")

    df = load_table(args.input, sheet_name=args.sheet)
    journal_cfg = specs["journals"][args.journal]
    palette = specs["palettes"][args.palette]

    if args.mode == "group":
        res = plot_group_comparison(
            df=df,
            group_col=args.group_col,
            value_col=args.value_col,
            ylabel=args.ylabel,
            journal_cfg=journal_cfg,
            palette=palette,
            out_prefix=args.out_prefix,
            control=args.control,
            panel_label=args.panel_label,
            title=args.title,
            height_mm=args.height_mm,
            show_ns=args.show_ns,
        )
    else:
        if not args.x_col:
            raise ValueError("--x-col is required when --mode trend")
        res = plot_trend_ribbon(
            df=df,
            x_col=args.x_col,
            y_col=args.value_col,
            group_col=args.group_col,
            xlabel=args.xlabel or args.x_col,
            ylabel=args.ylabel,
            journal_cfg=journal_cfg,
            palette=palette,
            out_prefix=args.out_prefix,
            err_type=args.err_type,
            panel_label=args.panel_label,
            title=args.title,
            height_mm=args.height_mm,
        )

    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
