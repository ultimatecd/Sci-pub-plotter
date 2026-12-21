#!/usr/bin/env python3
"""
figure_auditor.py - Publication Format & Traceability Quick-Check (v4.0)
Checks:
  1. Raster resolution (DPI >= 600 PASS, >= 300 WARN, < 300 FAIL)
  2. Physical dimensions: width within +/-0.5 mm of journal column width AND height <= max_height_mm
  3. Border clipping check (2 px outer margin ink detection)
  4. Vector PDF editable font check: rejects /Type3 fonts; requires embedded /TrueType + /FontFile2
  5. Bound statistical/descriptive traceability: verifies data_fingerprint, target_png match,
     degenerate-data flags, and surfaces manual review warnings honestly.

Note: Does NOT replace human visual inspection for multi-group label overlap, grayscale contrast,
or domain-specific scientific interpretation.
"""

import argparse
import json
import os
import re
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SPECS_PATH = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "references", "journal_specs.json"))


def _inspect_pdf_fonts(pdf_path: str) -> Tuple[str, str]:
    """
    Strictly inspect PDF font objects.
    - Rejects any /Type3 font (outlined/bitmap fonts from pdf.fonttype=3).
    - Requires embedded TrueType (/TrueType + /FontFile2) for PASS.
    """
    type3_found = False
    truetype_found = False
    fontfile2_found = False

    # Try structured inspection via pypdf first (handles compressed object streams)
    try:
        from pypdf import PdfReader
        reader = PdfReader(pdf_path)
        for page in reader.pages:
            res = page.get("/Resources")
            if res is None:
                continue
            res_obj = res.get_object()
            fonts = res_obj.get("/Font")
            if not fonts:
                continue
            fonts_obj = fonts.get_object()
            for _, f_ref in fonts_obj.items():
                f_dict = f_ref.get_object()
                subtype = str(f_dict.get("/Subtype", ""))
                if subtype == "/Type3":
                    type3_found = True
                if subtype in ("/TrueType", "/Type0"):
                    truetype_found = True
                desc = f_dict.get("/FontDescriptor")
                if desc is not None:
                    desc_obj = desc.get_object()
                    if "/FontFile2" in desc_obj:
                        fontfile2_found = True
                # Check CID descendant fonts for Type0
                descendants = f_dict.get("/DescendantFonts")
                if descendants:
                    for d_ref in descendants.get_object():
                        d_obj = d_ref.get_object()
                        d_desc = d_obj.get("/FontDescriptor")
                        if d_desc is not None and "/FontFile2" in d_desc.get_object():
                            fontfile2_found = True
                            truetype_found = True
    except Exception:
        # Fallback to strict raw PDF token regex if pypdf is unavailable
        with open(pdf_path, "rb") as pf:
            raw_pdf = pf.read()
        if re.search(rb"/Subtype\s*/Type3\b", raw_pdf):
            type3_found = True
        if re.search(rb"/Subtype\s*/(TrueType|Type0)\b", raw_pdf):
            truetype_found = True
        if re.search(rb"/FontFile2\b", raw_pdf):
            fontfile2_found = True

    size_kb = os.path.getsize(pdf_path) / 1024.0
    name = os.path.basename(pdf_path)

    if type3_found:
        return (
            "FAIL",
            f"{name} ({size_kb:.1f} KB) contains /Type3 fonts (non-editable outlines/bitmaps; set pdf.fonttype=42)",
        )
    if truetype_found and fontfile2_found:
        return (
            "PASS",
            f"{name} ({size_kb:.1f} KB) verified embedded editable TrueType fonts (/TrueType + /FontFile2, no /Type3)",
        )
    if truetype_found:
        return (
            "WARN",
            f"{name} ({size_kb:.1f} KB) declares /TrueType but /FontFile2 stream not embedded; verify in Illustrator/Acrobat",
        )
    return (
        "FAIL",
        f"{name} ({size_kb:.1f} KB) lacks embedded TrueType fonts (/TrueType + /FontFile2 not found)",
    )


