#!/usr/bin/env python3
"""
stat_selector.py - Publication-Grade Statistical Engine & Diagnostic Advisor (v4.0)
- Supports CSV, TSV/TXT, and Excel (.xlsx).
- Uses a single consistent inferential test family across all pairwise comparisons
  (default: two-sided Welch's t-test; explicit overrides: --test welch | mwu | permutation)
  with Holm-Bonferroni multiple-testing correction.
- Reports Shapiro-Wilk & Levene as descriptive diagnostics (NOT as a conditional test-switching gate).
- Computes effect sizes (Hedges' g or rank-biserial r) with 95% confidence intervals.
- Guards against degenerate inputs (single group and n < 2 blocked, n < 3 flagged,
  zero-variance constant groups blocked).
- Outputs a deterministic data_fingerprint and ready-to-use English Figure Legend / Methods templates.
"""

import argparse
import hashlib
import json
import os
import warnings as _warnings
from itertools import combinations
from typing import Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd
from scipy import stats


def load_table(path: str, sheet_name: Optional[Union[str, int]] = 0) -> pd.DataFrame:
    """Load tabular data from CSV, TSV/TXT, or Excel (.xlsx)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".tsv", ".txt"):
        return pd.read_csv(path, sep="\t")
    if ext == ".xls":
        raise ValueError(
            "Legacy .xls format is not supported (xlrd is not included). "
            "Please convert the file to .xlsx or .csv first."
        )
    if ext == ".xlsx":
        try:
            target_sheet: Union[str, int] = 0 if sheet_name is None else sheet_name
            return pd.read_excel(path, sheet_name=target_sheet, engine="openpyxl")
        except ImportError as exc:
            raise ImportError(
                "Reading .xlsx files requires 'openpyxl'. Install it with: pip install openpyxl"
            ) from exc
    return pd.read_csv(path)


def p_to_stars(p: Optional[float]) -> str:
    if p is None or np.isnan(p):
        return "NA"
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def holm_bonferroni(p_values: List[Optional[float]]) -> List[Optional[float]]:
    valid = [(i, p) for i, p in enumerate(p_values) if p is not None and not np.isnan(p)]
    adj: List[Optional[float]] = [None] * len(p_values)
    m = len(valid)
    if m == 0:
        return adj
    valid.sort(key=lambda x: x[1])
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(valid):
        val = min(1.0, p * (m - rank))
        running_max = max(running_max, val)
        adj[orig_idx] = running_max
    return adj


def compute_fingerprint(payload: Dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _bootstrap_ci(
    v1: np.ndarray,
    v2: np.ndarray,
    stat_fn,
    n_boot: int = 2000,
    seed: int = 42,
    alpha: float = 0.05,
) -> Tuple[float, float]:
    rng = np.random.default_rng(seed)
    n1, n2 = len(v1), len(v2)
    boots = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        s1 = rng.choice(v1, size=n1, replace=True)
        s2 = rng.choice(v2, size=n2, replace=True)
        boots[b] = stat_fn(s1, s2)
    lo, hi = np.percentile(boots, [100 * alpha / 2.0, 100 * (1.0 - alpha / 2.0)])
    return float(lo), float(hi)


def hedges_g(v1: np.ndarray, v2: np.ndarray) -> float:
    """Small-sample bias-corrected Hedges' g (v2 - v1)."""
    n1, n2 = len(v1), len(v2)
    if n1 < 2 or n2 < 2:
        return float("nan")
    s1_sq = np.var(v1, ddof=1)
    s2_sq = np.var(v2, ddof=1)
    pooled_var = ((n1 - 1) * s1_sq + (n2 - 1) * s2_sq) / (n1 + n2 - 2)
    if pooled_var <= 0:
        return float("nan")
    d = (np.mean(v2) - np.mean(v1)) / np.sqrt(pooled_var)
    df = n1 + n2 - 2
    j = 1.0 - 3.0 / (4.0 * df - 1.0) if df > 1 else 1.0
    return float(d * j)


