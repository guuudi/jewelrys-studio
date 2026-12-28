"""
Parametric 2D/3D jewelry stone packing & constraint solver (v4).

Features:
- All 8 fine-jewelry cuts (round, cushion, oval, emerald, pear, radiant, marquise, princess)
  + tapered baguette.
- Outward flower tilt (`tilt_deg`, e.g. 14° inner / 24° outer) with 3D tilted clearance math
  so zero stones clip even on steep double-halo domes.
- `stone_count_override` safely clamped to prevent clipping.
- Multi-stone clusters (`cluster_count`: 3, 5, 7) curving gracefully along the hoop.
- Half-size HK ring sizes (`hk_size: float`, e.g. 14.0, 14.5, 15.5).
- Graduated shank pavé (`side_end_diameter_mm`), multi-row pavé (`side_rows` 1..3),
  and alternating `marquise_round` band pattern.
- Exact JewelCraft Circle-Circle Tangent Bead Placement.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

import numpy as np
from shapely.geometry import LineString, Point, Polygon

from .gems import make_cut_outline_polygon_2d
from .materials import estimate_carat_weight, ring_inner_diameter_mm
from .schema import (
    CutType,
    HaloRingGeometry2D,
    LayoutResult,
    RingSpec,
    StoneInstance,
)


def make_gem_contour_2d(
    cut: CutType,
    width_x: float,
    length_y: float,
    n_pts: int = 128,
) -> Polygon:
    """Create a symmetric, closed 2D girdle contour polygon centered at (0, 0) for any cut."""
    rx = width_x * 0.5
    ry = length_y * 0.5
    pts = make_cut_outline_polygon_2d(cut, rx, ry, n_pts=n_pts)
    poly = Polygon(pts)
    if not poly.is_valid:
        poly = poly.buffer(0)
    return poly


def _resample_ring_cw_from_top(poly: Polygon, n_samples: int) -> List[Tuple[float, float]]:
    """
    Sample `n_samples` evenly spaced points along exterior ring of `poly`,
    starting strictly at 12 o'clock (0, +y_max) moving CLOCKWISE (B1..B24, D1..D32).
    """
    coords = list(poly.exterior.coords)
    if Polygon(coords).exterior.is_ccw:
        coords = list(reversed(coords))

    ring_line = LineString(coords)
    total_len = ring_line.length

    probe_n = 720
    best_s = 0.0
    best_score = -1e9
    for i in range(probe_n):
        s = total_len * i / probe_n
        p = ring_line.interpolate(s)
        if p.y > 0:
            score = p.y - 10.0 * abs(p.x)
            if score > best_score:
                best_score = score
                best_s = s

    pts: List[Tuple[float, float]] = []
    for k in range(n_samples):
        s = (best_s + total_len * (k / n_samples)) % total_len
        p = ring_line.interpolate(s)
        pts.append((float(p.x), float(p.y)))
    return pts


def _circle_poly_2d(cx: float, cy: float, r: float, n: int = 24) -> List[Tuple[float, float]]:
    return [
        (cx + r * math.cos(2.0 * math.pi * i / n), cy + r * math.sin(2.0 * math.pi * i / n))
        for i in range(n)
    ]


def _merge_nearby_points_2d(
    pts: List[Tuple[float, float, float]],
    merge_dist: float,
) -> List[Tuple[float, float, float]]:
    """Union-Find merge of overly close beads (JewelCraft `_merge_nearby_prongs`)."""
    n = len(pts)
    if n <= 1 or merge_dist <= 0.0:
        return pts
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(n):
        xi, yi, _ = pts[i]
        for j in range(i + 1, n):
            if math.hypot(xi - pts[j][0], yi - pts[j][1]) < merge_dist:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[rj] = ri

    groups: dict[int, List[Tuple[float, float, float]]] = {}
    for idx in range(n):
        groups.setdefault(find(idx), []).append(pts[idx])

    merged: List[Tuple[float, float, float]] = []
    for grp in groups.values():
        m = len(grp)
        merged.append((
            sum(p[0] for p in grp) / m,
            sum(p[1] for p in grp) / m,
            sum(p[2] for p in grp) / m,
        ))
    return merged


def _build_q1_rounded_rect_centerline(
    hx_in: float,
    hy_in: float,
    r_c_in: float,
    l_bag: float,
) -> Tuple[float, float, float, float, float, float]:
    """
    Analytical C1-continuous Quadrant-I rail parameters (12 o'clock CW -> 3 o'clock):
    Inner rail = rounded rectangle (hx_in, hy_in, corner radius r_c_in).
    Centerline rail = exact normal offset by +l_bag/2 (radius R_mid = r_c_in + l_bag/2).
    Returns (s_top, s_arc_mid, s_right, L_mid_q1, r_mid, r_c_in).
    """
    r_c = max(0.25, min(r_c_in, min(hx_in, hy_in) - 0.05))
    d_mid = 0.5 * l_bag
    r_mid = r_c + d_mid
    s_top = max(0.0, hx_in - r_c)
    s_arc = 0.5 * math.pi * r_mid
    s_right = max(0.0, hy_in - r_c)
    return s_top, s_arc, s_right, (s_top + s_arc + s_right), r_mid, r_c


def _sample_q1_rounded_rect(
    s: float,
    hx_in: float,
    hy_in: float,
    r_c: float,
    offset: float,
) -> Tuple[Tuple[float, float], Tuple[float, float]]:
    """
    Return exact ((x, y), (nx, ny)) at arc length `s` along the Quadrant-I centerline rail
    (where offset = 0.5 * l_bag gives C_mid, 0.0 gives C_in, l_bag gives C_out).
    """
    # Arc-length parameterization always uses centerline radius r_mid = r_c + offset?
    # Caller passes centerline s and offset; let's evaluate using r_mid via cx, cy!
    cx_arc = hx_in - r_c
    cy_arc = hy_in - r_c
    r_mid = r_c + offset
    s_top = max(0.0, cx_arc)
    s_arc = 0.5 * math.pi * r_mid
    if s <= s_top + 1e-12:
        return (s, hy_in + offset), (0.0, 1.0)
    if s <= s_top + s_arc + 1e-12:
        u = (s - s_top) / max(1e-12, s_arc)
        ang = 0.5 * math.pi * (1.0 - u)  # pi/2 -> 0 (CW)
        ca, sa = math.cos(ang), math.sin(ang)
        return (cx_arc + r_mid * ca, cy_arc + r_mid * sa), (ca, sa)
    v = s - (s_top + s_arc)
    y = max(0.0, cy_arc - v)
    return (hx_in + offset, y), (1.0, 0.0)


def _sample_q1_ellipse_rail(
    rx_in: float,
    ry_in: float,
    d_mid: float,
    n_lut: int = 512,
) -> Tuple[List[float], List[Tuple[float, float]], List[Tuple[float, float]]]:
    """
    Build exact Quadrant-I normal-offset centerline lookup table from inner ellipse (rx_in, ry_in).
    """
    pts: List[Tuple[float, float]] = []
    norms: List[Tuple[float, float]] = []
    for i in range(n_lut + 1):
        ang = 0.5 * math.pi * (1.0 - i / n_lut)  # 12 o'clock (pi/2) -> 3 o'clock (0)
        ca, sa = math.cos(ang), math.sin(ang)
        px, py = rx_in * ca, ry_in * sa
        gx, gy = px / (rx_in * rx_in), py / (ry_in * ry_in)
        gm = math.hypot(gx, gy) or 1.0
        nx, ny = gx / gm, gy / gm
        pts.append((px + d_mid * nx, py + d_mid * ny))
        norms.append((nx, ny))
    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    return cum, pts, norms


def _interp_lut(
    s: float,
    cum: List[float],
    pts: List[Tuple[float, float]],
    norms: List[Tuple[float, float]],
) -> Tuple[Tuple[float, float], Tuple[float, float]]:
    if s <= 0.0:
        return pts[0], norms[0]
    if s >= cum[-1]:
        return pts[-1], norms[-1]
    lo, hi = 0, len(cum) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if cum[mid] <= s:
            lo = mid
        else:
            hi = mid
    span = cum[hi] - cum[lo]
    t = (s - cum[lo]) / span if span > 1e-12 else 0.0
    p = (pts[lo][0] + t * (pts[hi][0] - pts[lo][0]), pts[lo][1] + t * (pts[hi][1] - pts[lo][1]))
    nx = norms[lo][0] + t * (norms[hi][0] - norms[lo][0])
    ny = norms[lo][1] + t * (norms[hi][1] - norms[lo][1])
    nm = math.hypot(nx, ny) or 1.0
    return p, (nx / nm, ny / nm)


def _solve_dual_rail_baguette_quads(
    current_outer_poly: Polygon,
    main_cut: CutType,
    eff_radial_gap: float,
    l_bag: float,
    target_w: float,
    stone_gap: float,
    stone_count_override: int | None,
) -> Tuple[List[List[Tuple[float, float]]], List[Tuple[float, float]], List[Tuple[float, float]], List[Tuple[float, float]], List[Tuple[float, float]], List[Tuple[float, float]], List[Tuple[float, float]]]:
    """
    Exact Dual-Rail Normal-Cut Slicing + 4-Way Mirror Symmetry for tapered baguette halos.

    Guarantees:
    - Exact normal-offset rails: C_mid = C_in + (L_B/2)*N, C_out = C_in + L_B*N
    - Every baguette has IDENTICAL perpendicular length == L_B (zero drift!)
    - Adjacent stone side edges are 100.000% parallel with constant perpendicular gap == g (zero V-gaps!)
    - 12 / 3 / 6 / 9 o'clock fall strictly on exact symmetry seam gaps!
    - Min inner width guard (W_in >= 0.75 mm) adjusts corner radius / n_q cleanly!

    Returns:
        (quads_all, centers_xy, normals_xy, inner_contour, outer_contour, seam_in_pts, seam_out_pts)
    """
    g = max(0.10, min(0.16, float(stone_gap)))
    d_mid = 0.5 * l_bag

    inner_buf = current_outer_poly.buffer(eff_radial_gap, join_style="round", quad_segs=64)
    minx, miny, maxx, maxy = inner_buf.bounds
    hx_in = max(abs(minx), abs(maxx))
    hy_in = max(abs(miny), abs(maxy))

    use_ellipse = main_cut in ("round", "oval")
    r_c_init = min(hx_in, hy_in) * 0.52
    if not use_ellipse:
        # Fit corner radius to 45° diagonal of actual inner buffered contour
        ix45, iy45 = _ray_contour_hit(inner_buf, 45.0, max(hx_in, hy_in) * 3.0)
        d_corner = ((hx_in - ix45) + (hy_in - iy45)) * 0.5
        # For a circular corner arc tangent to top/right walls: d_corner = r_c * (1 - sqrt(2)/2)
        denom = 1.0 - math.sqrt(0.5)
        r_c_est = d_corner / denom if denom > 1e-6 else r_c_init
        r_c_init = max(min(hx_in, hy_in) * 0.25, min(min(hx_in, hy_in) * 0.78, r_c_est))

    def build_q1_stations(n_q: int, r_c_cur: float) -> Tuple[List[Tuple[float, float]], List[Tuple[float, float]], float]:
        if use_ellipse:
            cum, lut_p, lut_n = _sample_q1_ellipse_rail(hx_in, hy_in, d_mid, n_lut=512)
            l_q1 = cum[-1]
            p_list, n_list = [], []
            for k in range(n_q + 1):
                p, n = _interp_lut(l_q1 * (k / n_q), cum, lut_p, lut_n)
                p_list.append(p)
                n_list.append(n)
            return p_list, n_list, l_q1
        _, _, _, l_q1, _, rc_eff = _build_q1_rounded_rect_centerline(hx_in, hy_in, r_c_cur, l_bag)
        p_list, n_list = [], []
        for k in range(n_q + 1):
            p, n = _sample_q1_rounded_rect(l_q1 * (k / n_q), hx_in, hy_in, rc_eff, d_mid)
            p_list.append(p)
            n_list.append(n)
        return p_list, n_list, l_q1

    # Estimate target n_q from centerline perimeter
    _, _, l_mid_q1_est = build_q1_stations(6, r_c_init)
    target_pitch = max(0.85, target_w) + g
    if stone_count_override is not None and stone_count_override > 0:
        n_q = max(3, int(round(stone_count_override / 4.0)))
    else:
        n_q = max(3, int(round((l_mid_q1_est / target_pitch))))

    def slice_q1_quads(p_st: List[Tuple[float, float]], n_st: List[Tuple[float, float]]) -> Tuple[List[List[Tuple[float, float]]], List[Tuple[float, float]], float]:
        quads_q1: List[List[Tuple[float, float]]] = []
        b_list: List[Tuple[float, float]] = []
        min_w_in = 1e9
        for i in range(len(p_st) - 1):
            pi, ni = p_st[i], n_st[i]
            pj, nj = p_st[i + 1], n_st[i + 1]
            # Clockwise unit tangents: T = (Ny, -Nx)
            ti = (ni[1], -ni[0])
            tj = (nj[1], -nj[0])
            # Left & right side lines strictly parallel to station normals, shifted by +/- g/2
            ai = (pi[0] + 0.5 * g * ti[0], pi[1] + 0.5 * g * ti[1])
            bj = (pj[0] - 0.5 * g * tj[0], pj[1] - 0.5 * g * tj[1])
            # Exact angle bisector radial axis
            bx_r = ni[0] + nj[0]
            by_r = ni[1] + nj[1]
            bm = math.hypot(bx_r, by_r) or 1.0
            b_u = (bx_r / bm, by_r / bm)
            u_a = ai[0] * b_u[0] + ai[1] * b_u[1]
            u_b = bj[0] * b_u[0] + bj[1] * b_u[1]
            u_mid = 0.5 * (u_a + u_b)
            u_in = u_mid - 0.5 * l_bag
            u_out = u_mid + 0.5 * l_bag

            d_ni = ni[0] * b_u[0] + ni[1] * b_u[1]
            d_nj = nj[0] * b_u[0] + nj[1] * b_u[1]
            t_in_l = (u_in - u_a) / max(1e-6, d_ni)
            t_out_l = (u_out - u_a) / max(1e-6, d_ni)
            t_in_r = (u_in - u_b) / max(1e-6, d_nj)
            t_out_r = (u_out - u_b) / max(1e-6, d_nj)

            q_in_l = (ai[0] + t_in_l * ni[0], ai[1] + t_in_l * ni[1])
            q_out_l = (ai[0] + t_out_l * ni[0], ai[1] + t_out_l * ni[1])
            q_in_r = (bj[0] + t_in_r * nj[0], bj[1] + t_in_r * nj[1])
            q_out_r = (bj[0] + t_out_r * nj[0], bj[1] + t_out_r * nj[1])

            # Check orientation (positive inner width)
            t_b = (b_u[1], -b_u[0])
            w_in_signed = (q_in_r[0] - q_in_l[0]) * t_b[0] + (q_in_r[1] - q_in_l[1]) * t_b[1]
            min_w_in = min(min_w_in, w_in_signed)
            quads_q1.append([q_in_l, q_in_r, q_out_r, q_out_l])
            b_list.append(b_u)
        return quads_q1, b_list, min_w_in

    # Min inner width guard (W_in >= 0.75 mm): grow corner radius slightly first, then decrement n_q
    r_c_use = r_c_init
    r_c_cap = min(hx_in, hy_in) * 0.65
    p_st, n_st, _ = build_q1_stations(n_q, r_c_use)
    quads_q1, b_q1, min_w_in = slice_q1_quads(p_st, n_st)

    while min_w_in < 0.75 and not use_ellipse and r_c_use < r_c_cap - 0.05:
        r_c_use = min(r_c_cap, r_c_use + 0.18)
        p_st, n_st, _ = build_q1_stations(n_q, r_c_use)
        quads_q1, b_q1, min_w_in = slice_q1_quads(p_st, n_st)

    while min_w_in < 0.75 and n_q > 3:
        n_q -= 1
        p_st, n_st, _ = build_q1_stations(n_q, r_c_use)
        quads_q1, b_q1, min_w_in = slice_q1_quads(p_st, n_st)

    # Exact 4-way mirror symmetry (CW starting right of 12 o'clock: Q1 -> Q4 -> Q3 -> Q2)
    def mx(pt: Tuple[float, float]) -> Tuple[float, float]:
        return (pt[0], -pt[1])

    def my(pt: Tuple[float, float]) -> Tuple[float, float]:
        return (-pt[0], pt[1])

    def mxy(pt: Tuple[float, float]) -> Tuple[float, float]:
        return (-pt[0], -pt[1])

    quads_all: List[List[Tuple[float, float]]] = []
    norms_all: List[Tuple[float, float]] = []

    # Q1 (12 -> 3 o'clock)
    for q, b in zip(quads_q1, b_q1):
        quads_all.append(q)
        norms_all.append(b)
    # Q4 (3 -> 6 o'clock, mirror X, swap L/R)
    for q, b in zip(reversed(quads_q1), reversed(b_q1)):
        quads_all.append([mx(q[1]), mx(q[0]), mx(q[3]), mx(q[2])])
        norms_all.append(mx(b))
    # Q3 (6 -> 9 o'clock, mirror XY)
    for q, b in zip(quads_q1, b_q1):
        quads_all.append([mxy(q[0]), mxy(q[1]), mxy(q[2]), mxy(q[3])])
        norms_all.append(mxy(b))
    # Q2 (9 -> 12 o'clock, mirror Y, swap L/R)
    for q, b in zip(reversed(quads_q1), reversed(b_q1)):
        quads_all.append([my(q[1]), my(q[0]), my(q[3]), my(q[2])])
        norms_all.append(my(b))

    centers_xy: List[Tuple[float, float]] = [
        (0.25 * sum(p[0] for p in q), 0.25 * sum(p[1] for p in q)) for q in quads_all
    ]

    # Exact seam points on inner & outer rails (4-way mirrored, starting at 12 o'clock CW)
    q1_in_seams = [(p[0] - d_mid * n[0], p[1] - d_mid * n[1]) for p, n in zip(p_st, n_st)]
    q1_out_seams = [(p[0] + d_mid * n[0], p[1] + d_mid * n[1]) for p, n in zip(p_st, n_st)]

    def mirror_closed_cw(q1_pts: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
        out = list(q1_pts[:-1])                              # 12 -> just before 3
        out.extend(mx(p) for p in reversed(q1_pts[1:]))      # 3  -> just before 6
        out.extend(mxy(p) for p in q1_pts[:-1])              # 6  -> just before 9
        out.extend(my(p) for p in reversed(q1_pts[1:]))      # 9  -> just before 12
        return out

    seam_in_pts = mirror_closed_cw(q1_in_seams)
    seam_out_pts = mirror_closed_cw(q1_out_seams)

    # Dense exact inner & outer closed contours for halo deck lofting
    n_q_dense = 32
    pd_st, nd_st, _ = build_q1_stations(n_q_dense, r_c_use)
    inner_contour = mirror_closed_cw([(p[0] - d_mid * n[0], p[1] - d_mid * n[1]) for p, n in zip(pd_st, nd_st)])
    outer_contour = mirror_closed_cw([(p[0] + d_mid * n[0], p[1] + d_mid * n[1]) for p, n in zip(pd_st, nd_st)])

    return quads_all, centers_xy, norms_all, inner_contour, outer_contour, seam_in_pts, seam_out_pts


def _main_prong_angles_for_cut(cut: CutType, prong_count: int) -> List[float]:
    if cut == "pear":
        if prong_count <= 4:
            return [90.0, 210.0, 330.0, 270.0]
        if prong_count == 5:
            return [90.0, 155.0, 225.0, 315.0, 25.0]
        return [90.0, 150.0, 215.0, 270.0, 325.0, 30.0]
    if cut == "marquise":
        if prong_count <= 4:
            return [90.0, 270.0, 0.0, 180.0]
        return [90.0, 270.0, 28.0, 152.0, 208.0, 332.0]
    if cut in ("cushion", "emerald", "radiant", "princess"):
        if prong_count >= 8:
            return [0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0]
        return [45.0, 135.0, 225.0, 315.0]
    # round / oval
    if prong_count <= 4:
        return [45.0, 135.0, 225.0, 315.0]
    if prong_count == 6:
        return [0.0, 60.0, 120.0, 180.0, 240.0, 300.0]
    return [0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0]


def _ray_contour_hit(poly: Polygon, deg: float, ray_len: float) -> Tuple[float, float]:
    rad = math.radians(deg)
    ray = LineString([(0.0, 0.0), (ray_len * math.cos(rad), ray_len * math.sin(rad))])
    inter = poly.exterior.intersection(ray)
    if hasattr(inter, "x"):
        return (float(inter.x), float(inter.y))
    geoms = list(getattr(inter, "geoms", []))
    if geoms:
        g0 = geoms[0]
        if hasattr(g0, "x"):
            return (float(g0.x), float(g0.y))
        c = g0.coords[0]
        return (float(c[0]), float(c[1]))
    return (ray_len * 0.25 * math.cos(rad), ray_len * 0.25 * math.sin(rad))


def _setting_label_for_halo(style: str, setting_style: str) -> str:
    base = "梯方" if style == "tapered_baguette" else "圆钻"
    mode_map = {
        "shared_prong": "共爪镶",
        "independent_prong": "独立爪镶",
        "bezel": "圆筒包边镶",
        "petal": "花瓣围镶",
    }
    return f"{base}{mode_map.get(setting_style, '共爪镶')}"


def solve_ring_layout(spec: RingSpec) -> LayoutResult:
    """
    Solve v4 zero-clipping stone layout supporting:
    - 8 gemstone cuts + tapered baguette
    - outward halo tilt (14° / 24°)
    - 3/5/7-stone cluster tops
    - HK half-sizes
    - graduated & multi-row shank pavé
    """
    warnings: List[str] = []
    inner_d = ring_inner_diameter_mm(spec.shank.hk_size)
    inner_r = inner_d * 0.5
    ms = spec.main_stone

    # Enforce gallery_cad_v1_0.md §1 culet-to-finger-bore clearance (>= 0.55 mm PT950 / >= 0.50 mm 18K)
    is_pt = str(spec.metal_id).upper().startswith("PT")
    culet_floor = 0.55 if is_pt else 0.50
    ref_w_main = min(ms.width_x_mm, ms.length_y_mm)
    if ms.cut == "cabochon":
        g_est = max(0.18, min(0.42, ms.depth_mm * 0.08))
        crown_est = max(0.8, ms.depth_mm * 0.78)
        pav_est = max(0.22, ms.depth_mm - crown_est - g_est * 0.5)
    elif ms.cut == "emerald":
        crown_est = max(0.03 * 1.4, min(ms.depth_mm * 0.34, ms.depth_mm * 0.28))
        pav_est = max(0.15, ms.depth_mm - crown_est)
    else:
        g_est = max(0.025, 0.03 * ref_w_main)
        crown_est = max(g_est * 1.2, min(ms.depth_mm * 0.36, (0.165 if ms.cut == "round" else 0.18) * ref_w_main))
        pav_est = max(0.15, ms.depth_mm - crown_est)
    min_elev_safe = round(pav_est + culet_floor + 0.03, 2)
    eff_elev = float(ms.elevation_mm)
    if eff_elev < min_elev_safe:
        warnings.append(f"主石底尖距内圈低于安全红线 {culet_floor:.2f} mm，已自动抬高托高 {eff_elev:.2f} → {min_elev_safe:.2f} mm")
        eff_elev = min_elev_safe
    main_z = inner_r + eff_elev

    # 1. Main stone contour & prong anchors
    main_poly = make_gem_contour_2d(ms.cut, ms.width_x_mm, ms.length_y_mm, n_pts=128)
    main_contour_2d = [(float(x), float(y)) for x, y in list(main_poly.exterior.coords)[:-1]]

    prong_style_label = {
        "claw": "鹰爪",
        "round": "圆爪",
        "v_prong": "V爪",
        "bezel": "包边",
    }.get(ms.prong_style, "鹰爪")

    main_ct = estimate_carat_weight(ms.cut, ms.length_y_mm, ms.width_x_mm, ms.depth_mm, ms.gem_id)
    stones: List[StoneInstance] = [
        StoneInstance(
            stone_id="A",
            group="main",
            gem_id=ms.gem_id,
            cut=ms.cut,
            setting_type=f"{ms.prong_count}{prong_style_label}主石镶" if ms.prong_style != "bezel" else "包边主石镶",
            center=(0.0, 0.0, main_z),
            normal=(0.0, 0.0, 1.0),
            angle_deg=0.0,
            width_mm=ms.width_x_mm,
            length_mm=ms.length_y_mm,
            depth_mm=ms.depth_mm,
            carat=main_ct,
            polygon_2d=main_contour_2d,
        )
    ]

    prong_angles = _main_prong_angles_for_cut(ms.cut, ms.prong_count)
    main_prong_points: List[Tuple[float, float, float]] = []
    ray_len = max(ms.width_x_mm, ms.length_y_mm) * 2.5
    prong_r = ms.prong_diameter_mm * 0.5
    bite_offset = prong_r * 0.58

    for deg in prong_angles:
        ix, iy = _ray_contour_hit(main_poly, deg, ray_len)
        r_cur = math.hypot(ix, iy) or 1.0
        ux, uy = ix / r_cur, iy / r_cur
        main_prong_points.append((ix + ux * bite_offset, iy + uy * bite_offset, main_z))

    # 1b. Multi-stone cluster tops (Three-Stone / Five-Stone / Seven-Stone)
    cluster_heads: List[Dict[str, Any]] = []
    cluster_max_x = ms.width_x_mm * 0.5 + prong_r
    cluster_count = int(ms.cluster_count)
    if cluster_count in (3, 5, 7):
        n_pairs = (cluster_count - 1) // 2
        side_cut: CutType = (
            ms.cluster_side_cut  # type: ignore[assignment]
            if ms.cluster_side_cut in ("round", "cushion", "oval", "emerald", "pear", "radiant", "marquise", "princess", "tapered_baguette", "cabochon")
            else "round"
        )
        side_gem = ms.cluster_side_gem_id or "diamond"
        ratio_base = max(0.32, min(0.95, float(ms.cluster_side_ratio)))
        r_main_arc = main_z

        c_idx = 2
        for side_sign in (+1.0, -1.0):
            prev_phi = 0.0
            prev_w = ms.width_x_mm
            prev_r = r_main_arc
            for k in range(1, n_pairs + 1):
                ratio_k = ratio_base * (0.88 ** (k - 1))
                w_in_bag: float | None = None
                w_out_bag: float | None = None
                if side_cut == "tapered_baguette":
                    # Side tapered baguette: radial span along hoop X, wider edge hugging main stone
                    w_k = max(2.2, round(ms.width_x_mm * ratio_k * 0.78, 2))
                    w_in_bag = max(1.8, round(ms.length_y_mm * ratio_k * 0.88, 2))
                    w_out_bag = max(1.2, round(w_in_bag * 0.64, 2))
                    l_k = round(0.5 * (w_in_bag + w_out_bag), 2)
                    d_k = round(min(w_k, l_k) * 0.62, 2)
                else:
                    w_k = max(1.8, round(ms.width_x_mm * ratio_k, 2))
                    if side_cut in ("round", "princess"):
                        l_k = w_k
                    elif side_cut == "pear":
                        l_k = round(w_k * 1.38, 2)
                    elif side_cut == "marquise":
                        l_k = round(w_k * 1.65, 2)
                    else:
                        l_k = round(max(w_k, ms.length_y_mm * ratio_k), 2)
                    d_k = round(min(w_k, l_k) * 0.62, 2)

                # Three-Stone Arch Envelope (gallery_cad_v1_0.md §2.4):
                # For 3-stone rings, side-stone table drops 0.80–1.50 mm below main table and tilts
                # gently outward 10°–18° along the hoop for a continuous arched silhouette & open cathedral gallery.
                # For 5/7-stone bands, consecutive pairs follow the hoop radius naturally.
                prong_d_k = max(0.62, min(0.86, ms.prong_diameter_mm * (0.80 ** k)))
                gap_k = max(0.42, prong_d_k * 0.62)

                if cluster_count == 3 and k == 1:
                    tilt_deg_k = 15.0 if side_cut == "tapered_baguette" else 16.0
                    tilt_rad_k = math.radians(tilt_deg_k)
                    crown_k = d_k * (0.28 if side_cut in ("tapered_baguette", "emerald") else 0.24)
                    main_table_z_est = main_z + crown_est
                    target_table_drop = 1.05 if side_cut == "tapered_baguette" else 1.12
                    target_side_table_z = main_table_z_est - target_table_drop
                    cz = target_side_table_z - crown_k * math.cos(tilt_rad_k)
                    # Guarantee culet clearance >= culet_floor + 0.35 mm above finger bore
                    pav_k_est = max(0.2, d_k - crown_k)
                    cx_abs = 0.5 * prev_w + gap_k + 0.5 * w_k * math.cos(tilt_rad_k)
                    cx = side_sign * cx_abs
                    r_k = math.hypot(cx_abs, cz)
                    # If culet would approach finger bore on very small sizes, gently lift along normal
                    cul_x = cx_abs - pav_k_est * math.sin(tilt_rad_k)
                    cul_z = cz - pav_k_est * math.cos(tilt_rad_k)
                    cul_r = math.hypot(cul_x, cul_z)
                    if cul_r < inner_r + culet_floor + 0.30:
                        lift = (inner_r + culet_floor + 0.30) - cul_r
                        cz += lift
                        r_k = math.hypot(cx_abs, cz)
                    phi = math.atan2(cx_abs, max(1e-4, cz))
                    nx = side_sign * math.sin(tilt_rad_k)
                    nz = math.cos(tilt_rad_k)
                    deg_ang = side_sign * tilt_deg_k
                else:
                    r_k = max(inner_r + 2.30, r_main_arc - 0.16 * k)
                    chord_needed = 0.5 * (prev_w + w_k) + gap_k
                    d_phi = 2.0 * math.asin(min(0.45, chord_needed / max(1.0, 2.0 * (0.5 * (prev_r + r_k)))))
                    phi = prev_phi + d_phi

                    if phi > math.radians(66.0):
                        warnings.append(f"多石款式第 {k} 对旁石超出戒顶弧度，已自动收敛")
                        break

                    cx = side_sign * r_k * math.sin(phi)
                    cz = r_k * math.cos(phi)
                    nx = side_sign * math.sin(phi)
                    nz = math.cos(phi)
                    deg_ang = math.degrees(side_sign * phi)

                if side_cut == "tapered_baguette" and w_in_bag is not None and w_out_bag is not None:
                    hx_b = w_k * 0.5
                    hy_in = w_in_bag * 0.5
                    hy_out = w_out_bag * 0.5
                    if side_sign > 0:
                        s_contour = [(-hx_b, -hy_in), (hx_b, -hy_out), (hx_b, hy_out), (-hx_b, hy_in)]
                    else:
                        s_contour = [(-hx_b, -hy_out), (hx_b, -hy_in), (hx_b, hy_in), (-hx_b, hy_out)]
                    ct_k = estimate_carat_weight(
                        "tapered_baguette", w_k, l_k, d_k, side_gem,
                        width_inner_mm=w_in_bag, width_outer_mm=w_out_bag,
                    )
                    cos_p = max(0.3, abs(math.cos(math.radians(deg_ang))))
                    poly_proj_k = [(cx + px * cos_p, py) for px, py in s_contour]
                    # Exact outward corner-bisector prong placement covering 17% of girdle (gallery_cad_v1_0.md §2.3)
                    s_prong_local = []
                    n_sc = len(s_contour)
                    for idx_c in range(n_sc):
                        p_prev = s_contour[(idx_c - 1) % n_sc]
                        p_cur = s_contour[idx_c]
                        p_nxt = s_contour[(idx_c + 1) % n_sc]
                        e1x, e1y = p_cur[0] - p_prev[0], p_cur[1] - p_prev[1]
                        e2x, e2y = p_nxt[0] - p_cur[0], p_nxt[1] - p_cur[1]
                        l1 = math.hypot(e1x, e1y) or 1.0
                        l2 = math.hypot(e2x, e2y) or 1.0
                        # Outward normals of CCW polygon edges: (ey, -ex)
                        n1x, n1y = e1y / l1, -e1x / l1
                        n2x, n2y = e2y / l2, -e2x / l2
                        bx, by = n1x + n2x, n1y + n2y
                        bm = math.hypot(bx, by) or 1.0
                        bx, by = bx / bm, by / bm
                        if bx * p_cur[0] + by * p_cur[1] < 0:
                            bx, by = -bx, -by
                        s_prong_local.append((p_cur[0] + bx * prong_d_k * 0.32, p_cur[1] + by * prong_d_k * 0.32))
                    set_type_k = "梯方旁石四爪镶"
                else:
                    ct_k = estimate_carat_weight(side_cut, l_k, w_k, d_k, side_gem)
                    rx_proj = max(0.25, w_k * 0.5 * max(0.3, abs(math.cos(math.radians(deg_ang)))))
                    ry_proj = l_k * 0.5
                    local_poly_k = make_cut_outline_polygon_2d(side_cut, rx_proj, ry_proj, n_pts=32)
                    poly_proj_k = [(cx + px, py) for px, py in local_poly_k]
                    s_poly = make_gem_contour_2d(side_cut, w_k, l_k, n_pts=48)
                    s_contour = [(float(x), float(y)) for x, y in list(s_poly.exterior.coords)[:-1]]
                    s_prong_local = []
                    for p_deg in _main_prong_angles_for_cut(side_cut, 4):
                        ix, iy = _ray_contour_hit(s_poly, p_deg, max(w_k, l_k) * 2.0)
                        rr = math.hypot(ix, iy) or 1.0
                        s_prong_local.append((ix + (ix / rr) * prong_d_k * 0.31, iy + (iy / rr) * prong_d_k * 0.31))
                    set_type_k = "旁石四爪镶"

                sid = f"A{c_idx}"
                stones.append(
                    StoneInstance(
                        stone_id=sid,
                        group="cluster",
                        gem_id=side_gem,
                        cut=side_cut,
                        setting_type=set_type_k,
                        center=(cx, 0.0, cz),
                        normal=(nx, 0.0, nz),
                        angle_deg=deg_ang,
                        width_mm=w_k,
                        length_mm=l_k,
                        depth_mm=d_k,
                        carat=ct_k,
                        width_inner_mm=w_in_bag,
                        width_outer_mm=w_out_bag,
                        polygon_2d=poly_proj_k,
                    )
                )

                cluster_heads.append({
                    "stone_id": sid,
                    "side_sign": side_sign,
                    "pair_index": k,
                    "cut": side_cut,
                    "center": (cx, 0.0, cz),
                    "normal": (nx, 0.0, nz),
                    "phi_signed": side_sign * phi,
                    "angle_deg": deg_ang,
                    "r_center": r_k,
                    "width_mm": w_k,
                    "length_mm": l_k,
                    "depth_mm": d_k,
                    "contour_local": s_contour,
                    "prongs_local": s_prong_local,
                    "prong_diameter_mm": prong_d_k,
                    "prong_style": ms.prong_style,
                })

                cluster_max_x = max(cluster_max_x, abs(cx) + w_k * 0.55 * abs(math.cos(phi)) + d_k * 0.35 * abs(math.sin(phi)))
                prev_phi = phi
                prev_w = w_k
                prev_r = r_k
                c_idx += 1

    # 2. Solve chained Halo layers with OUTWARD TILT & ZERO clipping
    current_outer_poly = main_poly
    halo_layers_out: List[HaloRingGeometry2D] = []
    prev_outer_edge_z = main_z - 0.12

    for h_idx, h in enumerate(spec.halos):
        if not h.enabled:
            continue

        tilt_deg = max(0.0, min(40.0, float(h.tilt_deg)))
        tilt_rad = math.radians(tilt_deg)
        sin_t = math.sin(tilt_rad)
        cos_t = math.cos(tilt_rad)

        if h_idx == 0:
            eff_radial_gap = max(h.radial_gap_mm, prong_r * 1.15 + 0.14)
            eff_z_drop = max(h.z_drop_mm, 0.38 if tilt_deg > 8.0 else 0.50)
        else:
            eff_radial_gap = max(h.radial_gap_mm, 0.32 + 0.22 * sin_t)
            prev_drop = spec.halos[h_idx - 1].z_drop_mm
            eff_z_drop = max(h.z_drop_mm, prev_drop + 0.36)

        if h.style == "tapered_baguette":
            rad_span_half = h.baguette_length_mm * 0.5
        else:
            rad_span_half = h.stone_diameter_mm * 0.5

        z_girdle = main_z - eff_z_drop
        # Ensure tilted inner edge doesn't poke into previous outer edge or main stone girdle
        if h_idx == 0:
            max_allowed_z = main_z - 0.16 - rad_span_half * sin_t
            if z_girdle > max_allowed_z:
                z_girdle = max_allowed_z
        else:
            max_allowed_z = prev_outer_edge_z - 0.10 - rad_span_half * sin_t
            if z_girdle > max_allowed_z:
                z_girdle = max_allowed_z

        prev_outer_edge_z = z_girdle - rad_span_half * sin_t
        group_name = f"halo_{h_idx + 1}"
        set_label = _setting_label_for_halo(h.style, h.setting_style)

        if h.style == "tapered_baguette":
            l_bag_exact = float(h.baguette_length_mm)
            (
                placed_quads,
                centers_xy,
                normals_xy,
                inner_contour,
                outer_contour,
                seam_in_pts,
                seam_out_pts,
            ) = _solve_dual_rail_baguette_quads(
                current_outer_poly=current_outer_poly,
                main_cut=ms.cut,
                eff_radial_gap=eff_radial_gap,
                l_bag=l_bag_exact,
                target_w=h.baguette_target_width_mm,
                stone_gap=h.stone_gap_mm if h.stone_gap_mm <= 0.16 else 0.12,
                stone_count_override=h.stone_count_override,
            )

            inner_poly = Polygon(inner_contour)
            outer_poly = Polygon(outer_contour)
            if not inner_poly.is_valid:
                inner_poly = inner_poly.buffer(0)
            if not outer_poly.is_valid:
                outer_poly = outer_poly.buffer(0)

            n_stones = len(placed_quads)
            bag_depth = max(0.80, min(1.36, h.baguette_target_width_mm * 0.78))
            stone_normals: List[Tuple[float, float, float]] = []
            stone_centers_3d: List[Tuple[float, float, float]] = []

            for k in range(n_stones):
                quad = placed_quads[k]  # [q_in_L, q_in_R, q_out_R, q_out_L]
                cx, cy = centers_xy[k]
                urx, ury = normals_xy[k]

                w_in = math.hypot(quad[1][0] - quad[0][0], quad[1][1] - quad[0][1])
                w_out = math.hypot(quad[2][0] - quad[3][0], quad[2][1] - quad[3][1])
                w_mid = 0.5 * (w_in + w_out)

                # Outward tilted normal
                norm = (urx * sin_t, ury * sin_t, cos_t)
                stone_normals.append(norm)
                stone_centers_3d.append((cx, cy, z_girdle))

                angle_deg = math.degrees(math.atan2(ury, urx))
                ct = estimate_carat_weight(
                    "tapered_baguette",
                    l_bag_exact,
                    w_mid,
                    bag_depth,
                    h.gem_id,
                    width_inner_mm=w_in,
                    width_outer_mm=w_out,
                )
                stones.append(
                    StoneInstance(
                        stone_id=f"{h.label_prefix}{k + 1}",
                        group=group_name,
                        gem_id=h.gem_id,
                        cut="tapered_baguette",
                        setting_type=set_label,
                        center=(cx, cy, z_girdle),
                        normal=norm,
                        angle_deg=angle_deg,
                        width_mm=round(w_mid, 4),
                        length_mm=round(l_bag_exact, 4),
                        depth_mm=round(bag_depth, 2),
                        carat=ct,
                        width_inner_mm=round(w_in, 4),
                        width_outer_mm=round(w_out, 4),
                        polygon_2d=quad,
                    )
                )

            # Shared corner beads anchored cleanly on exact inner & outer rail seam points
            bead_dia = max(0.36, min(0.46, h.prong_diameter_mm))
            r_b = bead_dia * 0.5
            prong_pts: List[Tuple[float, float, float]] = []

            for p_in_s, p_out_s in zip(seam_in_pts, seam_out_pts):
                sdx, sdy = p_out_s[0] - p_in_s[0], p_out_s[1] - p_in_s[1]
                smag = math.hypot(sdx, sdy) or l_bag_exact
                usx, usy = sdx / smag, sdy / smag

                # Outer shared bead hugging the exact outer rail seam
                obx = p_out_s[0] + usx * (r_b * 0.28)
                oby = p_out_s[1] + usy * (r_b * 0.28)
                obz = z_girdle - (smag * 0.5) * sin_t
                prong_pts.append((obx, oby, obz))

                # Inner shared bead hugging the exact inner rail seam (skip if colliding with main prong)
                ibx = p_in_s[0] - usx * (r_b * 0.24)
                iby = p_in_s[1] - usy * (r_b * 0.24)
                ibz = z_girdle + (smag * 0.5) * sin_t
                too_close = any(
                    math.hypot(ibx - mp[0], iby - mp[1]) < (prong_r + r_b + 0.18)
                    for mp in main_prong_points
                )
                if not too_close:
                    prong_pts.append((ibx, iby, ibz))

            prong_pts = _merge_nearby_points_2d(prong_pts, merge_dist=bead_dia * 0.72)

            halo_layers_out.append(
                HaloRingGeometry2D(
                    layer_index=h_idx,
                    label_prefix=h.label_prefix,
                    inner_contour=inner_contour,
                    outer_contour=outer_contour,
                    z_girdle=z_girdle,
                    deck_thickness_mm=max(1.15, h.deck_thickness_mm),
                    prong_points=prong_pts,
                    prong_diameter_mm=round(bead_dia, 2),
                    tilt_deg=tilt_deg,
                    setting_style=h.setting_style,
                    edge_style=h.edge_style,
                    style=h.style,
                    stone_normals=stone_normals,
                    stone_centers_3d=stone_centers_3d,
                )
            )
            current_outer_poly = outer_poly

        else:
            # Round melee halo with TRUE CHORD-DISTANCE COLLISION GUARD + OUTWARD TILT
            d = h.stone_diameter_mm
            r = d * 0.5
            center_offset = eff_radial_gap + r
            center_poly = current_outer_poly.buffer(center_offset, join_style="round", quad_segs=48)
            perim = center_poly.exterior.length

            min_allowed_gap = max(0.11, h.stone_gap_mm * 0.72)
            pitch = d + max(0.14, h.stone_gap_mm)
            auto_n = max(8, int(math.floor(perim / (4.0 * pitch))) * 4)

            if h.stone_count_override is not None and h.stone_count_override > 0:
                n_stones = max(6, int(h.stone_count_override))
            else:
                n_stones = auto_n

            centers: List[Tuple[float, float]] = []
            while n_stones >= 6:
                cand = _resample_ring_cw_from_top(center_poly, n_stones)
                min_chord = min(
                    math.hypot(cand[(k + 1) % n_stones][0] - cand[k][0], cand[(k + 1) % n_stones][1] - cand[k][1])
                    for k in range(n_stones)
                )
                if min_chord >= d + min_allowed_gap:
                    centers = cand
                    break
                n_stones -= (2 if h.stone_count_override else 4)
            if not centers:
                centers = _resample_ring_cw_from_top(center_poly, 8)
                n_stones = 8

            round_depth = round(d * 0.612, 2)
            actual_min_gap = min(
                math.hypot(centers[(k + 1) % n_stones][0] - centers[k][0], centers[(k + 1) % n_stones][1] - centers[k][1]) - d
                for k in range(n_stones)
            )
            if actual_min_gap < 0.09:
                warnings.append(f"围镶层 {h.label_prefix} 转角间距偏紧 ({actual_min_gap:.2f} mm)")

            bead_dia = max(0.36, min(0.46, 2.0 * ((d + max(0.14, actual_min_gap)) / math.sqrt(3.0) - r + 0.06 * d)))
            r_b = bead_dia * 0.5
            stone_normals = []
            stone_centers_3d = []

            for k in range(n_stones):
                cx, cy = centers[k]
                c_prev = centers[(k - 1) % n_stones]
                c_next = centers[(k + 1) % n_stones]
                tx, ty = c_next[0] - c_prev[0], c_next[1] - c_prev[1]
                tmag = math.hypot(tx, ty) or 1.0
                # Outward normal perpendicular to halo tangent
                urx, ury = -ty / tmag, tx / tmag
                if urx * cx + ury * cy < 0:
                    urx, ury = -urx, -ury
                norm = (urx * sin_t, ury * sin_t, cos_t)
                stone_normals.append(norm)
                stone_centers_3d.append((cx, cy, z_girdle))

                angle_deg = math.degrees(math.atan2(c_next[1] - cy, c_next[0] - cx))
                ct = estimate_carat_weight("round", d, d, round_depth, h.gem_id)
                stones.append(
                    StoneInstance(
                        stone_id=f"{h.label_prefix}{k + 1}",
                        group=group_name,
                        gem_id=h.gem_id,
                        cut="round",
                        setting_type=set_label,
                        center=(cx, cy, z_girdle),
                        normal=norm,
                        angle_deg=angle_deg,
                        width_mm=d,
                        length_mm=d,
                        depth_mm=round_depth,
                        carat=ct,
                        polygon_2d=_circle_poly_2d(cx, cy, r, n=20),
                    )
                )

            # Exact JewelCraft circle-circle tangent shared beads (Z follows tilt plane!)
            prong_pts = []
            overlap = r_b * 0.18
            target_dist = r + r_b - overlap

            for k in range(n_stones):
                c0 = centers[k]
                c1 = centers[(k + 1) % n_stones]
                dx, dy = c1[0] - c0[0], c1[1] - c0[1]
                chord = math.hypot(dx, dy)
                if chord < 1e-6:
                    continue
                mx, my = 0.5 * (c0[0] + c1[0]), 0.5 * (c0[1] + c1[1])
                px, py = -dy / chord, dx / chord
                if px * mx + py * my < 0:
                    px, py = -px, -py

                half_chord = chord * 0.5
                perp_off = math.sqrt(max(0.0, target_dist * target_dist - half_chord * half_chord))

                obx, oby = mx + px * perp_off, my + py * perp_off
                obz = z_girdle - perp_off * sin_t
                prong_pts.append((obx, oby, obz))

                ibx, iby = mx - px * perp_off, my - py * perp_off
                ibz = z_girdle + perp_off * sin_t
                clears_inner = current_outer_poly.distance(Point(ibx, iby)) >= (r_b + 0.04)
                clears_main_prongs = all(
                    math.hypot(ibx - mp[0], iby - mp[1]) >= (prong_r + r_b + 0.16)
                    for mp in main_prong_points
                )
                if clears_inner and clears_main_prongs:
                    prong_pts.append((ibx, iby, ibz))

            prong_pts = _merge_nearby_points_2d(prong_pts, merge_dist=bead_dia * 0.72)

            in_b = center_poly.buffer(-r, join_style="round", quad_segs=48)
            out_b = center_poly.buffer(+r, join_style="round", quad_segs=48)
            halo_layers_out.append(
                HaloRingGeometry2D(
                    layer_index=h_idx,
                    label_prefix=h.label_prefix,
                    inner_contour=[(float(x), float(y)) for x, y in list(in_b.exterior.coords)[:-1]],
                    outer_contour=[(float(x), float(y)) for x, y in list(out_b.exterior.coords)[:-1]],
                    z_girdle=z_girdle,
                    deck_thickness_mm=max(1.12, h.deck_thickness_mm),
                    prong_points=prong_pts,
                    prong_diameter_mm=round(bead_dia, 2),
                    tilt_deg=tilt_deg,
                    setting_style=h.setting_style,
                    edge_style=h.edge_style,
                    style=h.style,
                    stone_normals=stone_normals,
                    stone_centers_3d=stone_centers_3d,
                )
            )
            current_outer_poly = out_b

    minx, miny, maxx, maxy = current_outer_poly.bounds
    halo_max_x = max(abs(minx), abs(maxx), cluster_max_x)
    halo_max_y = max(abs(miny), abs(maxy))

    # 3. Solve Graduated & Multi-Row Shank Pavé with 3D Halo/Cluster Clearance
    sh = spec.shank
    shank_prong_points: List[Tuple[float, float, float, float]] = []

    if sh.side_stone_count_per_side > 0:
        n_side = int(sh.side_stone_count_per_side)
        d_start = max(0.85, float(sh.side_stone_diameter_mm))
        d_end = max(0.75, float(sh.side_end_diameter_mm if sh.side_end_diameter_mm > 0 else d_start))
        n_rows = max(1, min(3, int(sh.side_rows)))
        row_gap_y = max(0.24, sh.side_stone_gap_mm + 0.08)

        # Compute max diameter for safe shoulder width
        d_max = max(d_start, d_end)
        is_mq_alt = sh.side_pattern == "marquise_round"
        max_y_extent = (d_max * 1.42 if is_mq_alt else d_max) * n_rows + row_gap_y * (n_rows - 1)
        eff_shoulder_w = max(sh.shoulder_width_mm, max_y_extent + 0.68)
        eff_shoulder_t = max(sh.shoulder_thickness_mm, 1.98)

        row_offsets_y: List[float]
        if n_rows == 1:
            row_offsets_y = [0.0]
        elif n_rows == 2:
            step_y = d_max + row_gap_y
            row_offsets_y = [-0.5 * step_y, +0.5 * step_y]
        else:
            step_y = d_max + row_gap_y
            row_offsets_y = [-step_y, 0.0, +step_y]

        # Clear halo/cluster outer X or underside Z (strictly outside any cluster side-stone gallery & azure hole!)
        halo_outer_x_clear = halo_max_x + (0.68 if halo_layers_out else 0.62) + d_start * 0.5
        halo_bot_z = (
            min(hl.z_girdle - hl.deck_thickness_mm - 0.35 * math.sin(math.radians(hl.tilt_deg)) for hl in halo_layers_out)
            if halo_layers_out
            else (main_z - spec.basket.gallery_drop_mm)
        )
        min_cluster_phi = 0.0
        if cluster_heads:
            for ch in cluster_heads:
                phi_c = abs(float(ch["phi_signed"]))
                w_c = float(ch["width_mm"])
                r_c = float(ch["r_center"])
                # Clear side stone outer edge + outer gallery rib + leading shank bead
                edge_ang = math.atan2(w_c * 0.52 + 0.72 + d_start * 0.55, max(1.0, r_c - 1.5))
                min_cluster_phi = max(min_cluster_phi, phi_c + edge_ang)

        crown_0 = d_start * 0.165
        phi_start = max(math.radians(18.0), min_cluster_phi)
        start_deg = max(18, int(math.ceil(math.degrees(min_cluster_phi))))
        for deg_probe in range(start_deg, 92):
            phi_p = math.radians(deg_probe)
            blend_p = 0.5 * (1.0 - math.cos(phi_p))
            loc_t = eff_shoulder_t * (1.0 - blend_p) + sh.bottom_thickness_mm * blend_p
            r_g = inner_r + loc_t - (crown_0 + 0.06)
            sx_p = r_g * math.sin(phi_p)
            sz_p = r_g * math.cos(phi_p)
            if cluster_heads:
                if phi_p >= min_cluster_phi and sx_p >= halo_outer_x_clear - 0.20:
                    phi_start = phi_p
                    break
            elif sx_p >= halo_outer_x_clear or sz_p <= (halo_bot_z - d_start * 0.5 - 0.35):
                phi_start = phi_p
                break

        set_type_shank = {
            "cylinder_shared": "戒臂圆筒共爪镶",
            "bead": "戒臂法式起钉镶",
            "pave_shared": "戒臂微镶共爪",
            "channel": "戒臂轨道槽镶",
        }.get(sh.side_setting_style, "戒臂微镶共爪")

        stone_num = 1
        for side_sign, group_label in [(+1.0, "shank_right"), (-1.0, "shank_left")]:
            for row_idx, y_off in enumerate(row_offsets_y):
                placed_info: List[Tuple[float, float, float, float]] = []  # (phi, r_g, d_i, crown_i)
                cur_phi = phi_start
                for i in range(n_side):
                    t_grad = i / max(1, n_side - 1)
                    d_i = d_start * (1.0 - t_grad) + d_end * t_grad
                    if is_mq_alt and (i % 2 == 1):
                        cut_i: CutType = "marquise"
                        w_i = round(d_i * 0.78, 2)
                        l_i = round(d_i * 1.38, 2)
                    else:
                        cut_i = "round"
                        w_i = round(d_i, 2)
                        l_i = round(d_i, 2)

                    r_i = w_i * 0.5
                    depth_i = round(min(w_i, l_i) * 0.612, 2)
                    crown_i = min(w_i, l_i) * 0.165

                    if i > 0:
                        prev_phi, prev_rg, prev_w, _ = placed_info[-1]
                        pitch_i = 0.5 * (prev_w + w_i) + max(0.16, sh.side_stone_gap_mm)
                        cur_phi = prev_phi + pitch_i / max(1.0, prev_rg)

                    if cur_phi > math.radians(118.0):
                        if row_idx == 0 and side_sign > 0:
                            warnings.append(f"戒臂单侧 {n_side} 颗超出佩戴弧度，已调整至 {i} 颗")
                        break

                    blend = 0.5 * (1.0 - math.cos(cur_phi))
                    local_thick = eff_shoulder_t * (1.0 - blend) + sh.bottom_thickness_mm * blend
                    r_girdle = inner_r + local_thick - (crown_i + 0.06)

                    sx = side_sign * r_girdle * math.sin(cur_phi)
                    sz = r_girdle * math.cos(cur_phi)
                    nx = side_sign * math.sin(cur_phi)
                    nz = math.cos(cur_phi)

                    ct_s = estimate_carat_weight(cut_i, l_i, w_i, depth_i, sh.side_stone_gem_id)
                    rx_proj = max(0.18, r_i * abs(math.cos(cur_phi)))
                    poly_proj = [
                        (sx + rx_proj * math.cos(2 * math.pi * j / 16), y_off + l_i * 0.5 * math.sin(2 * math.pi * j / 16))
                        for j in range(16)
                    ]
                    stones.append(
                        StoneInstance(
                            stone_id=f"S{stone_num}",
                            group=group_label,
                            gem_id=sh.side_stone_gem_id,
                            cut=cut_i,
                            setting_type=set_type_shank,
                            center=(sx, y_off, sz),
                            normal=(nx, 0.0, nz),
                            angle_deg=math.degrees(side_sign * cur_phi),
                            width_mm=w_i,
                            length_mm=l_i,
                            depth_mm=depth_i,
                            carat=ct_s,
                            polygon_2d=poly_proj,
                        )
                    )
                    placed_info.append((cur_phi, r_girdle, w_i, crown_i))
                    stone_num += 1

                # Shared shank beads (skip top beads on channel setting)
                if placed_info and sh.side_setting_style != "channel":
                    bead_specs: List[Tuple[float, float, float, float]] = []
                    p0, r0, w0, c0 = placed_info[0]
                    bead_specs.append((p0 - (0.5 * w0 + 0.09) / r0, r0, w0, c0))
                    for idx in range(len(placed_info) - 1):
                        pa, ra, wa, ca = placed_info[idx]
                        pb, rb, wb, cb = placed_info[idx + 1]
                        bead_specs.append((0.5 * (pa + pb), 0.5 * (ra + rb), 0.5 * (wa + wb), 0.5 * (ca + cb)))
                    pl, rl, wl, cl = placed_info[-1]
                    bead_specs.append((pl + (0.5 * wl + 0.09) / rl, rl, wl, cl))

                    for b_phi, b_rg, b_w, b_crown in bead_specs:
                        pitch_b = b_w + max(0.16, sh.side_stone_gap_mm)
                        bead_dia_b = max(0.36, min(0.45, 2.0 * (pitch_b / math.sqrt(3.0) - b_w * 0.5 + 0.05 * b_w)))
                        r_bs = bead_dia_b * 0.5
                        target_s = b_w * 0.5 + r_bs - (0.16 * r_bs)
                        y_bead = math.sqrt(max(0.04, target_s * target_s - (pitch_b * 0.5) ** 2))
                        r_bseat = b_rg + b_crown * 0.25
                        for y_s in (+1.0, -1.0):
                            shank_prong_points.append((
                                side_sign * r_bseat * math.sin(b_phi),
                                y_off + y_s * y_bead,
                                r_bseat * math.cos(b_phi),
                                side_sign * b_phi,
                            ))

        if sh.shoulder_width_mm < eff_shoulder_w - 0.01:
            warnings.append(f"戒臂肩宽已自动保护至 {eff_shoulder_w:.2f} mm 以保留护边")

    # Craftsmanship minimum thickness checks
    min_w = spec.casting.min_wall_warning_mm
    if sh.bottom_thickness_mm < 1.25:
        warnings.append(f"戒底厚 {sh.bottom_thickness_mm:.2f} mm 偏薄（建议 ≥ 1.35 mm）")
    if sh.bottom_width_mm < 1.55:
        warnings.append(f"戒臂底宽 {sh.bottom_width_mm:.2f} mm 偏细（建议 ≥ 1.65 mm）")
    if ms.prong_diameter_mm < min_w:
        warnings.append(f"主石爪径 {ms.prong_diameter_mm:.2f} mm 偏细（建议 ≥ {min_w:.2f} mm）")

    # Engineering Manual v1.0 Ch. 6.2 brittle gem sharp-corner protection advisory
    _brittle_gems = {
        "emerald", "aquamarine", "tanzanite",
        "topaz_imperial", "topaz_london_blue",
        "opal_white", "opal_black", "zircon_blue",
    }
    _sharp_cuts = {"emerald", "princess", "pear", "marquise"}
    if ms.gem_id in _brittle_gems and ms.cut in _sharp_cuts and ms.prong_style not in ("v_prong", "bezel"):
        warnings.append("脆性彩宝搭配尖角切工，建议改用 V 形虎口爪或包镶护角防崩裂（规范 Ch. 6.2）")

    # Engineering Manual v1.0 Ch. 5.1 wide-band ergonomic sizing compensation advisory
    if sh.bottom_width_mm > 8.0:
        warnings.append(f"超宽戒臂 ({sh.bottom_width_mm:.1f} mm) 佩戴偏紧，建议手寸加大 1.0–1.5 号并采用舒适内弧（规范 Ch. 5.1）")
    elif sh.bottom_width_mm > 5.0:
        warnings.append(f"宽版戒臂 ({sh.bottom_width_mm:.1f} mm) 佩戴偏紧，建议手寸加大 0.5–1.0 号并采用舒适内弧（规范 Ch. 5.1）")
    elif sh.bottom_width_mm > 3.0:
        warnings.append(f"中宽戒臂 ({sh.bottom_width_mm:.1f} mm) 建议手寸加大 0.25–0.5 号并搭配舒适内弧 Comfort Fit（规范 Ch. 5.1）")

    total_ct = round(sum(s.carat for s in stones), 3)

    return LayoutResult(
        spec=spec,
        inner_radius_mm=inner_r,
        main_girdle_z_mm=main_z,
        main_contour_2d=main_contour_2d,
        main_prong_points=main_prong_points,
        halo_layers=halo_layers_out,
        stones=stones,
        shank_prong_points=shank_prong_points,
        total_stone_count=len(stones),
        total_carat=total_ct,
        halo_max_x_mm=round(halo_max_x, 2),
        halo_max_y_mm=round(halo_max_y, 2),
        warnings=warnings,
        cluster_heads=cluster_heads,
    )
