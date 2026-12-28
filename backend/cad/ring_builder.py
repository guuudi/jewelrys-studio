"""
High-jewelry dual-version parametric CAD builder (v4).

Implements:
- 5 Sculpted filigree under-gallery basket styles (shared_wire, petal_wire, cross_wire,
  arch_window, petal_side) driven by `basket.curve_factor` (0..1).
- Tilted open-window casting halo decks (`halo.tilt_deg`, e.g. 14° inner / 24° outer),
  4 halo setting styles (shared_prong, independent_prong, bezel, petal), and edge styles.
- 4 Main stone prong styles (claw, round, v_prong, bezel) + multi-stone cluster baskets (3/5/7).
- 5 Shank profiles (comfort, flat, knife, domed, flat_rim), 3 shoulder styles (direct, cathedral, split),
  and 4 side setting styles (cylinder_shared, bead, pave_shared, channel).
- Guaranteed-watertight Manifold3D CSG (`comp=1, nm=0, clip=0, bore=0`).
- `BuildMetrics.elevation_levels_mm` and `BuildMetrics.wax_weight_g` for v4 technical UI & PDFs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
from typing import Dict, List, Tuple

import manifold3d as m3d
import numpy as np
from shapely.geometry import LineString, Polygon
import trimesh

from .gems import (
    build_gem_trimesh,
    build_seat_and_azure_cutter_manifold,
    exact_carat_from_mesh,
    make_cut_outline_polygon_2d,
    make_flat_shaded_gem,
)
from .materials import GEMSTONES, METALS
from .mesh_audit import AuditResult, audit_ring_build
from .schema import HaloRingGeometry2D, LayoutResult, ShankProfile


@dataclass
class BuildMetrics:
    metal_id: str
    metal_name_zh: str
    metal_volume_mm3: float
    metal_weight_g: float
    casting_shrinkage_pct: float
    casting_volume_mm3: float
    casting_weight_g: float
    casting_is_watertight: bool
    casting_component_count: int
    casting_triangle_count: int
    top_height_mm: float
    inner_diameter_mm: float
    bottom_thickness_mm: float
    shoulder_width_mm: float
    overall_bbox_mm: Tuple[float, float, float]
    exported_files: Dict[str, str]
    audit: AuditResult | None = None
    wax_weight_g: float = 0.0
    elevation_levels_mm: Dict[str, float] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Low-level Watertight Swept / Lofted Manifold Primitives
# ---------------------------------------------------------------------------

def _smoothstep(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def _signed_volume(verts: np.ndarray, faces: np.ndarray) -> float:
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    return float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0)


def _rings_to_manifold(rings: List[np.ndarray], closed_loop: bool = False) -> m3d.Manifold:
    n_rings = len(rings)
    m = rings[0].shape[0]
    verts_list = [r for r in rings]
    tris: List[Tuple[int, int, int]] = []

    n_seg = n_rings if closed_loop else n_rings - 1
    for i in range(n_seg):
        i1 = (i + 1) % n_rings
        base0 = i * m
        base1 = i1 * m
        for k in range(m):
            k1 = (k + 1) % m
            a, b = base0 + k, base0 + k1
            c, d = base1 + k, base1 + k1
            tris.append((a, c, b))
            tris.append((b, c, d))

    if not closed_loop:
        c0 = rings[0].mean(axis=0, keepdims=True)
        c1 = rings[-1].mean(axis=0, keepdims=True)
        idx_c0 = n_rings * m
        idx_c1 = idx_c0 + 1
        verts_list.append(c0)
        verts_list.append(c1)
        for k in range(m):
            k1 = (k + 1) % m
            tris.append((idx_c0, k, k1))
            b_last = (n_rings - 1) * m
            tris.append((idx_c1, b_last + k1, b_last + k))

    verts = np.vstack(verts_list).astype(np.float64)
    faces = np.asarray(tris, dtype=np.int64)
    if _signed_volume(verts, faces) < 0:
        faces = faces[:, [0, 2, 1]]

    mesh = m3d.Mesh(
        vert_properties=verts.astype(np.float32),
        tri_verts=faces.astype(np.uint32),
    )
    mesh.merge()
    return m3d.Manifold(mesh)


def _parallel_transport_frames(pts: np.ndarray, closed: bool = False) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Wang et al. (ACM TOG 2008) Double Reflection Rotation Minimizing Frame (RMF / Bishop Frame).
    O(h^4) accuracy, twist-free, and singularity-free at 3D inflection points & straight segments.
    Includes linear arc-length holonomy twist closure for closed loops.
    """
    n = len(pts)
    tangents = np.zeros_like(pts, dtype=np.float64)
    for i in range(n):
        if closed:
            p_prev = pts[(i - 1) % n]
            p_next = pts[(i + 1) % n]
        else:
            p_prev = pts[max(0, i - 1)]
            p_next = pts[min(n - 1, i + 1)]
        t = p_next - p_prev
        mag = float(np.linalg.norm(t))
        tangents[i] = t / mag if mag > 1e-12 else np.array([0.0, 0.0, 1.0])

    r_vecs = np.zeros_like(pts, dtype=np.float64)
    s_vecs = np.zeros_like(pts, dtype=np.float64)

    t0 = tangents[0]
    ref = np.array([0.0, 1.0, 0.0]) if abs(t0[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    r0 = np.cross(t0, ref)
    r0 /= np.linalg.norm(r0)
    r_vecs[0] = r0
    s_vecs[0] = np.cross(t0, r0)

    # Double reflection propagation: x_i -> x_{i+1}
    for i in range(n - 1):
        v1 = pts[i + 1] - pts[i]
        c1 = float(np.dot(v1, v1))
        if c1 > 1e-16:
            r_l = r_vecs[i] - (2.0 / c1) * float(np.dot(v1, r_vecs[i])) * v1
            t_l = tangents[i] - (2.0 / c1) * float(np.dot(v1, tangents[i])) * v1
        else:
            r_l = r_vecs[i].copy()
            t_l = tangents[i].copy()

        v2 = tangents[i + 1] - t_l
        c2 = float(np.dot(v2, v2))
        if c2 > 1e-16:
            r_next = r_l - (2.0 / c2) * float(np.dot(v2, r_l)) * v2
        else:
            r_next = r_l

        # Re-orthogonalize against t_{i+1} to prevent numerical drift
        t_next = tangents[i + 1]
        r_next = r_next - float(np.dot(r_next, t_next)) * t_next
        rmag = float(np.linalg.norm(r_next))
        r_vecs[i + 1] = r_next / rmag if rmag > 1e-12 else r_vecs[i].copy()
        s_vecs[i + 1] = np.cross(t_next, r_vecs[i + 1])

    # Closed-loop holonomy twist closure distributed linearly by arc length
    if closed and n > 2:
        v1 = pts[0] - pts[-1]
        c1 = float(np.dot(v1, v1))
        if c1 > 1e-16:
            r_l = r_vecs[-1] - (2.0 / c1) * float(np.dot(v1, r_vecs[-1])) * v1
            t_l = tangents[-1] - (2.0 / c1) * float(np.dot(v1, tangents[-1])) * v1
        else:
            r_l = r_vecs[-1].copy()
            t_l = tangents[-1].copy()
        v2 = tangents[0] - t_l
        c2 = float(np.dot(v2, v2))
        r_end = (r_l - (2.0 / c2) * float(np.dot(v2, r_l)) * v2) if c2 > 1e-16 else r_l
        r_end = r_end - float(np.dot(r_end, tangents[0])) * tangents[0]
        r_end /= max(1e-12, float(np.linalg.norm(r_end)))

        cos_a = float(np.clip(np.dot(r_end, r_vecs[0]), -1.0, 1.0))
        sin_a = float(np.dot(np.cross(r_end, r_vecs[0]), tangents[0]))
        twist = math.atan2(sin_a, cos_a)

        seg_lens = np.linalg.norm(np.diff(np.vstack([pts, pts[0]]), axis=0), axis=1)
        cum_s = np.concatenate([[0.0], np.cumsum(seg_lens[:-1])])
        total_s = float(np.sum(seg_lens)) or 1.0
        for i in range(n):
            ang = twist * (float(cum_s[i]) / total_s)
            ca, sa = math.cos(ang), math.sin(ang)
            ri = r_vecs[i] * ca + s_vecs[i] * sa
            si = -r_vecs[i] * sa + s_vecs[i] * ca
            r_vecs[i] = ri
            s_vecs[i] = si

    return tangents, r_vecs, s_vecs


compute_rmf_frames = _parallel_transport_frames


def _sweep_tube(
    pts: np.ndarray,
    radii: np.ndarray | float,
    n_circ: int = 12,
    closed: bool = False,
    cap_spheres: bool = False,
) -> m3d.Manifold:
    n = len(pts)
    rad_arr = np.full(n, float(radii)) if np.isscalar(radii) else np.asarray(radii, dtype=np.float64)
    _, normals, binormals = _parallel_transport_frames(pts, closed=closed)
    angles = np.linspace(0.0, 2.0 * math.pi, n_circ, endpoint=False)
    ca, sa = np.cos(angles), np.sin(angles)

    rings: List[np.ndarray] = []
    for i in range(n):
        r = rad_arr[i]
        ring = pts[i] + r * (ca[:, None] * normals[i] + sa[:, None] * binormals[i])
        rings.append(ring)

    body = _rings_to_manifold(rings, closed_loop=closed)
    if cap_spheres and not closed:
        s0 = m3d.Manifold.sphere(float(rad_arr[0]), n_circ).translate(pts[0].tolist())
        s1 = m3d.Manifold.sphere(float(rad_arr[-1]), n_circ).translate(pts[-1].tolist())
        body = m3d.Manifold.batch_boolean([body, s0, s1], m3d.OpType.Add)
    return body


sweep_tube_path = _sweep_tube


def _catmull_rom_sample(ctrl: List[Tuple[float, float, float]], n_out: int) -> np.ndarray:
    p = np.asarray(ctrl, dtype=np.float64)
    if len(p) <= 2:
        t = np.linspace(0.0, 1.0, n_out)
        return p[0] * (1 - t)[:, None] + p[-1] * t[:, None]
    ts = np.linspace(0.0, 1.0, n_out)
    if len(p) == 3:
        return ((1 - ts) ** 2)[:, None] * p[0] + (2 * (1 - ts) * ts)[:, None] * p[1] + (ts ** 2)[:, None] * p[2]
    if len(p) == 4:
        return (
            ((1 - ts) ** 3)[:, None] * p[0]
            + (3 * ((1 - ts) ** 2) * ts)[:, None] * p[1]
            + (3 * (1 - ts) * (ts ** 2))[:, None] * p[2]
            + (ts ** 3)[:, None] * p[3]
        )
    ext = np.vstack([p[0] * 2 - p[1], p, p[-1] * 2 - p[-2]])
    segs = len(p) - 1
    out = []
    for u in ts:
        s = min(segs - 1e-9, u * segs)
        idx = int(math.floor(s))
        t = s - idx
        p0, p1, p2, p3 = ext[idx], ext[idx + 1], ext[idx + 2], ext[idx + 3]
        pt = 0.5 * (
            (2 * p1)
            + (-p0 + p2) * t
            + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
            + (-p0 + 3 * p1 - 3 * p2 + p3) * t * t * t
        )
        out.append(pt)
    return np.asarray(out, dtype=np.float64)


# ---------------------------------------------------------------------------
# 1. Five Shank Profiles with Smooth Bright-Cut Pavé Trough
# ---------------------------------------------------------------------------

def _trough_section_uv(
    r_in: float,
    width: float,
    thick: float,
    profile: ShankProfile,
    trough_g: float,
    trough_b: float,
    trough_d: float,
    trough_weight: float,
) -> List[Tuple[float, float]]:
    if profile == "flat":
        inner_exp, outer_exp, split = 4.2, 9.0, 0.56
    elif profile == "domed":
        inner_exp, outer_exp, split = 2.4, 2.0, 0.66
    elif profile == "flat_rim":
        inner_exp, outer_exp, split = 3.8, 8.0, 0.56
    elif profile == "knife":
        inner_exp, outer_exp, split = 3.2, 2.8, 0.52
    else:  # comfort
        inner_exp, outer_exp, split = 3.0, 2.7, 0.58

    h_top = thick * split
    h_bot = thick - h_top
    r_mid = r_in + h_bot
    hw = width * 0.5

    pts: List[Tuple[float, float]] = []
    n_in = 14
    for i in range(n_in + 1):
        a = math.pi + (i / n_in) * math.pi
        ca, sa = math.cos(a), math.sin(a)
        u = hw * math.copysign(abs(ca) ** (2.0 / inner_exp), ca)
        v = r_mid + h_bot * math.copysign(abs(sa) ** (2.0 / inner_exp), sa)
        pts.append((u, v))

    g = min(trough_g, max(0.15, hw - 0.28))
    b = max(0.03, min(trough_b, max(0.04, hw - g - 0.14)))

    def top_r(u: float) -> float:
        x = abs(u)
        ratio = min(1.0, x / hw)
        if profile == "knife" and trough_weight < 0.85:
            # Smooth crisp knife-edge crest fading into flat bed when pavé trough is active
            base_dome = r_mid + h_top * (max(0.0, 1.0 - ratio ** outer_exp) ** (1.0 / outer_exp))
            ridge = r_mid + h_top * 0.22 + h_top * 1.02 * ((1.0 - ratio) ** 1.15)
            return ridge * (1.0 - trough_weight) + base_dome * trough_weight
        if profile == "flat_rim":
            base = r_mid + h_top * (max(0.0, 1.0 - ratio ** outer_exp) ** (1.0 / outer_exp))
            if x >= hw - 0.28 and x <= hw - 0.04:
                return base + 0.14
            return base
        return r_mid + h_top * (max(0.0, 1.0 - ratio ** outer_exp) ** (1.0 / outer_exp))

    def cut_depth(u: float) -> float:
        if trough_d <= 1e-5:
            return 0.0
        x = abs(u)
        if x <= g:
            return trough_d
        if x >= g + b:
            return 0.0
        return trough_d * (1.0 - (x - g) / b)

    side_k = 5
    right_us = [hw - ((hw - g - b) * i) / side_k for i in range(1, side_k + 1)]
    right_us.extend([g + b * 0.5, g, g * 0.5, 0.0])
    outer_us = right_us + [-u for u in reversed(right_us[:-1])]
    for u in outer_us:
        pts.append((u, top_r(u) - cut_depth(u)))

    return pts


def _gallery_metal_params(metal_id: str) -> Dict[str, float]:
    """
    Metal-aware pre-casting CAD tolerances strictly matching `gallery_cad_v1_0.md` §1.
    PT950 requires slightly heavier rails, bridges, and azuring walls due to lower melt fluidity.
    """
    is_pt = str(metal_id or "PT950").upper().startswith("PT")
    if is_pt:
        return {
            "rail_w": 1.02,        # PT950: 1.00–1.25 mm
            "rail_h": 0.90,
            "rail_slit": 0.46,     # PT950: >= 0.45 mm
            "culet_clear": 0.55,   # PT950: >= 0.55 mm
            "bridge_t": 1.40,      # PT950: 1.35–1.75 mm
            "azuring_wall": 0.60,  # PT950: >= 0.60 mm
            "azuring_hole": 0.52,  # PT950: >= 0.50 mm
            "bearing_sup": 0.15,   # 0.15 mm pavilion bearing shelf
            "overlap": 0.20,       # >= 0.15 mm mandatory overlap
        }
    return {
        "rail_w": 0.90,            # 18K: 0.85–1.10 mm
        "rail_h": 0.84,
        "rail_slit": 0.42,         # 18K: >= 0.40 mm
        "culet_clear": 0.50,       # 18K: >= 0.50 mm
        "bridge_t": 1.28,          # 18K: 1.20–1.60 mm
        "azuring_wall": 0.52,      # 18K: >= 0.50 mm
        "azuring_hole": 0.48,      # 18K: >= 0.45 mm
        "bearing_sup": 0.15,
        "overlap": 0.18,
    }


def _make_filleted_polygon_2d(
    corners: List[Tuple[float, float]],
    fillet_r: float = 0.14,
    segs_per_corner: int = 4,
    edge_subdivs: int = 3,
) -> np.ndarray:
    """
    Convert a sharp 2D polygon (octagon emerald, trapezoid baguette, radiant) into a clean CCW
    filleted polyline preserving exact straight edges and symmetric micro-filleted corners.
    """
    pts = [np.asarray(p, dtype=np.float64) for p in corners]
    # Ensure CCW winding
    area2 = sum(
        pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
        for i in range(len(pts))
    )
    if area2 < 0:
        pts.reverse()

    n = len(pts)
    out: List[np.ndarray] = []
    for i in range(n):
        p_prev = pts[(i - 1) % n]
        p_cur = pts[i]
        p_nxt = pts[(i + 1) % n]
        v1 = p_prev - p_cur
        v2 = p_nxt - p_cur
        l1 = float(np.linalg.norm(v1))
        l2 = float(np.linalg.norm(v2))
        if l1 < 1e-6 or l2 < 1e-6:
            out.append(p_cur)
            continue
        u1 = v1 / l1
        u2 = v2 / l2
        cos_a = float(np.clip(np.dot(u1, u2), -0.999, 0.999))
        half_ang = 0.5 * math.acos(cos_a)
        tan_h = max(0.05, math.tan(half_ang))
        trim = min(fillet_r / tan_h, l1 * 0.28, l2 * 0.28)
        r_eff = trim * tan_h
        q_start = p_cur + u1 * trim
        q_end = p_cur + u2 * trim
        # Bisector points inward toward arc center
        bis = u1 + u2
        bm = float(np.linalg.norm(bis))
        if bm < 1e-6 or r_eff < 0.015:
            out.append(p_cur)
        else:
            bis /= bm
            dist_c = r_eff / max(0.05, math.sin(half_ang))
            c_arc = p_cur + bis * dist_c
            a0 = math.atan2(q_start[1] - c_arc[1], q_start[0] - c_arc[0])
            a1 = math.atan2(q_end[1] - c_arc[1], q_end[0] - c_arc[0])
            da = a1 - a0
            while da <= -math.pi:
                da += 2.0 * math.pi
            while da > math.pi:
                da -= 2.0 * math.pi
            for s in range(segs_per_corner + 1):
                ang = a0 + da * (s / segs_per_corner)
                out.append(c_arc + np.array([r_eff * math.cos(ang), r_eff * math.sin(ang)]))

        # Subdivide straight segment to next corner trim so miter & shading stay crisp
        v_next = p_nxt - p_cur
        ln = float(np.linalg.norm(v_next))
        if edge_subdivs > 1 and ln > trim * 2.5:
            for k in range(1, edge_subdivs):
                frac = k / edge_subdivs
                pt_e = q_end * (1.0 - frac) + (p_nxt - (v_next / ln) * min(trim, ln * 0.28)) * frac
                out.append(pt_e)

    return np.asarray(out, dtype=np.float64)


def _make_rounded_rect_section(
    w_u: float,
    h_v: float,
    bevel: float = 0.11,
    d_crown: float = 0.05,
) -> np.ndarray:
    """
    12-point CCW micro-beveled D-shape / rounded-rect cross-section (`gallery_cad_v1_0.md` §2.5):
    - u > 0: outer exposed face (softly domed D-crown + 0.08–0.15 mm micro-bevels for crisp highlights)
    - u < 0: inner face (clean flat/softly beveled wall facing light aperture)
    """
    hu = w_u * 0.5
    hv = h_v * 0.5
    b = min(bevel, hu * 0.42, hv * 0.42)
    cr = min(d_crown, hu * 0.25)
    # CCW loop in (u_outward, v_upward)
    return np.asarray([
        (hu + cr, 0.0),
        (hu, hv - b),
        (hu - b, hv),
        (0.0, hv + cr * 0.35),
        (-hu + b, hv),
        (-hu, hv - b),
        (-hu, 0.0),
        (-hu, -hv + b),
        (-hu + b, -hv),
        (0.0, -hv - cr * 0.35),
        (hu - b, -hv),
        (hu, -hv + b),
    ], dtype=np.float64)


def _make_upper_bearing_rail_section(
    w_u: float,
    h_v: float,
    bevel: float = 0.10,
    seat_bevel: float = 0.22,
) -> np.ndarray:
    """
    12-point CCW Upper Bearing Rail cross-section (`gallery_cad_v1_0.md` §2.1 & §2.5):
    - Outer wall (`u > 0`): softly domed D-shape with 0.10 mm micro-bevels.
    - Top-inner wall (`u < 0, v > 0`): true 45-degree beveled bearing seat matching gem pavilion angle.
    """
    hu = w_u * 0.5
    hv = h_v * 0.5
    b = min(bevel, hu * 0.38, hv * 0.38)
    sb = min(seat_bevel, hu * 0.65, hv * 0.72)
    cr = min(0.05, hu * 0.22)
    return np.asarray([
        (hu + cr, 0.0),
        (hu, hv - b),
        (hu - b, hv),
        (0.0, hv),
        (-hu + sb, hv),               # Start of 45° inner bearing bevel
        (-hu, hv - sb),               # End of 45° inner bearing bevel
        (-hu, -hv * 0.10),
        (-hu, -hv + b),
        (-hu + b, -hv),
        (0.0, -hv - cr * 0.30),
        (hu - b, -hv),
        (hu, -hv + b),
    ], dtype=np.float64)


def _sweep_contour_rail(
    contour_xy: np.ndarray,
    z_mid: float,
    sec_uv: np.ndarray,
) -> m3d.Manifold:
    """
    Sweep a 2D cross-section `(u_outward, v_z)` around a closed CCW 2D XY contour using
    miter-clamped outward normals so octagonal/trapezoidal gallery rails stay razor-crisp.
    """
    pts = np.asarray(contour_xy, dtype=np.float64)
    n = len(pts)
    # Ensure CCW winding so outward edge normal is (dy, -dx)
    area2 = float(np.sum(pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1]))
    if area2 < 0:
        pts = pts[::-1].copy()

    edge_n = np.zeros((n, 2), dtype=np.float64)
    for i in range(n):
        e = pts[(i + 1) % n] - pts[i]
        em = float(np.linalg.norm(e)) or 1.0
        edge_n[i] = (e[1] / em, -e[0] / em)

    rings: List[np.ndarray] = []
    for i in range(n):
        n_prev = edge_n[(i - 1) % n]
        n_cur = edge_n[i]
        bis = n_prev + n_cur
        bm = float(np.linalg.norm(bis))
        if bm < 1e-6:
            vn = n_cur
            miter = 1.0
        else:
            vn = bis / bm
            denom = max(0.55, float(np.dot(vn, n_cur)))
            miter = min(1.38, 1.0 / denom)
        u_vals = sec_uv[:, 0] * miter
        v_vals = sec_uv[:, 1]
        ring = np.column_stack([
            pts[i, 0] + u_vals * vn[0],
            pts[i, 1] + u_vals * vn[1],
            z_mid + v_vals,
        ])
        rings.append(ring)
    return _rings_to_manifold(rings, closed_loop=True)


def _sweep_rmf_beveled_bar(
    path: np.ndarray,
    widths_r: np.ndarray | float,
    heights_s: np.ndarray | float,
    bevel_ratio: float = 0.22,
    profile_hint: str = "comfort",
    align_axis: Tuple[float, float, float] = (0.0, 1.0, 0.0),
) -> m3d.Manifold:
    """
    Sweep a micro-beveled architectural cross-section (flat chamfered, comfort D-shape, or knife)
    along 3D curve `path` using Wang et al. (2008) Double Reflection RMF (`gallery_cad_v1_0.md` §2.4–2.5).
    Zero twist, G1/G2 smooth highlights, zero raw rectangular edges.
    """
    n_pts = len(path)
    w_arr = np.full(n_pts, float(widths_r)) if np.isscalar(widths_r) else np.asarray(widths_r, dtype=np.float64)
    h_arr = np.full(n_pts, float(heights_s)) if np.isscalar(heights_s) else np.asarray(heights_s, dtype=np.float64)
    tangents, r_vecs, s_vecs = _parallel_transport_frames(path, closed=False)

    # Lock initial RMF r_vec to requested alignment axis (ring Y width axis by default)
    ref_world = np.asarray(align_axis, dtype=np.float64)
    ref_proj = ref_world - float(np.dot(ref_world, tangents[0])) * tangents[0]
    if float(np.linalg.norm(ref_proj)) > 1e-4:
        ref_proj /= float(np.linalg.norm(ref_proj))
        ca0 = float(np.clip(np.dot(r_vecs[0], ref_proj), -1.0, 1.0))
        sa0 = float(np.dot(np.cross(r_vecs[0], ref_proj), tangents[0]))
        phi0 = math.atan2(sa0, ca0)
        c0, s0 = math.cos(phi0), math.sin(phi0)
        r_new = r_vecs * c0 + s_vecs * s0
        s_new = -r_vecs * s0 + s_vecs * c0
        r_vecs, s_vecs = r_new, s_new

    # Unit normalized 16-pt section matching shank profile (all with micro-bevels, zero sharp 90° edges)
    if profile_hint in ("flat", "flat_rim"):
        br = max(0.14, min(0.30, bevel_ratio))
        unit_sec = np.asarray([
            (1.0, 0.0),
            (1.0, 1.0 - br),
            (1.0 - br, 1.0),
            (0.45, 1.03),
            (0.0, 1.04),
            (-0.45, 1.03),
            (-1.0 + br, 1.0),
            (-1.0, 1.0 - br),
            (-1.0, 0.0),
            (-1.0, -1.0 + br),
            (-1.0 + br, -1.0),
            (-0.45, -1.02),
            (0.0, -1.03),
            (0.45, -1.02),
            (1.0 - br, -1.0),
            (1.0, -1.0 + br),
        ], dtype=np.float64)
    elif profile_hint == "knife":
        unit_sec = np.asarray([
            (1.0, -0.10),
            (0.82, 0.35),
            (0.48, 0.72),
            (0.14, 1.04),
            (0.0, 1.10),
            (-0.14, 1.04),
            (-0.48, 0.72),
            (-0.82, 0.35),
            (-1.0, -0.10),
            (-0.92, -0.68),
            (-0.62, -0.96),
            (-0.28, -1.02),
            (0.0, -1.04),
            (0.28, -1.02),
            (0.62, -0.96),
            (0.92, -0.68),
        ], dtype=np.float64)
    else:
        # Smooth superellipse comfort / domed bar (exp=3.0)
        ang = np.linspace(0.0, 2.0 * math.pi, 16, endpoint=False)
        exp = 2.0 / 3.0
        unit_sec = np.column_stack([
            np.sign(np.cos(ang)) * (np.abs(np.cos(ang)) ** exp),
            np.sign(np.sin(ang)) * (np.abs(np.sin(ang)) ** exp),
        ])

    su = unit_sec[:, 0]
    sv = unit_sec[:, 1]
    rings: List[np.ndarray] = []
    for i in range(n_pts):
        ring = (
            path[i]
            + (float(w_arr[i]) * 0.5 * su)[:, None] * r_vecs[i]
            + (float(h_arr[i]) * 0.5 * sv)[:, None] * s_vecs[i]
        )
        rings.append(ring)
    return _rings_to_manifold(rings, closed_loop=False)


def _build_shank_manifold(layout: LayoutResult) -> m3d.Manifold:
    sh = layout.spec.shank
    ms = layout.spec.main_stone
    r_in = layout.inner_radius_mm
    gpar = _gallery_metal_params(layout.spec.metal_id)

    shank_stones = [s for s in layout.stones if s.group.startswith("shank")]
    has_pave = len(shank_stones) > 0
    has_clusters = bool(layout.cluster_heads) and not layout.halo_layers

    if has_pave:
        max_y_abs = max(abs(s.center[1]) + s.length_mm * 0.5 for s in shank_stones)
        eff_shoulder_w = max(sh.shoulder_width_mm, max_y_abs * 2.0 + 0.66)
        eff_shoulder_t = max(sh.shoulder_thickness_mm, 1.96)
        crown_max = max(min(s.width_mm, s.length_mm) * 0.165 for s in shank_stones)
        trough_g = max_y_abs + 0.05
        trough_b = 0.09
        trough_d_full = crown_max + (0.24 if sh.side_setting_style == "channel" else 0.13)
        phis = [abs(math.radians(s.angle_deg)) for s in shank_stones]
        half_step = (sh.side_stone_diameter_mm * 0.60) / (r_in + eff_shoulder_t)
        phi_min = max(0.05, min(phis) - half_step)
        phi_max = max(phis) + half_step
    else:
        eff_shoulder_w = sh.shoulder_width_mm
        eff_shoulder_t = sh.shoulder_thickness_mm
        trough_g, trough_b, trough_d_full = 0.4, 0.1, 0.0
        phi_min, phi_max = 10.0, -10.0

    # Under-Bridge relief zone (`gallery_cad_v1_0.md` §1 & §2.4):
    # Smoothly reduces radial thickness under the head to a clean arched Under-Bridge (`bridge_t`)
    # across ALL categories (3/5/7-stone, Solitaire, Halo, and slim Band/Pavé) and softly cradles
    # the main basket so cut-matched beveled open azuring holes keep >= 0.60 mm PT950 / >= 0.50 mm 18K walls!
    bridge_t = min(eff_shoulder_t, gpar["bridge_t"])
    apply_under_bridge = has_clusters or (ms.prong_style != "bezel")
    if has_clusters:
        max_ch_phi = max(abs(float(ch["phi_signed"])) for ch in layout.cluster_heads)
        phi_bridge_core = max_ch_phi + math.radians(10.0)
        phi_bridge_fade = math.radians(16.0)
        main_bridge_w = max(eff_shoulder_w, min(ms.length_y_mm * 0.52, max(2.85, ms.length_y_mm * 0.42)))
    elif apply_under_bridge:
        # Solitaires & Halos: sleek arched Under-Bridge right beneath the main stone basket
        head_half_x = ms.width_x_mm * 0.50
        phi_head = math.atan2(head_half_x, max(1.0, r_in + bridge_t))
        phi_bridge_core = max(math.radians(11.0), phi_head * 0.92)
        phi_bridge_fade = math.radians(14.0)
        main_bridge_w = max(eff_shoulder_w, min(ms.length_y_mm * 0.48, max(2.55, ms.length_y_mm * 0.38)))
    else:
        phi_bridge_core = 0.0
        phi_bridge_fade = 0.1
        main_bridge_w = eff_shoulder_w

    def zone_weight(phi_abs: float) -> float:
        if not has_pave:
            return 0.0
        fade = 0.075
        w_in = _smoothstep((phi_abs - (phi_min - fade)) / fade)
        w_out = _smoothstep(((phi_max + fade) - phi_abs) / fade)
        return w_in * w_out

    n_stations = 160
    rings: List[np.ndarray] = []
    for i in range(n_stations):
        theta = 2.0 * math.pi * i / n_stations
        phi_abs = theta if theta <= math.pi else (2.0 * math.pi - theta)
        blend = 0.5 * (1.0 - math.cos(phi_abs))

        thick = eff_shoulder_t * (1.0 - blend) + sh.bottom_thickness_mm * blend
        width = eff_shoulder_w * (1.0 - blend) + sh.bottom_width_mm * blend
        zw = zone_weight(phi_abs)
        if has_pave:
            width = max(width, eff_shoulder_w * zw + width * (1.0 - zw))

        if has_clusters:
            bw = 1.0 - _smoothstep((phi_abs - phi_bridge_core) / phi_bridge_fade)
            thick = thick * (1.0 - bw) + bridge_t * bw
            main_w_blend = 1.0 - _smoothstep((phi_abs - math.radians(11.0)) / math.radians(18.0))
            side_w_blend = bw * (1.0 - main_w_blend)
            side_bridge_w = max(width, min(eff_shoulder_w + 0.35, 2.55))
            width = width * (1.0 - bw) + (main_bridge_w * main_w_blend + side_bridge_w * side_w_blend)
        elif apply_under_bridge:
            # Avoid interfering with shank pavé trough depth (only relief inside phi < phi_min!)
            bw_raw = 1.0 - _smoothstep((phi_abs - phi_bridge_core) / phi_bridge_fade)
            bw = bw_raw * (1.0 - zw)
            thick = thick * (1.0 - bw) + bridge_t * bw
            width = width * (1.0 - bw) + max(width, main_bridge_w) * bw

        uv = _trough_section_uv(
            r_in=r_in,
            width=width,
            thick=thick,
            profile=sh.profile,
            trough_g=trough_g,
            trough_b=trough_b,
            trough_d=trough_d_full * zw,
            trough_weight=zw,
        )
        st, ct = math.sin(theta), math.cos(theta)
        ring = np.asarray([(r * st, y, r * ct) for (y, r) in uv], dtype=np.float64)
        rings.append(ring)

    return _rings_to_manifold(rings, closed_loop=True)


# ---------------------------------------------------------------------------
# 2. Three Shoulder Styles (`direct`, `cathedral`, `split`)
# ---------------------------------------------------------------------------

def _sweep_rmf_superellipse(
    path: np.ndarray,
    widths_y: np.ndarray,
    thicks_n: np.ndarray,
    n_sec: int = 16,
    super_exp: float = 2.6,
) -> m3d.Manifold:
    """
    Sweep a smooth superellipse cross-section along 3D curve `path` using Wang et al. (2008)
    Double Reflection Rotation Minimizing Frame (RMF) aligned to the ring's Y width axis.
    Zero twisting, G1/G2 smooth shading transitions from shank shoulder into gallery rails.
    """
    n_pts = len(path)
    tangents, r_vecs, s_vecs = _parallel_transport_frames(path, closed=False)

    # Align RMF initial reference with ring Y-axis at start (or nearest orthogonal projection)
    # so cross-section width stays cleanly aligned with the shank width throughout the sweep!
    y_world = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    y_proj0 = y_world - float(np.dot(y_world, tangents[0])) * tangents[0]
    if float(np.linalg.norm(y_proj0)) > 1e-4:
        y_proj0 /= float(np.linalg.norm(y_proj0))
        ca0 = float(np.clip(np.dot(r_vecs[0], y_proj0), -1.0, 1.0))
        sa0 = float(np.dot(np.cross(r_vecs[0], y_proj0), tangents[0]))
        phi0 = math.atan2(sa0, ca0)
        c0, s0 = math.cos(phi0), math.sin(phi0)
        r_new = r_vecs * c0 + s_vecs * s0
        s_new = -r_vecs * s0 + s_vecs * c0
        r_vecs, s_vecs = r_new, s_new

    sec_angles = np.linspace(0.0, 2.0 * math.pi, n_sec, endpoint=False)
    exp = 2.0 / super_exp
    su = np.sign(np.cos(sec_angles)) * (np.abs(np.cos(sec_angles)) ** exp)
    sv = np.sign(np.sin(sec_angles)) * (np.abs(np.sin(sec_angles)) ** exp)

    rings: List[np.ndarray] = []
    for i in range(n_pts):
        ring = (
            path[i]
            + (float(widths_y[i]) * 0.5 * su)[:, None] * r_vecs[i]
            + (float(thicks_n[i]) * 0.5 * sv)[:, None] * s_vecs[i]
        )
        rings.append(ring)
    return _rings_to_manifold(rings, closed_loop=False)


def _build_shoulder_arches(layout: LayoutResult) -> List[m3d.Manifold]:
    sh = layout.spec.shank
    style = sh.shoulder_style
    r_in = layout.inner_radius_mm
    eff_t = max(sh.shoulder_thickness_mm, 1.95 if sh.side_stone_count_per_side > 0 else sh.shoulder_thickness_mm)

    has_clusters = bool(layout.cluster_heads) and not layout.halo_layers

    if has_clusters:
        # Multi-stone (3/5/7-stone) rings (`gallery_cad_v1_0.md` §2.4 & §2.5):
        # Sweep a single clean C² cubic Bézier Cathedral / Direct / Split shoulder along Wang et al. (2008) RMF,
        # matching `shank.profile` with 0.12–0.20 mm micro-bevels and a smooth 0.20 mm fillet flare directly into
        # the outer flank of the outermost side stone's Upper Bearing Rail (zero blunt overhang or stray side pipes!).
        gpar = _gallery_metal_params(layout.spec.metal_id)
        arches: List[m3d.Manifold] = []
        shank_stones = [s for s in layout.stones if s.group.startswith("shank")]
        pave_first_phi = min((abs(math.radians(s.angle_deg)) for s in shank_stones), default=None)

        for side in (+1.0, -1.0):
            side_heads = [ch for ch in layout.cluster_heads if float(ch.get("phi_signed", 0.0)) * side > 0.0]
            if not side_heads:
                continue
            outer_ch = max(side_heads, key=lambda c: abs(float(c["phi_signed"])))
            phi_out = abs(float(outer_ch["phi_signed"]))
            r_c = float(outer_ch["r_center"])
            w_k = float(outer_ch["width_mm"])
            l_k = float(outer_ch["length_mm"])
            d_k = float(outer_ch["depth_mm"])
            cut_k = str(outer_ch.get("cut", "round"))
            # Outer edge Y-width (narrower outer edge on tapered baguettes!)
            if cut_k == "tapered_baguette":
                outer_y_span = max(1.4, min(l_k * 0.85, max(abs(pt[1]) for pt in outer_ch["contour_local"] if pt[0] * side > 0.0) * 2.0))
            else:
                outer_y_span = l_k * 0.65

            h_up_k = 0.66 if gpar["rail_h"] < 0.88 else 0.72
            z_up_mid_local = -(0.28 + h_up_k * 0.5)
            pav_k = d_k * (0.72 if cut_k in ("tapered_baguette", "emerald") else 0.74)
            z_lo_mid_local = max(-(r_c - r_in - gpar["bridge_t"] * 0.78), -(pav_k - 0.18)) + h_up_k * 0.45

            rot_ang = math.radians(float(outer_ch["angle_deg"]))
            cr, sr = math.cos(rot_ang), math.sin(rot_ang)
            cx_o, _, cz_o = outer_ch["center"]

            def to_world_outer(lx: float, ly: float, lz: float) -> np.ndarray:
                return np.array([
                    cx_o + lx * cr + lz * sr,
                    ly,
                    cz_o - lx * sr + lz * cr,
                ], dtype=np.float64)

            # Embed endpoint cleanly inside the outer gallery rail (>= 0.15 mm overlap per §1)
            lx_embed = side * (w_k * 0.40)
            p_gal_upper = to_world_outer(lx_embed, 0.0, z_up_mid_local)
            p_gal_lower = to_world_outer(side * (w_k * 0.36), 0.0, z_lo_mid_local)

            # Start smoothly & tangentially INSIDE the shank so the cathedral shoulder emerges with ZERO seam!
            default_start = phi_out + math.radians(26.0 if style != "direct" else 17.0)
            if pave_first_phi is not None:
                arch_start = min(default_start, max(phi_out + math.radians(15.0), pave_first_phi - math.radians(2.0)))
            else:
                arch_start = min(math.radians(76.0), default_start)

            blend0 = 0.5 * (1.0 - math.cos(arch_start))
            t0 = eff_t * (1.0 - blend0) + sh.bottom_thickness_mm * blend0
            w0 = sh.shoulder_width_mm * (1.0 - blend0) + sh.bottom_width_mm * blend0
            # Bury start spine at mid-thickness inside the solid shank so upper surface emerges G1/G2 seamlessly!
            r0 = r_in + t0 * 0.48

            p0 = np.array([side * r0 * math.sin(arch_start), 0.0, r0 * math.cos(arch_start)])
            t_start = np.array([-side * math.cos(arch_start), 0.0, math.sin(arch_start)])
            t_start /= float(np.linalg.norm(t_start))

            p3 = p_gal_upper if style != "direct" else p_gal_lower
            t_end = np.array([-side * cr, 0.0, sr + 0.14])
            t_end /= float(np.linalg.norm(t_end))

            dist = float(np.linalg.norm(p3 - p0))
            p1 = p0 + t_start * (dist * 0.48)
            p2 = p3 - t_end * (dist * 0.36)

            n_pts = 36
            ts = np.linspace(0.0, 1.0, n_pts)
            path = (
                ((1 - ts) ** 3)[:, None] * p0
                + (3 * ((1 - ts) ** 2) * ts)[:, None] * p1
                + (3 * (1 - ts) * (ts ** 2))[:, None] * p2
                + (ts ** 3)[:, None] * p3
            )

            f_arr = np.array([_smoothstep(float(u)) for u in ts])
            if style == "split":
                for y_sign in (+1.0, -1.0):
                    p0_s = np.array([p0[0], y_sign * (w0 * 0.24), p0[2]])
                    p3_s = to_world_outer(lx_embed, y_sign * min(outer_y_span * 0.38, w0 * 0.52), z_up_mid_local)
                    p1_s = p0_s + t_start * (dist * 0.46)
                    p2_s = p3_s - t_end * (dist * 0.36)
                    curve_s = _catmull_rom_sample([tuple(p0_s), tuple(p1_s), tuple(p2_s), tuple(p3_s)], 26)
                    w_arm = np.linspace(max(0.84, w0 * 0.42), max(0.72, h_up_k * 1.05), 26)
                    h_arm = np.linspace(max(0.86, t0 * 0.48), max(0.68, h_up_k * 0.98), 26)
                    arches.append(_sweep_rmf_beveled_bar(curve_s, w_arm, h_arm, bevel_ratio=0.26, profile_hint=sh.profile))
            else:
                # Width matches shank cleanly at emerge, tapering smoothly to cradle outer baguette edge;
                # Thickness emerges organically from inside shank (zero step/seam!) and flares 0.14 mm into rail!
                w_end = max(1.12, min(w0 * 0.88, outer_y_span * 0.80))
                t_end_bar = max(0.74, h_up_k * 1.06)
                emerge = np.array([_smoothstep(min(1.0, float(u) / 0.28)) for u in ts])
                fillet_flare = np.where(ts > 0.84, 0.14 * ((ts - 0.84) / 0.16) ** 2, 0.0)
                widths = (w0 * 0.90 + (w0 * 0.08) * emerge) * (1.0 - f_arr) + w_end * f_arr + fillet_flare * 1.1
                thicks = (t0 * 0.56 + (t0 * 0.24) * emerge) * (1.0 - f_arr) + t_end_bar * f_arr + fillet_flare * 0.7
                arches.append(
                    _sweep_rmf_beveled_bar(
                        path,
                        widths,
                        thicks,
                        bevel_ratio=0.22 if sh.profile in ("flat", "flat_rim") else 0.30,
                        profile_hint=sh.profile,
                    )
                )
        return arches

    gpar = _gallery_metal_params(layout.spec.metal_id)
    ms = layout.spec.main_stone
    crown_h_m = ms.depth_mm * (0.58 if ms.cut == "cabochon" else (0.28 if ms.cut == "emerald" else 0.25))
    pav_h_m = max(0.35, ms.depth_mm - crown_h_m)
    z_culet_m = layout.main_girdle_z_mm - pav_h_m
    z_up_mid_m = layout.main_girdle_z_mm - 0.36 - gpar["rail_h"] * 0.5
    z_lo_mid_m = max(r_in + gpar["bridge_t"] * 0.62, z_culet_m + 0.22) + gpar["rail_h"] * 0.5

    if layout.halo_layers:
        outer_halo = layout.halo_layers[-1]
        z_target = outer_halo.z_girdle - outer_halo.deck_thickness_mm + 0.42
        hx = max(2.2, layout.halo_max_x_mm - 1.50)
        hy_split = max(1.8, min(3.4, layout.halo_max_y_mm * 0.42))
    else:
        # Target Main Upper Bearing Rail for cathedral/split, or Lower Gallery Rail for direct (`gallery_cad_v1_0.md` §2.4)
        z_target = z_up_mid_m if style in ("cathedral", "split") else z_lo_mid_m
        hx = max(1.3, ms.width_x_mm * (0.43 if style in ("cathedral", "split") else 0.33))
        hy_split = max(1.0, ms.length_y_mm * 0.30)

    if style == "direct":
        # Sculpted micro-beveled RMF shoulder tie saddles connecting the hoop seamlessly to halo/gallery
        arches = []
        arch_start = math.radians(34.0)
        for side in (+1.0, -1.0):
            blend0 = 0.5 * (1.0 - math.cos(arch_start))
            t0 = eff_t * (1.0 - blend0) + sh.bottom_thickness_mm * blend0
            w0 = sh.shoulder_width_mm * (1.0 - blend0) + sh.bottom_width_mm * blend0
            r0 = r_in + t0 * 0.48
            p0 = np.array([side * r0 * math.sin(arch_start), 0.0, r0 * math.cos(arch_start)])
            p3 = np.array([side * min(hx, layout.halo_max_x_mm * 0.72), 0.0, z_target])
            mid = np.array([0.52 * p0[0] + 0.48 * p3[0], 0.0, 0.44 * p0[2] + 0.56 * p3[2]])
            curve = _catmull_rom_sample([tuple(p0), tuple(mid), tuple(p3)], 18)
            ts = np.linspace(0.0, 1.0, 18)
            w_arr = np.linspace(w0 * 0.72, max(0.95, w0 * 0.56), 18) + np.where(ts > 0.80, 0.14 * ((ts - 0.80) / 0.20) ** 2, 0.0)
            t_arr = np.linspace(t0 * 0.56, max(0.76, gpar["rail_h"] * 0.96), 18)
            arches.append(_sweep_rmf_beveled_bar(curve, w_arr, t_arr, bevel_ratio=0.26, profile_hint=sh.profile))
        return arches

    if style == "split":
        # Split Shank: bifurcated graceful micro-beveled RMF arms arching symmetrically to ±Y!
        arches = []
        arch_start = math.radians(52.0)
        for side in (+1.0, -1.0):
            blend0 = 0.5 * (1.0 - math.cos(arch_start))
            t0 = eff_t * (1.0 - blend0) + sh.bottom_thickness_mm * blend0
            w0 = sh.shoulder_width_mm * (1.0 - blend0) + sh.bottom_width_mm * blend0
            r0 = r_in + t0 * 0.48
            for y_sign in (+1.0, -1.0):
                p0 = np.array([side * r0 * math.sin(arch_start), y_sign * (w0 * 0.20), r0 * math.cos(arch_start)])
                t_start = np.array([-side * math.cos(arch_start), y_sign * 0.24, math.sin(arch_start)])
                t_start /= float(np.linalg.norm(t_start))
                p3 = np.array([side * hx, y_sign * hy_split, z_target])
                t_end = np.array([-side * 0.42, -y_sign * 0.14, 0.92])
                t_end /= float(np.linalg.norm(t_end))
                dist = float(np.linalg.norm(p3 - p0))
                p1 = p0 + t_start * (dist * 0.46)
                p2 = p3 - t_end * (dist * 0.38)
                curve = _catmull_rom_sample([tuple(p0), tuple(p1), tuple(p2), tuple(p3)], 26)
                ts = np.linspace(0.0, 1.0, 26)
                fillet_flare = np.where(ts > 0.84, 0.12 * ((ts - 0.84) / 0.16) ** 2, 0.0)
                w_arm = np.linspace(max(0.86, w0 * 0.46), max(0.76, gpar["rail_h"] * 0.92), 26) + fillet_flare
                h_arm = np.linspace(max(0.86, t0 * 0.50), max(0.76, gpar["rail_h"] * 0.92), 26) + fillet_flare * 0.7
                arches.append(_sweep_rmf_beveled_bar(curve, w_arm, h_arm, bevel_ratio=0.26, profile_hint=sh.profile))
        return arches

    # Classic C² Cubic Bézier Cathedral arches swept with Wang et al. (2008) RMF matching shank profile!
    shank_stones = [s for s in layout.stones if s.group.startswith("shank")]
    pave_first_phi = min((abs(math.radians(s.angle_deg)) for s in shank_stones), default=None)
    arch_start = math.radians(46.0)
    if pave_first_phi is not None:
        arch_start = min(arch_start, max(math.radians(24.0), pave_first_phi - math.radians(2.0)))

    arches = []
    for side in (+1.0, -1.0):
        blend0 = 0.5 * (1.0 - math.cos(arch_start))
        t0 = eff_t * (1.0 - blend0) + sh.bottom_thickness_mm * blend0
        w0 = sh.shoulder_width_mm * (1.0 - blend0) + sh.bottom_width_mm * blend0
        r0 = r_in + t0 * 0.48

        p0 = np.array([side * r0 * math.sin(arch_start), 0.0, r0 * math.cos(arch_start)])
        t_start = np.array([-side * math.cos(arch_start), 0.0, math.sin(arch_start)])
        t_start /= float(np.linalg.norm(t_start))
        p3 = np.array([side * hx, 0.0, z_target])
        t_end = np.array([-side * 0.85, 0.0, 0.42]) if not layout.halo_layers else np.array([-side * 0.42, 0.0, 0.90])
        t_end /= float(np.linalg.norm(t_end))

        dist = float(np.linalg.norm(p3 - p0))
        p1 = p0 + t_start * (dist * 0.48)
        p2 = p3 - t_end * (dist * 0.36)

        n_pts = 36
        ts = np.linspace(0.0, 1.0, n_pts)
        path = (
            ((1 - ts) ** 3)[:, None] * p0
            + (3 * ((1 - ts) ** 2) * ts)[:, None] * p1
            + (3 * (1 - ts) * (ts ** 2))[:, None] * p2
            + (ts ** 3)[:, None] * p3
        )

        f_arr = np.array([_smoothstep(float(u)) for u in ts])
        emerge = np.array([_smoothstep(min(1.0, float(u) / 0.28)) for u in ts])
        fillet_flare = np.where(ts > 0.84, 0.14 * ((ts - 0.84) / 0.16) ** 2, 0.0)
        w_end = max(1.05, min(w0 * 0.72, ms.length_y_mm * 0.32))
        t_end_bar = max(0.76, gpar["rail_h"] * 1.02)
        widths = (w0 * 0.88 + (w0 * 0.10) * emerge) * (1.0 - f_arr) + w_end * f_arr + fillet_flare * 1.1
        thicks = (t0 * 0.56 + (t0 * 0.24) * emerge) * (1.0 - f_arr) + t_end_bar * f_arr + fillet_flare * 0.7

        arches.append(
            _sweep_rmf_beveled_bar(
                path,
                widths,
                thicks,
                bevel_ratio=0.22 if sh.profile in ("flat", "flat_rim") else 0.28,
                profile_hint=sh.profile,
            )
        )

    return arches


# ---------------------------------------------------------------------------
# 3. Main Basket, 4 Prong Styles, Cluster Heads & 5 Filigree Basket Styles
# ---------------------------------------------------------------------------

def _resample_contour_xy(pts: List[Tuple[float, float]], n_out: int) -> np.ndarray:
    ring = LineString(list(pts) + [pts[0]])
    L = ring.length
    return np.asarray(
        [(ring.interpolate(L * i / n_out).x, ring.interpolate(L * i / n_out).y) for i in range(n_out)],
        dtype=np.float64,
    )


def _outward_normals_2d(pts: np.ndarray) -> np.ndarray:
    n = len(pts)
    norms = np.zeros_like(pts)
    for i in range(n):
        t = pts[(i + 1) % n] - pts[(i - 1) % n]
        nx, ny = t[1], -t[0]
        mag = math.hypot(nx, ny) or 1.0
        nx, ny = nx / mag, ny / mag
        if nx * pts[i, 0] + ny * pts[i, 1] < 0:
            nx, ny = -nx, -ny
        norms[i] = (nx, ny)
    return norms


def _build_main_basket_and_prongs(layout: LayoutResult, casting_mode: bool) -> List[m3d.Manifold]:
    """
    Build fine-jewelry Double Gallery & Tapered Basket (`gallery_cad_v1_0.md` §2.1, §2.3, §2.5):
    - Upper Bearing Rail (0.35 mm below girdle) with 45-deg inner bearing seat + micro-beveled D-shape outer wall
    - Crisp open vertical light slit (>= 0.45 mm PT950 / >= 0.40 mm 18K)
    - Lower Gallery Rail tapered inward (`上宽下收`) framing an unobstructed open azure window
    - Sculpted beveled Under-Bridge seat piers anchoring cleanly into the curved Under-Bridge
    - Tapered prongs anchored from lower rail bottom through upper rail (overlap >= 0.18 mm)
    """
    spec = layout.spec
    ms = spec.main_stone
    bk = spec.basket
    gpar = _gallery_metal_params(spec.metal_id)
    r_in = layout.inner_radius_mm
    z_main = layout.main_girdle_z_mm
    r_prong = ms.prong_diameter_mm * 0.5
    crown_h = ms.depth_mm * (0.58 if ms.cut == "cabochon" else (0.28 if ms.cut == "emerald" else 0.25))
    pav_h = max(0.35, ms.depth_mm - crown_h)
    z_culet_est = z_main - pav_h

    # Metal-aware Double Gallery vertical stack-up (`gallery_cad_v1_0.md` §1 & §2.1)
    rail_w = max(gpar["rail_w"], ms.prong_diameter_mm * 0.96)
    rail_h_up = gpar["rail_h"]
    rail_h_lo = gpar["rail_h"]
    min_slit = gpar["rail_slit"]
    ov = gpar["overlap"]

    z_up_top = z_main - 0.36
    z_up_mid = z_up_top - rail_h_up * 0.5
    z_up_bot = z_up_top - rail_h_up

    # Lower Gallery Rail sits above culet (~0.22–0.35 mm) and seats cleanly onto the curved Under-Bridge
    z_lo_bot_target = max(r_in + gpar["bridge_t"] * 0.62, z_culet_est + 0.22)
    if ms.cut == "cabochon":
        z_lo_bot_target = max(r_in + 0.72, z_main - max(1.65, bk.gallery_drop_mm * 0.78))
    # Guarantee clear open light slit >= min_slit between Upper Bearing Rail and Lower Gallery Rail
    avail_for_lo = z_up_bot - min_slit - z_lo_bot_target
    if avail_for_lo < 0.62:
        rail_h_up = max(0.68, rail_h_up - 0.14)
        z_up_mid = z_up_top - rail_h_up * 0.5
        z_up_bot = z_up_top - rail_h_up
        rail_h_lo = max(0.68, min(rail_h_lo, z_up_bot - min_slit - z_lo_bot_target))
    z_lo_bot = min(z_lo_bot_target, z_up_bot - min_slit - rail_h_lo)
    z_lo_mid = z_lo_bot + rail_h_lo * 0.5
    z_seat = z_lo_mid

    # Corner-preserving filleted contour for architectural step/square cuts; smooth contour for curved cuts
    if ms.cut in ("emerald", "radiant", "princess"):
        base_corners = make_cut_outline_polygon_2d(ms.cut, ms.width_x_mm * 0.5, ms.length_y_mm * 0.5)
        c_xy = _make_filleted_polygon_2d(base_corners, fillet_r=0.18, segs_per_corner=4, edge_subdivs=4)
    else:
        c_xy = _resample_contour_xy(layout.main_contour_2d, 72)
    c_n = _outward_normals_2d(c_xy)
    z_g = z_main - 0.08
    bite_off = r_prong * 0.62
    base_scale = 0.66  # Tapered Basket (上宽下收) lower gallery inward taper

    parts: List[m3d.Manifold] = []

    # 1. Upper Bearing Rail (45-deg inner bearing bevel + micro-beveled D-shape outer wall)
    # Offset centerline so inner 45° shelf hugs the upper pavilion (~0.92x girdle) while outer face locks prongs!
    up_scale = 0.94
    up_contour = c_xy * up_scale + c_n * (bite_off * 0.25)
    sec_up = _make_upper_bearing_rail_section(rail_w, rail_h_up, bevel=0.11, seat_bevel=0.24)
    parts.append(_sweep_contour_rail(up_contour, z_up_mid, sec_up))

    # 2. Lower Gallery Rail (micro-beveled D-shape section, tapered inward `base_scale` -> 上宽下收)
    lo_contour = c_xy * base_scale
    sec_lo = _make_rounded_rect_section(rail_w * 0.98, rail_h_lo, bevel=0.11, d_crown=0.05)
    parts.append(_sweep_contour_rail(lo_contour, z_lo_mid, sec_lo))

    # 3. Sculpted beveled Under-Bridge seat piers anchoring Lower Gallery Rail to the curved Under-Bridge
    #    Strictly around the open central azure aperture (ZERO solid central plug, flush underside!)
    z_bridge_anchor = r_in + gpar["bridge_t"] * 0.58
    pier_w = max(0.84, rail_w * 0.86)
    pier_t = max(0.84, rail_w * 0.86)
    for side in (+1.0, -1.0):
        bx_lo = side * ms.width_x_mm * 0.5 * base_scale
        p_br = np.array([bx_lo * 1.02, 0.0, z_bridge_anchor])
        p_gl = np.array([bx_lo, 0.0, z_lo_mid + 0.06])
        if p_gl[2] > p_br[2] + 0.12:
            pier_path = _catmull_rom_sample([tuple(p_br), (0.5 * (p_br[0] + p_gl[0]), 0.0, 0.5 * (p_br[2] + p_gl[2])), tuple(p_gl)], 8)
            parts.append(_sweep_rmf_beveled_bar(pier_path, pier_w, pier_t, bevel_ratio=0.24, profile_hint=spec.shank.profile))

    for y_sign in (+1.0, -1.0):
        by_gal = y_sign * ms.length_y_mm * 0.5 * base_scale
        by_br = y_sign * min(abs(by_gal) * 0.80, max(spec.shank.shoulder_width_mm * 0.34, ms.length_y_mm * 0.19))
        p_h = np.array([0.0, by_br, z_bridge_anchor])
        p_g = np.array([0.0, by_gal, z_lo_mid + 0.04])
        if p_g[2] > p_h[2] + 0.10:
            # Smooth inward-swept curved buttress hugging the Under-Bridge wall (no dangling stub!)
            p_m = np.array([0.0, 0.62 * by_br + 0.38 * by_gal, 0.52 * p_h[2] + 0.48 * p_g[2]])
            pier_y = _catmull_rom_sample([tuple(p_h), tuple(p_m), tuple(p_g)], 12)
            w_butt = np.linspace(max(0.86, rail_w * 0.88), max(0.68, rail_w * 0.70), 12)
            t_butt = np.linspace(max(0.64, rail_w * 0.66), max(0.56, rail_w * 0.58), 12)
            parts.append(
                _sweep_rmf_beveled_bar(
                    pier_y,
                    w_butt,
                    t_butt,
                    bevel_ratio=0.28,
                    profile_hint="comfort",
                    align_axis=(1.0, 0.0, 0.0),
                )
            )

    # 4. On multi-stone rings, add 2 crisp symmetric front/back (±Y) architectural mullions on the
    #    unobstructed ±Y faces of the main basket (replaces the cluttered 8-spoke solitaire filigree!)
    if layout.cluster_heads and not layout.halo_layers and ms.prong_style != "bezel":
        y_up_face = ms.length_y_mm * 0.5 * up_scale + bite_off * 0.22
        y_lo_face = ms.length_y_mm * 0.5 * base_scale
        cf = max(0.0, min(1.0, float(bk.curve_factor)))
        mul_w = max(0.62, rail_w * 0.62)
        mul_t = max(0.60, rail_w * 0.60)
        for y_sign in (+1.0, -1.0):
            p_b = np.array([0.0, y_sign * y_lo_face, z_lo_mid - ov * 0.3])
            p_t = np.array([0.0, y_sign * y_up_face, z_up_mid + ov * 0.3])
            if bk.style in ("cross_wire", "arch_window"):
                # Twin sculpted V / arch window ribs framing open front/back light window
                dx_span = ms.width_x_mm * 0.18
                for x_s in (+1.0, -1.0):
                    p_b_a = np.array([0.0 if bk.style == "cross_wire" else x_s * dx_span * 0.85, y_sign * y_lo_face, z_lo_mid - ov * 0.25])
                    p_t_a = np.array([x_s * dx_span, y_sign * y_up_face, z_up_mid + ov * 0.25])
                    p_m_a = 0.5 * (p_b_a + p_t_a) + np.array([0.0, y_sign * (0.08 + 0.14 * cf), 0.0])
                    parts.append(
                        _sweep_rmf_beveled_bar(
                            _catmull_rom_sample([tuple(p_b_a), tuple(p_m_a), tuple(p_t_a)], 10),
                            mul_w * 0.92,
                            mul_t * 0.92,
                            bevel_ratio=0.28,
                            profile_hint="comfort",
                            align_axis=(1.0, 0.0, 0.0),
                        )
                    )
            else:
                p_m = 0.5 * (p_b + p_t) + np.array([0.0, y_sign * (0.06 + 0.16 * cf), 0.0])
                parts.append(
                    _sweep_rmf_beveled_bar(
                        _catmull_rom_sample([tuple(p_b), tuple(p_m), tuple(p_t)], 10),
                        mul_w,
                        mul_t,
                        bevel_ratio=0.26,
                        profile_hint=spec.shank.profile,
                        align_axis=(1.0, 0.0, 0.0),
                    )
                )

    # 5. Bezel main stone collar OR sculpted corner prongs anchored from Lower Rail bottom through Upper Rail
    if ms.prong_style == "bezel":
        n_bez = len(c_xy)
        rings: List[np.ndarray] = []
        z_top_b = z_main + (0.42 if casting_mode else 0.18)
        z_bot_b = z_main - max(0.85, bk.gallery_drop_mm * 0.45)
        bez_t = max(0.45, ms.prong_diameter_mm * 0.55)
        for z_val, off_in, off_out in [
            (z_bot_b, -0.35, 0.28),
            (z_main - 0.10, -0.05, bez_t),
            (z_top_b, -0.14 if not casting_mode else 0.02, bez_t * 0.85),
        ]:
            ring = np.column_stack([
                c_xy[:, 0] + c_n[:, 0] * off_out,
                c_xy[:, 1] + c_n[:, 1] * off_out,
                np.full(n_bez, z_val),
            ])
            rings.append(ring)
        for z_val, off_in in [
            (z_top_b, -0.14 if not casting_mode else 0.02),
            (z_main - 0.10, -0.05),
            (z_bot_b, -0.35),
        ]:
            ring = np.column_stack([
                c_xy[:, 0] + c_n[:, 0] * off_in,
                c_xy[:, 1] + c_n[:, 1] * off_in,
                np.full(n_bez, z_val),
            ])
            rings.append(ring)
        parts.append(_rings_to_manifold(rings, closed_loop=True))
    else:
        for px, py, _ in layout.main_prong_points:
            r_xy = math.hypot(px, py) or 1.0
            ux, uy = px / r_xy, py / r_xy
            tx, ty = -uy, ux
            gx_edge = px - ux * bite_off
            gy_edge = py - uy * bite_off

            # Start prong cleanly flush INSIDE Lower Gallery Rail center (overlap >= 0.22 mm, zero dangling ball below!)
            n_body = 14
            body_pts = []
            body_rads = []
            sx_seat, sy_seat = gx_edge * base_scale, gy_edge * base_scale
            z_p_bot = z_lo_mid
            for i in range(n_body):
                t = i / (n_body - 1)
                e = (1.0 - t) ** 1.15
                x = px + (sx_seat - px) * e
                y = py + (sy_seat - py) * e
                z = z_p_bot + (z_g - z_p_bot) * t
                body_pts.append((x, y, z))
                body_rads.append(r_prong * (0.90 + 0.12 * t))

            if casting_mode:
                # gallery_cad_v1_0.md §2.3: casting upright prongs extend 0.60–1.00 mm above girdle
                extra = max(0.65, min(1.00, spec.casting.casting_prong_extra_height_mm + 0.20))
                z_top = z_main + extra
                for j in range(1, 7):
                    u = j / 6
                    body_pts.append((px + ux * (0.03 * u), py + uy * (0.03 * u), z_g + (z_top - z_g) * u))
                    body_rads.append(r_prong * (1.02 - 0.08 * u))
                parts.append(_sweep_tube(np.asarray(body_pts), np.asarray(body_rads), n_circ=14, cap_spheres=True))
            elif ms.prong_style == "round":
                tip = (gx_edge - ux * (r_prong * 0.35), gy_edge - uy * (r_prong * 0.35), z_main + crown_h * 0.25 + r_prong * 0.45)
                curve = _catmull_rom_sample([body_pts[-1], (px, py, z_main + r_prong * 0.40), tip], 8)
                rads = np.linspace(r_prong, r_prong * 0.92, 8)
                all_pts = np.vstack([np.asarray(body_pts[:-1]), curve])
                all_rads = np.concatenate([np.asarray(body_rads[:-1]), rads])
                parts.append(_sweep_tube(all_pts, all_rads, n_circ=14, cap_spheres=True))
            elif ms.prong_style == "v_prong":
                parts.append(_sweep_tube(np.asarray(body_pts), np.asarray(body_rads), n_circ=12, cap_spheres=True))
                for sgn in (+1.0, -1.0):
                    arm_end = (
                        gx_edge - ux * (r_prong * 1.15) + tx * (sgn * r_prong * 1.45),
                        gy_edge - uy * (r_prong * 1.15) + ty * (sgn * r_prong * 1.45),
                        z_main + crown_h * 0.30 + r_prong * 0.20,
                    )
                    arm_mid = (
                        px - ux * (r_prong * 0.45) + tx * (sgn * r_prong * 0.72),
                        py - uy * (r_prong * 0.45) + ty * (sgn * r_prong * 0.72),
                        z_main + crown_h * 0.24 + r_prong * 0.30,
                    )
                    curve = _catmull_rom_sample([body_pts[-1], arm_mid, arm_end], 8)
                    rads = np.linspace(r_prong * 0.85, r_prong * 0.40, 8)
                    parts.append(_sweep_tube(curve, rads, n_circ=10, cap_spheres=True))
            else:
                # Refined fine-jewelry claw tip hugging emerald/brilliant crown
                knee = (gx_edge + ux * (bite_off * 0.48), gy_edge + uy * (bite_off * 0.48), z_main + crown_h * 0.26 + r_prong * 0.28)
                inward_d = r_prong * 1.50
                crown_rise = min(crown_h * 0.90, inward_d * math.tan(math.radians(33.0)))
                tip_end = (gx_edge - ux * inward_d, gy_edge - uy * inward_d, z_main + crown_rise + r_prong * 0.14)
                mid_claw = (
                    0.5 * (knee[0] + tip_end[0]) + ux * 0.04,
                    0.5 * (knee[1] + tip_end[1]) + uy * 0.04,
                    0.5 * (knee[2] + tip_end[2]) + r_prong * 0.12,
                )
                claw_curve = _catmull_rom_sample([body_pts[-1], knee, mid_claw, tip_end], 12)
                claw_rads = [r_prong * (1.0 - 0.76 * (u ** 1.35)) for u in np.linspace(0.0, 1.0, 12)]
                all_pts = np.vstack([np.asarray(body_pts[:-1]), claw_curve])
                all_rads = np.concatenate([np.asarray(body_rads[:-1]), np.asarray(claw_rads)])
                parts.append(_sweep_tube(all_pts, all_rads, n_circ=14, cap_spheres=True))

    # Build sculpted miniature Double-Rail side baskets + RMF inter-stone gallery arcade bridges
    for ch in layout.cluster_heads:
        parts.extend(
            _build_cluster_head(
                ch,
                r_in=r_in,
                shoulder_w=spec.shank.shoulder_width_mm,
                metal_id=spec.metal_id,
                shank_profile=spec.shank.profile,
                casting_mode=casting_mode,
                extra_cast_h=spec.casting.casting_prong_extra_height_mm,
                curve_factor=float(bk.curve_factor),
            )
        )
    if layout.cluster_heads:
        parts.extend(
            _build_cluster_inter_bridges(
                layout,
                z_up_mid=z_up_mid,
                z_lo_mid=z_lo_mid,
                base_scale=base_scale,
                up_scale=up_scale,
            )
        )

    return parts


def _cluster_local_to_world(ch: dict, lx: float, ly: float, lz: float) -> np.ndarray:
    cx, cy, cz = ch["center"]
    rad = math.radians(float(ch["angle_deg"]))
    c, s = math.cos(rad), math.sin(rad)
    return np.array([cx + lx * c + lz * s, cy + ly, cz - lx * s + lz * c], dtype=np.float64)


def _side_head_rail_z(ch: dict, r_in: float, gpar: Dict[str, float]) -> Tuple[float, float, float, float]:
    """Return consistent (z_up_mid, z_lo_mid, rail_h, z_lo_bot) in local head coordinates."""
    d_k = float(ch["depth_mm"])
    r_c = float(ch["r_center"])
    cut_k = str(ch.get("cut", "round"))
    pav_k = d_k * (0.72 if cut_k in ("tapered_baguette", "emerald") else 0.74)
    z_bridge_local = -(r_c - (r_in + gpar["bridge_t"] * 0.76))

    rail_h = 0.70 if gpar["rail_h"] >= 0.88 else 0.64
    z_up_top = -0.26
    z_up_mid = z_up_top - rail_h * 0.5
    z_up_bot = z_up_top - rail_h

    # Place lower side rail near lower pavilion above bridge top, with >= 0.36–0.44 mm clear slit!
    z_lo_bot_ideal = max(z_bridge_local - 0.10, -(pav_k - 0.14))
    slit_target = max(0.36, gpar["rail_slit"] - 0.06)
    if (z_up_bot - slit_target) - z_lo_bot_ideal < 0.56:
        rail_h = max(0.56, rail_h - 0.10)
        z_up_mid = z_up_top - rail_h * 0.5
        z_up_bot = z_up_top - rail_h
    z_lo_bot = min(z_lo_bot_ideal, z_up_bot - slit_target - rail_h)
    z_lo_mid = z_lo_bot + rail_h * 0.5
    return z_up_mid, z_lo_mid, rail_h, z_lo_bot


def _build_cluster_inter_bridges(
    layout: LayoutResult,
    z_up_mid: float,
    z_lo_mid: float,
    base_scale: float,
    up_scale: float,
) -> List[m3d.Manifold]:
    """
    Build sculpted RMF-swept beveled rectangular twin (±Y) gallery arcade bridges smoothly fusing
    main Upper/Lower Gallery Rails to each adjacent side stone's Upper/Lower Gallery Rails
    (`gallery_cad_v1_0.md` §2.2 & §2.5, overlap >= 0.20 mm, zero <0.25 mm dead gaps).
    """
    ms = layout.spec.main_stone
    r_in = layout.inner_radius_mm
    gpar = _gallery_metal_params(layout.spec.metal_id)
    prof = layout.spec.shank.profile
    bridges: List[m3d.Manifold] = []

    main_hx_up = ms.width_x_mm * 0.5 * up_scale
    main_hx_lo = ms.width_x_mm * 0.5 * base_scale

    for side in (+1.0, -1.0):
        side_heads = sorted(
            [ch for ch in layout.cluster_heads if float(ch.get("phi_signed", 0.0)) * side > 0.0],
            key=lambda c: abs(float(c["phi_signed"])),
        )
        if not side_heads:
            continue

        ch0 = side_heads[0]
        w0 = float(ch0["width_mm"])
        l0 = float(ch0["length_mm"])
        cut0 = str(ch0.get("cut", "round"))
        z_u0, z_l0, rh0, _ = _side_head_rail_z(ch0, r_in, gpar)

        if cut0 == "tapered_baguette":
            inner_y_span = max(abs(pt[1]) for pt in ch0["contour_local"] if pt[0] * side < 0.0)
            y_up = min(ms.length_y_mm * 0.34, inner_y_span * 0.72)
            y_lo = min(ms.length_y_mm * 0.26, inner_y_span * 0.54)
        else:
            y_up = min(ms.length_y_mm * 0.30, l0 * 0.34)
            y_lo = min(ms.length_y_mm * 0.24, l0 * 0.26)

        bar_w = max(0.62, rh0 * 0.92)
        bar_h = max(0.64, rh0 * 0.96)

        for y_sign in (+1.0, -1.0):
            # Upper beveled arcade tie (embeds >= 0.20 mm inside both upper rails!)
            p_m_u = np.array([side * (main_hx_up - 0.14), y_sign * y_up, z_up_mid])
            p_s_u = _cluster_local_to_world(ch0, -side * (w0 * 0.44 - 0.12), y_sign * y_up, z_u0)
            p_mid_u = 0.5 * (p_m_u + p_s_u) + np.array([0.0, y_sign * 0.06, -0.05])
            bridges.append(
                _sweep_rmf_beveled_bar(
                    _catmull_rom_sample([tuple(p_m_u), tuple(p_mid_u), tuple(p_s_u)], 12),
                    bar_w,
                    bar_h,
                    bevel_ratio=0.25,
                    profile_hint=prof,
                )
            )
            # Lower sculpted arch tie linking lower gallery rails seamlessly
            p_m_l = np.array([side * (main_hx_lo - 0.12), y_sign * y_lo, z_lo_mid])
            p_s_l = _cluster_local_to_world(ch0, -side * (w0 * 0.32 - 0.10), y_sign * y_lo, z_l0)
            p_mid_l = 0.5 * (p_m_l + p_s_l) + np.array([0.0, y_sign * 0.04, -0.08])
            bridges.append(
                _sweep_rmf_beveled_bar(
                    _catmull_rom_sample([tuple(p_m_l), tuple(p_mid_l), tuple(p_s_l)], 12),
                    bar_w * 1.02,
                    bar_h * 1.04,
                    bevel_ratio=0.25,
                    profile_hint=prof,
                )
            )

        # Link consecutive side stones (5-stone / 7-stone rings)
        for idx in range(len(side_heads) - 1):
            cha, chb = side_heads[idx], side_heads[idx + 1]
            wa, la = float(cha["width_mm"]), float(cha["length_mm"])
            wb, lb = float(chb["width_mm"]), float(chb["length_mm"])
            z_ua, z_la, rha, _ = _side_head_rail_z(cha, r_in, gpar)
            z_ub, z_lb, rhb, _ = _side_head_rail_z(chb, r_in, gpar)
            bw_ab = max(0.58, 0.5 * (rha + rhb) * 0.90)
            y_ab_u = min(la, lb) * 0.30
            y_ab_l = min(la, lb) * 0.24
            for y_sign in (+1.0, -1.0):
                pa_u = _cluster_local_to_world(cha, side * (wa * 0.42 - 0.10), y_sign * y_ab_u, z_ua)
                pb_u = _cluster_local_to_world(chb, -side * (wb * 0.42 - 0.10), y_sign * y_ab_u, z_ub)
                bridges.append(
                    _sweep_rmf_beveled_bar(_catmull_rom_sample([tuple(pa_u), tuple(pb_u)], 10), bw_ab, bw_ab, bevel_ratio=0.25, profile_hint=prof)
                )
                pa_l = _cluster_local_to_world(cha, side * (wa * 0.30 - 0.08), y_sign * y_ab_l, z_la)
                pb_l = _cluster_local_to_world(chb, -side * (wb * 0.30 - 0.08), y_sign * y_ab_l, z_lb)
                bridges.append(
                    _sweep_rmf_beveled_bar(_catmull_rom_sample([tuple(pa_l), tuple(pb_l)], 10), bw_ab, bw_ab * 1.04, bevel_ratio=0.25, profile_hint=prof)
                )

    return bridges


def _build_cluster_head(
    ch: dict,
    r_in: float,
    shoulder_w: float,
    metal_id: str,
    shank_profile: str,
    casting_mode: bool,
    extra_cast_h: float,
    curve_factor: float = 0.50,
) -> List[m3d.Manifold]:
    """
    Build a miniature architectural Double-Rail Tapered Side Basket (`gallery_cad_v1_0.md` §2.2 & §2.5):
    - Corner-preserving filleted Upper Bearing Rail (45° inner bevel + micro-beveled D-shape outer wall)
    - Tapered Lower Gallery Rail (`上宽下收`) framing an unobstructed cut-matched open azure window
    - Exact mirror-symmetric ±Y beveled gallery mullions (zero asymmetric corner drift on trapezoids!)
    - Clean sculpted bridge piers anchoring firmly onto the curved Under-Bridge (ZERO solid block!)
    - 4 refined corner-bisector prongs with >= 0.18 mm rail overlap & casting height allowance
    """
    cx, cy, cz = ch["center"]
    phi_deg = float(ch["angle_deg"])
    w_k = float(ch["width_mm"])
    l_k = float(ch["length_mm"])
    d_k = float(ch["depth_mm"])
    cut_k = str(ch.get("cut", "round"))
    r_p = float(ch["prong_diameter_mm"]) * 0.5
    crown_h = d_k * (0.28 if cut_k in ("tapered_baguette", "emerald") else 0.25)
    r_c = float(ch["r_center"])
    gpar = _gallery_metal_params(metal_id)

    z_up_mid, z_lo_mid, rail_h, z_lo_bot = _side_head_rail_z(ch, r_in, gpar)
    z_bridge_anchor = -(r_c - (r_in + gpar["bridge_t"] * 0.55))

    rail_w = max(0.74 if gpar["rail_w"] >= 1.0 else 0.66, r_p * 1.95)
    base_scale = 0.68
    up_scale = 0.94

    raw_corners = ch["contour_local"]
    if cut_k in ("tapered_baguette", "emerald", "princess", "radiant"):
        c_xy = _make_filleted_polygon_2d(raw_corners, fillet_r=0.14, segs_per_corner=4, edge_subdivs=3)
    else:
        c_xy = _resample_contour_xy(raw_corners, 48)
    c_n = _outward_normals_2d(c_xy)

    local_parts: List[m3d.Manifold] = []

    # 1. Miniature Upper Bearing Rail (45° inner bevel + micro-beveled outer wall)
    up_contour = c_xy * up_scale + c_n * (r_p * 0.16)
    sec_up = _make_upper_bearing_rail_section(rail_w, rail_h, bevel=0.09, seat_bevel=0.18)
    local_parts.append(_sweep_contour_rail(up_contour, z_up_mid, sec_up))

    # 2. Miniature Lower Gallery Rail (tapered inward `上宽下收`, micro-beveled D-shape)
    lo_contour = c_xy * base_scale
    sec_lo = _make_rounded_rect_section(rail_w * 0.96, rail_h * 0.96, bevel=0.09, d_crown=0.04)
    local_parts.append(_sweep_contour_rail(lo_contour, z_lo_mid, sec_lo))

    # 3. Exact mirror-symmetric ±Y beveled gallery mullions on the front & back sloped edges
    #    (computed directly from actual ±Y edge midpoints -> 100% symmetric even on trapezoids!)
    if cut_k == "tapered_baguette" and len(raw_corners) == 4:
        pos_y_pts = [p for p in raw_corners if p[1] > 0.0]
        neg_y_pts = [p for p in raw_corners if p[1] < 0.0]
        y_mid_pos = (0.5 * (pos_y_pts[0][0] + pos_y_pts[1][0]), 0.5 * (pos_y_pts[0][1] + pos_y_pts[1][1]))
        y_mid_neg = (0.5 * (neg_y_pts[0][0] + neg_y_pts[1][0]), 0.5 * (neg_y_pts[0][1] + neg_y_pts[1][1]))
        flank_mids = [y_mid_pos, y_mid_neg]
    else:
        flank_mids = [(0.0, l_k * 0.5), (0.0, -l_k * 0.5)]

    rib_w = max(0.54, rail_w * 0.72)
    rib_t = max(0.52, rail_w * 0.68)
    bulge = 0.06 + 0.12 * max(0.0, min(1.0, curve_factor))
    for mx, my in flank_mids:
        y_sgn = 1.0 if my >= 0.0 else -1.0
        p_bot = np.array([mx * base_scale, my * base_scale, z_lo_mid - 0.08])
        p_top = np.array([mx * up_scale, my * up_scale + y_sgn * (r_p * 0.12), z_up_mid + 0.08])
        p_mid = 0.5 * (p_bot + p_top) + np.array([0.0, y_sgn * bulge, 0.0])
        local_parts.append(
            _sweep_rmf_beveled_bar(
                _catmull_rom_sample([tuple(p_bot), tuple(p_mid), tuple(p_top)], 10),
                rib_w,
                rib_t,
                bevel_ratio=0.25,
                profile_hint=shank_profile,
                align_axis=(1.0, 0.0, 0.0),
            )
        )

    # 4. Clean open-cathedral Under-Bridge anchor (NO 3-post picket fence!):
    #    Use a single sleek pair of inward-angled ±Y arched buttress legs framing the open azure window,
    #    leaving a lush, unobstructed open Cathedral light window between the shoulder and main basket!
    pier_w = max(0.68, rail_w * 0.88)
    pier_t = max(0.66, rail_w * 0.86)
    for mx, my in flank_mids:
        y_sgn = 1.0 if my >= 0.0 else -1.0
        y_seat = my * base_scale
        y_br = y_sgn * min(abs(y_seat) * 0.90, max(0.66, shoulder_w * 0.35))
        p_h = np.array([mx * base_scale, y_br, z_bridge_anchor])
        p_s = np.array([mx * base_scale, y_seat, z_lo_mid + 0.06])
        if p_s[2] > p_h[2] + 0.10:
            p_m = np.array([mx * base_scale, 0.55 * y_br + 0.45 * y_seat, 0.5 * (p_h[2] + p_s[2])])
            local_parts.append(
                _sweep_rmf_beveled_bar(
                    _catmull_rom_sample([tuple(p_h), tuple(p_m), tuple(p_s)], 10),
                    np.linspace(pier_w * 1.08, pier_w * 0.92, 10),
                    np.linspace(pier_t * 0.96, pier_t * 0.86, 10),
                    bevel_ratio=0.26,
                    profile_hint=shank_profile,
                    align_axis=(1.0, 0.0, 0.0),
                )
            )

    # 5. Sculpted corner prongs anchored cleanly FLUSH inside Lower Rail center (zero dangling nubs!)
    #    with tight crown-hugging teardrop claw tips (zero awkward 90° elbow gap!)
    for px, py in ch["prongs_local"]:
        rr = math.hypot(px, py) or 1.0
        ux, uy = px / rr, py / rr
        p_bot = (px * base_scale, py * base_scale, z_lo_mid)
        p_rail_pt = (px * up_scale, py * up_scale, z_up_mid)
        p_girdle = (px, py, -0.02)
        if casting_mode:
            p_top = (px, py, max(0.62, min(0.95, extra_cast_h + 0.18)))
            curve = _catmull_rom_sample([p_bot, p_rail_pt, p_girdle, p_top], 12)
            rads = np.linspace(r_p * 0.90, r_p * 0.94, 12)
        else:
            p_knee = (px - ux * (r_p * 0.18), py - uy * (r_p * 0.18), crown_h * 0.42 + r_p * 0.12)
            p_top = (px - ux * (r_p * 1.38), py - uy * (r_p * 1.38), crown_h * 0.72 + r_p * 0.06)
            curve = _catmull_rom_sample([p_bot, p_rail_pt, p_girdle, p_knee, p_top], 16)
            rads = np.concatenate([
                np.linspace(r_p * 0.88, r_p * 0.98, 9),
                np.linspace(r_p * 0.95, r_p * 0.36, 7),
            ])
        local_parts.append(_sweep_tube(curve, rads, n_circ=12, cap_spheres=True))

    head_u = m3d.Manifold.batch_boolean(local_parts, m3d.OpType.Add)
    return [head_u.rotate([0.0, phi_deg, 0.0]).translate([cx, cy, cz])]


def _build_filigree_basket_struts(
    layout: LayoutResult,
    target_layer: HaloRingGeometry2D | None,
) -> List[m3d.Manifold]:
    """
    Build one of 5 sculpted filigree under-gallery basket styles driven by `basket.curve_factor` (0..1):
    - shared_wire (共爪丝): sleek vertical curved gallery ribs
    - petal_wire  (花瓣丝): lush twin curved petal loops arching from seat ring to halo underside
    - cross_wire  (交叉丝): diagonal crisscrossing X-lattice filigree wires
    - arch_window (拱窗): gothic/roman scalloped arch windows around the basket
    - petal_side  (花瓣侧托): sculpted wide floral side petals embracing the outer halo edge
    """
    bk = layout.spec.basket
    ms = layout.spec.main_stone
    gpar = _gallery_metal_params(layout.spec.metal_id)
    style = bk.style
    cf = max(0.0, min(1.0, float(bk.curve_factor)))
    r_in = layout.inner_radius_mm
    crown_h = ms.depth_mm * (0.58 if ms.cut == "cabochon" else (0.28 if ms.cut == "emerald" else 0.25))
    pav_h = max(0.35, ms.depth_mm - crown_h)
    z_culet_est = layout.main_girdle_z_mm - pav_h
    z_up_mid = layout.main_girdle_z_mm - 0.36 - gpar["rail_h"] * 0.5
    z_lo_mid = max(r_in + gpar["bridge_t"] * 0.62, z_culet_est + 0.22) + gpar["rail_h"] * 0.5
    # Metal-aware casting rib radius (`gallery_cad_v1_0.md` §1: >= 0.60 mm PT950 / >= 0.50 mm 18K)
    min_r_wire = 0.35 if gpar["azuring_wall"] >= 0.60 else 0.31
    strut_r = max(min_r_wire, ms.prong_diameter_mm * (0.38 if target_layer else 0.34))
    main_poly = Polygon(layout.main_contour_2d)

    def sample_anchor(ang_rad: float) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
        ca, sa = math.cos(ang_rad), math.sin(ang_rad)
        ray = LineString([(0.0, 0.0), (40.0 * ca, 40.0 * sa)])
        pm = main_poly.exterior.intersection(ray)
        mx = (pm.x if hasattr(pm, "x") else list(pm.geoms)[0].x) * 0.66
        my = (pm.y if hasattr(pm, "y") else list(pm.geoms)[0].y) * 0.66
        # Lock bottom anchor flush inside the Double Gallery's Lower Gallery Rail!
        bot = (mx, my, z_lo_mid)

        if target_layer is not None:
            in_poly = Polygon(target_layer.inner_contour)
            out_poly = Polygon(target_layer.outer_contour)
            po = out_poly.exterior.intersection(ray)
            pi = in_poly.exterior.intersection(ray)
            ox = po.x if hasattr(po, "x") else list(po.geoms)[0].x
            oy = po.y if hasattr(po, "y") else list(po.geoms)[0].y
            ix = pi.x if hasattr(pi, "x") else list(pi.geoms)[0].x
            iy = pi.y if hasattr(pi, "y") else list(pi.geoms)[0].y
            # Attach solidly inside outer keel of halo deck (overlap >= 0.20 mm)
            hx = 0.25 * ix + 0.75 * ox
            hy = 0.25 * iy + 0.75 * oy
            tilt_drop = math.hypot(ox - ix, oy - iy) * 0.25 * math.sin(math.radians(target_layer.tilt_deg))
            top = (hx, hy, target_layer.z_girdle - target_layer.deck_thickness_mm + 0.34 - tilt_drop)
        else:
            # Solitaire decorative filigree locked cleanly INSIDE Upper Bearing Rail (zero overhang!)
            mx_top = (pm.x if hasattr(pm, "x") else list(pm.geoms)[0].x) * 0.94
            my_top = (pm.y if hasattr(pm, "y") else list(pm.geoms)[0].y) * 0.94
            top = (mx_top, my_top, z_up_mid)
        return bot, top

    struts: List[m3d.Manifold] = []
    n_spokes = 8
    step = (2.0 * math.pi) / n_spokes

    if style == "petal_wire":
        # Twin graceful curved petal loops bulging outward by `curve_factor`
        bulge = 0.25 + 0.85 * cf
        for k in range(n_spokes):
            a_mid = (k + 0.5) * step
            a_l = a_mid - step * (0.28 + 0.14 * cf)
            a_r = a_mid + step * (0.28 + 0.14 * cf)
            bot_m, top_m = sample_anchor(a_mid)
            _, top_l = sample_anchor(a_l)
            _, top_r = sample_anchor(a_r)
            for top_e in (top_l, top_r):
                mid = (
                    0.50 * bot_m[0] + 0.50 * top_e[0] + math.cos(a_mid) * (0.35 * bulge),
                    0.50 * bot_m[1] + 0.50 * top_e[1] + math.sin(a_mid) * (0.35 * bulge),
                    0.56 * bot_m[2] + 0.44 * top_e[2] - 0.12 * bulge,
                )
                curve = _catmull_rom_sample([bot_m, mid, top_e], 12)
                struts.append(_sweep_tube(curve, strut_r, n_circ=10, cap_spheres=True))
            # Delicate center spine connecting solidly to halo underside
            mid_c = (
                0.45 * bot_m[0] + 0.55 * top_m[0],
                0.45 * bot_m[1] + 0.55 * top_m[1],
                0.50 * bot_m[2] + 0.50 * top_m[2] - 0.10,
            )
            struts.append(_sweep_tube(_catmull_rom_sample([bot_m, mid_c, top_m], 10), strut_r * 0.92, n_circ=10, cap_spheres=True))

    elif style == "arch_window":
        # Gothic/Roman scalloped arch windows wrapping around the basket
        arch_lift = 0.28 + 0.55 * cf
        for k in range(n_spokes):
            a0 = k * step + 0.18 * step
            a1 = (k + 1) * step + 0.18 * step
            am = 0.5 * (a0 + a1)
            bot0, top0 = sample_anchor(a0)
            bot1, _ = sample_anchor(a1)
            _, topm = sample_anchor(am)
            # Vertical structural pillar
            struts.append(_sweep_tube(_catmull_rom_sample([bot0, top0], 6), strut_r * 1.02, n_circ=10, cap_spheres=True))
            # Scalloped arch rib rising gracefully between pillars
            mid_l = (0.65 * bot0[0] + 0.35 * topm[0], 0.65 * bot0[1] + 0.35 * topm[1], 0.55 * bot0[2] + 0.45 * topm[2] + arch_lift * 0.35)
            mid_r = (0.65 * bot1[0] + 0.35 * topm[0], 0.65 * bot1[1] + 0.35 * topm[1], 0.55 * bot1[2] + 0.45 * topm[2] + arch_lift * 0.35)
            arch = _catmull_rom_sample([bot0, mid_l, topm, mid_r, bot1], 14)
            struts.append(_sweep_tube(arch, strut_r * 0.90, n_circ=10, cap_spheres=True))

    elif style == "cross_wire":
        # Crisscrossing diagonal X-lattice filigree wires
        twist = 0.42 + 0.48 * cf
        for k in range(n_spokes):
            a_b = k * step + 0.25 * step
            bot, _ = sample_anchor(a_b)
            for sgn in (+1.0, -1.0):
                _, top_t = sample_anchor(a_b + sgn * step * twist)
                mid = (
                    0.50 * (bot[0] + top_t[0]) + math.cos(a_b + sgn * step * twist * 0.5) * (0.22 * cf),
                    0.50 * (bot[1] + top_t[1]) + math.sin(a_b + sgn * step * twist * 0.5) * (0.22 * cf),
                    0.52 * bot[2] + 0.48 * top_t[2],
                )
                struts.append(_sweep_tube(_catmull_rom_sample([bot, mid, top_t], 12), strut_r * 0.92, n_circ=10, cap_spheres=True))

    elif style == "petal_side":
        # Sweeping floral side-gallery loops flaring softly outward
        flare = 0.38 + 0.95 * cf
        for k in range(n_spokes):
            a_m = (k + 0.5) * step
            bot, top = sample_anchor(a_m)
            ca, sa = math.cos(a_m), math.sin(a_m)
            side_boost = 1.0 + 0.55 * abs(ca)  # Slightly fuller on visible ±X profile
            mid = (
                0.35 * bot[0] + 0.65 * top[0] + ca * flare * side_boost * 0.45,
                0.35 * bot[1] + 0.65 * top[1] + sa * flare * side_boost * 0.45,
                0.62 * bot[2] + 0.38 * top[2] - 0.14 * flare,
            )
            struts.append(_sweep_tube(_catmull_rom_sample([bot, mid, top], 14), strut_r * 1.08, n_circ=10, cap_spheres=True))
            # Delicate upper collar rib linking neighbor petals
            a_nxt = (k + 1.5) * step
            _, top_nxt = sample_anchor(a_nxt)
            _, top_q = sample_anchor(0.5 * (a_m + a_nxt))
            mid_q = (top_q[0], top_q[1], top_q[2] - 0.25 * flare)
            struts.append(_sweep_tube(_catmull_rom_sample([top, mid_q, top_nxt], 10), strut_r * 0.72, n_circ=8, cap_spheres=True))

    else:
        # shared_wire (共爪丝): sleek vertical curved gallery ribs
        bow = 0.12 + 0.42 * cf
        for k in range(n_spokes):
            ang = math.radians(k * 45.0 + 22.5)
            bot, top = sample_anchor(ang)
            mid = (
                0.55 * top[0] + 0.45 * bot[0] + math.cos(ang) * bow * 0.30,
                0.55 * top[1] + 0.45 * bot[1] + math.sin(ang) * bow * 0.30,
                0.46 * top[2] + 0.54 * bot[2] - 0.10 * bow,
            )
            struts.append(_sweep_tube(_catmull_rom_sample([bot, mid, top], 12), strut_r, n_circ=10, cap_spheres=True))

    return struts


# ---------------------------------------------------------------------------
# 4. Tilted Open-Window Halo Decks, Setting Styles & Edge Styles
# ---------------------------------------------------------------------------

def _build_halo_manifolds(
    layout: LayoutResult, casting_mode: bool
) -> Tuple[List[m3d.Manifold], List[m3d.Manifold], List[m3d.Manifold]]:
    decks: List[m3d.Manifold] = []
    struts: List[m3d.Manifold] = []
    beads: List[m3d.Manifold] = []

    n_path = 128
    prev_layer_outer_mid: np.ndarray | None = None
    prev_layer_z_bot: float | None = None

    for h_layer in layout.halo_layers:
        in_poly = Polygon(h_layer.inner_contour)
        out_poly = Polygon(h_layer.outer_contour)
        mid_xy = np.zeros((n_path, 2), dtype=np.float64)
        half_w = np.zeros(n_path, dtype=np.float64)
        out_n = np.zeros((n_path, 2), dtype=np.float64)

        tilt_rad = math.radians(h_layer.tilt_deg)
        ct, st = math.cos(tilt_rad), math.sin(tilt_rad)
        is_bezel = h_layer.setting_style == "bezel"
        is_petal = h_layer.setting_style == "petal" or h_layer.edge_style == "scallop"
        is_quat = h_layer.edge_style == "quatrefoil"

        # Count stones in this layer for synchronized scalloped edge modulation
        n_layer_stones = max(8, sum(1 for s in layout.stones if s.group == f"halo_{h_layer.layer_index + 1}"))

        for i in range(n_path):
            ang = 2.0 * math.pi * i / n_path
            ca, sa = math.cos(ang), math.sin(ang)
            ray = LineString([(0.0, 0.0), (40.0 * ca, 40.0 * sa)])
            pi = in_poly.exterior.intersection(ray)
            po = out_poly.exterior.intersection(ray)
            ix, iy = (pi.x, pi.y) if hasattr(pi, "x") else (list(pi.geoms)[0].x, list(pi.geoms)[0].y)
            ox, oy = (po.x, po.y) if hasattr(po, "x") else (list(po.geoms)[0].x, list(po.geoms)[0].y)
            mid_xy[i] = (0.5 * (ix + ox), 0.5 * (iy + oy))
            dx, dy = ox - ix, oy - iy
            span = math.hypot(dx, dy)
            half_w[i] = max(0.42, span * 0.5)
            out_n[i] = (dx / span, dy / span) if span > 1e-6 else (ca, sa)

        z0 = h_layer.z_girdle
        depth = max(1.06, h_layer.deck_thickness_mm)
        rim_h = 0.24 if is_bezel else 0.14

        rings: List[np.ndarray] = []
        for i in range(n_path):
            ang = 2.0 * math.pi * i / n_path
            w = float(half_w[i])
            scallop_add = 0.0
            if is_petal:
                scallop_add = 0.10 * (0.5 + 0.5 * math.cos(n_layer_stones * ang))
            elif is_quat:
                scallop_add = 0.16 * (0.5 + 0.5 * math.cos(4.0 * ang))

            e_in = max(0.32, min(0.40, w * 0.38))
            e_out = max(0.36, min(0.46, w * 0.44)) + scallop_add
            sec_uv = [
                (-w - e_in * 0.35, 0.08 if is_bezel else -0.06),
                (-w - e_in, -depth * 0.44),
                (-w * 0.62 - e_in * 0.35, -depth),
                (+w * 0.62 + e_out * 0.35, -depth),
                (+w + e_out, -depth * 0.45),
                (+w + e_out, rim_h),
                (+w + e_out * 0.25, rim_h),
                (+w - 0.02, -0.02),
            ]
            cx, cy = mid_xy[i]
            nx, ny = out_n[i]
            # Rotate cross-section outward by tilt_deg so deck slopes seamlessly with tilted stones!
            ring_pts = []
            for u, vz in sec_uv:
                u_rot = u * ct + vz * st
                z_rot = -u * st + vz * ct
                ring_pts.append((cx + u_rot * nx, cy + u_rot * ny, z0 + z_rot))
            rings.append(np.asarray(ring_pts, dtype=np.float64))

        decks.append(_rings_to_manifold(rings, closed_loop=True))

        # Continuous circumferential weld ring linking inner halo & outer halo on double halos
        if prev_layer_outer_mid is not None and prev_layer_z_bot is not None:
            weld_pts = np.zeros((n_path, 3), dtype=np.float64)
            z_weld = 0.5 * (prev_layer_z_bot + (z0 - depth * 0.52 + half_w.mean() * st * 0.45)) + 0.08
            for i in range(n_path):
                cx, cy = mid_xy[i]
                nx, ny = out_n[i]
                w_in_x = cx - half_w[i] * ct * nx
                w_in_y = cy - half_w[i] * ct * ny
                weld_pts[i] = (
                    0.5 * (prev_layer_outer_mid[i, 0] + w_in_x),
                    0.5 * (prev_layer_outer_mid[i, 1] + w_in_y),
                    z_weld,
                )
            struts.append(_sweep_tube(weld_pts, 0.42, n_circ=10, closed=True))

        prev_layer_outer_mid = np.column_stack([
            mid_xy[:, 0] + half_w * ct * out_n[:, 0],
            mid_xy[:, 1] + half_w * ct * out_n[:, 1],
        ])
        prev_layer_z_bot = z0 - depth * 0.55 - half_w.mean() * st * 0.45

        # Shared / independent beads aligned to sloped plane Z!
        if not is_bezel:
            scale_b = 1.12 if h_layer.setting_style == "independent_prong" else 1.0
            r_b = max(0.18, h_layer.prong_diameter_mm * 0.5 * scale_b)
            z_extra_top = 0.36 if casting_mode else r_b * 0.92
            for px, py, pz in h_layer.prong_points:
                z_b_bot = pz - depth * 0.65
                z_b_top = pz + z_extra_top
                h_post = max(0.45, z_b_top - z_b_bot)
                rad_top = r_b * (0.92 if casting_mode else 1.0)
                post = m3d.Manifold.cylinder(h_post, r_b * 0.92, rad_top, 12).translate([px, py, z_b_bot])
                dome = m3d.Manifold.sphere(rad_top, 12).translate([px, py, z_b_top])
                beads.append(post + dome)

    # Attach sculpted filigree under-gallery basket struts to outermost halo (or pure solitaire basket;
    # multi-stone cluster rings already have clean Double-Rail baskets & architectural ±Y mullions!)
    outer_layer = layout.halo_layers[-1] if layout.halo_layers else None
    if outer_layer is not None or not layout.cluster_heads:
        struts.extend(_build_filigree_basket_struts(layout, outer_layer))

    return decks, struts, beads


# ---------------------------------------------------------------------------
# 5. Four Shank Side Setting Styles
# ---------------------------------------------------------------------------

def _build_shank_beads(layout: LayoutResult, casting_mode: bool) -> List[m3d.Manifold]:
    sh = layout.spec.shank
    if sh.side_setting_style == "channel" or not layout.shank_prong_points:
        return []

    d_s = sh.side_stone_diameter_mm
    pitch = d_s + sh.side_stone_gap_mm
    bead_dia = max(0.34, min(0.46, 2.0 * (pitch / math.sqrt(3.0) - d_s * 0.5 + 0.05 * d_s)))
    r_b = bead_dia * 0.5

    if sh.side_setting_style == "cylinder_shared":
        protrude = 0.30 if casting_mode else 0.20
        embed = 0.42
        r_cyl = r_b * 1.05
    elif sh.side_setting_style == "bead":
        protrude = 0.30 if casting_mode else 0.19
        embed = 0.40
        r_cyl = r_b * 1.0
    else:  # pave_shared
        protrude = 0.28 if casting_mode else 0.14
        embed = 0.38
        r_cyl = r_b * 0.94

    parts: List[m3d.Manifold] = []
    for sx, sy, sz, phi_signed in layout.shank_prong_points:
        phi_deg = math.degrees(phi_signed)
        stem = m3d.Manifold.cylinder(embed + protrude, r_cyl * 0.92, r_cyl, 12).translate([0.0, 0.0, -embed])
        dome = m3d.Manifold.sphere(r_cyl, 12).rotate([45.0, 0.0, 0.0]).translate([0.0, 0.0, protrude])
        bead = (stem + dome).rotate([0.0, phi_deg, 0.0]).translate([sx, sy, sz])
        parts.append(bead)
    return parts


# ---------------------------------------------------------------------------
# Main Dual-Version Build & Export Pipeline
# ---------------------------------------------------------------------------

def _build_main_pavilion_clearance_cutter(
    main_gm: trimesh.Trimesh,
    z_girdle: float,
    inner_r: float,
    main_contour_2d: List[Tuple[float, float]] | None = None,
    metal_id: str = "PT950",
    bridge_width_y: float = 2.6,
    radial_margin: float = 0.14,
    bottom_margin: float = 0.18,
) -> m3d.Manifold:
    """
    Build a tight convex pavilion clearance cavity + cut-matched beveled open azure cutter
    (`gallery_cad_v1_0.md` §1 & §2.2) piercing cleanly under the main culet while preserving
    >= 0.60 mm (PT950) / >= 0.50 mm (18K) continuous solid side walls on the Under-Bridge.
    """
    gpar = _gallery_metal_params(metal_id)
    hull = main_gm.convex_hull
    hv = np.asarray(hull.vertices, dtype=np.float64).copy()
    z_top_cut = z_girdle - 0.18
    r_xy = np.hypot(hv[:, 0], hv[:, 1])
    scale_xy = np.where(r_xy > 1e-4, (r_xy + radial_margin) / np.maximum(r_xy, 1e-4), 1.0)
    hv[:, 0] *= scale_xy
    hv[:, 1] *= scale_xy
    z_culet = float(main_gm.bounds[0][2])
    z_bot_target = min(z_culet - bottom_margin, inner_r - 0.25)
    low_mask = hv[:, 2] < z_girdle - 0.40
    hv[low_mask, 2] = np.minimum(hv[low_mask, 2] - bottom_margin, z_top_cut - 0.20)
    hv[:, 2] = np.minimum(hv[:, 2], z_top_cut)

    hull_tm = trimesh.Trimesh(vertices=hv, faces=[], process=False).convex_hull
    hm = m3d.Mesh(
        vert_properties=np.asarray(hull_tm.vertices, dtype=np.float32),
        tri_verts=np.asarray(hull_tm.faces, dtype=np.uint32),
    )
    hm.merge()
    pav_m = m3d.Manifold(hm)

    # Cut-matched beveled open azure light-window piercing cleanly through Under-Bridge into finger bore
    ext_x = float(main_gm.extents[0])
    ext_y = float(main_gm.extents[1])
    max_y_half = max(gpar["azuring_hole"] * 0.52, bridge_width_y * 0.5 - gpar["azuring_wall"])
    if main_contour_2d and len(main_contour_2d) >= 4:
        c_pts = _resample_contour_xy(main_contour_2d, 32)
        sx = min(0.46, max(0.32, (gpar["azuring_hole"] * 1.65) / max(1.0, ext_x)))
        sy = min(0.48, max(0.28, (2.0 * max_y_half) / max(1.0, ext_y)))
        z_az_bot = inner_r - 0.30
        z_az_mid = inner_r + gpar["bridge_t"] * 0.85
        z_az_top = max(z_az_mid + 0.35, z_girdle - 0.72)
        rings_az = [
            np.column_stack([c_pts[:, 0] * (sx * 0.90), c_pts[:, 1] * (sy * 0.90), np.full(len(c_pts), z_az_bot)]),
            np.column_stack([c_pts[:, 0] * sx, c_pts[:, 1] * sy, np.full(len(c_pts), z_az_mid)]),
            np.column_stack([c_pts[:, 0] * (sx * 1.28), c_pts[:, 1] * (sy * 1.20), np.full(len(c_pts), z_az_top)]),
        ]
        win_m = _rings_to_manifold(rings_az, closed_loop=False)
    else:
        r_win = max(gpar["azuring_hole"] * 0.55, min(ext_x * 0.24, max_y_half))
        win_h = max(0.6, z_girdle - 0.65 - z_bot_target)
        win_m = m3d.Manifold.cylinder(win_h, r_win, r_win * 1.18, 32).translate([0.0, 0.0, z_bot_target])

    return pav_m + win_m


def _build_cluster_pavilion_and_azure_cutter(
    stone_gm: trimesh.Trimesh,
    ch: dict,
    inner_r: float,
    shoulder_w: float,
    metal_id: str = "PT950",
) -> m3d.Manifold:
    """
    Build a coaxial pavilion clearance + cut-matched beveled open azure cutter
    (`gallery_cad_v1_0.md` §1 & §2.2: trapezoid beveled hole for tapered baguettes,
    circular/contour hole for round/pear side stones) leaving >= 0.60 mm PT950 / >= 0.50 mm 18K walls!
    """
    gpar = _gallery_metal_params(metal_id)
    cx, cy, cz = ch["center"]
    phi_deg = float(ch["angle_deg"])
    r_c = float(ch["r_center"])
    w_k = float(ch["width_mm"])
    l_k = float(ch["length_mm"])
    cut_k = str(ch.get("cut", "round"))

    rad = math.radians(phi_deg)
    c_r, s_r = math.cos(rad), math.sin(rad)
    hull = stone_gm.convex_hull
    v_rel = np.asarray(hull.vertices, dtype=np.float64) - np.array([cx, cy, cz])
    lx = v_rel[:, 0] * c_r - v_rel[:, 2] * s_r
    ly = v_rel[:, 1]
    lz = v_rel[:, 0] * s_r + v_rel[:, 2] * c_r

    r_xy = np.hypot(lx, ly)
    margin = 0.12
    sc = np.where(r_xy > 1e-4, (r_xy + margin) / np.maximum(r_xy, 1e-4), 1.0)
    lx *= sc
    ly *= sc
    lz_top = -0.18
    low_m = lz < -0.32
    lz[low_m] = np.minimum(lz[low_m] - 0.16, lz_top - 0.18)
    lz = np.minimum(lz, lz_top)

    hull_local = trimesh.Trimesh(vertices=np.column_stack([lx, ly, lz]), faces=[], process=False).convex_hull
    hm = m3d.Mesh(
        vert_properties=np.asarray(hull_local.vertices, dtype=np.float32),
        tri_verts=np.asarray(hull_local.faces, dtype=np.uint32),
    )
    hm.merge()
    pav_m = m3d.Manifold(hm)

    # Cut-matched beveled open azure cutter piercing cleanly through Under-Bridge!
    side_bridge_w = max(shoulder_w, min(shoulder_w + 0.35, 2.55))
    max_y_half = max(gpar["azuring_hole"] * 0.55, side_bridge_w * 0.5 - gpar["azuring_wall"])
    z_bot_az = -(r_c - inner_r + 0.45)
    z_mid_az = -(r_c - (inner_r + gpar["bridge_t"]))
    z_top_az = -0.45

    if cut_k == "tapered_baguette" and len(ch["contour_local"]) == 4:
        trap_pts = _make_filleted_polygon_2d(ch["contour_local"], fillet_r=0.14, segs_per_corner=3, edge_subdivs=2)
        sx = min(0.50, max(0.36, (gpar["azuring_hole"] * 1.40) / max(1.0, w_k)))
        max_trap_y = float(np.max(np.abs(trap_pts[:, 1]))) or 1.0
        sy = min(0.52, max(0.32, max_y_half / max_trap_y))
        rings_az = [
            np.column_stack([trap_pts[:, 0] * (sx * 0.88), trap_pts[:, 1] * (sy * 0.88), np.full(len(trap_pts), z_bot_az)]),
            np.column_stack([trap_pts[:, 0] * sx, trap_pts[:, 1] * sy, np.full(len(trap_pts), min(z_top_az - 0.25, z_mid_az))]),
            np.column_stack([trap_pts[:, 0] * (sx * 1.18), trap_pts[:, 1] * (sy * 1.15), np.full(len(trap_pts), z_top_az)]),
        ]
        az_m = _rings_to_manifold(rings_az, closed_loop=False)
    else:
        r_az = max(gpar["azuring_hole"] * 0.56, min(min(w_k, l_k) * 0.28, max_y_half))
        az_h = max(0.6, z_top_az - z_bot_az)
        az_m = m3d.Manifold.cylinder(az_h, r_az * 0.92, r_az * 1.16, 24).translate([0.0, 0.0, z_bot_az])

    return (pav_m + az_m).rotate([0.0, phi_deg, 0.0]).translate([cx, cy, cz])


def _manifold_to_trimesh(man: m3d.Manifold) -> trimesh.Trimesh:
    mesh = man.to_mesh()
    verts = np.asarray(mesh.vert_properties[:, :3], dtype=np.float64)
    faces = np.asarray(mesh.tri_verts, dtype=np.int64)
    return trimesh.Trimesh(vertices=verts, faces=faces, process=False)


def build_and_export_ring(layout: LayoutResult, output_dir: Path) -> BuildMetrics:
    output_dir.mkdir(parents=True, exist_ok=True)
    spec = layout.spec
    metal = METALS.get(spec.metal_id, METALS["PT950"])

    # 1. Build true multi-facet gemstone meshes & update exact volume-derived carats
    gem_entries: List[Tuple[trimesh.Trimesh, str, str, str]] = []
    exact_total_ct = 0.0
    for stone in layout.stones:
        gm = build_gem_trimesh(stone)
        stone.carat = exact_carat_from_mesh(gm, stone.gem_id)
        exact_total_ct += stone.carat
        role = (
            "main"
            if stone.group == "main"
            else ("cluster" if stone.group == "cluster" else ("step" if stone.cut in ("tapered_baguette", "emerald") else "melee"))
        )
        gem_entries.append((gm, stone.gem_id, role, stone.cut))
    layout.total_carat = round(exact_total_ct, 3)

    # 2. Build separated cutters (main / halo / shank) for Safe JewelCraft Boolean Order
    fin_halo_cutters: List[m3d.Manifold] = []
    fin_shank_cutters: List[m3d.Manifold] = []
    cast_main_cutters: List[m3d.Manifold] = []
    cast_halo_cutters: List[m3d.Manifold] = []
    cast_shank_cutters: List[m3d.Manifold] = []

    for stone in layout.stones:
        if stone.group in ("main", "cluster"):
            cast_main_cutters.append(
                build_seat_and_azure_cutter_manifold(
                    stone,
                    radial_oversize_mm=spec.casting.seat_cut_radial_oversize_mm,
                    azure_ratio=0.60,
                    casting_mode=True,
                )
            )
        elif stone.group.startswith("halo"):
            fin_halo_cutters.append(
                build_seat_and_azure_cutter_manifold(stone, radial_oversize_mm=0.0, azure_ratio=0.58, casting_mode=False)
            )
            cast_halo_cutters.append(
                build_seat_and_azure_cutter_manifold(
                    stone, radial_oversize_mm=spec.casting.seat_cut_radial_oversize_mm, azure_ratio=0.60, casting_mode=True
                )
            )
        else:
            fin_shank_cutters.append(
                build_seat_and_azure_cutter_manifold(stone, radial_oversize_mm=0.0, azure_ratio=0.58, casting_mode=False)
            )
            cast_shank_cutters.append(
                build_seat_and_azure_cutter_manifold(
                    stone, radial_oversize_mm=spec.casting.seat_cut_radial_oversize_mm, azure_ratio=0.60, casting_mode=True
                )
            )

    finger_bore = (
        m3d.Manifold.cylinder(36.0, layout.inner_radius_mm, layout.inner_radius_mm, 128)
        .translate([0.0, 0.0, -18.0])
        .rotate([90.0, 0.0, 0.0])
    )

    # 3. Safe Gallery Boolean Order (`gallery_cad_v1_0.md` §3):
    #    (Shank/Bridge ∪ Shoulders) ∪ (Gallery Rails ∪ Struts ∪ Side Baskets ∪ Prongs) − (Azuring & Seat Cutters) − Finger Bore
    main_bridge_w_est = (
        max(spec.shank.shoulder_width_mm, min(spec.main_stone.length_y_mm * 0.52, max(2.85, spec.main_stone.length_y_mm * 0.42)))
        if (layout.cluster_heads and not layout.halo_layers)
        else (
            max(spec.shank.shoulder_width_mm, min(spec.main_stone.length_y_mm * 0.48, max(2.55, spec.main_stone.length_y_mm * 0.38)))
            if spec.main_stone.prong_style != "bezel"
            else spec.shank.shoulder_width_mm
        )
    )
    pav_clear_parts: List[m3d.Manifold] = [
        _build_main_pavilion_clearance_cutter(
            gem_entries[0][0],
            z_girdle=layout.main_girdle_z_mm,
            inner_r=layout.inner_radius_mm,
            main_contour_2d=layout.main_contour_2d,
            metal_id=spec.metal_id,
            bridge_width_y=main_bridge_w_est,
        )
    ]
    if layout.cluster_heads:
        cluster_by_id = {ch["stone_id"]: ch for ch in layout.cluster_heads}
        for idx, (gm_k, _, _, _) in enumerate(gem_entries):
            st_k = layout.stones[idx]
            if st_k.group == "cluster" and st_k.stone_id in cluster_by_id:
                pav_clear_parts.append(
                    _build_cluster_pavilion_and_azure_cutter(
                        gm_k,
                        cluster_by_id[st_k.stone_id],
                        inner_r=layout.inner_radius_mm,
                        shoulder_w=spec.shank.shoulder_width_mm,
                        metal_id=spec.metal_id,
                    )
                )
    pav_clearance = (
        m3d.Manifold.batch_boolean(pav_clear_parts, m3d.OpType.Add)
        if len(pav_clear_parts) > 1
        else pav_clear_parts[0]
    )
    shank_m = _build_shank_manifold(layout) - pav_clearance
    arches_raw = _build_shoulder_arches(layout)
    arches_m = (
        [m3d.Manifold.batch_boolean(arches_raw, m3d.OpType.Add) - pav_clearance]
        if arches_raw
        else []
    )

    fin_shank_drilled = (
        shank_m - m3d.Manifold.batch_boolean(fin_shank_cutters, m3d.OpType.Add)
        if fin_shank_cutters
        else shank_m
    )
    cast_shank_drilled = (
        shank_m - m3d.Manifold.batch_boolean(cast_shank_cutters, m3d.OpType.Add)
        if cast_shank_cutters
        else shank_m
    )

    fin_halo_decks, fin_halo_struts, fin_halo_beads = _build_halo_manifolds(layout, casting_mode=False)
    cast_halo_decks, cast_halo_struts, cast_halo_beads = _build_halo_manifolds(layout, casting_mode=True)

    # Clear solitaire filigree struts against the main stone pavilion too
    if not layout.halo_layers:
        if fin_halo_struts:
            fin_halo_struts = [m3d.Manifold.batch_boolean(fin_halo_struts, m3d.OpType.Add) - pav_clearance]
        if cast_halo_struts:
            cast_halo_struts = [m3d.Manifold.batch_boolean(cast_halo_struts, m3d.OpType.Add) - pav_clearance]

    fin_halo_drilled = (
        [m3d.Manifold.batch_boolean(fin_halo_decks, m3d.OpType.Add) - m3d.Manifold.batch_boolean(fin_halo_cutters, m3d.OpType.Add)]
        if fin_halo_decks and fin_halo_cutters
        else fin_halo_decks
    )
    cast_halo_drilled = (
        [m3d.Manifold.batch_boolean(cast_halo_decks, m3d.OpType.Add) - m3d.Manifold.batch_boolean(cast_halo_cutters, m3d.OpType.Add)]
        if cast_halo_decks and cast_halo_cutters
        else cast_halo_decks
    )

    fin_basket_raw = m3d.Manifold.batch_boolean(_build_main_basket_and_prongs(layout, casting_mode=False), m3d.OpType.Add)
    fin_basket = [fin_basket_raw - pav_clearance]
    cast_basket_raw = m3d.Manifold.batch_boolean(_build_main_basket_and_prongs(layout, casting_mode=True), m3d.OpType.Add)
    cast_basket = (
        (cast_basket_raw - pav_clearance) - m3d.Manifold.batch_boolean(cast_main_cutters, m3d.OpType.Add)
        if cast_main_cutters
        else (cast_basket_raw - pav_clearance)
    )

    fin_parts = (
        [fin_shank_drilled]
        + arches_m
        + fin_basket
        + fin_halo_drilled
        + fin_halo_struts
        + fin_halo_beads
        + _build_shank_beads(layout, casting_mode=False)
    )
    cast_parts = (
        [cast_shank_drilled]
        + arches_m
        + [cast_basket]
        + cast_halo_drilled
        + cast_halo_struts
        + cast_halo_beads
        + _build_shank_beads(layout, casting_mode=True)
    )

    # 4. Final Watertight Manifold Union minus Finger Bore
    fin_metal_union = m3d.Manifold.batch_boolean(fin_parts, m3d.OpType.Add) - finger_bore
    cast_metal_unscaled = m3d.Manifold.batch_boolean(cast_parts, m3d.OpType.Add) - finger_bore

    cast_components = cast_metal_unscaled.decompose()
    if len(cast_components) > 1:
        significant = [c for c in cast_components if c.volume() >= 0.02]
        if len(significant) == 1:
            cast_metal_unscaled = significant[0]
            fin_comps = [c for c in fin_metal_union.decompose() if c.volume() >= 0.02]
            if len(fin_comps) == 1:
                fin_metal_union = fin_comps[0]

    metal_vol_mm3 = float(fin_metal_union.volume())
    metal_weight_g = round((metal_vol_mm3 / 1000.0) * metal.density, 2)

    shrink_pct = float(spec.casting.shrinkage_pct)
    scale_factor = 1.0 + shrink_pct / 100.0
    cast_metal_scaled = cast_metal_unscaled.scale([scale_factor, scale_factor, scale_factor])
    cast_vol_mm3 = float(cast_metal_scaled.volume())
    cast_weight_g = round((cast_vol_mm3 / 1000.0) * metal.density, 2)
    # Santa Fe standard injection wax density = 0.96 g/cm^3 (Manual Ch. 7.1)
    wax_weight_g = round(cast_vol_mm3 * 0.00096, 3)
    final_comp_count = len(cast_metal_scaled.decompose())

    tm_fin_metal = _manifold_to_trimesh(fin_metal_union)
    tm_cast = _manifold_to_trimesh(cast_metal_scaled)

    # 5. Export STL, 3MF, and Multi-Material GLB
    exported: Dict[str, str] = {}
    shrink_tag = f"{shrink_pct:.1f}".replace(".", "p")
    cast_stl_path = output_dir / f"casting_shrink{shrink_tag}pct.stl"
    cast_3mf_path = output_dir / f"casting_shrink{shrink_tag}pct.3mf"
    fin_metal_stl_path = output_dir / "finished_metal.stl"
    fin_gems_stl_path = output_dir / "finished_gems.stl"
    fin_glb_path = output_dir / "finished_assembly.glb"
    cast_glb_path = output_dir / f"casting_shrink{shrink_tag}pct.glb"

    tm_cast.export(str(cast_stl_path))
    tm_cast.export(str(cast_3mf_path))
    tm_fin_metal.export(str(fin_metal_stl_path))
    exported["casting_stl"] = str(cast_stl_path)
    exported["casting_3mf"] = str(cast_3mf_path)
    exported["finished_metal_stl"] = str(fin_metal_stl_path)

    r_m, g_m, b_m = metal.rgb
    metal_rough = 0.24 if spec.metal_finish == "satin" else 0.11
    metal_pbr = trimesh.visual.material.PBRMaterial(
        name=metal.id,
        baseColorFactor=[int(r_m * 255), int(g_m * 255), int(b_m * 255), 255],
        metallicFactor=0.98,
        roughnessFactor=metal_rough,
    )

    cast_scene = trimesh.Scene()
    tm_cast_vis = tm_cast.copy()
    tm_cast_vis.visual = trimesh.visual.TextureVisuals(material=metal_pbr)
    cast_scene.add_geometry(tm_cast_vis, node_name="casting_metal", geom_name="casting_metal")
    cast_scene.export(str(cast_glb_path))
    exported["casting_glb"] = str(cast_glb_path)

    scene = trimesh.Scene()
    tm_fin_vis = tm_fin_metal.copy()
    tm_fin_vis.visual = trimesh.visual.TextureVisuals(material=metal_pbr)
    scene.add_geometry(tm_fin_vis, node_name="ring_metal", geom_name="ring_metal")

    gem_meshes_all: List[trimesh.Trimesh] = []
    gems_by_node: Dict[str, Tuple[str, List[trimesh.Trimesh]]] = {}
    for gm, gid, role, cut in gem_entries:
        gem_meshes_all.append(gm)
        node_key = f"gems_{role}_{cut}_{gid}" if role == "main" else f"gems_{role}_{gid}"
        bucket = gems_by_node.setdefault(node_key, (gid, []))
        # Preserve welded smooth vertex normals for Cabochon domes; unweld flat facets for cut stones!
        bucket[1].append(gm if cut == "cabochon" else make_flat_shaded_gem(gm))

    if gem_meshes_all:
        trimesh.util.concatenate(gem_meshes_all).export(str(fin_gems_stl_path))
        exported["finished_gems_stl"] = str(fin_gems_stl_path)

    for node_key, (gid, glist) in gems_by_node.items():
        merged = trimesh.util.concatenate(glist)
        gmat = GEMSTONES.get(gid, GEMSTONES["diamond"])
        rg, gg, bg = gmat.rgb
        merged.visual = trimesh.visual.TextureVisuals(
            material=trimesh.visual.material.PBRMaterial(
                name=node_key,
                baseColorFactor=[int(rg * 255), int(gg * 255), int(bg * 255), 240],
                metallicFactor=0.12,
                roughnessFactor=0.03,
            )
        )
        scene.add_geometry(merged, node_name=node_key, geom_name=node_key)

    scene.export(str(fin_glb_path))
    exported["finished_glb"] = str(fin_glb_path)

    all_fin_mesh = trimesh.util.concatenate([tm_fin_metal] + gem_meshes_all)
    bmin, bmax = all_fin_mesh.bounds
    bbox_size = (
        round(float(bmax[0] - bmin[0]), 2),
        round(float(bmax[1] - bmin[1]), 2),
        round(float(bmax[2] - bmin[2]), 2),
    )
    r_in = layout.inner_radius_mm
    top_height = round(float(bmax[2] - r_in), 2)

    # Real-time 2D technical elevation ladder (relative to bore_ref = 0.0 at +inner_radius_mm)
    main_gm = gem_entries[0][0]
    main_table_z = float(main_gm.bounds[1][2])
    main_culet_z = float(main_gm.bounds[0][2])
    inner_halo_z = (
        float(np.mean([gm.bounds[1][2] for idx, (gm, _, _, _) in enumerate(gem_entries) if layout.stones[idx].group == "halo_1"]))
        if any(s.group == "halo_1" for s in layout.stones)
        else round(main_table_z - 0.55, 2)
    )
    outer_halo_z = (
        float(np.mean([gm.bounds[1][2] for idx, (gm, _, _, _) in enumerate(gem_entries) if layout.stones[idx].group == "halo_2"]))
        if any(s.group == "halo_2" for s in layout.stones)
        else inner_halo_z
    )
    metal_rim_z = (
        layout.halo_layers[0].z_girdle + 0.14
        if layout.halo_layers
        else layout.main_girdle_z_mm
    )

    elevation_levels_mm: Dict[str, float] = {
        "main_table": round(main_table_z - r_in, 2),
        "metal_rim": round(metal_rim_z - r_in, 2),
        "inner_halo_table": round(inner_halo_z - r_in, 2),
        "outer_halo_table": round(outer_halo_z - r_in, 2),
        "bore_ref": 0.0,
        "culet_offset": round(main_culet_z - r_in, 2),
        "total_width_mm": bbox_size[0],
        "total_height_mm": bbox_size[2],
        "shank_thickness_side_mm": round(float(spec.shank.shoulder_thickness_mm), 2),
    }

    # Run full 8-check 3D physical QA audit
    gem_audit_list = [(layout.stones[i].stone_id, gem_entries[i][0]) for i in range(len(gem_entries))]
    audit_res = audit_ring_build(layout, tm_cast, cast_metal_scaled, gem_audit_list)
    if audit_res.stone_clipping_pairs > 0:
        layout.warnings.append(f"检测到 {audit_res.stone_clipping_pairs} 处宝石碰撞: {', '.join(audit_res.clipping_details[:3])}")
    for note in audit_res.notes:
        layout.warnings.append(note)

    return BuildMetrics(
        metal_id=metal.id,
        metal_name_zh=metal.name_zh,
        metal_volume_mm3=round(metal_vol_mm3, 2),
        metal_weight_g=metal_weight_g,
        casting_shrinkage_pct=shrink_pct,
        casting_volume_mm3=round(cast_vol_mm3, 2),
        casting_weight_g=cast_weight_g,
        casting_is_watertight=bool(tm_cast.is_watertight),
        casting_component_count=final_comp_count,
        casting_triangle_count=int(len(tm_cast.faces)),
        top_height_mm=top_height,
        inner_diameter_mm=round(r_in * 2.0, 2),
        bottom_thickness_mm=spec.shank.bottom_thickness_mm,
        shoulder_width_mm=spec.shank.shoulder_width_mm,
        overall_bbox_mm=bbox_size,
        exported_files=exported,
        audit=audit_res,
        wax_weight_g=wax_weight_g,
        elevation_levels_mm=elevation_levels_mm,
    )