def rank_biserial(v1: np.ndarray, v2: np.ndarray) -> float:
    """Rank-biserial correlation r_rb for v2 vs v1 in [-1, 1]."""
    u_stat, _ = stats.mannwhitneyu(v2, v1, alternative="two-sided")
    n1, n2 = len(v1), len(v2)
    return float((2.0 * u_stat) / (n1 * n2) - 1.0)


def welch_diff_ci(v1: np.ndarray, v2: np.ndarray, alpha: float = 0.05) -> Tuple[float, float, float]:
    """Difference in means (v2 - v1) and Welch-Satterthwaite 95% CI."""
    n1, n2 = len(v1), len(v2)
    diff = float(np.mean(v2) - np.mean(v1))
    s1_sq = float(np.var(v1, ddof=1))
    s2_sq = float(np.var(v2, ddof=1))
    se = np.sqrt(s1_sq / n1 + s2_sq / n2)
    if se <= 0:
        return diff, float("nan"), float("nan")
    num = (s1_sq / n1 + s2_sq / n2) ** 2
    den = ((s1_sq / n1) ** 2) / (n1 - 1) + ((s2_sq / n2) ** 2) / (n2 - 1)
    df = num / den
    t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df))
    return diff, float(diff - t_crit * se), float(diff + t_crit * se)


def build_group_templates(report: Dict) -> Tuple[str, str]:
    method_map = {
        "welch": "two-sided Welch's t-test",
        "mwu": "two-sided Mann-Whitney U test",
        "permutation": "two-sided permutation test of mean differences (10,000 Monte Carlo resamples)",
    }
    ci_note = {
        "welch": "Mean differences are reported with Welch-Satterthwaite 95% CIs; effect sizes with 95% percentile bootstrap CIs (1,500 resamples).",
        "mwu": "Median differences and rank-biserial correlations are reported with 95% percentile bootstrap CIs (1,500 resamples).",
        "permutation": "Permutation p-values use 10,000 Monte Carlo resamples (resolution 1e-4); Hedges' g is reported with a 95% percentile bootstrap CI (1,500 resamples).",
    }.get(report["test_method"], "")
    m_desc = method_map.get(report["test_method"], report["test_method"])
    ns = [report["group_stats"][g]["n"] for g in report["groups"]]
    n_txt = f"n = {ns[0]} per group" if len(set(ns)) == 1 else ", ".join(f"{g}: n = {report['group_stats'][g]['n']}" for g in report["groups"])
    comp_txt = f"against {report['control']}" if report["control"] else "across all group pairs"

    p_snippets = []
    for r in report["pairwise"]:
        if r["p_adj"] is None:
            p_snippets.append(f"{r['group1']} vs {r['group2']}: invalid ({r['status']})")
        else:
            p_str = f"p = {r['p_adj']:.3g}" if r["p_adj"] >= 0.001 else f"p = {r['p_adj']:.2e}"
            es_str = f"{r['effect_size_name']} = {r['effect_size']:.2f}" if r["effect_size"] is not None else "ES = NA"
            p_snippets.append(f"{r['group1']} vs {r['group2']} ({p_str}, {es_str})")

    legend = (
        f"Box plots indicate median and interquartile range (IQR), whiskers extend to 1.5x IQR, "
        f"black diamonds denote group means, and dots represent individual replicates ({n_txt}). "
        f"Pairwise comparisons {comp_txt} were evaluated with {m_desc} followed by "
        f"Holm-Bonferroni multiple-testing correction (*p < 0.05, **p < 0.01, ***p < 0.001; exact adjusted p-values: "
        + "; ".join(p_snippets) + ")."
    )
    methods = (
        f"Group comparisons of {report['value_col']} across {report['group_col']} ({n_txt}) were performed using "
        f"{m_desc} with Holm-Bonferroni correction (family-wise alpha = {report['alpha']}). "
        f"{ci_note} "
        f"Distributional diagnostics (Shapiro-Wilk and Levene tests) and IQR outlier checks were logged without silent exclusion."
    )
    return legend, methods


