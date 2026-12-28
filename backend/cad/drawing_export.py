"""
Factory documentation exporter (v4 — Jewelrys Studio A4 2-Page Drawing Suite):
1. Deterministic SKU code generator (`MJ-XXXXXXXX`)
2. Numbered Stone Map (`.dxf` via ezdxf + `.svg` two-tone symmetry map matching v4 spec)
3. Stone BOM / Setting Sheet (`.csv` UTF-8-SIG + `report.json` with casting/wax weights & elevations)
4. 2-Page A4 Landscape Production Drawing (`production_drawing.pdf` + `production_page1.png`
   + `production_page2.png` + `production_sheet.png` copy for backward compatibility)
5. Factory Production Pack ZIP (`production_pack.zip` via stdlib `zipfile`)
"""
from __future__ import annotations

import csv
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional, Tuple
import zipfile

import ezdxf
import matplotlib

matplotlib.use("Agg")
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.collections import PolyCollection
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon as MplPolygon
import numpy as np
import trimesh

from . import materials as _materials_mod
from .materials import GEMSTONES, HK_RING_SIZES_MM, METALS
from .ring_builder import BuildMetrics
from .schema import LayoutResult, RingSpec, StoneInstance


# Configure CJK-safe font fallback on Windows
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

_CUT_ZH: Dict[str, str] = {
    "round": "圆形",
    "cushion": "枕形",
    "oval": "椭圆",
    "emerald": "祖母绿",
    "pear": "水滴",
    "radiant": "雷迪恩",
    "marquise": "马眼",
    "princess": "公主方",
    "tapered_baguette": "梯方",
    "cabochon": "素面蛋面",
}

_GROUP_ZH: Dict[str, str] = {
    "main": "主石",
    "cluster": "辅主石",
    "halo_1": "内围石",
    "halo_2": "外围石",
    "halo_3": "三层围石",
    "shank_right": "右戒臂",
    "shank_left": "左戒臂",
}

_GROUP_CODE: Dict[str, str] = {
    "main": "A",
    "cluster": "A'",
    "halo_1": "B",
    "halo_2": "D",
    "halo_3": "E",
    "shank_right": "S",
    "shank_left": "L",
}

# Soft boutique symmetry-map palette (matching v4 frame 00:37)
_HALO1_FILL = "#E8F1FB"  # Soft sky-blue inner halo
_HALO2_FILL = "#E8F6EC"  # Soft mint-green outer halo
_HALO3_FILL = "#FEF3C7"  # Soft amber optional 3rd halo
_SYMMETRY_RED = "#DC2626"
_LEFT_FADE_ALPHA = 0.38
_SYMMETRY_X_TOL_MM = -0.05  # Keeps 12/6 o'clock keystone stones crisp on the right side


def _base32_code(digest: bytes, length: int = 8) -> str:
    alphabet = "0123456789ABCDEFGHJKLMNPQRSTUVWXYZ"  # unambiguous uppercase alnum
    val = int.from_bytes(digest[:10], "big")
    chars: List[str] = []
    base = len(alphabet)
    for _ in range(length):
        chars.append(alphabet[val % base])
        val //= base
    return "".join(chars)


def generate_sku_code(spec: RingSpec) -> str:
    """Return deterministic `MJ-XXXXXXXX` SKU code (uses `spec.sku_code` if provided)."""
    explicit = str(getattr(spec, "sku_code", "") or "").strip().upper()
    if explicit:
        return explicit if explicit.startswith("MJ-") else f"MJ-{explicit}"
    payload = spec.to_dict()
    payload.pop("sku_code", None)
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    digest = hashlib.sha256(canonical).digest()
    return f"MJ-{_base32_code(digest, 8)}"


def _sku_short(sku_code: str) -> str:
    return sku_code[3:] if sku_code.startswith("MJ-") else sku_code


def _safe_hk_info(hk_size: float, inner_diameter_mm: float) -> Dict[str, Any]:
    """Lookup HK half-size metadata gracefully even if optional helpers are missing."""
    getter = getattr(_materials_mod, "get_hk_size_info", None)
    if callable(getter):
        try:
            return dict(getter(hk_size))
        except Exception:
            pass
    info_table = getattr(_materials_mod, "HK_RING_SIZES_INFO", None)
    if isinstance(info_table, dict):
        key = str(int(hk_size)) if abs(hk_size - round(hk_size)) < 1e-6 else f"{hk_size:.1f}"
        if key in info_table:
            return dict(info_table[key])
    # Fallback interpolation from integer HK_RING_SIZES_MM
    diam = inner_diameter_mm
    if diam <= 0 and HK_RING_SIZES_MM:
        nearest = min(HK_RING_SIZES_MM.keys(), key=lambda k: abs(k - hk_size))
        diam = float(HK_RING_SIZES_MM[nearest])
    circ = round(math.pi * diam, 1)
    us = round((3.0 + (hk_size - 6.0) * (8.0 / 18.0)) * 4.0) / 4.0
    return {"hk": float(hk_size), "diameter_mm": round(diam, 2), "circumference_mm": circ, "us": us}


def _fmt_hk(hk_size: float) -> str:
    return f"{int(round(hk_size))}#" if abs(hk_size - round(hk_size)) < 1e-6 else f"{hk_size:.1f}#"


def _gem_rgb_from_node_name(name: str) -> Tuple[float, float, float]:
    """Resolve gemstone RGB from GLB geometry/node name (supports v4 `gems_main_cushion_spinel_red`)."""
    best_id = "diamond"
    best_len = 0
    for gid in GEMSTONES.keys():
        if name == gid or name.endswith(f"_{gid}") or name.endswith(f"gems_{gid}"):
            if len(gid) > best_len:
                best_id = gid
                best_len = len(gid)
    return GEMSTONES[best_id].rgb


def _group_fill_color(group: str) -> str:
    if group == "halo_1":
        return _HALO1_FILL
    if group == "halo_2":
        return _HALO2_FILL
    if group == "halo_3":
        return _HALO3_FILL
    if group == "main":
        return "#FFFFFF"
    return "#F8FAFC"


def _stone_label_prefix(s: StoneInstance) -> str:
    if s.group == "main":
        return "A"
    return s.stone_id


def _load_preview_meshes(metrics: BuildMetrics) -> Tuple[trimesh.Trimesh, trimesh.Trimesh, List[Tuple[trimesh.Trimesh, Tuple[float, float, float]]]]:
    """Load finished metal, casting metal, and color-coded gem meshes for projection rendering."""
    fin_metal = trimesh.load(metrics.exported_files["finished_metal_stl"], force="mesh")
    cast_metal = trimesh.load(metrics.exported_files["casting_stl"], force="mesh")
    gem_meshes: List[Tuple[trimesh.Trimesh, Tuple[float, float, float]]] = []
    glb_path = metrics.exported_files.get("finished_glb", "")
    if glb_path and Path(glb_path).exists():
        glb_scene = trimesh.load(glb_path)
        if isinstance(glb_scene, trimesh.Scene):
            for name, geom in glb_scene.geometry.items():
                if name.startswith("gems_") or "gem" in name.lower():
                    if isinstance(geom, trimesh.Trimesh) and len(geom.faces) > 0:
                        gem_meshes.append((geom, _gem_rgb_from_node_name(name)))
    return fin_metal, cast_metal, gem_meshes


