"""Quick Track-B sandbox batch builder & strict QA runner."""
from __future__ import annotations

from pathlib import Path
import sys
import time

WB = Path(__file__).resolve().parent
if str(WB) not in sys.path:
    sys.path.insert(0, str(WB))

from sandbox_cad.layout_solver import solve_ring_layout
from sandbox_cad.presets import PRESET_MAP, get_presets
from sandbox_cad.ring_builder import build_and_export_ring


def main() -> int:
    args = sys.argv[1:]
    if args and args[0] == "--all":
        test_ids = [p.preset_id for p in get_presets()]
    elif args:
        test_ids = args
    else:
        test_ids = [
            "emerald_baguette_three_stone",
            "pink_radiant_three_stone",
            "ruby_oval_three_stone",
            "diamond_five_stone_classic",
            "sapphire_cushion_five_stone",
            "diamond_seven_stone_band",
            "solitaire_pave_1ct",
            "spinel_double_halo_7x8",
        ]

    out_root = WB / "output" / "sandbox"
    all_ok = True
    for pid in test_ids:
        t0 = time.perf_counter()
        spec = PRESET_MAP[pid]
        layout = solve_ring_layout(spec)
        m = build_and_export_ring(layout, out_root / pid)
        a = m.audit
        checks_ok = sum(1 for c in a.checks if c["passed"])
        fails = [f"{c['id']}({c['value']})" for c in a.checks if not c["passed"]]
        status = "PASS" if a.passed else "FAIL"
        if not a.passed:
            all_ok = False
        print(
            f"[{status}] {pid:30s} | {m.metal_weight_g:5.2f}g | comp={a.connected_components} "
            f"nm={a.non_manifold_edges} clip={a.stone_clipping_pairs} bore={a.finger_bore_intrusion_mm:.2f} "
            f"cul={a.min_culet_clearance_mm:.2f} sdf={a.max_forbidden_penetration_mm:.3f} "
            f"| {checks_ok}/{len(a.checks)} | {time.perf_counter()-t0:.1f}s"
        )
        if fails:
            print("   FAILS:", fails)
        if a.gallery_issues:
            print("   GALLERY_ISSUES:", a.gallery_issues)
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