def analyze_groups(
    df: pd.DataFrame,
    group_col: str,
    value_col: str,
    test_method: str = "welch",
    group_order: Optional[List[str]] = None,
    control: Optional[str] = None,
    alpha: float = 0.05,
    diag_alpha: float = 0.05,
    seed: int = 42,
) -> Dict:
    if test_method not in ("welch", "mwu", "permutation"):
        raise ValueError(f"Unsupported test_method '{test_method}'. Choose from: welch, mwu, permutation.")
    for col in (group_col, value_col):
        if col not in df.columns:
            raise ValueError(f"Column '{col}' not found. Available columns: {list(df.columns)}")

    clean_df = df[[group_col, value_col]].copy()
    missing_rows = int(clean_df.isna().any(axis=1).sum())
    clean_df = clean_df.dropna()
    clean_df[value_col] = pd.to_numeric(clean_df[value_col], errors="coerce")
    coerced_missing = int(clean_df[value_col].isna().sum())
    clean_df = clean_df.dropna()
    clean_df[group_col] = clean_df[group_col].astype(str)

    data_groups = list(dict.fromkeys(clean_df[group_col]))

    group_stats = {}
    samples = {}
    warnings: List[str] = []
    degenerate_flags: List[str] = []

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
                "they are excluded from analysis and plot."
            )
        groups = group_order
    else:
        groups = data_groups

    if len(groups) < 2:
        raise ValueError(f"At least 2 groups are required for comparison; found {len(groups)}: {groups}")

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
        sd_val = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
        zero_var = bool(len(vals) < 2 or np.isclose(sd_val, 0.0, atol=1e-12))

        if len(vals) < 3:
            shapiro_stat, shapiro_p, is_normal = None, None, None
            warnings.append(f"Group '{g}' has n={len(vals)} (< 3); inferential reliability is severely limited.")
        elif zero_var:
            shapiro_stat, shapiro_p, is_normal = None, None, False
            degenerate_flags.append(f"Group '{g}' has zero variance (constant value = {vals[0]:.4g}).")
            warnings.append(f"Group '{g}' has zero variance (all {len(vals)} values equal {vals[0]:.4g}); check measurement precision or data integrity.")
        elif len(vals) <= 5000:
            s_st, s_p = stats.shapiro(vals)
            shapiro_stat, shapiro_p = float(s_st), float(s_p)
            is_normal = bool(s_p >= diag_alpha)
        else:
            shapiro_stat, shapiro_p, is_normal = None, None, None
            warnings.append(f"Group '{g}' has n={len(vals)} (> 5000); Shapiro-Wilk skipped.")

        if outliers:
            warnings.append(
                f"Group '{g}' contains {len(outliers)} IQR outlier(s) ({[round(x, 2) for x in outliers]}). "
                "Kept intact without silent removal; review experimental logs manually."
            )

        group_stats[g] = {
            "n": int(len(vals)),
            "mean": float(np.mean(vals)),
            "sd": sd_val,
            "sem": float(stats.sem(vals)) if len(vals) > 1 else 0.0,
            "median": float(med),
            "q1": float(q1),
            "q3": float(q3),
            "iqr": float(iqr),
            "zero_variance": zero_var,
            "shapiro_stat": shapiro_stat,
            "shapiro_p": shapiro_p,
            "is_normal_diagnostic": is_normal,
            "outliers": outliers,
        }

    # Descriptive global diagnostics (never used as a conditional gate!)
    all_arrays = [samples[g] for g in groups]
    non_normal_groups = [g for g in groups if group_stats[g]["is_normal_diagnostic"] is False and not group_stats[g]["zero_variance"]]
    if non_normal_groups and test_method == "welch":
        warnings.append(
            f"Diagnostic note: Shapiro-Wilk suggests non-normality in {', '.join(non_normal_groups)} (diag_alpha={diag_alpha}). "
            "Welch's t-test was applied consistently across all pairs; consider a sensitivity check with --test mwu or --test permutation."
        )

    any_zero_var = any(group_stats[g]["zero_variance"] for g in groups)
    if any_zero_var:
        # Levene's test is undefined when a group has zero variance; skip it quietly.
        lev_stat_out, lev_p_out, equal_var_diag = None, None, None
    else:
        try:
            with _warnings.catch_warnings():
                _warnings.simplefilter("ignore", RuntimeWarning)
                lev_stat, lev_p = stats.levene(*all_arrays)
            lev_stat_out = None if np.isnan(lev_stat) else float(lev_stat)
            lev_p_out = None if np.isnan(lev_p) else float(lev_p)
            equal_var_diag = bool(lev_p >= diag_alpha) if lev_p_out is not None else None
        except Exception:
            lev_stat_out, lev_p_out, equal_var_diag = None, None, None

    if control is not None:
        if control not in groups:
            raise ValueError(f"Control group '{control}' not found in groups: {groups}")
        pairs: List[Tuple[str, str]] = [(control, g) for g in groups if g != control]
    else:
        pairs = list(combinations(groups, 2))

    raw_results = []
    for pair_idx, (g1, g2) in enumerate(pairs):
        v1, v2 = samples[g1], samples[g2]
        zv1 = group_stats[g1]["zero_variance"]
        zv2 = group_stats[g2]["zero_variance"]
        too_small = (len(v1) < 2) or (len(v2) < 2)

        if too_small or (zv1 and zv2):
            reason = "Insufficient sample size (n < 2)" if too_small else "Both groups have zero variance (constant values); test statistic is undefined"
            degenerate_flags.append(f"{g1} vs {g2}: {reason}")
            raw_results.append({
                "group1": g1,
                "group2": g2,
                "method": f"{test_method} (blocked)",
                "status": "DEGENERATE_ZERO_VARIANCE" if (zv1 and zv2) else "INSUFFICIENT_N",
                "stat": None,
                "p_raw": None,
                "p_adj": None,
                "stars": "NA",
                "diff_metric": "mean_diff",
                "diff_value": float(np.mean(v2) - np.mean(v1)),
                "diff_ci95": [None, None],
                "effect_size_name": "Hedges_g" if test_method != "mwu" else "rank_biserial_r",
                "effect_size": None,
                "effect_size_ci95": [None, None],
                "note": reason,
            })
            continue

        if test_method == "welch":
            stat_v, p_v = stats.ttest_ind(v1, v2, equal_var=False)
            diff_val, ci_lo, ci_hi = welch_diff_ci(v1, v2, alpha=alpha)
            es_val = hedges_g(v1, v2)
            es_lo, es_hi = _bootstrap_ci(v1, v2, hedges_g, n_boot=1500, seed=seed + pair_idx, alpha=alpha)
            raw_results.append({
                "group1": g1,
                "group2": g2,
                "method": "Welch t-test",
                "status": "OK",
                "stat": float(stat_v),
                "p_raw": float(p_v),
                "diff_metric": "mean_diff",
                "diff_value": diff_val,
                "diff_ci95": [ci_lo, ci_hi],
                "effect_size_name": "Hedges_g",
                "effect_size": None if np.isnan(es_val) else es_val,
                "effect_size_ci95": [None if np.isnan(es_lo) else es_lo, None if np.isnan(es_hi) else es_hi],
                "note": "Consistent Welch t-test across all pairs",
            })
        elif test_method == "mwu":
            stat_v, p_v = stats.mannwhitneyu(v1, v2, alternative="two-sided")
            med_diff = float(np.median(v2) - np.median(v1))
            ci_lo, ci_hi = _bootstrap_ci(v1, v2, lambda a, b: float(np.median(b) - np.median(a)), n_boot=1500, seed=seed + pair_idx, alpha=alpha)
            es_val = rank_biserial(v1, v2)
            es_lo, es_hi = _bootstrap_ci(v1, v2, rank_biserial, n_boot=1500, seed=seed + 100 + pair_idx, alpha=alpha)
            raw_results.append({
                "group1": g1,
                "group2": g2,
                "method": "Mann-Whitney U",
                "status": "OK",
                "stat": float(stat_v),
                "p_raw": float(p_v),
                "diff_metric": "median_diff",
                "diff_value": med_diff,
                "diff_ci95": [ci_lo, ci_hi],
                "effect_size_name": "rank_biserial_r",
                "effect_size": es_val,
                "effect_size_ci95": [es_lo, es_hi],
                "note": "Consistent two-sided Mann-Whitney U test across all pairs",
            })
        else:  # permutation
            res_perm = stats.permutation_test(
                (v2, v1),
                statistic=lambda x, y: np.mean(x) - np.mean(y),
                n_resamples=10000,
                alternative="two-sided",
                random_state=seed + pair_idx,
            )
            diff_val = float(res_perm.statistic)
            ci_lo, ci_hi = _bootstrap_ci(v1, v2, lambda a, b: float(np.mean(b) - np.mean(a)), n_boot=1500, seed=seed + pair_idx, alpha=alpha)
            es_val = hedges_g(v1, v2)
            es_lo, es_hi = _bootstrap_ci(v1, v2, hedges_g, n_boot=1500, seed=seed + 100 + pair_idx, alpha=alpha)
            raw_results.append({
                "group1": g1,
                "group2": g2,
                "method": "Permutation test (mean diff)",
                "status": "OK",
                "stat": diff_val,
                "p_raw": float(res_perm.pvalue),
                "diff_metric": "mean_diff",
                "diff_value": diff_val,
                "diff_ci95": [ci_lo, ci_hi],
                "effect_size_name": "Hedges_g",
                "effect_size": None if np.isnan(es_val) else es_val,
                "effect_size_ci95": [None if np.isnan(es_lo) else es_lo, None if np.isnan(es_hi) else es_hi],
                "note": "Two-sided permutation test (10,000 resamples) across all pairs",
            })

    adj_ps = holm_bonferroni([r["p_raw"] for r in raw_results])
    for r, p_adj in zip(raw_results, adj_ps):
        r["p_adj"] = p_adj
        r["stars"] = p_to_stars(p_adj)

    fp_payload = {
        "mode": "group",
        "group_col": group_col,
        "value_col": value_col,
        "groups": groups,
        "counts": {g: int(len(samples[g])) for g in groups},
        "values_rounded": {g: [round(float(x), 6) for x in samples[g].tolist()] for g in groups},
    }

    report = {
        "schema_version": "4.0.0",
        "mode": "group",
        "data_fingerprint": compute_fingerprint(fp_payload),
        "group_col": group_col,
        "value_col": value_col,
        "test_method": test_method,
        "alpha": alpha,
        "diag_alpha": diag_alpha,
        "control": control,
        "groups": groups,
        "group_stats": group_stats,
        "diagnostics": {
            "levene_global": {
                "stat": lev_stat_out,
                "p_value": lev_p_out,
                "equal_var_diagnostic": equal_var_diag,
            },
            "non_normal_groups": non_normal_groups,
            "note": "Shapiro-Wilk and Levene are reported as descriptive diagnostics only; they do not conditionally switch the inferential test.",
        },
        "pairwise": raw_results,
        "multiple_testing_correction": "Holm-Bonferroni",
        "ci_method": {
            "welch": "mean difference: Welch-Satterthwaite analytic 95% CI; effect size: 95% percentile bootstrap (1,500 resamples)",
            "mwu": "median difference and effect size: 95% percentile bootstrap (1,500 resamples)",
            "permutation": "mean difference and effect size: 95% percentile bootstrap (1,500 resamples); permutation p-values: 10,000 Monte Carlo resamples (resolution 1e-4)",
        }[test_method],
        "degenerate_flags": degenerate_flags,
        "warnings": warnings,
    }
    legend_tpl, methods_tpl = build_group_templates(report)
    report["legend_template"] = legend_tpl
    report["methods_template"] = methods_tpl
    return report