def export_stone_map_dxf(layout: LayoutResult, dxf_path: Path) -> str:
    """Export CAD-ready DXF numbered stone map with separated factory layers."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # Factory standard layers
    doc.layers.add("CENTERLINES", color=1)         # Red
    doc.layers.add("OUTLINE_METAL", color=8)       # Gray
    doc.layers.add("STONES_MAIN", color=1)         # Red
    doc.layers.add("STONES_HALO_INNER", color=5)   # Blue
    doc.layers.add("STONES_HALO_OUTER", color=3)   # Green
    doc.layers.add("STONES_SHANK", color=6)        # Magenta
    doc.layers.add("LABELS", color=7)              # White/Black

    # Centerlines
    span = max(layout.halo_max_x_mm, layout.halo_max_y_mm) + 4.5
    msp.add_line((-span, 0), (span, 0), dxfattribs={"layer": "CENTERLINES"})
    msp.add_line((0, -span), (0, span), dxfattribs={"layer": "CENTERLINES"})

    # Halo metal outlines
    for h_layer in layout.halo_layers:
        if len(h_layer.outer_contour) >= 3:
            msp.add_lwpolyline(h_layer.outer_contour, close=True, dxfattribs={"layer": "OUTLINE_METAL"})
        if len(h_layer.inner_contour) >= 3:
            msp.add_lwpolyline(h_layer.inner_contour, close=True, dxfattribs={"layer": "OUTLINE_METAL"})

    # Draw stones and numbered labels
    for s in layout.stones:
        if s.group in ("main", "cluster"):
            layer = "STONES_MAIN"
        elif s.group == "halo_1":
            layer = "STONES_HALO_INNER"
        elif s.group == "halo_2":
            layer = "STONES_HALO_OUTER"
        else:
            layer = "STONES_SHANK"

        if s.cut == "round" and not s.group.startswith("shank"):
            msp.add_circle((s.center[0], s.center[1]), s.width_mm * 0.5, dxfattribs={"layer": layer})
        elif len(s.polygon_2d) >= 3:
            msp.add_lwpolyline(s.polygon_2d, close=True, dxfattribs={"layer": layer})

        txt_h = 0.85 if s.group == "main" else 0.36
        if not s.group.startswith("shank"):
            msp.add_text(
                s.stone_id,
                dxfattribs={"layer": "LABELS", "height": txt_h},
            ).set_placement((s.center[0], s.center[1]), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)

    doc.saveas(str(dxf_path))
    return str(dxf_path)


def export_stone_map_svg(layout: LayoutResult, svg_path: Path) -> str:
    """
    Export crisp two-tone symmetry numbered stone map SVG (matching video frame 00:37):
    - Pure white vector canvas with centered vertical red dashed symmetry centerline (#DC2626)
    - Right half (x >= -0.05 mm): crisp dark strokes, inner halo soft sky-blue (#E8F1FB),
      outer halo soft mint-green (#E8F6EC), main stone clean crisp outline with centered `A`
    - Left half (x < -0.05 mm): softly faded (opacity=0.38) while every stone stays clearly numbered
    - Zero overlapping text labels
    """
    scale = 28.0  # px per mm
    pad_mm = 3.2
    half_mm = max(layout.halo_max_x_mm, layout.halo_max_y_mm, 6.0) + pad_mm
    size_px = int(round(half_mm * 2.0 * scale))
    cx_px = size_px * 0.5
    cy_px = size_px * 0.5

    def to_px(x_mm: float, y_mm: float) -> Tuple[float, float]:
        return (cx_px + x_mm * scale, cy_px - y_mm * scale)

    lines: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size_px}" height="{size_px}" viewBox="0 0 {size_px} {size_px}">',
        '<rect width="100%" height="100%" fill="#FFFFFF"/>',
    ]

    # Subtle outer/inner metal reference outline (very light so stones dominate)
    for h_layer in layout.halo_layers:
        for contour in (h_layer.outer_contour, h_layer.inner_contour):
            if len(contour) >= 3:
                pts_str = " ".join(f"{to_px(x, y)[0]:.1f},{to_px(x, y)[1]:.1f}" for x, y in contour)
                lines.append(
                    f'<polygon points="{pts_str}" fill="none" stroke="#E2E8F0" stroke-width="0.9"/>'
                )

    # Vertical red dashed symmetry centerline (drawn under text, crisp & centered)
    lines.append(
        f'<line x1="{cx_px:.1f}" y1="16" x2="{cx_px:.1f}" y2="{size_px - 16}" '
        f'stroke="{_SYMMETRY_RED}" stroke-width="1.25" stroke-dasharray="6,4" opacity="0.88"/>'
    )

    top_stones = [s for s in layout.stones if not s.group.startswith("shank")]

    def _render_stone(s: StoneInstance) -> List[str]:
        out: List[str] = []
        sx, sy = to_px(s.center[0], s.center[1])
        is_main = s.group == "main"
        is_right = is_main or (s.center[0] >= _SYMMETRY_X_TOL_MM)
        group_opacity = "1" if is_right else f"{_LEFT_FADE_ALPHA:.2f}"
        fill_col = _group_fill_color(s.group) if is_right else "#FFFFFF"
        stroke_col = "#94A3B8" if is_main else ("#0F172A" if is_right else "#64748B")
        stroke_w = "1.2" if is_main else ("1.25" if is_right else "0.95")
        label = _stone_label_prefix(s)

        out.append(f'<g opacity="{group_opacity}">')
        if is_main:
            if len(s.polygon_2d) >= 3:
                pts_str = " ".join(f"{to_px(x, y)[0]:.1f},{to_px(x, y)[1]:.1f}" for x, y in s.polygon_2d)
                out.append(
                    f'<polygon points="{pts_str}" fill="#FFFFFF" stroke="{stroke_col}" stroke-width="{stroke_w}"/>'
                )
            else:
                r_px = (s.width_mm * 0.5) * scale
                out.append(
                    f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{r_px:.1f}" fill="#FFFFFF" stroke="{stroke_col}" stroke-width="{stroke_w}"/>'
                )
            out.append(
                f'<text x="{sx:.1f}" y="{sy + 7:.1f}" text-anchor="middle" '
                f'font-family="Arial,Helvetica,sans-serif" font-size="22" font-weight="500" fill="#94A3B8">A</text>'
            )
        elif s.cut == "tapered_baguette" and len(s.polygon_2d) >= 3:
            pts_str = " ".join(f"{to_px(x, y)[0]:.1f},{to_px(x, y)[1]:.1f}" for x, y in s.polygon_2d)
            out.append(
                f'<polygon points="{pts_str}" fill="{fill_col}" stroke="{stroke_col}" stroke-width="{stroke_w}"/>'
            )
            eff_w_px = min(s.width_mm, s.length_mm) * scale
            font_sz = max(7.5, min(11.8, eff_w_px * 0.36))
            text_fill = "#0F172A" if is_right else "#475569"
            out.append(
                f'<text x="{sx:.1f}" y="{sy + font_sz * 0.36:.1f}" text-anchor="middle" '
                f'font-family="Arial,Helvetica,sans-serif" font-size="{font_sz:.1f}" font-weight="600" fill="{text_fill}">{label}</text>'
            )
        elif s.cut != "round" and len(s.polygon_2d) >= 3:
            pts_str = " ".join(f"{to_px(x, y)[0]:.1f},{to_px(x, y)[1]:.1f}" for x, y in s.polygon_2d)
            out.append(
                f'<polygon points="{pts_str}" fill="{fill_col}" stroke="{stroke_col}" stroke-width="{stroke_w}"/>'
            )
            eff_w_px = min(s.width_mm, s.length_mm) * scale
            font_sz = max(8.0, min(13.5, eff_w_px * 0.30))
            text_fill = "#0F172A" if is_right else "#475569"
            out.append(
                f'<text x="{sx:.1f}" y="{sy + font_sz * 0.36:.1f}" text-anchor="middle" '
                f'font-family="Arial,Helvetica,sans-serif" font-size="{font_sz:.1f}" font-weight="600" fill="{text_fill}">{label}</text>'
            )
        else:
            r_px = (s.width_mm * 0.5) * scale
            out.append(
                f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{r_px:.1f}" fill="{fill_col}" stroke="{stroke_col}" stroke-width="{stroke_w}"/>'
            )
            text_fill = "#0F172A" if is_right else "#475569"
            if r_px >= 11.5:
                font_sz = max(7.2, min(11.0, r_px * 0.62 if len(label) <= 2 else r_px * 0.54))
                out.append(
                    f'<text x="{sx:.1f}" y="{sy + font_sz * 0.36:.1f}" text-anchor="middle" '
                    f'font-family="Arial,Helvetica,sans-serif" font-size="{font_sz:.1f}" font-weight="600" fill="{text_fill}">{label}</text>'
                )
            else:
                # Radial outside callout bubble for ultra-small melee stones
                r_dist = math.hypot(s.center[0], s.center[1]) or 1.0
                ux, uy = s.center[0] / r_dist, s.center[1] / r_dist
                lx, ly = to_px(s.center[0] + ux * 1.45, s.center[1] + uy * 1.45)
                out.append(
                    f'<line x1="{sx + ux * r_px:.1f}" y1="{sy - uy * r_px:.1f}" x2="{lx:.1f}" y2="{ly:.1f}" '
                    f'stroke="#94A3B8" stroke-width="0.7"/>'
                )
                out.append(
                    f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="9.5" fill="{fill_col}" stroke="{stroke_col}" stroke-width="0.75"/>'
                )
                out.append(
                    f'<text x="{lx:.1f}" y="{ly + 2.8:.1f}" text-anchor="middle" '
                    f'font-family="Arial,Helvetica,sans-serif" font-size="7.2" font-weight="600" fill="{text_fill}">{label}</text>'
                )
        out.append("</g>")
        return out

    # Render main first, then left-half faded stones, then right-half vivid stones on top
    main_stones = [s for s in top_stones if s.group == "main"]
    left_stones = [s for s in top_stones if s.group != "main" and s.center[0] < _SYMMETRY_X_TOL_MM]
    right_stones = [s for s in top_stones if s.group != "main" and s.center[0] >= _SYMMETRY_X_TOL_MM]

    for s in main_stones:
        lines.extend(_render_stone(s))
    for s in left_stones:
        lines.extend(_render_stone(s))
    for s in right_stones:
        lines.extend(_render_stone(s))

    lines.append("</svg>")
    svg_path.write_text("\n".join(lines), encoding="utf-8")
    return str(svg_path)


def _format_id_list_compact(ids: List[str]) -> str:
    """Format stone IDs like ['B1','B2','B6','B7','B8'] into clean 'B1–B2, B6–B8'."""
    if not ids:
        return ""
    if len(ids) == 1:
        return ids[0]
    import re
    parsed = []
    for sid in ids:
        m = re.match(r"^([A-Za-z]+)(\d+)$", sid)
        if not m:
            return f"{ids[0]}–{ids[-1]}"
        parsed.append((m.group(1), int(m.group(2)), sid))
    parsed.sort(key=lambda x: (x[0], x[1]))
    runs: List[str] = []
    start_p, start_n, start_s = parsed[0]
    prev_p, prev_n, prev_s = parsed[0]
    for p, n, s in parsed[1:]:
        if p == prev_p and n == prev_n + 1:
            prev_n, prev_s = n, s
        else:
            runs.append(start_s if start_n == prev_n else f"{start_s}–{prev_s}")
            start_p, start_n, start_s = p, n, s
            prev_p, prev_n, prev_s = p, n, s
    runs.append(start_s if start_n == prev_n else f"{start_s}–{prev_s}")
    if len(runs) <= 4:
        return ", ".join(runs)
    return f"{runs[0]} … {runs[-1]} ({len(ids)}颗)"


def _format_stone_spec(s: StoneInstance) -> str:
    if s.cut == "round":
        return f"Ø{s.width_mm:.2f}"
    if s.cut == "tapered_baguette":
        wi = s.width_inner_mm if s.width_inner_mm is not None else s.width_mm
        wo = s.width_outer_mm if s.width_outer_mm is not None else s.width_mm
        if abs(wo - wi) <= 0.05:
            return f"{s.length_mm:.2f}×{0.5 * (wi + wo):.2f}"
        return f"{s.length_mm:.2f}×{wi:.2f}–{wo:.2f}"
    return f"{s.width_mm:.2f}×{s.length_mm:.2f}"


def _build_grouped_stones(layout: LayoutResult) -> List[Dict[str, Any]]:
    """
    Group stones for factory BOM & Title Block:
    - For tapered_baguette: splits into 直梯方 (|W_out - W_in| <= 0.05 mm) vs 锥形梯方 (> 0.05 mm)
      and merges specs within 0.05 mm tolerance, formatted explicitly as `L × W` or `L × W_in–W_out`.
    """
    groups: Dict[str, Dict[str, Any]] = {}
    baguette_buckets: List[Dict[str, Any]] = []

    for s in layout.stones:
        gem = GEMSTONES.get(s.gem_id, GEMSTONES["diamond"])
        if s.cut == "tapered_baguette":
            wi = float(s.width_inner_mm if s.width_inner_mm is not None else s.width_mm)
            wo = float(s.width_outer_mm if s.width_outer_mm is not None else s.width_mm)
            is_straight = abs(wo - wi) <= 0.05
            sub_cut_zh = "直梯方" if is_straight else "锥形梯方"
            matched = None
            for b in baguette_buckets:
                if (
                    b["group"] == s.group
                    and b["gem_id"] == s.gem_id
                    and b["setting_type"] == s.setting_type
                    and b["is_straight"] == is_straight
                    and abs(b["ref_l"] - s.length_mm) <= 0.05
                    and abs(b["ref_wi"] - wi) <= 0.05
                    and abs(b["ref_wo"] - wo) <= 0.05
                ):
                    matched = b
                    break
            if matched is None:
                matched = {
                    "group": s.group,
                    "group_code": _GROUP_CODE.get(s.group, s.stone_id[:1]),
                    "group_zh": _GROUP_ZH.get(s.group, s.group),
                    "gem_id": s.gem_id,
                    "gem_name_zh": gem.name_zh,
                    "cut": s.cut,
                    "cut_zh": sub_cut_zh,
                    "setting_type": s.setting_type,
                    "is_straight": is_straight,
                    "ref_l": float(s.length_mm),
                    "ref_wi": wi,
                    "ref_wo": wo,
                    "id_list": [],
                    "wi_list": [],
                    "wo_list": [],
                    "l_list": [],
                    "count": 0,
                    "total_carat": 0.0,
                }
                baguette_buckets.append(matched)
            matched["id_list"].append(s.stone_id)
            matched["wi_list"].append(wi)
            matched["wo_list"].append(wo)
            matched["l_list"].append(float(s.length_mm))
            matched["count"] += 1
            matched["total_carat"] = round(matched["total_carat"] + s.carat, 4)
            # Keep running average as bucket centroid within 0.05 mm merge rule
            matched["ref_l"] = sum(matched["l_list"]) / len(matched["l_list"])
            matched["ref_wi"] = sum(matched["wi_list"]) / len(matched["wi_list"])
            matched["ref_wo"] = sum(matched["wo_list"]) / len(matched["wo_list"])
            continue

        key = f"{s.group}|{s.gem_id}|{s.cut}|{s.setting_type}"
        g = groups.setdefault(key, {
            "group": s.group,
            "group_code": _GROUP_CODE.get(s.group, s.stone_id[:1]),
            "group_zh": _GROUP_ZH.get(s.group, s.group),
            "gem_id": s.gem_id,
            "gem_name_zh": gem.name_zh,
            "cut": s.cut,
            "cut_zh": _CUT_ZH.get(s.cut, s.cut),
            "setting_type": s.setting_type,
            "id_list": [],
            "w_list": [],
            "l_list": [],
            "count": 0,
            "total_carat": 0.0,
            "spec_mm": _format_stone_spec(s),
        })
        g["id_list"].append(s.stone_id)
        g["w_list"].append(s.width_mm)
        g["l_list"].append(s.length_mm)
        g["count"] += 1
        g["total_carat"] = round(g["total_carat"] + s.carat, 4)

    # Assemble in natural group order: main -> halo_1 (baguettes sorted straight first then tapered) -> halo_2 -> shank
    grouped_list: List[Dict[str, Any]] = []

    def _finalize_regular(g: Dict[str, Any]) -> Dict[str, Any]:
        ids = g.pop("id_list")
        ws = g.pop("w_list")
        ls = g.pop("l_list")
        w_min, w_max = min(ws), max(ws)
        l_min, l_max = min(ls), max(ls)
        if g["cut"] == "round":
            g["spec_mm"] = f"Ø{w_min:.2f}" if (w_max - w_min) < 0.015 else f"Ø{w_min:.2f}–{w_max:.2f}"
        else:
            w_str = f"{w_min:.2f}" if (w_max - w_min) < 0.015 else f"{w_min:.2f}–{w_max:.2f}"
            l_str = f"{l_min:.2f}" if (l_max - l_min) < 0.015 else f"{l_min:.2f}–{l_max:.2f}"
            g["spec_mm"] = f"{w_str}×{l_str}"
        g["id_range"] = _format_id_list_compact(ids)
        return g

    def _finalize_baguette(b: Dict[str, Any]) -> Dict[str, Any]:
        ids = b.pop("id_list")
        wis = b.pop("wi_list")
        wos = b.pop("wo_list")
        ls = b.pop("l_list")
        is_str = b.pop("is_straight")
        b.pop("ref_l")
        b.pop("ref_wi")
        b.pop("ref_wo")
        l_avg = sum(ls) / len(ls)
        wi_avg = sum(wis) / len(wis)
        wo_avg = sum(wos) / len(wos)
        if is_str:
            b["spec_mm"] = f"{l_avg:.2f}×{0.5 * (wi_avg + wo_avg):.2f}"
        else:
            b["spec_mm"] = f"{l_avg:.2f}×{wi_avg:.2f}–{wo_avg:.2f}"
        b["id_range"] = _format_id_list_compact(ids)
        return b

    # Emit main & cluster first
    regular_items = list(groups.values())
    for g in regular_items:
        if g["group"] in ("main", "cluster"):
            grouped_list.append(_finalize_regular(g))
    # Emit halo_1 (baguettes first, straight then tapered, then any round halo_1)
    for b in sorted([x for x in baguette_buckets if x["group"] == "halo_1"], key=lambda x: (not x["is_straight"], -x["count"])):
        grouped_list.append(_finalize_baguette(b))
    for g in regular_items:
        if g["group"] == "halo_1":
            grouped_list.append(_finalize_regular(g))
    # Emit halo_2 & remaining
    for b in sorted([x for x in baguette_buckets if x["group"] != "halo_1"], key=lambda x: (x["group"], not x["is_straight"], -x["count"])):
        grouped_list.append(_finalize_baguette(b))
    for g in regular_items:
        if g["group"] not in ("main", "cluster", "halo_1"):
            grouped_list.append(_finalize_regular(g))

    return grouped_list


def export_stone_bom(layout: LayoutResult, metrics: BuildMetrics, csv_path: Path, json_path: Path) -> Dict[str, Any]:
    """Export per-stone CSV BOM + grouped summary JSON with v4 SKU, weights & elevation ladder."""
    sku_code = generate_sku_code(layout.spec)

    # Write detailed per-stone CSV (UTF-8 with BOM for direct Excel opening on Windows)
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            "SKU", "编号", "分组", "宝石", "切工", "镶法",
            "宽(mm)", "长(mm)", "深(mm)", "内宽(mm)", "外宽(mm)",
            "估算克拉(ct)", "中心X(mm)", "中心Y(mm)", "中心Z(mm)",
        ])
        for s in layout.stones:
            gem = GEMSTONES.get(s.gem_id, GEMSTONES["diamond"])
            writer.writerow([
                sku_code,
                s.stone_id,
                _GROUP_ZH.get(s.group, s.group),
                gem.name_zh,
                _CUT_ZH.get(s.cut, s.cut),
                s.setting_type,
                f"{s.width_mm:.2f}",
                f"{s.length_mm:.2f}",
                f"{s.depth_mm:.2f}",
                f"{s.width_inner_mm:.2f}" if s.width_inner_mm is not None else "",
                f"{s.width_outer_mm:.2f}" if s.width_outer_mm is not None else "",
                f"{s.carat:.4f}",
                f"{s.center[0]:.2f}",
                f"{s.center[1]:.2f}",
                f"{s.center[2]:.2f}",
            ])

    grouped_list = _build_grouped_stones(layout)
    metal = METALS.get(layout.spec.metal_id, METALS["PT950"])

    # Graceful v4 optional metric reads
    casting_weight_g = float(getattr(metrics, "casting_weight_g", 0.0) or 0.0)
    if casting_weight_g <= 0.0:
        casting_weight_g = round(metrics.metal_weight_g * (1.0 - metrics.casting_shrinkage_pct / 100.0 * 0.5), 2)
    wax_weight_g = float(getattr(metrics, "wax_weight_g", 0.0) or 0.0)
    if wax_weight_g <= 0.0:
        cast_vol = float(getattr(metrics, "casting_volume_mm3", metrics.metal_volume_mm3) or metrics.metal_volume_mm3)
        wax_weight_g = round(cast_vol * 0.00105, 3)

    hk_info = _safe_hk_info(layout.spec.shank.hk_size, metrics.inner_diameter_mm)
    circumference_mm = float(hk_info.get("circumference_mm", round(math.pi * metrics.inner_diameter_mm, 1)))
    us_size = hk_info.get("us", 6.5)
    prong_diameter_mm = round(float(layout.spec.main_stone.prong_diameter_mm), 2)

    elevation_levels = getattr(metrics, "elevation_levels_mm", None)
    if not isinstance(elevation_levels, dict) or not elevation_levels:
        elevation_levels = {
            "main_table": round(metrics.top_height_mm, 2),
            "metal_rim": round(max(0.5, metrics.top_height_mm - 1.2), 2),
            "inner_halo_table": round(max(0.4, metrics.top_height_mm - 1.35), 2),
            "outer_halo_table": round(max(0.3, metrics.top_height_mm - 2.1), 2),
            "bore_ref": 0.0,
            "culet_offset": round(layout.main_girdle_z_mm - layout.inner_radius_mm - layout.spec.main_stone.depth_mm * 0.62, 2),
            "total_width_mm": metrics.overall_bbox_mm[0],
            "total_height_mm": metrics.overall_bbox_mm[2],
            "shank_thickness_side_mm": round(float(layout.spec.shank.shoulder_thickness_mm), 2),
        }

    # Reference quote calculation (transparent & editable)
    metal_cost = round(metrics.metal_weight_g * 1.12 * metal.price_per_g_cny, 0)  # +12% casting loss
    setting_fee = (layout.total_stone_count - 1) * 18 + 150
    cad_wax_fee = 280

    report = {
        "sku_code": sku_code,
        "preset_id": layout.spec.preset_id,
        "name_zh": layout.spec.name_zh,
        "summary": {
            "sku_code": sku_code,
            "total_stone_count": layout.total_stone_count,
            "total_carat": layout.total_carat,
            "metal_name_zh": metrics.metal_name_zh,
            "metal_weight_g": metrics.metal_weight_g,
            "casting_weight_g": casting_weight_g,
            "wax_weight_g": wax_weight_g,
            "casting_shrinkage_pct": metrics.casting_shrinkage_pct,
            "casting_is_watertight": metrics.casting_is_watertight,
            "hk_ring_size": layout.spec.shank.hk_size,
            "circumference_mm": circumference_mm,
            "us_size": us_size,
            "prong_diameter_mm": prong_diameter_mm,
            "inner_diameter_mm": metrics.inner_diameter_mm,
            "top_height_mm": metrics.top_height_mm,
            "bottom_thickness_mm": metrics.bottom_thickness_mm,
            "shoulder_width_mm": metrics.shoulder_width_mm,
            "overall_bbox_mm": list(metrics.overall_bbox_mm),
            "elevation_levels_mm": elevation_levels,
        },
        "grouped_stones": grouped_list,
        "reference_cost_cny": {
            "metal_with_loss": metal_cost,
            "setting_labor": setting_fee,
            "cad_and_wax": cad_wax_fee,
            "note": "不含裸石采购价，仅含金料(含12%损耗)+镶工+起版费参考",
        },
        "warnings": layout.warnings,
        "audit": metrics.audit.to_dict() if metrics.audit else None,
        "exported_files": metrics.exported_files,
    }
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


# ---------------------------------------------------------------------------
# Crisp Studio Orthographic / 3D Shaded Mesh Projection (pure white, no grids)
# ---------------------------------------------------------------------------

def _project_vertices(v: np.ndarray, view: str) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return (px, py, depth, vdir, ldir) for a given studio view."""
    if view == "top":       # Look from +Z onto XY
        ldir = np.array([0.22, 0.34, 0.91])
        vdir = np.array([0.0, 0.0, 1.0])
        return v[:, 0], v[:, 1], v[:, 2], vdir, ldir / np.linalg.norm(ldir)
    if view == "front":     # Look from +Y onto XZ (upright ring circle)
        ldir = np.array([0.26, 0.88, 0.40])
        vdir = np.array([0.0, 1.0, 0.0])
        return v[:, 0], v[:, 2], v[:, 1], vdir, ldir / np.linalg.norm(ldir)
    if view == "side":      # Look from +X onto YZ (side profile)
        ldir = np.array([0.88, 0.24, 0.41])
        vdir = np.array([1.0, 0.0, 0.0])
        return v[:, 1], v[:, 2], v[:, 0], vdir, ldir / np.linalg.norm(ldir)

    # 3D perspective-like orthographic angles
    if view == "back_gallery":
        # Rear underside 3/4 view showing the sculpted filigree under-gallery basket
        az, el = math.radians(150.0), math.radians(-22.0)
        # Soft under-fill key light aimed up into the filigree basket
        ldir_local = np.array([0.36, -0.58, -0.73])
    elif view == "iso_cast":
        az, el = math.radians(38.0), math.radians(30.0)
        ldir_local = np.array([0.45, -0.52, 0.72])
    else:  # "hero" 3/4 glamour view matching top-center of frame 00:34
        az, el = math.radians(30.0), math.radians(24.0)
        ldir_local = np.array([0.42, -0.52, 0.74])

    ca, sa = math.cos(az), math.sin(az)
    ce, se = math.cos(el), math.sin(el)
    # Rotate around Z by az, then tilt around X by el
    x1 = v[:, 0] * ca - v[:, 1] * sa
    y1 = v[:, 0] * sa + v[:, 1] * ca
    z1 = v[:, 2]
    px = x1
    py = y1 * se + z1 * ce
    depth = -y1 * ce + z1 * se

    # Camera forward direction (looking toward origin from +depth side) in world coords
    vdir_cam = np.array([0.0, -ce, se])
    # Inverse Z rotation to get world-space vdir
    vdir = np.array([
        vdir_cam[0] * ca + vdir_cam[1] * sa,
        -vdir_cam[0] * sa + vdir_cam[1] * ca,
        vdir_cam[2],
    ])
    vdir = vdir / np.linalg.norm(vdir)

    ldir = np.array([
        ldir_local[0] * ca + ldir_local[1] * sa,
        -ldir_local[0] * sa + ldir_local[1] * ca,
        ldir_local[2],
    ])
    ldir = ldir / np.linalg.norm(ldir)
    return px, py, depth, vdir, ldir


def _render_mesh_view(
    ax: plt.Axes,
    metal_mesh: trimesh.Trimesh,
    gem_meshes: List[Tuple[trimesh.Trimesh, Tuple[float, float, float]]],
    view: str,
    metal_rgb: Tuple[float, float, float] = (0.78, 0.80, 0.84),
    draw_outline: bool = False,
) -> Tuple[float, float, float, float]:
    """Render clean studio-shaded ring projection on pure white paper and return bounds (xmin,xmax,ymin,ymax)."""
    ax.set_facecolor("#FFFFFF")
    ax.axis("off")

    all_xmin, all_xmax = float("inf"), float("-inf")
    all_ymin, all_ymax = float("inf"), float("-inf")

    def _draw_one(
        tm: trimesh.Trimesh,
        base_rgb: Tuple[float, float, float],
        is_gem: bool,
    ) -> None:
        nonlocal all_xmin, all_xmax, all_ymin, all_ymax
        v = tm.vertices
        f = tm.faces
        if len(f) == 0:
            return
        px, py, depth, vdir, ldir = _project_vertices(v, view)
        all_xmin = min(all_xmin, float(px.min()))
        all_xmax = max(all_xmax, float(px.max()))
        all_ymin = min(all_ymin, float(py.min()))
        all_ymax = max(all_ymax, float(py.max()))

        norms = tm.face_normals
        facing = (norms @ vdir) > -0.06
        f_vis = f[facing]
        if len(f_vis) == 0:
            return
        d_vis = depth[f_vis].mean(axis=1)
        n_vis = norms[facing]

        order = np.argsort(d_vis)
        f_ord = f_vis[order]
        n_ord = n_vis[order]

        # Crisp two-light studio shading tailored for white architectural sheets
        h_vec = ldir + vdir
        h_vec = h_vec / (np.linalg.norm(h_vec) or 1.0)
        ndotl = np.clip(n_ord @ ldir, 0.0, 1.0)
        ndoth = np.clip(n_ord @ h_vec, 0.0, 1.0)
        rim_dir = -np.array([ldir[0], ldir[1], -0.3])
        rim_dir = rim_dir / (np.linalg.norm(rim_dir) or 1.0)
        rim = np.clip(n_ord @ rim_dir, 0.0, 1.0)

        if is_gem:
            spec = 0.62 * (ndoth ** 26.0)
            diff = 0.30 + 0.66 * ndotl + 0.14 * rim
            edge_col = (0.12, 0.15, 0.22, 0.20)
            lw = 0.18
        else:
            spec = 0.38 * (ndoth ** 18.0)
            diff = 0.24 + 0.68 * ndotl + 0.18 * rim
            edge_col = (0.20, 0.22, 0.26, 0.12) if draw_outline else "none"
            lw = 0.12 if draw_outline else 0.0

        polys = np.stack([px[f_ord], py[f_ord]], axis=-1)
        colors = np.zeros((len(f_ord), 4), dtype=np.float32)
        colors[:, 0] = np.clip(base_rgb[0] * diff + spec, 0.0, 1.0)
        colors[:, 1] = np.clip(base_rgb[1] * diff + spec, 0.0, 1.0)
        colors[:, 2] = np.clip(base_rgb[2] * diff + spec, 0.0, 1.0)
        colors[:, 3] = 1.0

        coll = PolyCollection(
            polys,
            facecolors=colors,
            edgecolors=edge_col,
            linewidths=lw,
            antialiased=is_gem,
            rasterized=True,
        )
        ax.add_collection(coll)

    # Combine metal + gems in a depth-sorted single pass for 3D views to prevent interpenetration artifacts
    if view in ("top", "front", "side", "hero", "back_gallery") and gem_meshes:
        all_polys = []
        all_colors = []
        all_depths = []
        all_edges = []

        def _collect(tm: trimesh.Trimesh, base_rgb: Tuple[float, float, float], is_gem: bool) -> None:
            nonlocal all_xmin, all_xmax, all_ymin, all_ymax
            if len(tm.faces) == 0:
                return
            px, py, depth, vdir, ldir = _project_vertices(tm.vertices, view)
            all_xmin = min(all_xmin, float(px.min()))
            all_xmax = max(all_xmax, float(px.max()))
            all_ymin = min(all_ymin, float(py.min()))
            all_ymax = max(all_ymax, float(py.max()))

            norms = tm.face_normals
            facing = (norms @ vdir) > -0.06
            f_vis = tm.faces[facing]
            if len(f_vis) == 0:
                return
            d_vis = depth[f_vis].mean(axis=1)
            n_vis = norms[facing]

            h_vec = ldir + vdir
            h_vec = h_vec / (np.linalg.norm(h_vec) or 1.0)
            ndotl = np.clip(n_vis @ ldir, 0.0, 1.0)
            ndoth = np.clip(n_vis @ h_vec, 0.0, 1.0)
            rim_dir = -np.array([ldir[0], ldir[1], -0.3])
            rim_dir = rim_dir / (np.linalg.norm(rim_dir) or 1.0)
            rim = np.clip(n_vis @ rim_dir, 0.0, 1.0)

            if is_gem:
                spec = 0.62 * (ndoth ** 26.0)
                diff = 0.34 + 0.66 * ndotl + 0.16 * rim
                ec = np.tile(np.array([0.14, 0.17, 0.24, 0.24], dtype=np.float32), (len(f_vis), 1))
            else:
                spec = 0.38 * (ndoth ** 18.0)
                base_amb = 0.42 if view == "back_gallery" else 0.26
                diff = base_amb + 0.62 * ndotl + 0.20 * rim
                ec = np.zeros((len(f_vis), 4), dtype=np.float32)

            polys = np.stack([px[f_vis], py[f_vis]], axis=-1)
            cols = np.zeros((len(f_vis), 4), dtype=np.float32)
            cols[:, 0] = np.clip(base_rgb[0] * diff + spec, 0.0, 1.0)
            cols[:, 1] = np.clip(base_rgb[1] * diff + spec, 0.0, 1.0)
            cols[:, 2] = np.clip(base_rgb[2] * diff + spec, 0.0, 1.0)
            cols[:, 3] = 1.0

            all_polys.append(polys)
            all_colors.append(cols)
            all_depths.append(d_vis)
            all_edges.append(ec)

        _collect(metal_mesh, metal_rgb, False)
        for gm, rgb in gem_meshes:
            _collect(gm, rgb, True)

        if all_polys:
            polys_cat = np.concatenate(all_polys, axis=0)
            cols_cat = np.concatenate(all_colors, axis=0)
            depths_cat = np.concatenate(all_depths, axis=0)
            edges_cat = np.concatenate(all_edges, axis=0)
            order = np.argsort(depths_cat)
            coll = PolyCollection(
                polys_cat[order],
                facecolors=cols_cat[order],
                edgecolors=edges_cat[order],
                linewidths=0.14,
                antialiased=False,
                rasterized=True,
            )
            ax.add_collection(coll)
    else:
        _draw_one(metal_mesh, metal_rgb, False)

    if not math.isfinite(all_xmin):
        return (-10.0, 10.0, -10.0, 10.0)

    cx = 0.5 * (all_xmin + all_xmax)
    cy = 0.5 * (all_ymin + all_ymax)
    span_x = all_xmax - all_xmin
    span_y = all_ymax - all_ymin
    pad_x = max(1.2, span_x * 0.12)
    pad_y = max(1.2, span_y * 0.12)
    ax.set_xlim(cx - span_x * 0.5 - pad_x, cx + span_x * 0.5 + pad_x)
    ax.set_ylim(cy - span_y * 0.5 - pad_y, cy + span_y * 0.5 + pad_y)
    ax.set_aspect("equal", adjustable="box")
    return (all_xmin, all_xmax, all_ymin, all_ymax)


# ---------------------------------------------------------------------------
# Architectural CAD Dimensioning Helpers (matching video frame 00:36)
# ---------------------------------------------------------------------------

def _dim_h_bracket(
    ax: plt.Axes,
    x0: float,
    x1: float,
    y_line: float,
    y_ext_start: float,
    label: str,
    fontsize: float = 6.8,
    text_offset: float = 0.45,
    color: str = "#1E293B",
) -> None:
    """Clean horizontal CAD dimension arrow with extension ticks."""
    tick = 0.35 if y_line < y_ext_start else -0.35
    ax.plot([x0, x0], [y_ext_start, y_line + tick], color="#94A3B8", lw=0.55, zorder=20)
    ax.plot([x1, x1], [y_ext_start, y_line + tick], color="#94A3B8", lw=0.55, zorder=20)
    ax.annotate(
        "",
        xy=(x1, y_line),
        xytext=(x0, y_line),
        arrowprops=dict(arrowstyle="<|-|>", color=color, lw=0.75, mutation_scale=7.5),
        zorder=21,
    )
    va = "top" if text_offset < 0 else "bottom"
    ax.text(
        0.5 * (x0 + x1),
        y_line + text_offset,
        label,
        ha="center",
        va=va,
        fontsize=fontsize,
        color=color,
        fontweight="medium",
        zorder=22,
    )


def _dim_v_bracket(
    ax: plt.Axes,
    y0: float,
    y1: float,
    x_line: float,
    x_ext_start: float,
    label: str,
    fontsize: float = 6.8,
    text_side: str = "left",
    color: str = "#1E293B",
) -> None:
    """Clean vertical CAD dimension arrow with extension ticks and rotated label."""
    tick = -0.35 if text_side == "left" else 0.35
    ax.plot([x_ext_start, x_line + tick], [y0, y0], color="#94A3B8", lw=0.55, zorder=20)
    ax.plot([x_ext_start, x_line + tick], [y1, y1], color="#94A3B8", lw=0.55, zorder=20)
    ax.annotate(
        "",
        xy=(x_line, y1),
        xytext=(x_line, y0),
        arrowprops=dict(arrowstyle="<|-|>", color=color, lw=0.75, mutation_scale=7.5),
        zorder=21,
    )
    dx = -0.65 if text_side == "left" else 0.65
    rot = 90 if text_side == "left" else -90
    ax.text(
        x_line + dx,
        0.5 * (y0 + y1),
        label,
        ha="center",
        va="center",
        rotation=rot,
        fontsize=fontsize,
        color=color,
        fontweight="medium",
        zorder=22,
    )


def _spread_ladder_y(items: List[Tuple[str, float]], min_gap: float = 1.45) -> List[Tuple[str, float, float]]:
    """
    Given [(label, actual_y), ...], return [(label, actual_y, label_y), ...]
    with guaranteed vertical separation so elevation ladder text NEVER overlaps.
    """
    sorted_items = sorted(items, key=lambda t: t[1], reverse=True)
    result: List[Tuple[str, float, float]] = []
    last_ly: Optional[float] = None
    for lbl, ay in sorted_items:
        ly = ay if last_ly is None else min(ay, last_ly - min_gap)
        result.append((lbl, ay, ly))
        last_ly = ly
    return result


def _annotate_front_view(
    ax: plt.Axes,
    bounds: Tuple[float, float, float, float],
    layout: LayoutResult,
    metrics: BuildMetrics,
    elevation_levels: Dict[str, float],
    hk_info: Dict[str, Any],
) -> None:
    """Draw exact architectural CAD callouts matching video frame 00:36."""
    xmin, xmax, ymin, ymax = bounds
    r_in = layout.inner_radius_mm
    inner_diam = metrics.inner_diameter_mm
    top_h = float(elevation_levels.get("main_table", metrics.top_height_mm))
    metal_rim_h = float(elevation_levels.get("metal_rim", max(0.5, top_h - 1.2)))
    inner_halo_h = float(elevation_levels.get("inner_halo_table", max(0.4, top_h - 1.35)))
    outer_halo_h = float(elevation_levels.get("outer_halo_table", max(0.3, top_h - 2.1)))
    total_w = float(elevation_levels.get("total_width_mm", xmax - xmin))
    shank_t = float(elevation_levels.get("shank_thickness_side_mm", layout.spec.shank.shoulder_thickness_mm))
    prong_d = float(layout.spec.main_stone.prong_diameter_mm)

    # 1. Left vertical bracket: 顶高 (bore crown z = r_in to main stone table z = r_in + top_h)
    x_top_dim = xmin - 2.4
    _dim_v_bracket(
        ax,
        r_in,
        r_in + top_h,
        x_line=x_top_dim,
        x_ext_start=xmin + 0.5,
        label=f"顶高 {top_h:.2f}",
        fontsize=6.9,
        text_side="left",
    )

    # 2. Upper-left leader callout: 爪径
    prong_x = -min(layout.spec.main_stone.width_x_mm * 0.42, 3.6)
    prong_y = r_in + top_h - 0.55
    ax.annotate(
        f"爪径 {prong_d:.2f}",
        xy=(prong_x, prong_y),
        xytext=(xmin - 1.1, r_in + top_h + 0.35),
        ha="right",
        va="center",
        fontsize=6.6,
        color="#1E293B",
        arrowprops=dict(arrowstyle="-|>", color="#334155", lw=0.65, mutation_scale=6.5),
        zorder=22,
    )

    # 3. Right elevation ladder (stacked cleanly with non-overlapping labels)
    ladder_items: List[Tuple[str, float]] = [
        (f"主石台面  {top_h:.2f}", r_in + top_h),
        (f"内壁基准  0.0", r_in),
    ]
    if any(s.group == "halo_1" for s in layout.stones):
        ladder_items.append((f"金属边  {metal_rim_h:.2f}", r_in + metal_rim_h))
        ladder_items.append((f"围石台面  {inner_halo_h:.2f}", r_in + inner_halo_h))
    if any(s.group == "halo_2" for s in layout.stones):
        ladder_items.append((f"外圈台面  {outer_halo_h:.2f}", r_in + outer_halo_h))

    spread = _spread_ladder_y(ladder_items, min_gap=1.65)
    x_tick = xmax + 1.5
    x_txt = xmax + 2.3
    for lbl, ay, ly in spread:
        ax.plot([xmax * 0.48, x_tick], [ay, ay], color="#94A3B8", lw=0.5, ls="-", zorder=18)
        ax.plot([x_tick, x_txt - 0.25], [ay, ly], color="#64748B", lw=0.55, zorder=19)
        ax.scatter([x_tick], [ay], s=4.0, color="#0F172A", zorder=20)
        is_ref = "0.0" in lbl
        ax.text(
            x_txt,
            ly,
            lbl,
            ha="left",
            va="center",
            fontsize=6.4,
            fontweight="bold" if is_ref else "normal",
            color="#0F172A",
            zorder=22,
        )

    # 4. Inside ring circle: big clean 14# + horizontal inner diameter arrow + 内径 16.84
    ax.text(
        0.0,
        1.15,
        _fmt_hk(layout.spec.shank.hk_size),
        ha="center",
        va="center",
        fontsize=12.5,
        fontweight="bold",
        color="#0F172A",
        zorder=22,
    )
    ax.annotate(
        "",
        xy=(r_in - 0.15, -0.3),
        xytext=(-r_in + 0.15, -0.3),
        arrowprops=dict(arrowstyle="<|-|>", color="#1E293B", lw=0.72, mutation_scale=7.5),
        zorder=21,
    )
    ax.text(
        0.0,
        -1.35,
        f"内径 {inner_diam:.2f}",
        ha="center",
        va="top",
        fontsize=6.7,
        color="#1E293B",
        zorder=22,
    )

    # 5. Bottom thickness: 底厚 1.50 (inside bottom band)
    ax.annotate(
        "",
        xy=(0.0, -r_in - metrics.bottom_thickness_mm),
        xytext=(0.0, -r_in),
        arrowprops=dict(arrowstyle="<|-|>", color="#1E293B", lw=0.72, mutation_scale=6.5),
        zorder=21,
    )
    ax.text(
        0.0,
        -r_in + 1.15,
        f"底厚 {metrics.bottom_thickness_mm:.2f}",
        ha="center",
        va="bottom",
        fontsize=6.6,
        color="#1E293B",
        zorder=22,
    )

    # 6. Right shank wall thickness: 臂厚 1.74
    ax.annotate(
        f"臂厚 {shank_t:.2f}",
        xy=(r_in + shank_t, 0.0),
        xytext=(xmax + 1.9, -0.9),
        ha="left",
        va="center",
        fontsize=6.5,
        color="#1E293B",
        arrowprops=dict(arrowstyle="-|>", color="#334155", lw=0.65, mutation_scale=6.5),
        zorder=22,
    )

    # 7. Bottom overall width bracket: 总宽 XX.XX
    _dim_h_bracket(
        ax,
        xmin,
        xmax,
        y_line=ymin - 2.3,
        y_ext_start=ymin + 0.5,
        label=f"总宽 {total_w:.2f}",
        fontsize=6.9,
        text_offset=-0.45,
    )

    # Update axes limits comfortably so NO annotation is clipped
    ax.set_xlim(xmin - 5.2, xmax + 11.4)
    ax.set_ylim(ymin - 4.4, ymax + 2.4)


def _annotate_side_view(
    ax: plt.Axes,
    bounds: Tuple[float, float, float, float],
    layout: LayoutResult,
    metrics: BuildMetrics,
) -> None:
    """Clean Side View architectural CAD dimensions (head Y span, total height, bottom & shoulder width)."""
    xmin, xmax, ymin, ymax = bounds
    head_w = xmax - xmin
    total_h = ymax - ymin
    bot_w = float(layout.spec.shank.bottom_width_mm)
    sh_w = float(layout.spec.shank.shoulder_width_mm)

    # Top head span
    _dim_h_bracket(
        ax,
        xmin,
        xmax,
        y_line=ymax + 1.9,
        y_ext_start=ymax - 0.5,
        label=f"头宽 {head_w:.2f}",
        fontsize=6.8,
        text_offset=0.4,
    )

    # Right vertical total height
    _dim_v_bracket(
        ax,
        ymin,
        ymax,
        x_line=xmax + 2.2,
        x_ext_start=xmax - 0.5,
        label=f"总高 {total_h:.2f}",
        fontsize=6.8,
        text_side="right",
    )

    # Bottom band width
    _dim_h_bracket(
        ax,
        -bot_w * 0.5,
        bot_w * 0.5,
        y_line=ymin - 2.1,
        y_ext_start=ymin + 0.3,
        label=f"底宽 {bot_w:.2f}",
        fontsize=6.6,
        text_offset=-0.42,
    )

    # Shoulder width callout on the LEFT side so it never overlaps right-side 总高
    ax.annotate(
        f"肩宽 {sh_w:.2f}",
        xy=(-sh_w * 0.5, layout.inner_radius_mm * 0.38),
        xytext=(xmin + 0.8, layout.inner_radius_mm * 0.38),
        ha="right",
        va="center",
        fontsize=6.4,
        color="#1E293B",
        arrowprops=dict(arrowstyle="-|>", color="#334155", lw=0.65, mutation_scale=6.2),
        zorder=22,
    )

    ax.set_xlim(xmin - 5.6, xmax + 6.4)
    ax.set_ylim(ymin - 4.4, ymax + 4.1)


def _draw_page1_title_block(
    ax: plt.Axes,
    sku_code: str,
    layout: LayoutResult,
    metrics: BuildMetrics,
    report: Dict[str, Any],
    hk_info: Dict[str, Any],
) -> None:
    """Clean architectural factory title block (matching right column of video frame 00:34)."""
    ax.axis("off")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)

    summary = report.get("summary", {})
    metal_label = layout.spec.metal_id.replace("_W", "").replace("_Y", "").replace("_R", "")
    metal_zh = metrics.metal_name_zh

    # Top SKU header
    ax.text(0, 95.5, sku_code, fontsize=16.0, fontweight="bold", color="#0F172A", va="top")
    ax.text(0, 86.2, layout.spec.name_zh, fontsize=8.0, color="#64748B", va="top")
    ax.text(100, 86.2, f"绝对码 {_sku_short(sku_code)}", fontsize=6.6, color="#64748B", va="top", ha="right")
    ax.plot([0, 100], [80.8, 80.8], color="#0F172A", lw=0.9)

    # Compact grouped stone summary table (A / B / D / S ...)
    grouped = report.get("grouped_stones", [])
    y = 75.8
    ax.text(0, y, "石组", fontsize=6.5, color="#64748B", fontweight="bold", va="center")
    ax.text(18, y, "宝石 · 切工", fontsize=6.5, color="#64748B", fontweight="bold", va="center")
    ax.text(49, y, "尺寸", fontsize=6.5, color="#64748B", fontweight="bold", va="center")
    ax.text(81, y, "数量", fontsize=6.5, color="#64748B", fontweight="bold", va="center", ha="right")
    ax.text(100, y, "镶法", fontsize=6.5, color="#64748B", fontweight="bold", va="center", ha="right")
    y -= 2.8
    ax.plot([0, 100], [y, y], color="#E2E8F0", lw=0.6)
    y -= 4.0

    for g in grouped[:6]:
        code = g.get("group_code", "")
        gzh = g.get("group_zh", "")
        gem_cut = f"{g.get('gem_name_zh', '')} {g.get('cut_zh', '')}"
        spec_mm = g.get("spec_mm", "")
        cnt = g.get("count", 0)
        setting = str(g.get("setting_type", ""))
        if len(setting) > 6:
            setting = setting[:6]
        ax.text(0, y, f"{code} {gzh}", fontsize=6.4, fontweight="bold", color="#0F172A", va="center")
        ax.text(18, y, gem_cut[:9], fontsize=6.3, color="#334155", va="center")
        ax.text(49, y, spec_mm, fontsize=6.1, color="#334155", va="center")
        ax.text(81, y, f"{cnt} 颗", fontsize=6.4, color="#0F172A", va="center", ha="right")
        ax.text(100, y, setting, fontsize=6.1, color="#475569", va="center", ha="right")
        y -= 4.5

    y_total = y - 1.2
    ax.text(
        100,
        y_total,
        f"共 {layout.total_stone_count} 颗  ·  约 {layout.total_carat:.2f} ct",
        fontsize=7.2,
        fontweight="bold",
        color="#0F172A",
        ha="right",
        va="center",
    )
    y_div2 = y_total - 4.0
    ax.plot([0, 100], [y_div2, y_div2], color="#CBD5E1", lw=0.7)

    # Weight & Ring Size 2-column block
    cast_w = float(summary.get("casting_weight_g", getattr(metrics, "casting_weight_g", 0.0) or 0.0))
    wax_w = float(summary.get("wax_weight_g", getattr(metrics, "wax_weight_g", 0.0) or 0.0))
    us_sz = summary.get("us_size", hk_info.get("us", 6.5))
    circ_mm = summary.get("circumference_mm", hk_info.get("circumference_mm", 52.9))
    scale_factor = 1.0 + metrics.casting_shrinkage_pct / 100.0

    yw1 = y_div2 - 5.5
    yw2 = y_div2 - 11.4
    ax.text(0, yw1, f"成品 {metal_label}", fontsize=7.0, color="#475569", va="center")
    ax.text(46, yw1, f"{metrics.metal_weight_g:.2f} g", fontsize=9.2, fontweight="bold", color="#0F172A", va="center", ha="right")
    ax.text(56, yw1, f"{_fmt_hk(layout.spec.shank.hk_size)}", fontsize=8.4, fontweight="bold", color="#0F172A", va="center")
    ax.text(100, yw1, f"US {us_sz}", fontsize=7.2, color="#475569", va="center", ha="right")

    ax.text(0, yw2, f"铸造 {metal_label}", fontsize=7.0, color="#475569", va="center")
    ax.text(46, yw2, f"{cast_w:.2f} g", fontsize=8.2, fontweight="bold", color="#1E293B", va="center", ha="right")
    ax.text(56, yw2, "蜡重", fontsize=7.0, color="#475569", va="center")
    ax.text(100, yw2, f"{wax_w:.3f} g", fontsize=7.6, color="#0F172A", va="center", ha="right")

    y_div3 = yw2 - 5.0
    ax.plot([0, 100], [y_div3, y_div3], color="#E2E8F0", lw=0.7)

    # Casting shrinkage & 8-item QA pass notes (avoid Unicode checkmarks missing from YaHei!)
    audit = metrics.audit
    if audit is not None and isinstance(getattr(audit, "checks", None), list) and audit.checks:
        passed_cnt = sum(1 for c in audit.checks if c.get("passed"))
        total_cnt = len(audit.checks)
        if passed_cnt == total_cnt:
            qa_line = f"模检 {passed_cnt}/{total_cnt} PASS · 水密/单连通/零非流形/零穿模/零指圈入侵"
            qa_color = "#15803D"
        else:
            failed = [c.get("label_zh", c.get("id", "")) for c in audit.checks if not c.get("passed")]
            qa_line = f"模检 {passed_cnt}/{total_cnt} 待检: {', '.join(failed[:3])}"
            qa_color = "#B91C1C"
    else:
        wt_txt = "PASS" if metrics.casting_is_watertight else "FAIL"
        qa_line = f"水密校验 {wt_txt} · 单连通体={metrics.casting_component_count}"
        qa_color = "#15803D" if metrics.casting_is_watertight else "#B91C1C"

    note_lines = [
        f"• 材质: {metal_zh}   内周长: {circ_mm:.1f} mm   内径: Ø{metrics.inner_diameter_mm:.2f} mm",
        f"• 铸造模型已放大 ×{scale_factor:.4f} (缩水 +{metrics.casting_shrinkage_pct:.1f}%)，以工厂实际收缩为准",
        f"• 外包络: {metrics.overall_bbox_mm[0]:.2f} × {metrics.overall_bbox_mm[1]:.2f} × {metrics.overall_bbox_mm[2]:.2f} mm",
    ]
    ax.text(0, y_div3 - 2.6, "\n".join(note_lines), fontsize=5.8, color="#475569", va="top", linespacing=1.42)
    ax.text(0, max(-2.5, y_div3 - 17.5), qa_line, fontsize=6.0, fontweight="bold", color=qa_color, va="top")


def _draw_two_tone_stone_map_mpl(ax: plt.Axes, layout: LayoutResult) -> None:
    """Render Page 2 crisp two-tone symmetry stone map in Matplotlib (identical palette to SVG)."""
    ax.set_facecolor("#FFFFFF")
    ax.axis("off")

    lim = max(layout.halo_max_x_mm, layout.halo_max_y_mm, 6.0) + 2.3
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim, lim)
    ax.set_aspect("equal", adjustable="box")

    # Faint halo reference contours
    for h_layer in layout.halo_layers:
        if len(h_layer.outer_contour) >= 3:
            ax.add_patch(MplPolygon(h_layer.outer_contour, closed=True, fill=False, ec="#E2E8F0", lw=0.75, zorder=1))
        if len(h_layer.inner_contour) >= 3:
            ax.add_patch(MplPolygon(h_layer.inner_contour, closed=True, fill=False, ec="#E2E8F0", lw=0.75, zorder=1))

    # Red dashed vertical symmetry centerline
    ax.plot([0.0, 0.0], [-lim + 0.4, lim - 0.4], color=_SYMMETRY_RED, ls="--", lw=1.05, alpha=0.88, zorder=2)

    top_stones = [s for s in layout.stones if not s.group.startswith("shank")]

    def _draw_stone(s: StoneInstance) -> None:
        is_main = s.group == "main"
        is_right = is_main or (s.center[0] >= _SYMMETRY_X_TOL_MM)
        alpha = 1.0 if is_right else _LEFT_FADE_ALPHA
        fc = _group_fill_color(s.group) if is_right else "#FFFFFF"
        ec = "#94A3B8" if is_main else ("#0F172A" if is_right else "#64748B")
        lw = 0.95 if is_main else (0.9 if is_right else 0.72)
        z = 5 if is_right else 3

        if is_main:
            if len(s.polygon_2d) >= 3:
                ax.add_patch(MplPolygon(s.polygon_2d, closed=True, fc="#FFFFFF", ec=ec, lw=lw, zorder=4))
            else:
                ax.add_patch(Circle((s.center[0], s.center[1]), s.width_mm * 0.5, fc="#FFFFFF", ec=ec, lw=lw, zorder=4))
            ax.text(s.center[0], s.center[1], "A", ha="center", va="center", fontsize=13, color="#94A3B8", zorder=6)
        elif s.cut == "tapered_baguette" and len(s.polygon_2d) >= 3:
            ax.add_patch(MplPolygon(s.polygon_2d, closed=True, fc=fc, ec=ec, lw=lw, alpha=alpha, zorder=z))
            fs = max(5.2, min(7.6, min(s.width_mm, s.length_mm) * 4.4))
            ax.text(
                s.center[0], s.center[1], s.stone_id,
                ha="center", va="center", fontsize=fs, fontweight="bold",
                color="#0F172A" if is_right else "#475569", alpha=alpha, zorder=z + 2,
            )
        elif s.cut != "round" and len(s.polygon_2d) >= 3:
            ax.add_patch(MplPolygon(s.polygon_2d, closed=True, fc=fc, ec=ec, lw=lw, alpha=alpha, zorder=z))
            fs = max(5.2, min(7.8, min(s.width_mm, s.length_mm) * 3.0))
            ax.text(
                s.center[0], s.center[1], s.stone_id,
                ha="center", va="center", fontsize=fs, fontweight="bold",
                color="#0F172A" if is_right else "#475569", alpha=alpha, zorder=z + 2,
            )
        else:
            r = s.width_mm * 0.5
            ax.add_patch(Circle((s.center[0], s.center[1]), r, fc=fc, ec=ec, lw=lw, alpha=alpha, zorder=z))
            fs = max(4.6, min(6.6, r * 8.4 if len(s.stone_id) <= 2 else r * 7.0))
            ax.text(
                s.center[0], s.center[1], s.stone_id,
                ha="center", va="center", fontsize=fs, fontweight="bold",
                color="#0F172A" if is_right else "#475569", alpha=alpha, zorder=z + 2,
            )

    for s in top_stones:
        if s.group == "main":
            _draw_stone(s)
    for s in top_stones:
        if s.group != "main" and s.center[0] < _SYMMETRY_X_TOL_MM:
            _draw_stone(s)
    for s in top_stones:
        if s.group != "main" and s.center[0] >= _SYMMETRY_X_TOL_MM:
            _draw_stone(s)


def _draw_shank_stone_strip(ax: plt.Axes, layout: LayoutResult) -> None:
    """Horizontal shank side-stone strip (`S1..Sk` circles with diameters & spacing callout)."""
    ax.set_facecolor("#F8FAFC")
    ax.axis("off")

    right_stones = [s for s in layout.stones if s.group == "shank_right"]
    left_stones = [s for s in layout.stones if s.group == "shank_left"]
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)

    # Border frame
    ax.add_patch(MplPolygon([(0, 0), (100, 0), (100, 100), (0, 100)], closed=True, fc="#FAFBFC", ec="#E2E8F0", lw=0.8))
    ax.text(4, 90, "戒臂配石展开图  (Shank Side Stones)", fontsize=7.8, fontweight="bold", color="#0F172A", va="top")

    if not right_stones and not left_stones:
        ax.text(50, 48, "光面戒臂（无戒臂配石）", ha="center", va="center", fontsize=8.0, color="#94A3B8")
        return

    setting_lbl = (right_stones or left_stones)[0].setting_type
    gap_mm = layout.spec.shank.side_stone_gap_mm
    rows_cnt = int(getattr(layout.spec.shank, "side_rows", 1) or 1)
    d_start = layout.spec.shank.side_stone_diameter_mm
    d_end = float(getattr(layout.spec.shank, "side_end_diameter_mm", d_start) or d_start)
    size_txt = f"Ø{d_start:.2f} mm" if abs(d_start - d_end) < 0.02 else f"Ø{d_start:.2f} → {d_end:.2f} mm"
    ax.text(
        4, 78,
        f"镶法: {setting_lbl}  ·  排数: {rows_cnt} 排  ·  石径: {size_txt}  ·  间距: {gap_mm:.2f} mm",
        fontsize=6.3, color="#475569", va="top",
    )

    def _draw_row(stones_list: List[StoneInstance], y_center: float, row_label: str, fill_hex: str) -> None:
        if not stones_list:
            return
        n = min(len(stones_list), 16)
        ax.text(4, y_center, row_label, fontsize=6.4, fontweight="bold", color="#334155", va="center")
        x_start, x_end = 16.0, 94.0
        span = x_end - x_start
        max_d = max(s.width_mm for s in stones_list[:n]) or 1.5
        step = span / max(n, 1)
        r_max = min(step * 0.40, 8.2)
        for i, s in enumerate(stones_list[:n]):
            cx = x_start + step * (i + 0.5)
            r = max(2.2, r_max * (s.width_mm / max_d))
            # Convert data units into equal visual circle via ellipse scaled by aspect (~2.4)
            from matplotlib.patches import Ellipse
            ax.add_patch(Ellipse((cx, y_center), width=r * 1.12, height=r * 2.5, fc=fill_hex, ec="#0F172A", lw=0.75, zorder=3))
            ax.text(cx, y_center, s.stone_id, ha="center", va="center", fontsize=4.8, fontweight="bold", color="#0F172A", zorder=4)
            if i == 0 or i == n - 1 or (n <= 8 and i % 2 == 0):
                ax.text(cx, y_center - r * 1.85, f"{s.width_mm:.2f}", ha="center", va="top", fontsize=4.6, color="#64748B")

        if len(stones_list) > 16:
            ax.text(97.5, y_center, f"+{len(stones_list)-16}", fontsize=5.2, color="#64748B", ha="right", va="center")

    if right_stones and left_stones:
        _draw_row(right_stones, 52.0, "右臂", "#E8F1FB")
        _draw_row(left_stones, 23.0, "左臂", "#F1F5F9")
    else:
        only = right_stones or left_stones
        _draw_row(only, 40.0, "配石", "#E8F1FB")


