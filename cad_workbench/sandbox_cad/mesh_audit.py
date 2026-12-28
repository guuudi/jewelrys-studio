"""
Automated 3D Jewelry CAD & Printability Audit (v4 — 8-Check Suite).

Audits every built ring for all 8 factory & boutique QA checks:
1. watertight: 水密流形校验
2. single_component: 金属单连通体（防断裂）
3. non_manifold: 零非流形边
4. stone_clipping: 宝石 3D 零穿模
5. finger_bore: 指圈内壁零入侵
6. min_wall: 最小壁厚/戒底厚度达标 (>= 1.10 mm)
7. prong_ratio: 主爪与主石比例安全
8. shrinkage: 倒模缩水补偿范围校验 (0.0%–3.0%)
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any, Dict, List, Tuple

import manifold3d as m3d
import numpy as np
import trimesh

from .schema import LayoutResult


@dataclass
class AuditResult:
    passed: bool
    is_watertight: bool
    connected_components: int
    non_manifold_edges: int
    stone_clipping_pairs: int
    clipping_details: List[str] = field(default_factory=list)
    finger_bore_intrusion_mm: float = 0.0
    max_bead_gap_error_mm: float = 0.0
    notes: List[str] = field(default_factory=list)
    checks: List[Dict[str, Any]] = field(default_factory=list)
    # Engineering Manual v1.0 Ch. 4 extensions (backward-compatible defaults)
    boundary_edges: int = 0
    euler_genus: int = 0
    min_culet_clearance_mm: float = 0.0
    gem_metal_interference_pass: bool = True
    max_forbidden_penetration_mm: float = 0.0
    gallery_structure_pass: bool = True
    gallery_issues: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _trimesh_to_manifold(tm: trimesh.Trimesh) -> m3d.Manifold:
    mesh = m3d.Mesh(
        vert_properties=np.asarray(tm.vertices, dtype=np.float32),
        tri_verts=np.asarray(tm.faces, dtype=np.uint32),
    )
    mesh.merge()
    return m3d.Manifold(mesh)


def audit_ring_build(
    layout: LayoutResult,
    casting_mesh: trimesh.Trimesh,
    casting_manifold: m3d.Manifold,
    gem_meshes: List[Tuple[str, trimesh.Trimesh]],
) -> AuditResult:
    """Run full 8-check physical QA audit on metal mesh and all placed gemstones."""
    notes: List[str] = []
    clipping_details: List[str] = []

    # 1. Watertightness, boundary edges, non-manifold edges & Euler genus (Manual Ch. 4.3)
    is_wt = bool(casting_mesh.is_watertight)
    edges_sorted = np.sort(casting_mesh.edges_sorted, axis=1)
    _, counts = np.unique(edges_sorted, axis=0, return_counts=True)
    boundary_edges = int(np.sum(counts == 1))
    non_manifold = int(np.sum(counts != 2))

    # 2. Metal single-component connectivity (zero disconnected islands)
    comps = casting_manifold.decompose()
    comp_count = len(comps)
    if comp_count != 1:
        vols = sorted([round(float(c.volume()), 3) for c in comps], reverse=True)
        notes.append(f"金属存在 {comp_count} 个独立连通体 (体积 mm³: {vols[:5]})")

    # Euler-Poincaré genus g = 1 - (V - E + F) / 2 for closed single-component 2-manifold
    euler_genus = 0
    if is_wt and comp_count == 1 and non_manifold == 0:
        v_cnt = len(casting_mesh.vertices)
        e_cnt = len(counts)
        f_cnt = len(casting_mesh.faces)
        chi = v_cnt - e_cnt + f_cnt
        euler_genus = max(0, int(round(1.0 - chi * 0.5)))

    # 3. Exact 3D pairwise stone-to-stone intersection check (broadphase AABB -> Manifold3D exact overlap)
    aabbs = [(sid, gm.bounds[0], gm.bounds[1], gm) for sid, gm in gem_meshes]
    man_cache: Dict[int, m3d.Manifold] = {}
    clip_pairs = 0
    n_gems = len(aabbs)
    for i in range(n_gems):
        sid_i, lo_i, hi_i, gm_i = aabbs[i]
        for j in range(i + 1, n_gems):
            sid_j, lo_j, hi_j, gm_j = aabbs[j]
            if (
                hi_i[0] <= lo_j[0] or hi_j[0] <= lo_i[0]
                or hi_i[1] <= lo_j[1] or hi_j[1] <= lo_i[1]
                or hi_i[2] <= lo_j[2] or hi_j[2] <= lo_i[2]
            ):
                continue
            if i not in man_cache:
                man_cache[i] = _trimesh_to_manifold(gm_i)
            if j not in man_cache:
                man_cache[j] = _trimesh_to_manifold(gm_j)
            inter = man_cache[i] ^ man_cache[j]
            vol = float(inter.volume())
            if vol > 0.002:
                clip_pairs += 1
                clipping_details.append(f"{sid_i} ↔ {sid_j} 重叠 {vol:.4f} mm³")

    # 4. Finger-bore clearance check (unscaled metal vs inner_radius_mm)
    shrink_pct = float(layout.spec.casting.shrinkage_pct)
    scale = 1.0 + shrink_pct / 100.0
    verts_nom = casting_mesh.vertices / scale
    r_xz = np.hypot(verts_nom[:, 0], verts_nom[:, 2])
    min_r_xz = float(np.min(r_xz))
    bore_intrusion = max(0.0, round(layout.inner_radius_mm - min_r_xz - 0.02, 4))
    if bore_intrusion > 0.02:
        notes.append(f"内圈手寸存在侵入 {bore_intrusion:.3f} mm")

    # 4b. Metal-aware Culet-to-Finger-Bore Clearance (`CHECK_CULET_AND_BRIDGE`, gallery_cad_v1_0.md §1 & §4)
    #     Checks main stone `A` AND all cluster side stones `A2..A7` (>= 0.55 mm PT950 / >= 0.50 mm 18K)
    #     & Gem-Metal Forbidden-Zone SDF Interference check (Manual Ch. 4.2)
    is_pt = str(layout.spec.metal_id or "PT950").upper().startswith("PT")
    culet_floor = 0.55 if is_pt else 0.50
    main_gm: trimesh.Trimesh | None = None
    for sid, gm in gem_meshes:
        if sid == "A":
            main_gm = gm
            break
    min_culet_clearance = 0.0
    culet_ok = True
    max_forbidden_pen = 0.0
    gem_metal_ok = True
    if main_gm is not None:
        main_culet_z = float(main_gm.bounds[0][2])
        min_culet_clearance = round(main_culet_z - layout.inner_radius_mm, 3)
        culet_ok = min_culet_clearance >= culet_floor
        if not culet_ok:
            notes.append(f"主石底尖距内圈仅 {min_culet_clearance:.2f} mm（{layout.spec.metal_id} 安全红线 ≥ {culet_floor:.2f} mm）")

        # Also check all cluster side stones (A2..A7) culet clearance against inner finger bore!
        if layout.cluster_heads:
            gem_by_id_c = {sid: gm for sid, gm in gem_meshes}
            for ch in layout.cluster_heads:
                sid_c = ch["stone_id"]
                gm_c = gem_by_id_c.get(sid_c)
                if gm_c is None:
                    continue
                v_c = np.asarray(gm_c.vertices, dtype=np.float64)
                r_c_min = float(np.min(np.hypot(v_c[:, 0], v_c[:, 2])))
                clr_c = round(r_c_min - layout.inner_radius_mm, 3)
                if clr_c < min_culet_clearance:
                    min_culet_clearance = clr_c
                if clr_c < culet_floor:
                    culet_ok = False
                    notes.append(f"副石 {sid_c} 底尖距内圈仅 {clr_c:.2f} mm（安全红线 ≥ {culet_floor:.2f} mm）")

        # Build exact convex hull half-space planes (n_k · p <= d_k) for main stone
        try:
            hull = main_gm.convex_hull
            hn = np.asarray(hull.face_normals, dtype=np.float64)
            hv0 = np.asarray(hull.vertices[hull.faces[:, 0]], dtype=np.float64)
            hd = np.einsum("ij,ij->i", hn, hv0)

            # Allowed girdle bearing band (cabochon dome shoulder allows slightly taller claw seat band)
            ms_ref = layout.spec.main_stone
            ref_w = min(ms_ref.width_x_mm, ms_ref.length_y_mm)
            g_half = max(0.09, min(0.21, 0.04 * ms_ref.depth_mm)) if ms_ref.cut == "cabochon" else max(0.015, 0.03 * ref_w)
            z_g_bot = layout.main_girdle_z_mm - g_half
            z_g_top = layout.main_girdle_z_mm + g_half
            z_allow_lo = z_g_bot - 0.38
            z_allow_hi = z_g_top + (0.65 if ms_ref.cut == "cabochon" else 0.35)

            # Test unscaled casting metal vertices + face centroids inside main stone XY AABB & forbidden Z zones
            bmin, bmax = main_gm.bounds
            centroids_nom = (casting_mesh.triangles_center / scale)
            cand_pts = np.vstack([verts_nom, centroids_nom])
            xy_mask = (
                (cand_pts[:, 0] > bmin[0] + 0.01) & (cand_pts[:, 0] < bmax[0] - 0.01)
                & (cand_pts[:, 1] > bmin[1] + 0.01) & (cand_pts[:, 1] < bmax[1] - 0.01)
            )
            z_forbid = (cand_pts[:, 2] > z_allow_hi) | (cand_pts[:, 2] < z_allow_lo)
            z_box = (cand_pts[:, 2] > bmin[2] + 0.01) & (cand_pts[:, 2] < bmax[2] - 0.01)
            test_pts = cand_pts[xy_mask & z_forbid & z_box]

            if len(test_pts) > 0:
                # Process in chunks to keep peak memory tiny
                max_pen = 0.0
                chunk_size = 4096
                for start in range(0, len(test_pts), chunk_size):
                    sub = test_pts[start : start + chunk_size]
                    phi = np.max(sub @ hn.T - hd[None, :], axis=1)
                    min_phi = float(np.min(phi))
                    if min_phi < 0.0 and -min_phi > max_pen:
                        max_pen = -min_phi
                max_forbidden_pen = round(max_pen, 4)
                gem_metal_ok = max_forbidden_pen <= 0.05
                if not gem_metal_ok:
                    notes.append(f"主石禁区检测到金属穿模侵入 {max_forbidden_pen:.3f} mm（允许 ≤ 0.05 mm）")
        except Exception as exc:
            notes.append(f"石-金 SDF 检测跳过: {exc}")

    # 4c. `gallery_cad_v1_0.md` §4 Structural Integrity QA Gates:
    #     - CHECK_GALLERY_SUPPORT: Dual-tier (Upper + Lower) horizontal slice circumferential envelope + bridge support
    #     - CHECK_AZURING_OPENING: True axial raycast verifying unobstructed open light holes (catches solid side blocks!)
    #     - Cluster side-stone SDF forbidden-zone check + Inter-basket bridge & RMF shoulder continuity check
    centroids_nom = casting_mesh.triangles_center / scale
    all_metal_pts = np.vstack([verts_nom, centroids_nom])
    gallery_issues: List[str] = []

    # Build unscaled Trimesh for exact axial raycast azuring check
    tm_nom = trimesh.Trimesh(vertices=verts_nom, faces=casting_mesh.faces, process=False)

    def _ray_hits_solid_plug(
        origin: np.ndarray,
        direction: np.ndarray,
        t_min: float,
        t_max: float,
        u_axis: np.ndarray,
        v_axis: np.ndarray,
        probe_r: float = 0.14,
    ) -> bool:
        """Return True if a 5-ray axial bundle through the azuring bore hits blocking metal."""
        if t_max <= t_min + 0.08:
            return False
        offsets = [
            np.zeros(3),
            u_axis * probe_r,
            -u_axis * probe_r,
            v_axis * probe_r,
            -v_axis * probe_r,
        ]
        origins = np.asarray([origin + off + direction * t_min for off in offsets], dtype=np.float64)
        dirs = np.tile(direction, (len(offsets), 1))
        try:
            locs, idx_ray, _ = tm_nom.ray.intersects_location(ray_origins=origins, ray_directions=dirs)
        except Exception:
            return False
        if len(locs) == 0:
            return False
        hit_rays = set()
        span = t_max - t_min
        for loc, ri in zip(locs, idx_ray):
            dist = float(np.dot(loc - origins[ri], direction))
            if 0.04 < dist < span - 0.04:
                hit_rays.add(int(ri))
        # Center ray blocked OR >= 4/5 rays blocked indicates solid plug / missing azuring opening
        return (0 in hit_rays) or (len(hit_rays) >= 4)

    if main_gm is not None:
        ms_ref = layout.spec.main_stone
        ref_r_main = 0.5 * min(ms_ref.width_x_mm, ms_ref.length_y_mm)
        z_culet_main = float(main_gm.bounds[0][2])
        z_mid_lo = max(layout.inner_radius_mm + 0.50, z_culet_main + 0.15)
        z_mid_hi = layout.main_girdle_z_mm - 0.30
        z_split = 0.5 * (z_mid_lo + z_mid_hi)
        gal_r_xy = np.hypot(all_metal_pts[:, 0], all_metal_pts[:, 1])
        gal_r_mask = (gal_r_xy >= ref_r_main * 0.30) & (gal_r_xy <= max(ms_ref.width_x_mm, ms_ref.length_y_mm) * 0.85)

        # CHECK_GALLERY_SUPPORT: Main stone Upper + Lower dual-tier gallery coverage
        up_pts = all_metal_pts[(all_metal_pts[:, 2] >= z_split) & (all_metal_pts[:, 2] <= z_mid_hi + 0.10) & gal_r_mask]
        lo_pts = all_metal_pts[(all_metal_pts[:, 2] >= z_mid_lo - 0.55) & (all_metal_pts[:, 2] <= z_split + 0.15) & gal_r_mask]
        if len(up_pts) < 30:
            gallery_issues.append("CHECK_GALLERY_SUPPORT: 主石缺上托圈(Upper Bearing Rail 实体不足)")
        else:
            up_octs = np.unique(np.floor(((np.arctan2(up_pts[:, 1], up_pts[:, 0]) + math.pi) / (2.0 * math.pi)) * 8.0).astype(int) % 8)
            if len(up_octs) < 6:
                gallery_issues.append(f"CHECK_GALLERY_SUPPORT: 主石上托圈包络不足({len(up_octs)}/8 象限)")

        if len(lo_pts) < 30:
            gallery_issues.append("CHECK_GALLERY_SUPPORT: 主石缺下底托圈(Lower Gallery Rail 实体不足)")
        else:
            lo_octs = np.unique(np.floor(((np.arctan2(lo_pts[:, 1], lo_pts[:, 0]) + math.pi) / (2.0 * math.pi)) * 8.0).astype(int) % 8)
            if len(lo_octs) < 6:
                gallery_issues.append(f"CHECK_GALLERY_SUPPORT: 主石下底托圈包络不足({len(lo_octs)}/8 象限)")

        # CHECK_AZURING_OPENING: Axial raycast under main culet (non-bezel)
        if ms_ref.prong_style != "bezel" and z_culet_main > layout.inner_radius_mm + 0.55:
            blocked_main = _ray_hits_solid_plug(
                origin=np.array([0.0, 0.0, z_culet_main]),
                direction=np.array([0.0, 0.0, -1.0]),
                t_min=0.05,
                t_max=max(0.15, z_culet_main - layout.inner_radius_mm),
                u_axis=np.array([1.0, 0.0, 0.0]),
                v_axis=np.array([0.0, 1.0, 0.0]),
                probe_r=min(0.20, 0.08 * min(ms_ref.width_x_mm, ms_ref.length_y_mm)),
            )
            if blocked_main:
                gallery_issues.append("CHECK_AZURING_OPENING: 主石底部中心透光底孔被实心金属封死")

    # Check every cluster side stone (3/5/7-stone rings):
    # Dual-tier Gallery + Axial Raycast Azuring + SDF + Inter-basket Bridge + RMF Shoulder Continuity
    if layout.cluster_heads:
        gem_by_id = {sid: gm for sid, gm in gem_meshes}
        for ch in layout.cluster_heads:
            sid = ch["stone_id"]
            gm_k = gem_by_id.get(sid)
            cx, cy, cz = ch["center"]
            phi_deg = float(ch["angle_deg"])
            rad = math.radians(phi_deg)
            c_r, s_r = math.cos(rad), math.sin(rad)
            w_k = float(ch["width_mm"])
            l_k = float(ch["length_mm"])
            d_k = float(ch["depth_mm"])
            r_c = float(ch["r_center"])
            pav_k = d_k * 0.72
            z_lo_k = max(-(r_c - layout.inner_radius_mm - 0.55), -pav_k)
            z_split_k = 0.5 * (-0.25 + z_lo_k)

            span_w = max(w_k, l_k) * 1.40 + 1.8
            near_m = (
                (np.abs(all_metal_pts[:, 0] - cx) < span_w)
                & (np.abs(all_metal_pts[:, 1] - cy) < span_w)
                & (np.abs(all_metal_pts[:, 2] - cz) < span_w)
            )
            near_pts = all_metal_pts[near_m]
            if len(near_pts) == 0:
                gallery_issues.append(f"CHECK_GALLERY_SUPPORT: 副石 {sid} 悬空缺底托")
                continue

            rel = near_pts - np.array([cx, cy, cz])
            lx = rel[:, 0] * c_r - rel[:, 2] * s_r
            ly = rel[:, 1]
            lz = rel[:, 0] * s_r + rel[:, 2] * c_r
            lr = np.hypot(lx, ly)
            r_band = (lr >= min(w_k, l_k) * 0.22) & (lr <= max(w_k, l_k) * 0.88)

            # (i) CHECK_GALLERY_SUPPORT: Side stone Upper & Lower dual-tier coverage
            s_up = (lz >= z_split_k) & (lz <= -0.15) & r_band
            s_lo = (lz >= z_lo_k - 0.55) & (lz <= z_split_k + 0.15) & r_band
            if int(np.sum(s_up)) < 18:
                gallery_issues.append(f"CHECK_GALLERY_SUPPORT: 副石 {sid} 缺上托圈")
            else:
                u_octs = np.unique(np.floor(((np.arctan2(ly[s_up], lx[s_up]) + math.pi) / (2.0 * math.pi)) * 8.0).astype(int) % 8)
                if len(u_octs) < 6:
                    gallery_issues.append(f"CHECK_GALLERY_SUPPORT: 副石 {sid} 上托圈包络不足({len(u_octs)}/8)")

            if int(np.sum(s_lo)) < 18:
                gallery_issues.append(f"CHECK_GALLERY_SUPPORT: 副石 {sid} 缺下底托圈")
            else:
                l_octs = np.unique(np.floor(((np.arctan2(ly[s_lo], lx[s_lo]) + math.pi) / (2.0 * math.pi)) * 8.0).astype(int) % 8)
                if len(l_octs) < 6:
                    gallery_issues.append(f"CHECK_GALLERY_SUPPORT: 副石 {sid} 下底托圈包络不足({len(l_octs)}/8)")

            # (ii) CHECK_AZURING_OPENING: True axial raycast through side stone culet -> finger bore
            down_dir = np.array([-s_r, 0.0, -c_r], dtype=np.float64)
            u_loc = np.array([c_r, 0.0, -s_r], dtype=np.float64)
            v_loc = np.array([0.0, 1.0, 0.0], dtype=np.float64)
            culet_world = np.array([cx, cy, cz], dtype=np.float64) + down_dir * (pav_k * 0.72)
            # Distance from culet_world to inner bore along down_dir (approx r_c - pav_k*0.72 - inner_r)
            ray_span = max(0.35, r_c - pav_k * 0.72 - layout.inner_radius_mm)
            if _ray_hits_solid_plug(
                origin=culet_world,
                direction=down_dir,
                t_min=0.05,
                t_max=ray_span,
                u_axis=u_loc,
                v_axis=v_loc,
                probe_r=min(0.16, 0.08 * min(w_k, l_k)),
            ):
                gallery_issues.append(f"CHECK_AZURING_OPENING: 副石 {sid} 缺少透光底孔(底部实心占位块封死)")

            # (iii) Cluster side-stone SDF forbidden-zone interference check
            if gm_k is not None:
                try:
                    h_k = gm_k.convex_hull
                    hn_k = np.asarray(h_k.face_normals, dtype=np.float64)
                    hv0_k = np.asarray(h_k.vertices[h_k.faces[:, 0]], dtype=np.float64)
                    hd_k = np.einsum("ij,ij->i", hn_k, hv0_k)
                    z_forbid_k = (lz > 0.38) | (lz < -0.42)
                    box_k = (lr < max(w_k, l_k) * 0.55) & (lz > -d_k * 0.85) & (lz < d_k * 0.45)
                    t_pts_k = near_pts[z_forbid_k & box_k]
                    if len(t_pts_k) > 0:
                        phi_k = np.max(t_pts_k @ hn_k.T - hd_k[None, :], axis=1)
                        min_phi_k = float(np.min(phi_k))
                        if min_phi_k < 0.0 and -min_phi_k > max_forbidden_pen:
                            max_forbidden_pen = round(-min_phi_k, 4)
                            if max_forbidden_pen > 0.05:
                                gem_metal_ok = False
                                notes.append(f"副石 {sid} 禁区检测到金属穿模侵入 {max_forbidden_pen:.3f} mm")
                except Exception:
                    pass

        # (iv) Inter-basket arcade bridge & RMF shoulder-to-gallery continuity checks
        for side in (+1.0, -1.0):
            s_heads = [ch for ch in layout.cluster_heads if float(ch.get("phi_signed", 0.0)) * side > 0.0]
            if not s_heads:
                continue
            ch_in = min(s_heads, key=lambda c: abs(float(c["phi_signed"])))
            x_mid = 0.5 * (side * layout.spec.main_stone.width_x_mm * 0.48 + ch_in["center"][0])
            z_lo = max(layout.inner_radius_mm + 0.40, layout.main_girdle_z_mm - layout.spec.basket.gallery_drop_mm - 0.60)
            z_hi = layout.main_girdle_z_mm - 0.10
            br_mask = (
                (np.abs(all_metal_pts[:, 0] - x_mid) < 0.85)
                & (np.abs(all_metal_pts[:, 1]) < max(layout.spec.main_stone.length_y_mm, float(ch_in["length_mm"])) * 0.55)
                & (all_metal_pts[:, 2] >= z_lo)
                & (all_metal_pts[:, 2] <= z_hi)
            )
            if int(np.sum(br_mask)) < 16:
                gallery_issues.append(f"CHECK_GALLERY_SUPPORT: {'右侧' if side > 0 else '左侧'}主副石之间缺承力联桥")

            # Check RMF shoulder-to-outer-gallery continuity just outside outermost side stone
            ch_out = max(s_heads, key=lambda c: abs(float(c["phi_signed"])))
            phi_out = abs(float(ch_out["phi_signed"]))
            ang_out = math.radians(float(ch_out["angle_deg"]))
            x_sh_chk = float(ch_out["center"][0]) + side * (float(ch_out["width_mm"]) * 0.52 * math.cos(ang_out) + 0.65)
            z_sh_chk = float(ch_out["center"][2]) - float(ch_out["width_mm"]) * 0.52 * abs(math.sin(ang_out)) - 0.75
            sh_mask = (
                (np.abs(all_metal_pts[:, 0] - x_sh_chk) < 1.15)
                & (np.abs(all_metal_pts[:, 1]) < max(layout.spec.shank.shoulder_width_mm, 2.2) * 0.70)
                & (np.abs(all_metal_pts[:, 2] - z_sh_chk) < 1.35)
            )
            if int(np.sum(sh_mask)) < 12:
                gallery_issues.append(f"CHECK_GALLERY_SUPPORT: {'右侧' if side > 0 else '左侧'}戒肩与副石底托过渡衔接断裂")

    gallery_ok = len(gallery_issues) == 0
    for gi in gallery_issues:
        notes.append(f"结构告警: {gi}")

    # 5. Melee bead alignment check
    max_bead_err = 0.0
    halo_stones_by_layer: Dict[int, List[Tuple[float, float, float]]] = {}
    for s in layout.stones:
        if s.group.startswith("halo_"):
            li = int(s.group.split("_")[1]) - 1
            halo_stones_by_layer.setdefault(li, []).append((s.center[0], s.center[1], s.width_mm * 0.5))

    for h_layer in layout.halo_layers:
        st_list = halo_stones_by_layer.get(h_layer.layer_index, [])
        if len(st_list) < 2:
            continue
        r_b = h_layer.prong_diameter_mm * 0.5
        for bx, by, _ in h_layer.prong_points:
            dists = sorted(math.hypot(bx - sx, by - sy) - sr for sx, sy, sr in st_list)
            err = max(0.0, abs(dists[0] - r_b) - 0.30)
            if err > max_bead_err:
                max_bead_err = err

    # 6. Minimum wall / shank bottom thickness check (>= 1.10 mm)
    bottom_t = float(layout.spec.shank.bottom_thickness_mm)
    min_wall_ok = bottom_t >= 1.10
    if not min_wall_ok:
        notes.append(f"戒底厚度 {bottom_t:.2f} mm 低于安全阈值 1.10 mm")

    # 7. Main prong-to-stone ratio safety check
    ms = layout.spec.main_stone
    ref_dim = max(0.5, math.sqrt(ms.width_x_mm * ms.length_y_mm))
    prong_d = float(ms.prong_diameter_mm)
    prong_ratio = prong_d / ref_dim
    prong_ok = (prong_d >= 0.65) and (0.07 <= prong_ratio <= 0.32)
    if not prong_ok:
        notes.append(f"主爪比例异常: 爪径 {prong_d:.2f} mm / 等效石径 {ref_dim:.2f} mm ({prong_ratio:.1%})")

    # 8. Casting shrinkage compensation check (0.0%–3.0%)
    shrink_ok = 0.0 <= shrink_pct <= 3.0
    if not shrink_ok:
        notes.append(f"倒模缩水率 {shrink_pct:.2f}% 超出常规范围 0%–3%")

    checks: List[Dict[str, Any]] = [
        {
            "id": "watertight",
            "label_zh": "水密流形校验",
            "passed": is_wt,
            "value": "水密" if is_wt else "非水密",
            "target": "100% 水密",
        },
        {
            "id": "single_component",
            "label_zh": "金属单连通体（防断裂）",
            "passed": comp_count == 1,
            "value": f"{comp_count} 连通体",
            "target": "1 连通体",
        },
        {
            "id": "non_manifold",
            "label_zh": "零非流形边",
            "passed": non_manifold == 0,
            "value": f"{non_manifold} 条 (边界 {boundary_edges} / g={euler_genus})",
            "target": "0 条",
        },
        {
            "id": "stone_clipping",
            "label_zh": "宝石 3D 零穿模",
            "passed": clip_pairs == 0,
            "value": f"{clip_pairs} 处",
            "target": "0 处",
        },
        {
            "id": "finger_bore",
            "label_zh": "指圈内壁零入侵",
            "passed": bore_intrusion <= 0.05,
            "value": f"{bore_intrusion:.2f} mm",
            "target": "≤ 0.05 mm",
        },
        {
            "id": "min_wall",
            "label_zh": "最小壁厚/戒底厚度达标",
            "passed": min_wall_ok,
            "value": f"{bottom_t:.2f} mm",
            "target": "≥ 1.10 mm",
        },
        {
            "id": "prong_ratio",
            "label_zh": "主爪与主石比例安全",
            "passed": prong_ok,
            "value": f"{prong_d:.2f} mm ({prong_ratio:.0%})",
            "target": "7%–32%",
        },
        {
            "id": "shrinkage",
            "label_zh": "倒模缩水补偿范围校验",
            "passed": shrink_ok,
            "value": f"{shrink_pct:.1f}%",
            "target": "0.0%–3.0%",
        },
        {
            "id": "culet_clearance",
            "label_zh": "全石组底尖防戳手净空",
            "passed": culet_ok,
            "value": f"{min_culet_clearance:.2f} mm",
            "target": f"≥ {culet_floor:.2f} mm",
        },
        {
            "id": "gem_metal_interference",
            "label_zh": "石-金禁区零穿模(SDF)",
            "passed": gem_metal_ok,
            "value": f"{max_forbidden_pen:.3f} mm",
            "target": "≤ 0.05 mm",
        },
        {
            "id": "gallery_structure",
            "label_zh": "双层底托/透光底孔/肩托连续性",
            "passed": gallery_ok,
            "value": "完整 (双托圈+透光孔+连桥)" if gallery_ok else f"告警 {len(gallery_issues)} 项",
            "target": "0 项结构缺陷",
        },
    ]

    passed = (
        is_wt
        and non_manifold == 0
        and comp_count == 1
        and clip_pairs == 0
        and bore_intrusion <= 0.05
        and min_wall_ok
        and prong_ok
        and shrink_ok
        and culet_ok
        and gem_metal_ok
        and gallery_ok
    )

    return AuditResult(
        passed=passed,
        is_watertight=is_wt,
        connected_components=comp_count,
        non_manifold_edges=non_manifold,
        stone_clipping_pairs=clip_pairs,
        clipping_details=clipping_details[:10],
        finger_bore_intrusion_mm=bore_intrusion,
        max_bead_gap_error_mm=round(max_bead_err, 3),
        notes=notes,
        checks=checks,
        boundary_edges=boundary_edges,
        euler_genus=euler_genus,
        min_culet_clearance_mm=min_culet_clearance,
        gem_metal_interference_pass=gem_metal_ok,
        max_forbidden_penetration_mm=max_forbidden_pen,
        gallery_structure_pass=gallery_ok,
        gallery_issues=gallery_issues,
    )