def print_summary(report: Dict) -> None:
    print(f"=== Statistical Analysis & Diagnostic Report (v{report.get('schema_version', '4.0.0')}) ===")
    print(f"Target: {report['value_col']} by {report['group_col']} | Test: {report['test_method']} | alpha={report['alpha']} | Fingerprint: {report['data_fingerprint']}")
    print("\n[1] Per-Group Summary & Descriptive Diagnostics (Shapiro-Wilk):")
    for g in report["groups"]:
        s = report["group_stats"][g]
        sp = f"{s['shapiro_p']:.4f}" if s["shapiro_p"] is not None else "NA"
        norm_flag = "NORMAL" if s["is_normal_diagnostic"] is True else ("ZERO-VAR" if s["zero_variance"] else ("NON-NORMAL" if s["is_normal_diagnostic"] is False else "NA"))
        out_str = f", outliers={len(s['outliers'])}" if s["outliers"] else ""
        print(
            f"  - {g:15s}: n={s['n']:2d}, mean={s['mean']:.2f} +/- {s['sd']:.2f} (SD), "
            f"median={s['median']:.2f} (IQR={s['iqr']:.2f}), Shapiro p={sp} [{norm_flag}]{out_str}"
        )

    print(f"\n[2] Pairwise Comparisons (Consistent Family + {report['multiple_testing_correction']}):")
    for r in report["pairwise"]:
        if r["p_adj"] is None:
            print(f"  - {r['group1']} vs {r['group2']}: BLOCKED [{r['status']}] | {r['note']}")
        else:
            es_str = f"{r['effect_size_name']}={r['effect_size']:.2f}" if r["effect_size"] is not None else "ES=NA"
            ci_lo, ci_hi = r["diff_ci95"]
            ci_str = f"[{ci_lo:.2f}, {ci_hi:.2f}]" if ci_lo is not None else "[NA, NA]"
            print(
                f"  - {r['group1']} vs {r['group2']}: {r['method']} | "
                f"p_raw={r['p_raw']:.4g}, p_adj={r['p_adj']:.4g} ({r['stars']}) | "
                f"{r['diff_metric']}={r['diff_value']:.2f} 95%CI {ci_str} | {es_str}"
            )

    if report["degenerate_flags"]:
        print("\n[ERROR] Degenerate Data Guards Triggered:")
        for d in report["degenerate_flags"]:
            print(f"  ! {d}")

    if report["warnings"]:
        print("\n[!] Manual Review Notes:")
        for w in report["warnings"]:
            print(f"  * {w}")