def _draw_page2_bom_table(ax: plt.Axes, report: Dict[str, Any], layout: LayoutResult) -> None:
    """Full-width crisp architectural Stone BOM Table at the bottom of Page 2."""
    ax.axis("off")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)

    ax.text(0, 96, "完整石单明细  (Stone BOM)", fontsize=8.4, fontweight="bold", color="#0F172A", va="top")

    headers = ["分组", "编号范围", "宝石", "切工", "镶法", "尺寸 (mm)", "颗数", "总克拉 (ct)"]
    col_x = [0.5, 10.5, 31.0, 41.5, 51.5, 68.5, 85.5, 99.5]
    col_align = ["left", "left", "left", "left", "left", "left", "right", "right"]

    grouped = report.get("grouped_stones", [])
    n_rows = min(len(grouped), 8)
    y_top = 84.0
    row_h = min(9.2, 68.0 / max(n_rows + 2, 4))

    # Header bar
    ax.add_patch(MplPolygon([(0, y_top - row_h), (100, y_top - row_h), (100, y_top), (0, y_top)], closed=True, fc="#F1F5F9", ec="none"))
    ax.plot([0, 100], [y_top, y_top], color="#0F172A", lw=0.85)
    ax.plot([0, 100], [y_top - row_h, y_top - row_h], color="#94A3B8", lw=0.65)
    for x, al, h in zip(col_x, col_align, headers):
        ax.text(x, y_top - row_h * 0.5, h, fontsize=6.7, fontweight="bold", color="#334155", ha=al, va="center")

    y = y_top - row_h
    for idx, g in enumerate(grouped[:8]):
        if idx % 2 == 1:
            ax.add_patch(MplPolygon([(0, y - row_h), (100, y - row_h), (100, y), (0, y)], closed=True, fc="#F8FAFC", ec="none"))
        vals = [
            f"{g.get('group_code', '')} {g.get('group_zh', '')}",
            str(g.get("id_range", "")),
            str(g.get("gem_name_zh", "")),
            str(g.get("cut_zh", "")),
            str(g.get("setting_type", "")),
            str(g.get("spec_mm", "")),
            f"{g.get('count', 0)}",
            f"{float(g.get('total_carat', 0.0)):.3f}",
        ]
        for x, al, v in zip(col_x, col_align, vals):
            ax.text(x, y - row_h * 0.5, v, fontsize=6.6, color="#0F172A", ha=al, va="center")
        ax.plot([0, 100], [y - row_h, y - row_h], color="#E2E8F0", lw=0.45)
        y -= row_h

    # Bold Total row
    ax.add_patch(MplPolygon([(0, y - row_h), (100, y - row_h), (100, y), (0, y)], closed=True, fc="#FFFFFF", ec="none"))
    ax.plot([0, 100], [y, y], color="#0F172A", lw=0.75)
    ax.plot([0, 100], [y - row_h, y - row_h], color="#0F172A", lw=0.95)
    ax.text(col_x[0], y - row_h * 0.5, "合计", fontsize=7.0, fontweight="bold", color="#0F172A", ha="left", va="center")
    ax.text(col_x[2], y - row_h * 0.5, f"共 {len(grouped)} 组规格", fontsize=6.6, color="#475569", ha="left", va="center")
    ax.text(col_x[6], y - row_h * 0.5, f"{layout.total_stone_count}", fontsize=7.1, fontweight="bold", color="#0F172A", ha="right", va="center")
    ax.text(col_x[7], y - row_h * 0.5, f"{layout.total_carat:.3f}", fontsize=7.1, fontweight="bold", color="#0F172A", ha="right", va="center")

    if len(grouped) > 8:
        ax.text(100, y - row_h - 2.6, f"注：另余 {len(grouped) - 8} 组细分规格详见 stone_bom.csv", fontsize=5.8, color="#64748B", ha="right", va="top")


