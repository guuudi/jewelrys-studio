"""
High-jewelry multi-facet gemstone mesh generator & JewelCraft 3-zone seat/azure cutters (v4).

Supports all 8 fine-jewelry cuts + tapered baguette:
- round, cushion, oval, emerald, pear, radiant, marquise, princess, tapered_baguette
- Full 3D orthonormal orientation via Rodrigues rotation so tilted halo stones (e.g. 14° / 24°)
  and their seat/azure cutters stay 100% coaxial with zero skew or self-intersection.
- Exact polyhedron volume carat computation (Divergence Theorem).
- Flat-shaded non-indexed export for razor-sharp facet reflections in WebGL viewports.
"""
from __future__ import annotations

import math
from typing import List, Tuple

import manifold3d as m3d
import numpy as np
import trimesh

from .materials import GEMSTONES
from .schema import CutType, StoneInstance


Vec3 = Tuple[float, float, float]


def _sample_polyline_at(poly: List[Tuple[float, float]], t: float) -> Tuple[float, float]:
    """Sample a closed 2D polyline uniformly by arc length at t in [0, 1)."""
    n = len(poly)
    seg_lens = [
        math.hypot(poly[(i + 1) % n][0] - poly[i][0], poly[(i + 1) % n][1] - poly[i][1])
        for i in range(n)
    ]
    total = sum(seg_lens)
    if total <= 1e-12:
        return poly[0]
    target = (t % 1.0) * total
    acc = 0.0
    for i, sl in enumerate(seg_lens):
        if acc + sl >= target or i == n - 1:
            u = (target - acc) / sl if sl > 1e-12 else 0.0
            p0, p1 = poly[i], poly[(i + 1) % n]
            return (p0[0] + u * (p1[0] - p0[0]), p0[1] + u * (p1[1] - p0[1]))
        acc += sl
    return poly[0]