def main():
    parser = argparse.ArgumentParser(description="Consistent statistical test engine with diagnostics & effect sizes")
    parser.add_argument("--input", required=True, help="Path to CSV, TSV, or Excel (.xlsx) file")
    parser.add_argument("--sheet", default=None, help="Sheet name for .xlsx input (default: first sheet)")
    parser.add_argument("--group-col", required=True, help="Grouping column name")
    parser.add_argument("--value-col", required=True, help="Numeric value column name")
    parser.add_argument("--test", choices=["welch", "mwu", "permutation"], default="welch", help="Consistent pairwise test family (default: welch)")
    parser.add_argument("--group-order", default=None, help="Comma-separated explicit group order")
    parser.add_argument("--control", default=None, help="Control group name for vs-control comparisons")
    parser.add_argument("--alpha", type=float, default=0.05, help="Inferential significance threshold")
    parser.add_argument("--diag-alpha", type=float, default=0.05, help="Diagnostic threshold for Shapiro-Wilk/Levene notes")
    parser.add_argument("--output-json", default="stat_report.json", help="Output JSON report path")
    args = parser.parse_args()

    df = load_table(args.input, sheet_name=args.sheet)
    g_order = [x.strip() for x in args.group_order.split(",")] if args.group_order else None
    report = analyze_groups(
        df,
        args.group_col,
        args.value_col,
        test_method=args.test,
        group_order=g_order,
        control=args.control,
        alpha=args.alpha,
        diag_alpha=args.diag_alpha,
    )
    with open(args.output_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print_summary(report)
    print(f"\nSaved statistical report to: {args.output_json}")


if __name__ == "__main__":
    main()
