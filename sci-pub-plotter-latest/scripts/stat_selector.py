#!/usr/bin/env python3
"""
stat_selector.py - Automated Statistical Assumption Checker & Test Selector
Supports CSV, TSV/TXT, and Excel (.xlsx/.xls) inputs.
Checks Shapiro-Wilk normality, Levene variance homogeneity, IQR outliers (without silent dropping),
selects Student t / Welch t / Mann-Whitney U per pair, and applies Holm-Bonferroni correction.
"""

import argparse
import json
import os
from itertools import combinations
from typing import Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd
from scipy import stats


def load_table(path: str, sheet_name: Optional[Union[str, int]] = 0) -> pd.DataFrame:
    """Load tabular data from CSV, TSV/TXT, or Excel (.xlsx/.xls)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".tsv", ".txt"):
        return pd.read_csv(path, sep="\t")
    if ext in (".xlsx", ".xls"):
        try:
            target_sheet: Union[str, int] = 0 if sheet_name is None else sheet_name
            return pd.read_excel(path, sheet_name=target_sheet)
        except ImportError as exc:
            raise ImportError(
                "Reading Excel files requires 'openpyxl'. Install it with: pip install openpyxl"
            ) from exc
    return pd.read_csv(path)


def p_to_stars(p: float) -> str:
    if np.isnan(p):
        return "NA"
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def holm_bonferroni(p_values: List[float]) -> List[float]:
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    adj = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        val = min(1.0, p * (m - rank))
        running_max = max(running_max, val)
        adj[orig_idx] = running_max
    return adj


def analyze_groups(
    df: pd.DataFrame,
    group_col: str,
    value_col: str,
    group_order: Optional[List[str]] = None,
    control: Optional[str] = None,
    alpha: float = 0.05,
) -> Dict:
    for col in (group_col, value_col):
        if col not in df.columns:
            raise ValueError(f"Column '{col}' not found. Available columns: {list(df.columns)}")

    clean_df = df[[group_col, value_col]].copy()
    missing_rows = int(clean_df.isna().any(axis=1).sum())
    clean_df = clean_df.dropna()
    clean_df[value_col] = pd.to_numeric(clean_df[value_col], errors="coerce")
    coerced_missing = int(clean_df[value_col].isna().sum())
    clean_df = clean_df.dropna()

    groups = group_order if group_order else list(dict.fromkeys(clean_df[group_col].astype(str)))
    clean_df[group_col] = clean_df[group_col].astype(str)

    group_stats = {}
    samples = {}
    warnings = []

    if missing_rows + coerced_missing > 0:
        warnings.append(
            f"Excluded {missing_rows + coerced_missing} row(s) with missing or non-numeric values before analysis."
        )

    for g in groups:
        vals = clean_df.loc[clean_df[group_col] == g, value_col].to_numpy(dtype=float)
        if len(vals) == 0:
            raise ValueError(f"Group '{g}' has no valid numeric observations.")
        samples[g] = vals
        q1, med, q3 = np.percentile(vals, [25, 50, 75])
        iqr = q3 - q1
        lower_fence = q1 - 1.5 * iqr
        upper_fence = q3 + 1.5 * iqr
        outliers = [float(v) for v in vals if v < lower_fence or v > upper_fence]

        if 3 <= len(vals) <= 5000:
            shapiro_stat, shapiro_p = stats.shapiro(vals)
            is_normal = bool(shapiro_p >= alpha)
        else:
            shapiro_stat, shapiro_p = float("nan"), float("nan")
            is_normal = False
            warnings.append(f"Group '{g}' has n={len(vals)}; Shapiro-Wilk requires 3 <= n <= 5000.")

        if outliers:
            warnings.append(
                f"Group '{g}' contains {len(outliers)} IQR outlier(s) ({[round(x, 2) for x in outliers]}). "
                "Kept intact without silent removal; review experimental logs manually."
            )

        group_stats[g] = {
            "n": int(len(vals)),
            "mean": float(np.mean(vals)),
            "sd": float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0,
            "sem": float(stats.sem(vals)) if len(vals) > 1 else 0.0,
            "median": float(med),
            "q1": float(q1),
            "q3": float(q3),
            "iqr": float(iqr),
            "shapiro_stat": None if np.isnan(shapiro_stat) else float(shapiro_stat),
            "shapiro_p": None if np.isnan(shapiro_p) else float(shapiro_p),
            "is_normal": is_normal,
            "outliers": outliers,
        }

    all_arrays = [samples[g] for g in groups]
    if len(groups) >= 2:
        lev_stat, lev_p = stats.levene(*all_arrays)
        equal_var_global = bool(lev_p >= alpha)
    else:
        lev_stat, lev_p, equal_var_global = float("nan"), float("nan"), True

    all_normal = all(group_stats[g]["is_normal"] for g in groups)
    omnibus = {}
    if len(groups) > 2:
        if all_normal and equal_var_global:
            stat_v, p_v = stats.f_oneway(*all_arrays)
            omnibus = {"method": "One-way ANOVA", "stat": float(stat_v), "p_value": float(p_v)}
        else:
            stat_v, p_v = stats.kruskal(*all_arrays)
            omnibus = {"method": "Kruskal-Wallis H", "stat": float(stat_v), "p_value": float(p_v)}

    if control is not None:
        if control not in groups:
            raise ValueError(f"Control group '{control}' not found in groups: {groups}")
        pairs: List[Tuple[str, str]] = [(control, g) for g in groups if g != control]
    else:
        pairs = list(combinations(groups, 2))

    raw_results = []
    for g1, g2 in pairs:
        v1, v2 = samples[g1], samples[g2]
        both_normal = group_stats[g1]["is_normal"] and group_stats[g2]["is_normal"]
        _, pair_lev_p = stats.levene(v1, v2)
        pair_eq_var = bool(pair_lev_p >= alpha)

        if both_normal and pair_eq_var:
            stat_v, p_v = stats.ttest_ind(v1, v2, equal_var=True)
            method = "Student t-test"
            reason = "Both groups pass Shapiro-Wilk and Levene tests"
        elif both_normal and not pair_eq_var:
            stat_v, p_v = stats.ttest_ind(v1, v2, equal_var=False)
            method = "Welch t-test"
            reason = "Both groups normal, but Levene test indicates unequal variance"
        else:
            stat_v, p_v = stats.mannwhitneyu(v1, v2, alternative="two-sided")
            method = "Mann-Whitney U"
            non_norm = [g for g in (g1, g2) if not group_stats[g]["is_normal"]]
            reason = f"Non-normal distribution detected in {', '.join(non_norm)} (Shapiro-Wilk p < {alpha})"

        raw_results.append({
            "group1": g1,
            "group2": g2,
            "method": method,
            "reason": reason,
            "stat": float(stat_v),
            "p_raw": float(p_v),
            "levene_p": float(pair_lev_p),
        })

    adj_ps = holm_bonferroni([r["p_raw"] for r in raw_results])
    for r, p_adj in zip(raw_results, adj_ps):
        r["p_adj"] = float(p_adj)
        r["stars"] = p_to_stars(p_adj)

    return {
        "group_col": group_col,
        "value_col": value_col,
        "alpha": alpha,
        "control": control,
        "groups": groups,
        "group_stats": group_stats,
        "levene_global": {
            "stat": None if np.isnan(lev_stat) else float(lev_stat),
            "p_value": None if np.isnan(lev_p) else float(lev_p),
            "equal_var": equal_var_global,
        },
        "omnibus": omnibus,
        "pairwise": raw_results,
        "multiple_testing_correction": "Holm-Bonferroni",
        "warnings": warnings,
    }


def print_summary(report: Dict) -> None:
    print("=== Statistical Assumption & Selection Report ===")
    print(f"Target variable: {report['value_col']} by {report['group_col']} (alpha={report['alpha']})")
    print("\n[1] Per-Group Summary & Normality (Shapiro-Wilk):")
    for g in report["groups"]:
        s = report["group_stats"][g]
        sp = f"{s['shapiro_p']:.4f}" if s["shapiro_p"] is not None else "NA"
        norm_flag = "NORMAL" if s["is_normal"] else "NON-NORMAL"
        out_str = f", outliers={len(s['outliers'])}" if s["outliers"] else ""
        print(
            f"  - {g:15s}: n={s['n']:2d}, mean={s['mean']:.2f} +/- {s['sd']:.2f} (SD), "
            f"median={s['median']:.2f} (IQR={s['iqr']:.2f}), Shapiro p={sp} [{norm_flag}]{out_str}"
        )

    if report["omnibus"]:
        om = report["omnibus"]
        print(f"\n[2] Omnibus Test: {om['method']} (stat={om['stat']:.3f}, p={om['p_value']:.4g})")

    print(f"\n[3] Pairwise Tests (Correction: {report['multiple_testing_correction']}):")
    for r in report["pairwise"]:
        print(
            f"  - {r['group1']} vs {r['group2']}: {r['method']} | "
            f"p_raw={r['p_raw']:.4g}, p_adj={r['p_adj']:.4g} ({r['stars']}) | {r['reason']}"
        )

    if report["warnings"]:
        print("\n[!] Manual Review Notes:")
        for w in report["warnings"]:
            print(f"  * {w}")


def main():
    parser = argparse.ArgumentParser(description="Auto statistical assumption check & test selector")
    parser.add_argument("--input", required=True, help="Path to CSV, TSV, or Excel (.xlsx/.xls) file")
    parser.add_argument("--sheet", default=None, help="Sheet name for Excel input (default: first sheet)")
    parser.add_argument("--group-col", required=True, help="Grouping column name")
    parser.add_argument("--value-col", required=True, help="Numeric value column name")
    parser.add_argument("--control", default=None, help="Control group name for vs-control comparisons")
    parser.add_argument("--alpha", type=float, default=0.05, help="Significance threshold")
    parser.add_argument("--output-json", default="stat_report.json", help="Output JSON report path")
    args = parser.parse_args()

    df = load_table(args.input, sheet_name=args.sheet)
    report = analyze_groups(df, args.group_col, args.value_col, control=args.control, alpha=args.alpha)
    with open(args.output_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print_summary(report)
    print(f"\nSaved statistical report to: {args.output_json}")


if __name__ == "__main__":
    main()
