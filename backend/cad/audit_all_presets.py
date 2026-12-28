"""
Batch build & strict 8-item 3D QA audit across ALL built-in presets (24 presets).
Exports each preset to `output/presets_v3/<preset_id>/`, prints the 8-item QA summary
table (comp, nm, clip, bore, X/8 checks), and writes `output/presets_v3/audit_summary.json`.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import time

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from cad import drawing_export
from cad.layout_solver import solve_ring_layout
from cad.presets import get_presets
from cad.ring_builder import build_and_export_ring


def main() -> int:
    out_root = PROJECT_ROOT / "output" / "presets_v3"
    out_root.mkdir(parents=True, exist_ok=True)
    presets = get_presets()
    summary = []
    all_ok = True

    print(f"Auditing {len(presets)} fine-jewelry v4 presets -> {out_root}\n")
    print(
        f"{'STATUS':6s} {'CATEGORY':16s} {'PRESET_ID':30s} | {'ST/CT/G':21s} "
        f"| {'COMP':4s} {'NM':3s} {'CLIP':4s} {'BORE':7s} {'CHECKS':6s} {'TIME':>6s}"
    )
    print("-" * 124)

    for spec in presets:
        t0 = time.perf_counter()
        pdir = out_root / spec.preset_id
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "ring_spec.json").write_text(spec.to_json(), encoding="utf-8")

        layout = solve_ring_layout(spec)
        metrics = build_and_export_ring(layout, pdir)

        dxf_p = drawing_export.export_stone_map_dxf(layout, pdir / "stone_map.dxf")
        svg_p = drawing_export.export_stone_map_svg(layout, pdir / "stone_map.svg")
        metrics.exported_files["stone_map_dxf"] = dxf_p
        metrics.exported_files["stone_map_svg"] = svg_p

        report = drawing_export.export_stone_bom(layout, metrics, pdir / "stone_bom.csv", pdir / "report.json")
        sheet_p = drawing_export.export_production_sheet_png(layout, metrics, pdir, pdir / "production_sheet.png")
        metrics.exported_files["production_sheet_png"] = sheet_p

        # Optional v4 2-page A4 PDF / dual-page PNG export if implemented by Helium-2
        if hasattr(drawing_export, "export_production_pdf"):
            try:
                pdf_p = drawing_export.export_production_pdf(layout, metrics, pdir, pdir / "production_sheet.pdf")
                metrics.exported_files["production_pdf"] = pdf_p
            except Exception as exc:
                print(f"       [WARN] export_production_pdf skipped for {spec.preset_id}: {exc}")

        if metrics.audit:
            report["audit"] = metrics.audit.to_dict()
        (pdir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

        dt = time.perf_counter() - t0
        a = metrics.audit
        checks = list(getattr(a, "checks", []) or []) if a else []
        checks_total = len(checks) if checks else 8
        checks_passed = sum(1 for c in checks if c.get("passed")) if checks else (8 if (a and a.passed) else 0)
        failed_checks = [
            f"{c.get('id')}({c.get('value')} vs {c.get('target')})"
            for c in checks
            if not c.get("passed")
        ]

        status = "PASS" if (a and a.passed) else "FAIL"
        if status != "PASS":
            all_ok = False

        cat = getattr(spec, "category", "halo")
        row = {
            "preset_id": spec.preset_id,
            "category": cat,
            "name_zh": spec.name_zh,
            "status": status,
            "stones": layout.total_stone_count,
            "carat": layout.total_carat,
            "metal_g": metrics.metal_weight_g,
            "wax_g": getattr(metrics, "wax_weight_g", round(metrics.metal_volume_mm3 * 0.00105, 3)),
            "watertight": a.is_watertight if a else False,
            "components": a.connected_components if a else -1,
            "non_manifold": a.non_manifold_edges if a else -1,
            "clip_pairs": a.stone_clipping_pairs if a else -1,
            "clip_details": a.clipping_details if a else [],
            "bore_intrusion": a.finger_bore_intrusion_mm if a else -1,
            "bead_err": a.max_bead_gap_error_mm if a else -1,
            "checks_passed": checks_passed,
            "checks_total": checks_total,
            "checks": checks,
            "warnings": layout.warnings,
            "time_s": round(dt, 2),
        }
        summary.append(row)

        metrics_str = f"{row['stones']:2d}st {row['carat']:5.2f}ct {row['metal_g']:5.2f}g"
        print(
            f"[{status:4s}] {cat:16s} {spec.preset_id:30s} | {metrics_str:21s} "
            f"| {row['components']:4d} {row['non_manifold']:3d} {row['clip_pairs']:4d} "
            f"{row['bore_intrusion']:6.3f}  {checks_passed}/{checks_total:<4d} {row['time_s']:5.2f}s"
        )
        if failed_checks:
            print(f"       FAILED_CHECKS: {', '.join(failed_checks)}")
        if row["clip_details"]:
            print(f"       CLIPPING: {row['clip_details']}")
        if row["warnings"]:
            print(f"       WARNINGS: {row['warnings']}")

    passed_count = sum(1 for r in summary if r["status"] == "PASS")
    (out_root / "audit_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("-" * 124)
    print(f"SUMMARY: {passed_count}/{len(presets)} presets passed | ALL_{len(presets)}_PRESETS_PASSED = {all_ok}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