def export_production_a4_pdf_and_pages(
    layout: LayoutResult,
    metrics: BuildMetrics,
    output_dir: Path,
    report: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """
    Generate the v4 2-Page A4 Landscape Production Drawing:
      - `production_page1.png` (5 Views + CAD Dimension Arrows + Factory Title Block)
      - `production_page2.png` (Two-tone Symmetry Stone Map + Shank Strip + Casting Iso + Full BOM)
      - `production_sheet.png` (copy of Page 1 for backward compatibility)
      - `production_drawing.pdf` (combined 2-page A4 landscape vector/high-DPI PDF via PdfPages)
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    sku_code = generate_sku_code(layout.spec)
    today_str = date.today().isoformat()

    if report is None:
        report_file = output_dir / "report.json"
        if report_file.exists():
            report = json.loads(report_file.read_text(encoding="utf-8"))
        else:
            report = {
                "sku_code": sku_code,
                "grouped_stones": _build_grouped_stones(layout),
                "summary": {},
            }

    hk_info = _safe_hk_info(layout.spec.shank.hk_size, metrics.inner_diameter_mm)
    elevation_levels = report.get("summary", {}).get("elevation_levels_mm") or getattr(metrics, "elevation_levels_mm", None) or {
        "main_table": round(metrics.top_height_mm, 2),
        "metal_rim": round(max(0.5, metrics.top_height_mm - 1.2), 2),
        "inner_halo_table": round(max(0.4, metrics.top_height_mm - 1.35), 2),
        "outer_halo_table": round(max(0.3, metrics.top_height_mm - 2.1), 2),
        "bore_ref": 0.0,
        "total_width_mm": metrics.overall_bbox_mm[0],
        "total_height_mm": metrics.overall_bbox_mm[2],
        "shank_thickness_side_mm": round(float(layout.spec.shank.shoulder_thickness_mm), 2),
    }

    fin_metal, cast_metal, gem_meshes = _load_preview_meshes(metrics)
    metal_mat = METALS.get(layout.spec.metal_id, METALS["PT950"])
    # Keep silver/platinum crisp & legible on white paper while warming yellow/rose gold gently
    metal_rgb = (
        tuple(min(0.88, max(0.68, c * 0.94)) for c in metal_mat.rgb)
        if layout.spec.metal_id in ("PT950", "AU750_W", "AG925")
        else metal_mat.rgb
    )

    page1_path = output_dir / "production_page1.png"
    page2_path = output_dir / "production_page2.png"
    sheet_path = output_dir / "production_sheet.png"
    pdf_path = output_dir / "production_drawing.pdf"

    # ===================== PAGE 1 (A4 Landscape 11.69 x 8.27 in) =====================
    fig1 = plt.figure(figsize=(11.69, 8.27), dpi=200, facecolor="#FFFFFF")

    # Subtle micro-callout above Top View matching frame 00:34
    spec_chips = []
    for g in report.get("grouped_stones", [])[:4]:
        spec_chips.append(f"{g.get('group_code', '')} {g.get('spec_mm', '')}")
    fig1.text(0.04, 0.955, " · ".join(spec_chips), fontsize=7.0, color="#475569", fontweight="medium", va="top")
    fig1.text(0.96, 0.955, "俯视  |  立体成品  |  底托背面", fontsize=6.8, color="#94A3B8", va="top", ha="right")

    # Top row: 3 shaded 3D projections on pure white
    ax_top = fig1.add_axes([0.04, 0.57, 0.28, 0.36])
    _render_mesh_view(ax_top, fin_metal, gem_meshes, "top", metal_rgb=metal_rgb)

    ax_hero = fig1.add_axes([0.34, 0.56, 0.31, 0.39])
    _render_mesh_view(ax_hero, fin_metal, gem_meshes, "hero", metal_rgb=metal_rgb)

    ax_back = fig1.add_axes([0.67, 0.56, 0.29, 0.38])
    _render_mesh_view(ax_back, fin_metal, gem_meshes, "back_gallery", metal_rgb=metal_rgb)

    # Subtle horizontal hairline separating top gallery and bottom technical drawings
    fig1.lines.append(plt.Line2D([0.035, 0.965], [0.545, 0.545], transform=fig1.transFigure, color="#E2E8F0", lw=0.7))

    # Bottom row: Front View (large with full CAD ladder), Side View, Factory Title Block
    ax_front = fig1.add_axes([0.03, 0.085, 0.36, 0.435])
    front_bounds = _render_mesh_view(ax_front, fin_metal, gem_meshes, "front", metal_rgb=metal_rgb)
    _annotate_front_view(ax_front, front_bounds, layout, metrics, elevation_levels, hk_info)

    ax_side = fig1.add_axes([0.405, 0.085, 0.23, 0.435])
    side_bounds = _render_mesh_view(ax_side, fin_metal, gem_meshes, "side", metal_rgb=metal_rgb)
    _annotate_side_view(ax_side, side_bounds, layout, metrics)

    ax_title = fig1.add_axes([0.655, 0.09, 0.305, 0.425])
    _draw_page1_title_block(ax_title, sku_code, layout, metrics, report, hk_info)

    # Footer
    fig1.lines.append(plt.Line2D([0.035, 0.965], [0.052, 0.052], transform=fig1.transFigure, color="#E2E8F0", lw=0.7))
    fig1.text(0.035, 0.028, f"Jewelrys Studio · {sku_code} · {today_str}", fontsize=6.6, color="#64748B", va="center")
    fig1.text(0.50, 0.028, "正视、侧视按真实比例出图，单位 mm", fontsize=6.6, color="#64748B", va="center", ha="center")
    fig1.text(0.965, 0.028, "1 / 2", fontsize=7.0, fontweight="bold", color="#334155", va="center", ha="right")

    # ===================== PAGE 2 (A4 Landscape 11.69 x 8.27 in) =====================
    fig2 = plt.figure(figsize=(11.69, 8.27), dpi=200, facecolor="#FFFFFF")

    # Header bar
    fig2.text(0.035, 0.945, sku_code, fontsize=13.5, fontweight="bold", color="#0F172A", va="center")
    fig2.text(0.185, 0.945, f"石位编号图与完整石单  ·  {layout.spec.name_zh}", fontsize=9.0, color="#475569", va="center")
    fig2.text(0.965, 0.945, "石位图  2 / 2", fontsize=8.0, fontweight="bold", color="#334155", va="center", ha="right")
    fig2.lines.append(plt.Line2D([0.035, 0.965], [0.915, 0.915], transform=fig2.transFigure, color="#0F172A", lw=0.85))

    # Top-left: Large crisp two-tone symmetry stone map
    ax_map = fig2.add_axes([0.035, 0.385, 0.48, 0.505])
    _draw_two_tone_stone_map_mpl(ax_map, layout)
    fig2.text(
        0.275,
        0.372,
        "对称中轴右侧彩色实显（内圈淡蓝 / 外圈淡绿），左侧淡化示意镜像对称 · 编号依顺时针排列",
        fontsize=6.0,
        color="#64748B",
        ha="center",
        va="top",
    )

    # Top-right upper: Shank side-stone strip
    ax_strip = fig2.add_axes([0.535, 0.655, 0.43, 0.225])
    _draw_shank_stone_strip(ax_strip, layout)

    # Top-right lower: Casting isometric preview
    ax_cast_frame = fig2.add_axes([0.535, 0.385, 0.43, 0.245])
    ax_cast_frame.axis("off")
    ax_cast_frame.set_xlim(0, 100)
    ax_cast_frame.set_ylim(0, 100)
    ax_cast_frame.add_patch(MplPolygon([(0, 0), (100, 0), (100, 100), (0, 100)], closed=True, fc="#FAFBFC", ec="#E2E8F0", lw=0.8))
    ax_cast_frame.text(
        4, 93,
        f"倒模铸造版  (Casting · 放大 +{metrics.casting_shrinkage_pct:.1f}%)",
        fontsize=7.6, fontweight="bold", color="#0F172A", va="top",
    )
    ax_cast_frame.text(
        4, 82,
        "无宝石 · 立爪加高预留镶嵌余量 · 底部开洗孔与弧形承石口",
        fontsize=6.0, color="#64748B", va="top",
    )

    ax_cast = fig2.add_axes([0.595, 0.390, 0.31, 0.180])
    _render_mesh_view(ax_cast, cast_metal, [], "iso_cast", metal_rgb=(0.76, 0.78, 0.82))
    ax_cast.set_facecolor("#FAFBFC")

    # Bottom full-width: Complete Stone BOM table
    ax_bom = fig2.add_axes([0.035, 0.072, 0.93, 0.285])
    _draw_page2_bom_table(ax_bom, report, layout)

    # Footer
    fig2.lines.append(plt.Line2D([0.035, 0.965], [0.052, 0.052], transform=fig2.transFigure, color="#E2E8F0", lw=0.7))
    fig2.text(0.035, 0.028, f"Jewelrys Studio · {sku_code} · {today_str}", fontsize=6.6, color="#64748B", va="center")
    fig2.text(0.50, 0.028, "请配合 DXF 线稿与 3MF/STL 倒模文件核对最终镶口尺寸", fontsize=6.5, color="#64748B", va="center", ha="center")
    fig2.text(0.965, 0.028, "2 / 2", fontsize=7.0, fontweight="bold", color="#334155", va="center", ha="right")

    # Export high-DPI PNGs + combined 2-page A4 PDF
    fig1.savefig(str(page1_path), dpi=200, facecolor="#FFFFFF")
    fig2.savefig(str(page2_path), dpi=200, facecolor="#FFFFFF")
    shutil.copy2(page1_path, sheet_path)

    with PdfPages(str(pdf_path)) as pdf:
        pdf.savefig(fig1, facecolor="#FFFFFF")
        pdf.savefig(fig2, facecolor="#FFFFFF")

    plt.close(fig1)
    plt.close(fig2)

    return {
        "production_page1_png": str(page1_path),
        "production_page2_png": str(page2_path),
        "production_sheet_png": str(sheet_path),
        "production_pdf": str(pdf_path),
    }


def export_production_sheet_png(
    layout: LayoutResult,
    metrics: BuildMetrics,
    output_dir: Path,
    png_path: Path,
) -> str:
    """Backward-compatible wrapper that renders the v4 2-page A4 suite and returns Page 1 PNG path."""
    out = export_production_a4_pdf_and_pages(layout, metrics, output_dir)
    p1 = Path(out["production_page1_png"])
    if p1.resolve() != Path(png_path).resolve():
        shutil.copy2(p1, png_path)
    return str(png_path)


def export_production_zip(
    job_dir: Path,
    sku_code: str,
    report: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Bundle factory delivery pack into `production_pack.zip` using stdlib `zipfile.ZIP_DEFLATED`:
    - production_drawing.pdf
    - casting .stl & .3mf
    - stone_map.dxf
    - stone_bom.csv
    - ring_spec.json
    - finished_polished.glb (preferred) or finished_assembly.glb
    """
    job_dir = Path(job_dir)
    zip_path = job_dir / "production_pack.zip"
    exp = (report or {}).get("exported_files", {}) if isinstance(report, dict) else {}

    def _pick_file(keys: List[str], fallback_globs: List[str]) -> Optional[Path]:
        for k in keys:
            p = exp.get(k)
            if p and Path(p).exists():
                return Path(p)
        for pat in fallback_globs:
            matches = sorted(job_dir.glob(pat))
            if matches:
                return matches[0]
        return None

    candidates: List[Tuple[str, Optional[Path]]] = [
        ("production_drawing.pdf", _pick_file(["production_pdf"], ["production_drawing.pdf"])),
        ("stone_map.dxf", _pick_file(["stone_map_dxf"], ["stone_map.dxf"])),
        ("stone_map.svg", _pick_file(["stone_map_svg"], ["stone_map.svg"])),
        ("stone_bom.csv", job_dir / "stone_bom.csv" if (job_dir / "stone_bom.csv").exists() else None),
        ("ring_spec.json", job_dir / "ring_spec.json" if (job_dir / "ring_spec.json").exists() else None),
        ("production_page1.png", job_dir / "production_page1.png" if (job_dir / "production_page1.png").exists() else None),
        ("production_page2.png", job_dir / "production_page2.png" if (job_dir / "production_page2.png").exists() else None),
    ]

    cast_stl = _pick_file(["casting_stl"], ["casting_shrink*.stl", "casting*.stl"])
    if cast_stl:
        candidates.append((cast_stl.name, cast_stl))

    cast_3mf = _pick_file(["casting_3mf"], ["casting_shrink*.3mf", "casting*.3mf"])
    if cast_3mf:
        candidates.append((cast_3mf.name, cast_3mf))

    polished_glb = job_dir / "finished_polished.glb"
    fin_glb = polished_glb if polished_glb.exists() else _pick_file(["finished_glb"], ["finished_assembly.glb", "finished*.glb"])
    if fin_glb:
        candidates.append((fin_glb.name, fin_glb))

    folder = sku_code or job_dir.name
    seen: set[str] = set()
    with zipfile.ZipFile(str(zip_path), "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for arc_name, src in candidates:
            if src is None or not src.exists():
                continue
            if arc_name in seen:
                continue
            seen.add(arc_name)
            zf.write(str(src), arcname=f"{folder}/{arc_name}")

    return str(zip_path)
