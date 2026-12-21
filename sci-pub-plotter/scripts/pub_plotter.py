#!/usr/bin/env python3
"""
pub_plotter.py - Deterministic Publication-Grade Scientific Figure Engine (v4.0)
Generates journal-compliant PNG (600 DPI), editable TrueType PDF (Type 42), SVG,
and a bound *_stats.json report (including data_fingerprint & English legend templates)
in a single deterministic pass.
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
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from stat_selector import analyze_groups, compute_fingerprint, load_table

DEFAULT_SPECS_PATH = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "references", "journal_specs.json"))


def load_specs(specs_path: str = DEFAULT_SPECS_PATH) -> Dict:
    with open(specs_path, "r", encoding="utf-8") as f:
        return json.load(f)


def resolve_colors(groups: List[str], palette: List[str], color_map_arg: Optional[str] = None) -> List[str]:
    """Assign deterministic colors to groups, supporting explicit persistent --color-map."""
    user_map: Dict[str, str] = {}
    if color_map_arg:
        if os.path.exists(color_map_arg):
            with open(color_map_arg, "r", encoding="utf-8") as f:
                user_map = json.load(f)
        else:
            user_map = json.loads(color_map_arg)

    colors: List[str] = []
    fallback_idx = 0
    for g in groups:
        if g in user_map:
            colors.append(user_map[g])
        else:
            colors.append(palette[fallback_idx % len(palette)])
            fallback_idx += 1
    return colors


def configure_journal_rc(j_cfg: Dict) -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": j_cfg["font_family"],
        "font.size": j_cfg["tick_pt"],
        "axes.labelsize": j_cfg["label_pt"],
        "axes.titlesize": j_cfg["title_pt"],
        "xtick.labelsize": j_cfg["tick_pt"],
        "ytick.labelsize": j_cfg["tick_pt"],
        "legend.fontsize": j_cfg["legend_pt"],
        "axes.linewidth": j_cfg["spine_lw"],
        "xtick.major.width": j_cfg["spine_lw"],
        "ytick.major.width": j_cfg["spine_lw"],
        "xtick.major.size": 3.0,
        "ytick.major.size": 3.0,
        "xtick.direction": "out",
        "ytick.direction": "out",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "figure.dpi": j_cfg["dpi"],
        "savefig.dpi": j_cfg["dpi"],
    })


def format_p_label(r: Dict) -> str:
    p_adj = r["p_adj"]
    stars = r["stars"]
    if p_adj is None:
        return "NA (blocked)"
    if p_adj < 0.001:
        p_txt = "p < 0.001"
    elif p_adj < 0.01:
        p_txt = f"p = {p_adj:.3f}"
    else:
        p_txt = f"p = {p_adj:.2f}"
    tag = "Welch" if "Welch" in r["method"] else ("MWU" if "Mann" in r["method"] else "Perm")
    return f"{stars} ({tag}, {p_txt})"


def plot_group_comparison(
    df: pd.DataFrame,
    group_col: str,
    value_col: str,
    ylabel: str,
    j_cfg: Dict,
    palette: List[str],
    out_prefix: str,
    test_method: str = "welch",
    group_order: Optional[List[str]] = None,
    color_map_arg: Optional[str] = None,
    control: Optional[str] = None,
    title: Optional[str] = None,
    panel_label: Optional[str] = None,
    height_mm: Optional[float] = None,
    show_all_ns: bool = False,
) -> Dict:
    configure_journal_rc(j_cfg)
    stat_report = analyze_groups(
        df,
        group_col=group_col,
        value_col=value_col,
        test_method=test_method,
        group_order=group_order,
        control=control,
    )
    groups = stat_report["groups"]
    colors = resolve_colors(groups, palette, color_map_arg)

    if len(groups) > len(palette) and not color_map_arg:
        stat_report["warnings"].append(
            f"Number of groups ({len(groups)}) exceeds palette size ({len(palette)}); colors cycled. Pass --color-map for distinct colors."
        )
    if len(groups) > 6:
        stat_report["warnings"].append(
            f"Figure has {len(groups)} groups (> 6); inspect exported PDF manually for X-axis label overlap or switch to double-column."
        )

    clean_df = df[[group_col, value_col]].dropna().copy()
    clean_df[value_col] = pd.to_numeric(clean_df[value_col], errors="coerce")
    clean_df = clean_df.dropna()
    clean_df[group_col] = clean_df[group_col].astype(str)
    data_list = [clean_df.loc[clean_df[group_col] == g, value_col].to_numpy(dtype=float) for g in groups]

    w_in = j_cfg["width_mm"] / 25.4
    h_in = (height_mm if height_mm else j_cfg["default_height_mm"]) / 25.4

    fig, ax = plt.subplots(figsize=(w_in, h_in), layout="constrained")
    positions = np.arange(len(groups))

    bp = ax.boxplot(
        data_list,
        positions=positions,
        widths=0.46,
        patch_artist=True,
        showfliers=False,
        medianprops={"color": "#1A1A1A", "linewidth": j_cfg["data_lw"] * 1.15},
        whiskerprops={"color": "#333333", "linewidth": j_cfg["spine_lw"]},
        capprops={"color": "#333333", "linewidth": j_cfg["spine_lw"]},
        boxprops={"linewidth": j_cfg["spine_lw"], "edgecolor": "#333333"},
    )
    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.32)

    rng = np.random.default_rng(42)
    for idx, (vals, color) in enumerate(zip(data_list, colors)):
        jitter = rng.uniform(-0.14, 0.14, size=len(vals))
        ax.scatter(
            np.full(len(vals), positions[idx]) + jitter,
            vals,
            s=14,
            color=color,
            edgecolors="#222222",
            linewidths=0.35,
            alpha=0.88,
            zorder=3,
        )
        ax.scatter(
            [positions[idx]],
            [np.mean(vals)],
            marker="D",
            s=16,
            color="#111111",
            edgecolors="#FFFFFF",
            linewidths=0.5,
            zorder=4,
            label="Mean" if idx == 0 else None,
        )

    y_min = float(min(np.min(v) for v in data_list))
    y_max = float(max(np.max(v) for v in data_list))
    y_span = max(y_max - y_min, 1e-6)

    sig_pairs = [
        r for r in stat_report["pairwise"]
        if r["p_adj"] is not None and (show_all_ns or r["stars"] != "ns")
    ]
    sig_pairs.sort(key=lambda r: abs(groups.index(r["group2"]) - groups.index(r["group1"])))

    top_cursor = y_max + 0.08 * y_span
    step_h = 0.125 * y_span
    tick_h = 0.025 * y_span

    for r in sig_pairs:
        i1 = groups.index(r["group1"])
        i2 = groups.index(r["group2"])
        x1, x2 = min(i1, i2), max(i1, i2)
        y_bar = top_cursor
        ax.plot(
            [x1, x1, x2, x2],
            [y_bar - tick_h, y_bar, y_bar, y_bar - tick_h],
            color="#222222",
            linewidth=j_cfg["spine_lw"],
        )
        ax.text(
            0.5 * (x1 + x2),
            y_bar + 0.012 * y_span,
            format_p_label(r),
            ha="center",
            va="bottom",
            fontsize=max(j_cfg["tick_pt"] - 0.8, 5.5),
            color="#111111",
        )
        top_cursor += step_h

    ax.set_ylim(y_min - 0.08 * y_span, max(y_max + 0.14 * y_span, top_cursor + 0.04 * y_span))
    ax.set_xticks(positions)
    ax.set_xticklabels([f"{g}\n(n={len(v)})" for g, v in zip(groups, data_list)])
    ax.set_ylabel(ylabel)
    ax.yaxis.grid(True, linestyle="--", linewidth=0.45, color="#D8D8D8", alpha=0.8)
    ax.set_axisbelow(True)

    # Place panel label via axes title (left-aligned) so constrained_layout reserves safe space
    if panel_label and title:
        ax.set_title(f"{panel_label}   {title}", loc="left", fontsize=j_cfg["title_pt"], fontweight="bold", pad=6)
    elif panel_label:
        ax.set_title(panel_label, loc="left", fontsize=j_cfg["panel_pt"], fontweight="bold", pad=4)
    elif title:
        ax.set_title(title, pad=6, fontweight="bold")

    ax.legend(frameon=False, loc="lower right", handletextpad=0.3, borderaxespad=0.3)

    png_path = f"{out_prefix}.png"
    pdf_path = f"{out_prefix}.pdf"
    svg_path = f"{out_prefix}.svg"
    stats_path = f"{out_prefix}_stats.json"

    fig.savefig(png_path, dpi=j_cfg["dpi"])
    fig.savefig(pdf_path)
    fig.savefig(svg_path)
    plt.close(fig)

    stat_report["figure_meta"] = {
        "journal_label": j_cfg["label"],
        "target_png": os.path.basename(png_path),
        "target_pdf": os.path.basename(pdf_path),
        "target_svg": os.path.basename(svg_path),
        "color_map": dict(zip(groups, colors)),
    }
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(stat_report, f, ensure_ascii=False, indent=2)

    return {
        "png": png_path,
        "pdf": pdf_path,
        "svg": svg_path,
        "stats_json": stats_path,
        "stat_report": stat_report,
    }


def plot_trend_ribbon(
    df: pd.DataFrame,
    x_col: str,
    group_col: str,
    value_col: str,
    xlabel: str,
    ylabel: str,
    j_cfg: Dict,
    palette: List[str],
    out_prefix: str,
    err_type: str = "sd",
    group_order: Optional[List[str]] = None,
    color_map_arg: Optional[str] = None,
    title: Optional[str] = None,
    panel_label: Optional[str] = None,
    height_mm: Optional[float] = None,
) -> Dict:
    configure_journal_rc(j_cfg)
    for col in (x_col, group_col, value_col):
        if col not in df.columns:
            raise ValueError(f"Column '{col}' not found. Available columns: {list(df.columns)}")

    clean_df = df[[x_col, group_col, value_col]].copy()
    missing_rows = int(clean_df.isna().any(axis=1).sum())
    clean_df = clean_df.dropna()
    clean_df[value_col] = pd.to_numeric(clean_df[value_col], errors="coerce")
    coerced_y = int(clean_df[value_col].isna().sum())
    clean_df = clean_df.dropna()
    if clean_df.empty:
        raise ValueError(
            f"No valid rows remain after cleaning columns '{x_col}', '{group_col}', '{value_col}'; "
            "cannot generate a trend figure."
        )
    clean_df[group_col] = clean_df[group_col].astype(str)

    # Attempt numeric coercion on x_col so "10" never sorts before "2"
    x_numeric = pd.to_numeric(clean_df[x_col], errors="coerce")
    x_is_numeric = bool(x_numeric.notna().all())
    if x_is_numeric:
        clean_df[x_col] = x_numeric

    warnings: List[str] = []
    data_groups = list(dict.fromkeys(clean_df[group_col]))
    if group_order:
        missing_in_data = [g for g in group_order if g not in data_groups]
        if missing_in_data:
            raise ValueError(
                f"Group(s) in group_order not found in data: {missing_in_data}. Available groups: {data_groups}"
            )
        omitted = [g for g in data_groups if g not in group_order]
        if omitted:
            warnings.append(
                f"group_order omits {len(omitted)} group(s) present in data ({', '.join(omitted)}); "
                "they are excluded from plot."
            )
        groups = group_order
    else:
        groups = data_groups

    colors = resolve_colors(groups, palette, color_map_arg)
    markers = ["o", "s", "^", "D", "v", "P", "X", "*"]

    if missing_rows + coerced_y > 0:
        warnings.append(f"Excluded {missing_rows + coerced_y} row(s) with missing or non-numeric values.")
    if not x_is_numeric:
        warnings.append(f"X column '{x_col}' contains non-numeric categories; preserving order of appearance.")

    w_in = j_cfg["width_mm"] / 25.4
    h_in = (height_mm if height_mm else j_cfg["default_height_mm"]) / 25.4

    fig, ax = plt.subplots(figsize=(w_in, h_in), layout="constrained")
    err_label = "SD" if err_type == "sd" else "SEM"
    series_summary = {}

    low_n_points = 0
    for idx, (g, color) in enumerate(zip(groups, colors)):
        sub = clean_df[clean_df[group_col] == g]
        if x_is_numeric:
            grouped = sub.groupby(x_col, sort=True)[value_col]
        else:
            x_order = list(dict.fromkeys(sub[x_col]))
            grouped = sub.groupby(x_col, sort=False)[value_col]

        agg = grouped.agg(["count", "mean", "std"]).reset_index()
        agg["std"] = agg["std"].fillna(0.0)
        low_n_points += int((agg["count"] < 3).sum())

        x_vals = agg[x_col].to_numpy()
        y_mean = agg["mean"].to_numpy(dtype=float)
        y_err = agg["std"].to_numpy(dtype=float) if err_type == "sd" else (agg["std"] / np.sqrt(agg["count"])).to_numpy(dtype=float)

        ax.plot(
            x_vals,
            y_mean,
            color=color,
            linewidth=j_cfg["data_lw"],
            marker=markers[idx % len(markers)],
            markersize=3.4,
            markeredgecolor="#FFFFFF",
            markeredgewidth=0.35,
            label=f"{g} (mean +/- {err_label})",
            zorder=3,
        )
        ax.fill_between(
            x_vals,
            y_mean - y_err,
            y_mean + y_err,
            color=color,
            alpha=0.18,
            linewidth=0,
            zorder=2,
        )
        series_summary[g] = {
            "n_points": int(len(agg)),
            "min_replicates_per_point": int(agg["count"].min()),
            "max_replicates_per_point": int(agg["count"].max()),
        }

    if low_n_points > 0:
        warnings.append(f"Detected {low_n_points} (group, x) point(s) with n < 3 replicates; error ribbons may be unstable.")

    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.yaxis.grid(True, linestyle="--", linewidth=0.45, color="#D8D8D8", alpha=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="best", handlelength=1.8)

    if panel_label and title:
        ax.set_title(f"{panel_label}   {title}", loc="left", fontsize=j_cfg["title_pt"], fontweight="bold", pad=6)
    elif panel_label:
        ax.set_title(panel_label, loc="left", fontsize=j_cfg["panel_pt"], fontweight="bold", pad=4)
    elif title:
        ax.set_title(title, pad=6, fontweight="bold")

    png_path = f"{out_prefix}.png"
    pdf_path = f"{out_prefix}.pdf"
    svg_path = f"{out_prefix}.svg"
    stats_path = f"{out_prefix}_stats.json"

    fig.savefig(png_path, dpi=j_cfg["dpi"])
    fig.savefig(pdf_path)
    fig.savefig(svg_path)
    plt.close(fig)

    fp_payload = {
        "mode": "trend",
        "x_col": x_col,
        "group_col": group_col,
        "value_col": value_col,
        "groups": groups,
        "n_rows": int(len(clean_df)),
    }
    trend_report = {
        "schema_version": "4.0.0",
        "mode": "trend",
        "data_fingerprint": compute_fingerprint(fp_payload),
        "x_col": x_col,
        "group_col": group_col,
        "value_col": value_col,
        "err_type": err_label,
        "groups": groups,
        "series_summary": series_summary,
        "degenerate_flags": [],
        "warnings": warnings,
        "legend_template": (
            f"Lines and shaded bands show mean +/- {err_label} of {ylabel} versus {xlabel} across "
            + ", ".join(f"{g} (n = {series_summary[g]['min_replicates_per_point']}–{series_summary[g]['max_replicates_per_point']} per point)" for g in groups)
            + "."
        ),
        "figure_meta": {
            "journal_label": j_cfg["label"],
            "target_png": os.path.basename(png_path),
            "target_pdf": os.path.basename(pdf_path),
            "target_svg": os.path.basename(svg_path),
            "color_map": dict(zip(groups, colors)),
        },
    }
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(trend_report, f, ensure_ascii=False, indent=2)

    return {
        "png": png_path,
        "pdf": pdf_path,
        "svg": svg_path,
        "stats_json": stats_path,
        "stat_report": trend_report,
    }


def main():
    parser = argparse.ArgumentParser(description="Generate journal-compliant scientific figures (PNG/PDF/SVG + bound stats JSON)")
    parser.add_argument("--input", required=True, help="Input CSV, TSV, or Excel (.xlsx) file")
    parser.add_argument("--sheet", default=None, help="Sheet name for .xlsx input (default: first sheet)")
    parser.add_argument("--mode", choices=["group", "trend"], default="group", help="Plot mode")
    parser.add_argument("--group-col", required=True, help="Group/Condition column")
    parser.add_argument("--value-col", required=True, help="Numeric metric column")
    parser.add_argument("--x-col", default=None, help="X-axis column (required for --mode trend)")
    parser.add_argument("--xlabel", default=None, help="X-axis label with units")
    parser.add_argument("--ylabel", required=True, help="Y-axis label with units")
    parser.add_argument("--test", choices=["welch", "mwu", "permutation"], default="welch", help="Consistent statistical test family for group mode (default: welch)")
    parser.add_argument("--group-order", default=None, help="Comma-separated explicit group display order")
    parser.add_argument("--color-map", default=None, help="JSON string or path mapping group name -> hex color")
    parser.add_argument("--control", default=None, help="Control group name for group mode")
    parser.add_argument("--show-ns", action="store_true", help="Also draw non-significant pairwise brackets in group mode")
    parser.add_argument("--err-type", choices=["sd", "sem"], default="sd", help="Error band type for trend mode")
    parser.add_argument("--journal", default="nature_single", help="Journal preset key from journal_specs.json")
    parser.add_argument("--palette", default="okabe_ito", help="Colorblind-safe palette key")
    parser.add_argument("--title", default=None, help="Optional figure title")
    parser.add_argument("--panel-label", default=None, help="Optional panel label (e.g. a, b)")
    parser.add_argument("--height-mm", type=float, default=None, help="Optional custom height in mm")
    parser.add_argument("--out-prefix", default="pub_figure", help="Output path prefix")
    args = parser.parse_args()

    specs = load_specs()
    if args.journal not in specs["journals"]:
        raise ValueError(f"Unknown journal '{args.journal}'. Available: {list(specs['journals'].keys())}")
    if args.palette not in specs["palettes"]:
        raise ValueError(f"Unknown palette '{args.palette}'. Available: {list(specs['palettes'].keys())}")

    j_cfg = specs["journals"][args.journal]
    palette = specs["palettes"][args.palette]
    df = load_table(args.input, sheet_name=args.sheet)
    g_order = [x.strip() for x in args.group_order.split(",")] if args.group_order else None

    out_dir = os.path.dirname(os.path.abspath(args.out_prefix))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    if args.mode == "group":
        res = plot_group_comparison(
            df=df,
            group_col=args.group_col,
            value_col=args.value_col,
            ylabel=args.ylabel,
            j_cfg=j_cfg,
            palette=palette,
            out_prefix=args.out_prefix,
            test_method=args.test,
            group_order=g_order,
            color_map_arg=args.color_map,
            control=args.control,
            title=args.title,
            panel_label=args.panel_label,
            height_mm=args.height_mm,
            show_all_ns=args.show_ns,
        )
    else:
        if not args.x_col:
            raise ValueError("--x-col is required when --mode trend")
        res = plot_trend_ribbon(
            df=df,
            x_col=args.x_col,
            group_col=args.group_col,
            value_col=args.value_col,
            xlabel=args.xlabel or args.x_col,
            ylabel=args.ylabel,
            j_cfg=j_cfg,
            palette=palette,
            out_prefix=args.out_prefix,
            err_type=args.err_type,
            group_order=g_order,
            color_map_arg=args.color_map,
            title=args.title,
            panel_label=args.panel_label,
            height_mm=args.height_mm,
        )

    print(f"Generated publication figures ({j_cfg['label']}):")
    for k in ("png", "pdf", "svg", "stats_json"):
        if k in res:
            print(f"  - {k.upper():10s}: {res[k]}")


if __name__ == "__main__":
    main()