def audit_figure(
    png_path: str,
    journal: str = "nature_single",
    pdf_path: Optional[str] = None,
    stat_json_path: Optional[str] = None,
    specs_path: str = DEFAULT_SPECS_PATH,
) -> Dict:
    with open(specs_path, "r", encoding="utf-8") as f:
        specs = json.load(f)
    if journal not in specs["journals"]:
        raise ValueError(f"Unknown journal preset: {journal}")
    j_cfg = specs["journals"][journal]

    checks: List[Dict] = []

    with Image.open(png_path) as im:
        w_px, h_px = im.size
        dpi_info = im.info.get("dpi", (72.0, 72.0))
        dpi_x = float(dpi_info[0]) if isinstance(dpi_info, (tuple, list)) else float(dpi_info)
        phys_w_mm = (w_px / dpi_x) * 25.4
        phys_h_mm = (h_px / dpi_x) * 25.4

        # 1. Resolution
        if dpi_x >= 599.0:
            checks.append({"item": "Resolution (DPI)", "status": "PASS", "detail": f"{dpi_x:.0f} DPI (>= 600 DPI journal standard)"})
        elif dpi_x >= 299.0:
            checks.append({"item": "Resolution (DPI)", "status": "WARN", "detail": f"{dpi_x:.0f} DPI (meets 300 DPI minimum, 600 DPI recommended)"})
        else:
            checks.append({"item": "Resolution (DPI)", "status": "FAIL", "detail": f"{dpi_x:.0f} DPI (< 300 DPI minimum; will blur in print)"})

        # 2. Physical Width (+/- 0.5 mm PASS, +/- 1.0 mm WARN, > 1.0 mm FAIL) & Max Height
        target_w = j_cfg["width_mm"]
        max_h = j_cfg.get("max_height_mm", 240.0)
        diff_mm = abs(phys_w_mm - target_w)
        if phys_h_mm > max_h:
            checks.append({
                "item": f"Physical Dimensions ({j_cfg['label']})",
                "status": "FAIL",
                "detail": f"Height {phys_h_mm:.1f} mm exceeds journal max height {max_h:.1f} mm (width {phys_w_mm:.1f} mm)",
            })
        elif diff_mm <= 0.5:
            checks.append({
                "item": f"Physical Dimensions ({j_cfg['label']})",
                "status": "PASS",
                "detail": f"{phys_w_mm:.1f} mm x {phys_h_mm:.1f} mm (target width {target_w:.1f} mm, delta {diff_mm:.2f} mm <= 0.5 mm; max H {max_h:.0f} mm)",
            })
        elif diff_mm <= 1.0:
            checks.append({
                "item": f"Physical Dimensions ({j_cfg['label']})",
                "status": "WARN",
                "detail": f"{phys_w_mm:.1f} mm x {phys_h_mm:.1f} mm (delta {diff_mm:.2f} mm from {target_w:.1f} mm; tighten to <= 0.5 mm)",
            })
        else:
            checks.append({
                "item": f"Physical Dimensions ({j_cfg['label']})",
                "status": "FAIL",
                "detail": f"{phys_w_mm:.1f} mm differs from target {target_w:.1f} mm by {diff_mm:.1f} mm (> 1.0 mm tolerance; font scaling will distort)",
            })

        # 3. Border Clipping
        rgb = np.asarray(im.convert("RGB"))
        border_pixels = np.concatenate([
            rgb[:2, :, :].reshape(-1, 3),
            rgb[-2:, :, :].reshape(-1, 3),
            rgb[:, :2, :].reshape(-1, 3),
            rgb[:, -2:, :].reshape(-1, 3),
        ], axis=0)
        dark_ratio = float(np.mean(np.all(border_pixels < 235, axis=1)))
        if dark_ratio == 0.0:
            checks.append({"item": "Edge Clipping Check", "status": "PASS", "detail": "Clean 2 px outer margins (note: still visually inspect internal label overlap)"})
        elif dark_ratio < 0.01:
            checks.append({"item": "Edge Clipping Check", "status": "WARN", "detail": f"Minor edge ink ({dark_ratio*100:.2f}%); inspect margins visually"})
        else:
            checks.append({"item": "Edge Clipping Check", "status": "FAIL", "detail": f"Detected {dark_ratio*100:.2f}% dark pixels on border; likely label clipping"})

    # 4. Vector PDF & Strict Editable Font Check
    if pdf_path:
        if os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 500:
            f_status, f_detail = _inspect_pdf_fonts(pdf_path)
            checks.append({"item": "Vector PDF & Editable Fonts", "status": f_status, "detail": f_detail})
        else:
            checks.append({"item": "Vector PDF & Editable Fonts", "status": "FAIL", "detail": f"Missing or empty PDF file: {pdf_path}"})
    else:
        checks.append({"item": "Vector PDF & Editable Fonts", "status": "FAIL", "detail": "No vector PDF provided; raster-only output fails top-journal submission rules"})

    # 5. Bound Statistical / Descriptive Traceability
    if stat_json_path and os.path.exists(stat_json_path):
        with open(stat_json_path, "r", encoding="utf-8") as sf:
            s_rep = json.load(sf)

        fp = s_rep.get("data_fingerprint")
        mode = s_rep.get("mode", "unknown")
        fig_meta = s_rep.get("figure_meta", {})
        expected_png = fig_meta.get("target_png")
        actual_png = os.path.basename(png_path)
        degen = s_rep.get("degenerate_flags", [])
        warns = s_rep.get("warnings", [])

        if not fp:
            checks.append({
                "item": "Statistical Traceability",
                "status": "FAIL",
                "detail": "Stats JSON lacks data_fingerprint (legacy/unverified report)",
            })
        elif expected_png and expected_png != actual_png:
            checks.append({
                "item": "Statistical Traceability",
                "status": "FAIL",
                "detail": f"Mismatched report: stats JSON belongs to '{expected_png}', not '{actual_png}' (fingerprint={fp})",
            })
        elif degen:
            checks.append({
                "item": "Statistical Traceability",
                "status": "FAIL",
                "detail": f"Degenerate statistical guard triggered ({len(degen)} issue(s), fingerprint={fp}): {degen[0]}",
            })
        elif warns:
            checks.append({
                "item": "Statistical Traceability",
                "status": "WARN",
                "detail": f"Bound report verified (mode={mode}, fingerprint={fp}), but {len(warns)} manual review note(s) require confirmation before submission",
            })
        else:
            checks.append({
                "item": "Statistical Traceability",
                "status": "PASS",
                "detail": f"Bound report verified (mode={mode}, fingerprint={fp}, 0 warnings)",
            })
    else:
        checks.append({
            "item": "Statistical Traceability",
            "status": "WARN",
            "detail": "No bound *_stats.json attached; verify statistical methods and sample sizes manually",
        })

    n_fail = sum(1 for c in checks if c["status"] == "FAIL")
    n_warn = sum(1 for c in checks if c["status"] == "WARN")
    overall = "PASS" if (n_fail == 0 and n_warn == 0) else ("WARN" if n_fail == 0 else "FAIL")

    return {
        "overall_status": overall,
        "target_journal": j_cfg["label"],
        "png_path": png_path,
        "pdf_path": pdf_path,
        "summary": {"pass": len(checks) - n_fail - n_warn, "warn": n_warn, "fail": n_fail},
        "checks": checks,
        "audit_scope_note": "Format & traceability quick-check only; visual inspection for internal label overlap and colorblind/grayscale readability remains required.",
    }


def print_audit(report: Dict) -> None:
    print(f"=== Publication Format & Traceability Quick-Check [{report['overall_status']}] ({report['target_journal']}) ===")
    for c in report["checks"]:
        print(f"  [{c['status']:4s}] {c['item']}: {c['detail']}")
    s = report["summary"]
    print(f"Summary: {s['pass']} PASS, {s['warn']} WARN, {s['fail']} FAIL")
    print(f"Scope: {report['audit_scope_note']}")


def main():
    parser = argparse.ArgumentParser(description="Publication format & traceability quick-check for scientific figures")
    parser.add_argument("--png", required=True, help="Path to PNG figure")
    parser.add_argument("--pdf", default=None, help="Path to vector PDF figure")
    parser.add_argument("--stats", default=None, help="Path to bound *_stats.json")
    parser.add_argument("--journal", default="nature_single", help="Target journal preset")
    parser.add_argument("--output-json", default=None, help="Optional JSON output path")
    args = parser.parse_args()

    report = audit_figure(args.png, journal=args.journal, pdf_path=args.pdf, stat_json_path=args.stats)
    print_audit(report)
    if args.output_json:
        with open(args.output_json, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