def make_cut_outline_polygon_2d(
    cut: CutType,
    rx: float,
    ry: float,
    n_pts: int = 96,
) -> List[Tuple[float, float]]:
    """
    Generate a clean CCW closed 2D outline polygon (exact bbox [-rx, +rx] x [-ry, +ry])
    for any fine-jewelry cut. Point (0, +ry) is 12 o'clock (pear tip / marquise tip).
    """
    if cut == "round":
        r = 0.5 * (rx + ry)
        return [(r * math.cos(2.0 * math.pi * i / n_pts), r * math.sin(2.0 * math.pi * i / n_pts)) for i in range(n_pts)]

    if cut in ("oval", "cabochon"):
        return [(rx * math.cos(2.0 * math.pi * i / n_pts), ry * math.sin(2.0 * math.pi * i / n_pts)) for i in range(n_pts)]

    if cut == "cushion":
        exp = 2.0 / 3.0
        pts: List[Tuple[float, float]] = []
        for i in range(n_pts):
            a = 2.0 * math.pi * i / n_pts
            ca, sa = math.cos(a), math.sin(a)
            pts.append((rx * math.copysign(abs(ca) ** exp, ca), ry * math.copysign(abs(sa) ** exp, sa)))
        return pts

    if cut == "emerald":
        c = min(rx, ry) * 0.28
        return [
            (rx - c, ry),
            (rx, ry - c),
            (rx, -ry + c),
            (rx - c, -ry),
            (-rx + c, -ry),
            (-rx, -ry + c),
            (-rx, ry - c),
            (-rx + c, ry),
        ]

    if cut == "radiant":
        c = min(rx, ry) * 0.22
        return [
            (rx, -ry + c),
            (rx, ry - c),
            (rx - c, ry),
            (-rx + c, ry),
            (-rx, ry - c),
            (-rx, -ry + c),
            (-rx + c, -ry),
            (rx - c, -ry),
        ]

    if cut == "princess":
        c = min(rx, ry) * 0.035
        return [
            (rx, -ry + c),
            (rx, ry - c),
            (rx - c, ry),
            (-rx + c, ry),
            (-rx, ry - c),
            (-rx, -ry + c),
            (-rx + c, -ry),
            (rx - c, -ry),
        ]

    if cut == "pear":
        # Authentic GIA pear: bottom elliptical belly (y <= y0) + C1-tangent quadratic Bézier wings to sharp tip (0, +ry)
        y0 = -0.22 * ry
        ry_b = y0 + ry  # 0.78 * ry
        n_q = max(8, n_pts // 4)
        pts = []
        # Right wing: bottom-mid (0, -ry) -> (rx, y0)
        for i in range(n_q):
            a = -0.5 * math.pi + (0.5 * math.pi) * (i / n_q)
            pts.append((rx * math.cos(a), y0 + ry_b * math.sin(a)))
        # Right upper Bézier: (rx, y0) -> ctrl (rx, y0 + 0.56*(ry-y0)) -> tip (0, ry)
        cy_ctrl = y0 + 0.56 * (ry - y0)
        for i in range(n_q):
            t = i / n_q
            u = 1.0 - t
            x = u * u * rx + 2.0 * u * t * rx
            y = u * u * y0 + 2.0 * u * t * cy_ctrl + t * t * ry
            pts.append((x, y))
        # Left upper Bézier: tip (0, ry) -> (-rx, y0)
        for i in range(n_q):
            t = i / n_q
            u = 1.0 - t
            x = 2.0 * u * t * (-rx) + t * t * (-rx)
            y = u * u * ry + 2.0 * u * t * cy_ctrl + t * t * y0
            pts.append((x, y))
        # Left belly: (-rx, y0) -> bottom-mid (0, -ry)
        for i in range(n_q):
            a = math.pi + (0.5 * math.pi) * (i / n_q)
            pts.append((rx * math.cos(a), y0 + ry_b * math.sin(a)))
        return _ensure_ccw_2d(pts)

    if cut == "marquise":
        # Two symmetric exact circular arcs meeting sharply at (0, +ry) and (0, -ry), widest at (+/-rx, 0)
        safe_rx = max(1e-4, rx)
        safe_ry = max(safe_rx * 1.08, ry)
        xc = (safe_ry * safe_ry - safe_rx * safe_rx) / (2.0 * safe_rx)
        rad = (safe_ry * safe_ry + safe_rx * safe_rx) / (2.0 * safe_rx)
        phi_max = math.asin(min(0.9999, safe_ry / rad))
        n_half = max(12, n_pts // 2)
        pts = []
        # Right arc: bottom tip -> top tip (CCW)
        for i in range(n_half):
            phi = -phi_max + (2.0 * phi_max) * (i / n_half)
            pts.append((rad * math.cos(phi) - xc, rad * math.sin(phi)))
        # Left arc: top tip -> bottom tip (CCW)
        for i in range(n_half):
            phi = phi_max - (2.0 * phi_max) * (i / n_half)
            pts.append((-(rad * math.cos(phi) - xc), rad * math.sin(phi)))
        return _ensure_ccw_2d(pts)

    return [(rx * math.cos(2.0 * math.pi * i / n_pts), ry * math.sin(2.0 * math.pi * i / n_pts)) for i in range(n_pts)]


def _outline_point_at(cut: CutType, rx: float, ry: float, t: float) -> Tuple[float, float]:
    """Parametric closed 2D outline in XY at t in [0, 1)."""
    a = 2.0 * math.pi * t
    ca, sa = math.cos(a), math.sin(a)
    if cut == "round":
        r = 0.5 * (rx + ry)
        return (r * ca, r * sa)
    if cut == "oval":
        return (rx * ca, ry * sa)
    if cut == "cushion":
        exp = 2.0 / 3.0
        return (
            rx * math.copysign(abs(ca) ** exp, ca),
            ry * math.copysign(abs(sa) ** exp, sa),
        )
    if cut in ("pear", "marquise", "princess", "radiant", "emerald"):
        poly = make_cut_outline_polygon_2d(cut, rx, ry, n_pts=96)
        return _sample_polyline_at(poly, t)
    return (rx * ca, ry * sa)


def _outline_center_bias(cut: CutType, ry: float) -> Tuple[float, float]:
    """Shift table/culet center slightly toward belly on asymmetric cuts (pear) to avoid facet inversion."""
    if cut == "pear":
        return (0.0, -0.18 * ry)
    return (0.0, 0.0)


def _side_xy(a: Vec3, b: Vec3, p: Vec3) -> float:
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


class _FacetMeshBuilder:
    """Collects oriented watertight triangles and guarantees outward normals."""

    def __init__(self) -> None:
        self.verts: List[Vec3] = []
        self.tris: List[Tuple[int, int, int]] = []
        self._vmap: dict[Tuple[int, int, int], int] = {}

    def _idx(self, p: Vec3) -> int:
        key = (int(round(p[0] * 1e5)), int(round(p[1] * 1e5)), int(round(p[2] * 1e5)))
        idx = self._vmap.get(key)
        if idx is None:
            idx = len(self.verts)
            self.verts.append((float(p[0]), float(p[1]), float(p[2])))
            self._vmap[key] = idx
        return idx

    def tri(self, a: Vec3, b: Vec3, c: Vec3) -> None:
        ia, ib, ic = self._idx(a), self._idx(b), self._idx(c)
        if ia != ib and ib != ic and ia != ic:
            self.tris.append((ia, ib, ic))

    def quad(self, a: Vec3, b: Vec3, c: Vec3, d: Vec3) -> None:
        self.tri(a, b, c)
        self.tri(a, c, d)

    def fan(self, center: Vec3, ring: List[Vec3], flip: bool = False) -> None:
        n = len(ring)
        for i in range(n):
            a, b = ring[i], ring[(i + 1) % n]
            if flip:
                self.tri(center, b, a)
            else:
                self.tri(center, a, b)

    def strip(self, ring_a: List[Vec3], ring_b: List[Vec3], flip: bool = False) -> None:
        n = len(ring_a)
        for i in range(n):
            j = (i + 1) % n
            if flip:
                self.quad(ring_a[i], ring_b[i], ring_b[j], ring_a[j])
            else:
                self.quad(ring_a[i], ring_a[j], ring_b[j], ring_b[i])

    def build_trimesh(self) -> trimesh.Trimesh:
        v = np.asarray(self.verts, dtype=np.float64)
        f = np.asarray(self.tris, dtype=np.int64)
        tm = trimesh.Trimesh(vertices=v, faces=f, process=True)
        trimesh.repair.fix_winding(tm)
        if tm.volume < 0:
            tm.invert()
        return tm


def _ensure_ccw_2d(pts: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    area2 = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    return list(reversed(pts)) if area2 < 0 else list(pts)


def build_brilliant_local(
    cut: CutType,
    width_x: float,
    length_y: float,
    depth: float,
    detail: str = "high",
    pavilion_tiers: int = 1,
) -> trimesh.Trimesh:
    """
    Build a local-space multi-facet Brilliant (57-facet round/oval/pear/marquise or
    chevron-pavilion cushion/radiant/princess) centered at girdle (0,0,0), table facing +Z.
    """
    rx = width_x * 0.5
    ry = length_y * 0.5
    ref_w = min(width_x, length_y)

    g = max(0.025, min(0.06 * ref_w, 0.03 * ref_w))
    crown = max(g * 1.2, min(depth * 0.36, 0.165 * ref_w if cut == "round" else 0.18 * ref_w))
    pav = max(0.15, depth - crown)
    if cut == "princess":
        tr = 0.68
    elif cut == "radiant":
        tr = 0.64
    elif cut == "round":
        tr = 0.56
    else:
        tr = 0.59

    z_t = crown
    z_gu = g * 0.5
    z_gl = -g * 0.5
    z_c = -pav

    cx_off, cy_off = _outline_center_bias(cut, ry)
    poly_cache = make_cut_outline_polygon_2d(cut, rx, ry, n_pts=96) if cut in ("pear", "marquise", "princess", "radiant", "emerald") else None

    def at_girdle(t: float) -> Tuple[float, float]:
        if poly_cache is not None:
            return _sample_polyline_at(poly_cache, t)
        return _outline_point_at(cut, rx, ry, t)

    def at(t: float, r_scale: float, z: float) -> Vec3:
        x, y = at_girdle(t)
        return (cx_off + (x - cx_off) * r_scale, cy_off + (y - cy_off) * r_scale, z)

    k = 8
    m = 3 if detail == "high" else 1
    n_girdle = 2 * k * m

    mb = _FacetMeshBuilder()
    table_center: Vec3 = (cx_off, cy_off, z_t)
    culet_center: Vec3 = (cx_off, cy_off, z_c)

    gu = [at(j / n_girdle, 1.0, z_gu) for j in range(n_girdle)]
    gl = [at(j / n_girdle, 1.0, z_gl) for j in range(n_girdle)]

    # ---- Crown: table + k stars + k kite bezels + 2k upper-girdle facets ----
    sr = tr + 0.50 * (1.0 - tr)
    z_cone_sr = z_gu + (z_t - z_gu) * (1.0 - sr) / (1.0 - tr)
    z_s = z_cone_sr + 0.12 * (z_t - z_cone_sr)

    T = [at(i / k, tr, z_t) for i in range(k)]
    S = [at((i + 0.5) / k, sr, z_s) for i in range(k)]

    mb.fan(table_center, T, flip=False)
    for i in range(k):
        ti = T[i]
        ti1 = T[(i + 1) % k]
        si = S[i]
        s_prev = S[(i - 1) % k]
        mb.tri(ti, si, ti1)
        g_main = gu[(2 * i * m) % n_girdle]
        if _side_xy(s_prev, si, ti) * _side_xy(s_prev, si, g_main) < 0:
            mb.tri(s_prev, g_main, si)
            mb.tri(s_prev, si, ti)
        else:
            mb.tri(ti, s_prev, g_main)
            mb.tri(ti, g_main, si)
        for j in range(2 * i * m, 2 * (i + 1) * m):
            mb.tri(si, gu[j % n_girdle], gu[(j + 1) % n_girdle])

    # ---- Girdle band ----
    mb.strip(gu, gl, flip=True)

    # ---- Pavilion ----
    if pavilion_tiers >= 2 and detail == "high":
        n_chev = 2 * k
        rows: List[List[Vec3]] = []
        for r_idx in range(1, pavilion_tiers + 1):
            row: List[Vec3] = []
            for i in range(n_chev):
                t = i / n_chev
                f = (r_idx if i % 2 == 0 else r_idx - 0.48) / (pavilion_tiers + 0.35)
                z_val = z_c + (z_gl - z_c) * (f ** 1.2)
                row.append(at(t, f, z_val))
            rows.append(row)
        mb.fan(culet_center, rows[0], flip=True)
        for r_idx in range(len(rows) - 1):
            mb.strip(rows[r_idx], rows[r_idx + 1], flip=False)
        outer = rows[-1]
        for i in range(n_chev):
            a_o = outer[i]
            b_o = outer[(i + 1) % n_chev]
            g0 = i * m
            g1 = (i + 1) * m
            for j in range(g0, g1):
                mb.tri(a_o, gl[(j + 1) % n_girdle], gl[j % n_girdle])
            mb.tri(a_o, b_o, gl[g1 % n_girdle])
    else:
        lg = 0.78
        Lp: List[Vec3] = []
        for i in range(k):
            g_mid = gl[((2 * i + 1) * m) % n_girdle]
            f = 1.0 - lg
            Lp.append((
                culet_center[0] + f * (g_mid[0] - culet_center[0]),
                culet_center[1] + f * (g_mid[1] - culet_center[1]),
                culet_center[2] + f * (g_mid[2] - culet_center[2]),
            ))
        for i in range(k):
            g_main = gl[(2 * i * m) % n_girdle]
            l_prev = Lp[(i - 1) % k]
            l_cur = Lp[i]
            mb.tri(culet_center, g_main, l_prev)
            mb.tri(culet_center, l_cur, g_main)
            for j in range(2 * i * m, 2 * (i + 1) * m):
                mb.tri(l_cur, gl[(j + 1) % n_girdle], gl[j % n_girdle])

    return mb.build_trimesh()


def build_step_cut_from_polygon(
    girdle_2d: List[Tuple[float, float]],
    z_girdle: float,
    depth: float,
    crown_rows: int = 3,
    pav_rows: int = 3,
    table_ratio: float = 0.62,
) -> trimesh.Trimesh:
    """
    Build an authentic multi-tier Step Cut ("Hall of Mirrors") for Emerald or Tapered Baguette,
    with nonlinearly bowed crown/pavilion rows closing onto a crisp keel line.
    """
    poly = _ensure_ccw_2d(girdle_2d)
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)

    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    span = min(max(xs) - min(xs), max(ys) - min(ys))
    g = max(0.03, min(0.08, 0.04 * span))
    crown = max(g * 1.4, min(depth * 0.34, depth * 0.28))
    pav = max(0.15, depth - crown)

    z_t = z_girdle + crown
    z_gu = z_girdle + g * 0.5
    z_gl = z_girdle - g * 0.5
    z_c = z_girdle - pav

    def scaled_ring(scale_xy: float, z: float, keel_bias: float = 0.0) -> List[Vec3]:
        if keel_bias > 0.0 and len(poly) == 4:
            m0 = (0.5 * (poly[0][0] + poly[1][0]), 0.5 * (poly[0][1] + poly[1][1]))
            m1 = (0.5 * (poly[2][0] + poly[3][0]), 0.5 * (poly[2][1] + poly[3][1]))
            dx, dy = m1[0] - m0[0], m1[1] - m0[1]
            mag = math.hypot(dx, dy) or 1.0
            ux, uy = dx / mag, dy / mag
            vx, vy = -uy, ux
            out: List[Vec3] = []
            for x, y in poly:
                rx, ry = x - cx, y - cy
                du = rx * ux + ry * uy
                dv = rx * vx + ry * vy
                su = max(scale_xy, keel_bias * 0.52)
                sv = max(0.04, scale_xy)
                out.append((cx + du * su * ux + dv * sv * vx, cy + du * su * uy + dv * sv * vy, z))
            return out
        return [(cx + (x - cx) * scale_xy, cy + (y - cy) * scale_xy, z) for (x, y) in poly]

    mb = _FacetMeshBuilder()
    gu = scaled_ring(1.0, z_gu)
    gl = scaled_ring(1.0, z_gl)

    prev = gu
    for r_idx in range(1, crown_rows + 1):
        f = r_idx / crown_rows
        rise = 1.0 - (1.0 - f) ** 1.6
        sc = 1.0 - f * (1.0 - table_ratio)
        nxt = scaled_ring(sc, z_gu + (z_t - z_gu) * rise)
        mb.strip(prev, nxt, flip=False)
        prev = nxt
    mb.fan((cx, cy, z_t), prev, flip=False)

    mb.strip(gu, gl, flip=True)

    prev = gl
    for r_idx in range(1, pav_rows + 1):
        f = r_idx / pav_rows
        drop = 1.0 - (1.0 - f) ** 1.5
        sc = max(0.04, 1.0 - f * 0.96)
        nxt = scaled_ring(sc, z_gl + (z_c - z_gl) * drop, keel_bias=f)
        mb.strip(prev, nxt, flip=True)
        prev = nxt
    mb.fan((cx, cy, z_c), prev, flip=True)

    return mb.build_trimesh()


def _rodrigues_from_z(normal: Tuple[float, float, float]) -> np.ndarray:
    """Return 3x3 rotation matrix mapping +Z=(0,0,1) onto unit `normal` via shortest arc."""
    n = np.asarray(normal, dtype=np.float64)
    mag = float(np.linalg.norm(n))
    if mag < 1e-12:
        return np.eye(3, dtype=np.float64)
    n /= mag
    z = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    dot = float(np.clip(np.dot(z, n), -1.0, 1.0))
    if dot > 1.0 - 1e-9:
        return np.eye(3, dtype=np.float64)
    if dot < -1.0 + 1e-9:
        return np.diag([1.0, -1.0, -1.0])
    v = np.cross(z, n)
    s = float(np.linalg.norm(v))
    vx = np.array([
        [0.0, -v[2], v[1]],
        [v[2], 0.0, -v[0]],
        [-v[1], v[0], 0.0],
    ], dtype=np.float64)
    return np.eye(3) + vx + (vx @ vx) * ((1.0 - dot) / (s * s))


def _transform_mesh_to_stone(tm: trimesh.Trimesh, stone: StoneInstance) -> trimesh.Trimesh:
    """Place a local-origin (+Z table) gemstone mesh onto stone's world 3D center and normal."""
    cx, cy, cz = stone.center
    nx, ny, nz = stone.normal
    mat = np.eye(4, dtype=np.float64)
    if stone.group.startswith("shank") or stone.group == "cluster":
        # Rotate cleanly around +Y by angle_deg (preserves marquise tangent orientation on shank)
        rad = math.radians(stone.angle_deg)
        c, s = math.cos(rad), math.sin(rad)
        mat[0, 0], mat[0, 2] = c, s
        mat[2, 0], mat[2, 2] = -s, c
    elif abs(nz - 1.0) > 1e-5:
        # Tilted halo stone: shortest-arc Rodrigues rotation from +Z onto exact 3D outward normal
        mat[:3, :3] = _rodrigues_from_z((nx, ny, nz))
    mat[0, 3], mat[1, 3], mat[2, 3] = cx, cy, cz
    tm_copy = tm.copy()
    tm_copy.apply_transform(mat)
    return tm_copy


def _rotate_world_step_cut_by_normal(tm: trimesh.Trimesh, stone: StoneInstance) -> trimesh.Trimesh:
    """Rotate a world-space XY step-cut mesh around stone's girdle center to match its tilted normal."""
    nx, ny, nz = stone.normal
    if abs(nz - 1.0) <= 1e-5:
        return tm
    cx, cy, cz = stone.center
    rot = _rodrigues_from_z((nx, ny, nz))
    tm_copy = tm.copy()
    v = tm_copy.vertices - np.array([cx, cy, cz], dtype=np.float64)
    tm_copy.vertices = (v @ rot.T) + np.array([cx, cy, cz], dtype=np.float64)
    return tm_copy


def _cluster_baguette_local_quad(stone: StoneInstance) -> List[Tuple[float, float]]:
    hx = stone.width_mm * 0.5
    hy_in = (stone.width_inner_mm or stone.length_mm * 1.15) * 0.5
    hy_out = (stone.width_outer_mm or stone.length_mm * 0.78) * 0.5
    if stone.angle_deg >= 0.0:
        return [(-hx, -hy_in), (hx, -hy_out), (hx, hy_out), (-hx, hy_in)]
    return [(-hx, -hy_out), (hx, -hy_in), (hx, hy_in), (-hx, hy_out)]


def build_cabochon_local(
    width_x: float,
    length_y: float,
    depth: float,
    n_u: int = 64,
    n_v_dome: int = 22,
    n_v_base: int = 6,
) -> trimesh.Trimesh:
    """
    Build a high-resolution, silky-smooth high-dome fine-jewelry Cabochon
    (Manual v1.0 Ch. 2.2: high elliptical dome 40–65% H/W, soft girdle band,
    gently convex underside for clean gallery seating & light entry).
    Centered at girdle z=0, dome apex facing +Z.
    """
    rx = width_x * 0.5
    ry = length_y * 0.5
    g = max(0.18, min(0.42, depth * 0.08))
    crown_h = max(0.8, depth * 0.78)
    base_h = max(0.22, depth - crown_h - g)

    z_gu = g * 0.5
    z_gl = -g * 0.5

    angles = [2.0 * math.pi * i / n_u for i in range(n_u)]
    ca = [math.cos(a) for a in angles]
    sa = [math.sin(a) for a in angles]

    def ellipse_ring(r_scale: float, z: float) -> List[Vec3]:
        return [(rx * r_scale * ca[i], ry * r_scale * sa[i], z) for i in range(n_u)]

    mb = _FacetMeshBuilder()

    # Smooth high-dome crown rings (superellipsoid profile with lush full shoulders)
    crown_rings: List[List[Vec3]] = []
    for j in range(n_v_dome):
        # theta in [0, pi/2) -> last ring near apex then fan to apex
        theta = (0.5 * math.pi) * (j / n_v_dome)
        r_sc = max(0.02, math.cos(theta) ** 0.90)
        z_val = z_gu + crown_h * (math.sin(theta) ** 0.94)
        crown_rings.append(ellipse_ring(r_sc, z_val))

    for j in range(len(crown_rings) - 1):
        mb.strip(crown_rings[j], crown_rings[j + 1], flip=False)
    apex: Vec3 = (0.0, 0.0, z_gu + crown_h)
    mb.fan(apex, crown_rings[-1], flip=False)

    # Girdle band (z_gu -> z_gl)
    gl_ring = ellipse_ring(1.0, z_gl)
    mb.strip(crown_rings[0], gl_ring, flip=True)

    # Gently convex underside (double-cabochon subtle belly for secure gallery seating)
    base_rings: List[List[Vec3]] = [gl_ring]
    for j in range(1, n_v_base):
        theta = (0.5 * math.pi) * (j / n_v_base)
        r_sc = max(0.04, math.cos(theta))
        z_val = z_gl - base_h * math.sin(theta)
        base_rings.append(ellipse_ring(r_sc, z_val))

    for j in range(len(base_rings) - 1):
        mb.strip(base_rings[j], base_rings[j + 1], flip=True)
    bot_center: Vec3 = (0.0, 0.0, z_gl - base_h)
    mb.fan(bot_center, base_rings[-1], flip=True)

    return mb.build_trimesh()


def build_gem_trimesh(stone: StoneInstance) -> trimesh.Trimesh:
    """Build world-space, watertight, multi-faceted (or smooth cabochon) Trimesh for any StoneInstance."""
    if stone.cut == "cabochon":
        local = build_cabochon_local(stone.width_mm, stone.length_mm, stone.depth_mm)
        return _transform_mesh_to_stone(local, stone)

    if stone.cut == "tapered_baguette" and stone.group == "cluster":
        local_quad = _cluster_baguette_local_quad(stone)
        tm = build_step_cut_from_polygon(
            local_quad,
            z_girdle=0.0,
            depth=stone.depth_mm,
            crown_rows=2,
            pav_rows=2,
            table_ratio=0.62,
        )
        return _transform_mesh_to_stone(tm, stone)

    if stone.cut == "tapered_baguette" and len(stone.polygon_2d) == 4:
        tm = build_step_cut_from_polygon(
            stone.polygon_2d,
            z_girdle=stone.center[2],
            depth=stone.depth_mm,
            crown_rows=2,
            pav_rows=2,
            table_ratio=0.60,
        )
        return _rotate_world_step_cut_by_normal(tm, stone)

    if stone.cut == "emerald" and stone.group == "main" and len(stone.polygon_2d) >= 4:
        return build_step_cut_from_polygon(
            stone.polygon_2d,
            z_girdle=stone.center[2],
            depth=stone.depth_mm,
            crown_rows=3,
            pav_rows=3,
            table_ratio=0.64,
        )

    if stone.cut == "emerald":
        local_poly = make_cut_outline_polygon_2d("emerald", stone.width_mm * 0.5, stone.length_mm * 0.5)
        tm = build_step_cut_from_polygon(
            local_poly,
            z_girdle=0.0,
            depth=stone.depth_mm,
            crown_rows=3 if stone.group in ("main", "cluster") else 2,
            pav_rows=3 if stone.group in ("main", "cluster") else 2,
            table_ratio=0.64,
        )
        return _transform_mesh_to_stone(tm, stone)

    is_hero = stone.group in ("main", "cluster")
    detail = "high" if is_hero else "low"
    pav_tiers = 2 if (is_hero and stone.cut in ("cushion", "radiant", "princess")) else 1
    local = build_brilliant_local(
        stone.cut,
        stone.width_mm,
        stone.length_mm,
        stone.depth_mm,
        detail=detail,
        pavilion_tiers=pav_tiers,
    )
    return _transform_mesh_to_stone(local, stone)


def exact_carat_from_mesh(tm: trimesh.Trimesh, gem_id: str) -> float:
    """Compute exact gemstone carat weight via Divergence Theorem mesh volume."""
    gem = GEMSTONES.get(gem_id, GEMSTONES["diamond"])
    vol_mm3 = abs(float(tm.volume))
    return round((vol_mm3 * gem.sg / 1000.0) * 5.0, 4)


def make_flat_shaded_gem(tm: trimesh.Trimesh) -> trimesh.Trimesh:
    """Unweld vertices per face so WebGL/3D viewers render razor-sharp faceted reflections."""
    verts = tm.vertices[tm.faces].reshape(-1, 3)
    faces = np.arange(len(verts), dtype=np.int64).reshape(-1, 3)
    return trimesh.Trimesh(vertices=verts, faces=faces, process=False)


def build_seat_and_azure_cutter_manifold(
    stone: StoneInstance,
    radial_oversize_mm: float = 0.03,
    azure_ratio: float = 0.60,
    through_depth_mm: float = 2.6,
    casting_mode: bool = True,
) -> m3d.Manifold:
    """
    Build JewelCraft-standard 3-zone casting cutter aligned 100% coaxially with any 3D stone normal
    (including tilted inner/outer halos at 14° / 24° and cluster/shank stones).
    """
    depth = stone.depth_mm
    pav_h = depth * 0.68
    z_top_cut = 0.12 if casting_mode else -0.04

    def ring_from_poly(poly: List[Tuple[float, float]], scale: float, z: float, cx: float, cy: float) -> List[Vec3]:
        return [(cx + (x - cx) * scale, cy + (y - cy) * scale, z) for (x, y) in poly]

    mb = _FacetMeshBuilder()

    if stone.cut == "tapered_baguette" and stone.group == "cluster":
        local_quad = _ensure_ccw_2d(_cluster_baguette_local_quad(stone))
        # gallery_cad_v1_0.md §2.3: seat cut depth strictly <= 25% of prong diameter
        over = min(0.03, radial_oversize_mm) if casting_mode else 0.0
        scale_over = 1.0 + (2.0 * over) / max(0.8, min(stone.width_mm, stone.length_mm))
        z_main_top = 0.20 if casting_mode else 0.04
        levels = [
            ring_from_poly(local_quad, 0.72 * scale_over, -pav_h * 0.55, 0.0, 0.0),
            ring_from_poly(local_quad, 0.90 * scale_over, -0.22, 0.0, 0.0),
            ring_from_poly(local_quad, 0.99 * scale_over, -0.04, 0.0, 0.0),
            ring_from_poly(local_quad, 0.99 * scale_over, z_main_top, 0.0, 0.0),
            ring_from_poly(local_quad, 0.90 * scale_over, z_main_top + 0.14, 0.0, 0.0),
        ]
        mb.fan((0.0, 0.0, -pav_h * 0.55), levels[0], flip=True)
        for i in range(len(levels) - 1):
            mb.strip(levels[i], levels[i + 1], flip=False)
        mb.fan((0.0, 0.0, z_main_top + 0.14), levels[-1], flip=False)
        tm = _transform_mesh_to_stone(mb.build_trimesh(), stone)
    elif stone.cut == "tapered_baguette" and len(stone.polygon_2d) == 4:
        poly = _ensure_ccw_2d(stone.polygon_2d)
        cx = sum(p[0] for p in poly) / 4.0
        cy = sum(p[1] for p in poly) / 4.0
        z0 = stone.center[2]
        s_seat = 0.94 if casting_mode else 0.90
        levels = [
            ring_from_poly(poly, azure_ratio, z0 - through_depth_mm, cx, cy),
            ring_from_poly(poly, azure_ratio, z0 - pav_h * 0.85, cx, cy),
            ring_from_poly(poly, 0.80, z0 - pav_h * 0.40, cx, cy),
            ring_from_poly(poly, s_seat, z0 - 0.05, cx, cy),
            ring_from_poly(poly, s_seat, z0 + z_top_cut, cx, cy),
        ]
        mb.fan((cx, cy, z0 - through_depth_mm), levels[0], flip=True)
        for i in range(len(levels) - 1):
            mb.strip(levels[i], levels[i + 1], flip=False)
        mb.fan((cx, cy, z0 + z_top_cut), levels[-1], flip=False)
        tm = _rotate_world_step_cut_by_normal(mb.build_trimesh(), stone)
    else:
        over = min(0.03, radial_oversize_mm) if (casting_mode and stone.group in ("main", "cluster")) else (radial_oversize_mm if casting_mode else -0.02)
        rx = max(0.25, (stone.width_mm + 2.0 * over) * 0.5)
        ry = max(0.25, (stone.length_mm + 2.0 * over) * 0.5)
        n_pts = 24 if stone.group in ("main", "cluster") else 16
        poly = make_cut_outline_polygon_2d(stone.cut, rx, ry, n_pts=n_pts)
        poly = _ensure_ccw_2d(poly)

        if stone.group in ("main", "cluster"):
            z_main_top = (depth * 0.40 if stone.cut == "cabochon" else 0.24) if casting_mode else 0.04
            pav_cut = (depth * 0.22) if stone.cut == "cabochon" else (pav_h * 0.52)
            r_top_sc = 0.995 if stone.cut == "cabochon" else 0.985
            levels = [
                ring_from_poly(poly, 0.70, -pav_cut, 0.0, 0.0),
                ring_from_poly(poly, 0.90, -min(0.24, pav_cut * 0.62), 0.0, 0.0),
                ring_from_poly(poly, r_top_sc, -0.04, 0.0, 0.0),
                ring_from_poly(poly, r_top_sc, z_main_top, 0.0, 0.0),
                ring_from_poly(poly, 0.88, z_main_top + 0.14, 0.0, 0.0),
            ]
            z_bot, z_top = -pav_cut, z_main_top + 0.14
        else:
            hole_depth = through_depth_mm if not stone.group.startswith("shank") else 2.2
            levels = [
                ring_from_poly(poly, azure_ratio, -hole_depth, 0.0, 0.0),
                ring_from_poly(poly, azure_ratio, -pav_h * 0.78, 0.0, 0.0),
                ring_from_poly(poly, 0.82, -pav_h * 0.36, 0.0, 0.0),
                ring_from_poly(poly, 0.94, -0.05, 0.0, 0.0),
                ring_from_poly(poly, 0.94, z_top_cut, 0.0, 0.0),
            ]
            z_bot, z_top = -hole_depth, z_top_cut

        mb.fan((0.0, 0.0, z_bot), levels[0], flip=True)
        for i in range(len(levels) - 1):
            mb.strip(levels[i], levels[i + 1], flip=False)
        mb.fan((0.0, 0.0, z_top), levels[-1], flip=False)
        tm = _transform_mesh_to_stone(mb.build_trimesh(), stone)

    mesh = m3d.Mesh(
        vert_properties=np.asarray(tm.vertices, dtype=np.float32),
        tri_verts=np.asarray(tm.faces, dtype=np.uint32),
    )
    mesh.merge()
    return m3d.Manifold(mesh)
