"""
Command-line runner for the parametric jewelry CAD engine.
Generates finished + casting dual-version models, numbered DXF/SVG stone map,
BOM CSV/JSON, and 4-view production sheet PNG.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

from cad.drawing_export import (
    export_production_sheet_png,
    export_stone_bom,
    export_stone_map_dxf,
    export_stone_map_svg,
)
from cad.layout_solver import solve_ring_layout
from cad.ring_builder import build_and_export_ring
from cad.schema import preset_sapphire_single_halo, preset_spinel_double_halo


PRESETS = {
    "spinel_double_halo_7x8": preset_spinel_double_halo,
    "sapphire_single_halo_6x8": preset_sapphire_single_halo,
}


def run_preset(preset_name: str, out_root: Path) -> None:
    t0 = time.perf_counter()
    spec = PRESETS[preset_name]()
    out_dir = out_root / spec.preset_id
    out_dir.mkdir(parents=True, exist_ok=True)

    # Save RingSpec JSON (Single Source of Truth)
    (out_dir / "ring_spec.json").write_text(spec.to_json(), encoding="utf-8")

    # 1. Solve symmetric stone layout
    layout = solve_ring_layout(spec)
    t1 = time.perf_counter()
    print(f"[1/3] Layout solved in {t1 - t0:.2f}s: {layout.total_stone_count} stones, {layout.total_carat:.2f} ct")

    # 2. Build dual-version CAD (finished + casting with seats, azures & shrinkage)
    metrics = build_and_export_ring(layout, out_dir)
    t2 = time.perf_counter()
    print(
        f"[2/3] Dual CAD built in {t2 - t1:.2f}s: "
        f"{metrics.metal_name_zh} {metrics.metal_weight_g:.2f}g, "
        f"casting watertight={metrics.casting_is_watertight}, "
        f"tris={metrics.casting_triangle_count}"
    )

    # 3. Export factory drawings, numbered stone maps, and BOM
    dxf_path = export_stone_map_dxf(layout, out_dir / "stone_map.dxf")
    svg_path = export_stone_map_svg(layout, out_dir / "stone_map.svg")
    metrics.exported_files["stone_map_dxf"] = dxf_path
    metrics.exported_files["stone_map_svg"] = svg_path
    report = export_stone_bom(layout, metrics, out_dir / "stone_bom.csv", out_dir / "report.json")
    sheet_path = export_production_sheet_png(layout, metrics, out_dir, out_dir / "production_sheet.png")
    metrics.exported_files["production_sheet_png"] = sheet_path
    # Update report.json with complete exported_files map
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    t3 = time.perf_counter()
    print(f"[3/3] Drawings & BOM exported in {t3 - t2:.2f}s (total {t3 - t0:.2f}s)")
    print(f"Output folder: {out_dir}")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Parametric Jewelry CAD Engine CLI")
    parser.add_argument(
        "--preset",
        choices=list(PRESETS.keys()),
        default="spinel_double_halo_7x8",
        help="Preset ring design to generate",
    )
    parser.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parent.parent / "output"),
        help="Output root directory",
    )
    args = parser.parse_args()
    run_preset(args.preset, Path(args.out))


if __name__ == "__main__":
    main()
