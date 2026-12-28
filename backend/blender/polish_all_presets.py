r"""
Blender 5.3 Automated Jewelry Polish, 3D-Print Toolbox Mesh Audit, and Cycles Thumbnail Generator.

Runs across ALL v4 presets (24 presets) in `d:\Gemini\珠宝建模设计\output\presets_v3\`:
1. Imports `finished_assembly.glb` and `casting_shrink*.glb`.
2. Runs non-destructive Blender `bmesh` 3D-Print Toolbox audit & cleanup:
   - Preserves Manifold3D's exact `nm_before == 0` topology (only runs `remove_doubles` if needed)
   - Recalculates outward normals, audits `non_manifold_edges`, `bad_contiguous`, `zero_area_faces`, volume
   - Smooth shading on metal, crisp flat shading on gemstones
3. Re-exports Blender-polished `finished_polished.glb` (and `casting_polished.stl` in native mm).
4. Dynamically loads ALL 40 gemstone colors & IORs and ALL 5 metals from `backend/cad/materials.py`
   (with a complete embedded fallback dictionary).
5. Renders clean luxury light-gray studio thumbnails (`thumb.png`, 420x420, `#EAECEF` cyclorama,
   20 OptiX adaptive samples) matching the boutique catalog in the v4 reference video.
6. For the hero preset `spinel_double_halo_7x8`, ALSO renders the iconic dark burgundy luxury
   velvet hero (`blender_hero_render.png`, 1200x900) and dual finished-vs-casting compare
   (`blender_dual_compare.png`, 1200x900).
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector


PROJECT_ROOT = Path(r"d:\Gemini\珠宝建模设计")
BACKEND_DIR = PROJECT_ROOT / "backend"
PRESETS_ROOT = PROJECT_ROOT / "output" / "presets_v3"

# Complete embedded fallback matching backend/cad/materials.py (40 gems + 5 metals)
_FALLBACK_METAL_HEX = {
    "PT950": "#E3E7EC",
    "AU750_W": "#ECEEF2",
    "AU750_Y": "#E7C47B",
    "AU750_R": "#E5A692",
    "AG925": "#DDE1E6",
}

_FALLBACK_GEM_OPTICS = {
    # (hex, ior, dispersion)
    "diamond": ("#F5F8FF", 2.417, 0.044),
    "yellow_diamond": ("#F7D94C", 2.417, 0.044),
    "pink_diamond": ("#F4A7C1", 2.417, 0.044),
    "blue_diamond": ("#7AB8F5", 2.417, 0.044),
    "champagne_diamond": ("#D7B38A", 2.417, 0.044),
    "black_diamond": ("#23252A", 2.417, 0.020),
    "spinel_red": ("#E0262A", 1.718, 0.020),
    "spinel_pink": ("#EC5888", 1.718, 0.020),
    "spinel_cobalt": ("#1E4FD8", 1.718, 0.020),
    "spinel_lavender": ("#A989D6", 1.718, 0.020),
    "ruby": ("#C6102E", 1.770, 0.018),
    "sapphire_royal": ("#1638A8", 1.770, 0.018),
    "sapphire_cornflower": ("#3568E0", 1.770, 0.018),
    "sapphire_pink": ("#E86FA5", 1.770, 0.018),
    "sapphire_yellow": ("#F2BE2C", 1.770, 0.018),
    "padparadscha": ("#F28B72", 1.770, 0.018),
    "emerald": ("#0E8E52", 1.577, 0.014),
    "tsavorite": ("#15A84F", 1.740, 0.028),
    "paraiba": ("#2CE3D6", 1.624, 0.017),
    "tourmaline_rubellite": ("#C82258", 1.624, 0.017),
    "tourmaline_green": ("#1A7D56", 1.624, 0.017),
    "tourmaline_indicolite": ("#1F6D8F", 1.624, 0.017),
    "aquamarine": ("#7FD8E8", 1.577, 0.014),
    "morganite": ("#F5B8B4", 1.585, 0.014),
    "tanzanite": ("#4B3DC8", 1.695, 0.030),
    "alexandrite": ("#2E8A78", 1.746, 0.015),
    "chrysoberyl": ("#D9C848", 1.746, 0.015),
    "garnet_spessartite": ("#EE6A1A", 1.800, 0.027),
    "garnet_rhodolite": ("#9B1D4E", 1.760, 0.026),
    "peridot": ("#8AC926", 1.654, 0.020),
    "topaz_imperial": ("#E69535", 1.619, 0.014),
    "topaz_london_blue": ("#245C84", 1.619, 0.014),
    "amethyst": ("#8341B8", 1.544, 0.013),
    "citrine": ("#E8A620", 1.544, 0.013),
    "kunzite": ("#E3A7E8", 1.660, 0.017),
    "zircon_blue": ("#36B4E0", 1.925, 0.039),
    "moissanite": ("#F0F6FF", 2.650, 0.104),
    "opal_white": ("#EDE8F5", 1.450, 0.010),
    "opal_black": ("#151924", 1.450, 0.002),
    "moonstone": ("#DCE8F7", 1.520, 0.012),
    "labradorite": ("#2D4F6C", 1.563, 0.012),
    "sunstone": ("#D66D42", 1.542, 0.012),
    "pearl": ("#F5F1EC", 1.530, 0.010),
    "demantoid": ("#27B84A", 1.887, 0.057),
    "sphene": ("#B6D435", 1.905, 0.051),
    "jadeite": ("#1AA35B", 1.660, 0.008),
    "nephrite": ("#E6E8DE", 1.615, 0.008),
    "turquoise": ("#2EB8C4", 1.610, 0.008),
    "lapis_lazuli": ("#1B3B96", 1.500, 0.008),
    "amber_blue": ("#D49B2A", 1.542, 0.010),
    "benitoite": ("#1E4ED8", 1.757, 0.046),
}

# Exact Sellmeier oscillator coefficients from Monograph v2.0 Ch. 7.2 (λ in μm, C in μm²)
_SELLMEIER_TABLE = {
    "diamond": [(0.3306, 0.030625), (4.3356, 0.011236)],  # Peter (1923)
    "corundum": [  # Malitson (1962) o-wave
        (1.43134930, 5.2799261e-3),
        (0.65054713, 1.42382647e-2),
        (5.3414021, 325.017834),
    ],
    "spinel": [(1.8938, 9.8843e-3), (3.0755, 250.4623)],  # Tropf & Thomas (1991)
    "silica": [  # Malitson (1965) Fused Silica
        (0.6961663, 4.679148e-3),
        (0.4079426, 1.351206e-2),
        (0.8974794, 97.93400),
    ],
}

# Cr³⁺ / UV BBRRDF Fluorescence Volume Emission profiles (Monograph Ch. 5, Jung et al. 2018)
_FLUORESCENCE_PROFILES = {
    "spinel_red": ((1.0, 0.05, 0.06, 1.0), 0.28),    # 685 nm Jedi red spinel
    "ruby": ((1.0, 0.03, 0.08, 1.0), 0.24),          # 694 nm Pigeon blood ruby
    "spinel_pink": ((1.0, 0.16, 0.40, 1.0), 0.20),   # Cr³⁺ pink spinel
    "padparadscha": ((1.0, 0.28, 0.16, 1.0), 0.16),  # Lotus orange-pink fluorescence
    "amber_blue": ((0.10, 0.72, 1.0, 1.0), 0.30),    # Pyrene blue-green surface/volume glow
    "benitoite": ((0.10, 0.42, 1.0, 1.0), 0.24),     # SW-UV neon blue
    "kunzite": ((1.0, 0.48, 0.72, 1.0), 0.14),       # Mn³⁺ pink-violet fluorescence
}

# Monograph v2.0 millimeter Beer-Lambert absorption σ_a(λ) [mm^-1] synced 1:1 with WebGL gemMaterials.ts
_SPECIES_SIGMA_MM_INV = {
    "yellow_diamond": (0.006, 0.044, 0.380),
    "pink_diamond": (0.008, 0.185, 0.072),
    "blue_diamond": (0.245, 0.068, 0.010),
    "champagne_diamond": (0.020, 0.078, 0.185),
    "ruby": (0.026, 0.580, 0.340),
    "sapphire_royal": (0.540, 0.320, 0.032),
    "sapphire_cornflower": (0.340, 0.155, 0.020),
    "sapphire_pink": (0.022, 0.230, 0.105),
    "sapphire_yellow": (0.014, 0.062, 0.360),
    "padparadscha": (0.016, 0.165, 0.215),
    "spinel_red": (0.020, 0.460, 0.370),
    "spinel_pink": (0.020, 0.260, 0.140),
    "spinel_cobalt": (0.460, 0.235, 0.024),
    "spinel_lavender": (0.115, 0.165, 0.038),
    "emerald": (0.580, 0.042, 0.245),
    "aquamarine": (0.225, 0.032, 0.007),
    "morganite": (0.015, 0.092, 0.088),
    "tsavorite": (0.460, 0.028, 0.235),
    "demantoid": (0.340, 0.022, 0.245),
    "garnet_spessartite": (0.016, 0.205, 0.520),
    "garnet_rhodolite": (0.028, 0.440, 0.215),
    "garnet_malaya": (0.018, 0.185, 0.220),
    "alexandrite": (0.310, 0.038, 0.125),
    "chrysoberyl": (0.044, 0.032, 0.275),
    "tanzanite": (0.300, 0.315, 0.024),
    "andalusite": (0.145, 0.052, 0.320),
    "iolite": (0.295, 0.240, 0.030),
    "kunzite": (0.018, 0.118, 0.034),
    "peridot": (0.108, 0.024, 0.355),
    "paraiba": (0.420, 0.018, 0.020),
    "tourmaline_rubellite": (0.024, 0.430, 0.220),
    "tourmaline_green": (0.455, 0.042, 0.230),
    "tourmaline_indicolite": (0.455, 0.145, 0.036),
    "topaz_imperial": (0.016, 0.112, 0.335),
    "topaz_london_blue": (0.385, 0.145, 0.036),
    "amethyst": (0.165, 0.350, 0.034),
    "citrine": (0.016, 0.088, 0.360),
    "zircon_blue": (0.315, 0.062, 0.016),
    "sphene": (0.068, 0.028, 0.315),
    "benitoite": (0.385, 0.195, 0.020),
    "amber_blue": (0.028, 0.145, 0.420),
}


def _sigma_mm_to_cycles_volume(sigma_rgb: tuple[float, float, float]) -> tuple[tuple[float, float, float], float]:
    """Convert exact millimeter Beer-Lambert σ_a(λ) [mm^-1] to Cycles meter-scale VolumeAbsorption (Color, Density)."""
    sr, sg, sb = max(0.0, sigma_rgb[0]), max(0.0, sigma_rgb[1]), max(0.0, sigma_rgb[2])
    s_max = max(sr, sg, sb)
    if s_max < 1e-4:
        return ((1.0, 1.0, 1.0), 0.0)
    density = (1000.0 * s_max) / 0.98
    cr = max(0.02, min(0.995, 1.0 - (1000.0 * sr) / density))
    cg = max(0.02, min(0.995, 1.0 - (1000.0 * sg) / density))
    cb = max(0.02, min(0.995, 1.0 - (1000.0 * sb) / density))
    return ((cr, cg, cb), density)


def _fallback_sigma_mm_from_linear_rgb(r: float, g: float, b: float) -> tuple[float, float, float]:
    max_c = max(r, g, b, 1e-4)
    t_peak = max(0.82, min(0.93, 0.82 + 0.10 * math.sqrt(max_c)))
    scale = t_peak / max_c
    tr = max(0.015, min(0.94, min(1.0, r * scale) ** 0.78))
    tg = max(0.015, min(0.94, min(1.0, g * scale) ** 0.78))
    tb = max(0.015, min(0.94, min(1.0, b * scale) ** 0.78))
    return (-math.log(tr) / 10.0, -math.log(tg) / 10.0, -math.log(tb) / 10.0)


def _eval_sellmeier(terms, lam_um: float) -> float:
    lam2 = lam_um * lam_um
    n2 = 1.0
    for b_i, c_i in terms:
        n2 += (b_i * lam2) / (lam2 - c_i)
    return math.sqrt(max(1.0, n2))


def compute_rgb_iors(gem_id: str, n_d: float, disp: float) -> tuple[float, float, float]:
    """Compute exact Sellmeier/Cauchy RGB IORs at (656nm, 550nm, 450nm).
    Tries cad.materials.compute_sellmeier_cauchy_rgb first, then exact Monograph v2.0
    Sellmeier coefficients, then Cauchy inverse (B = disp / 3.27035, A = n_D - B / 0.5893²)."""
    try:
        if str(BACKEND_DIR) not in sys.path:
            sys.path.insert(0, str(BACKEND_DIR))
        from cad.materials import GEMSTONES, compute_sellmeier_cauchy_rgb

        gem_obj = GEMSTONES.get((gem_id or "").lower())
        if gem_obj is not None:
            res = compute_sellmeier_cauchy_rgb(gem_obj)
            if isinstance(res, dict):
                return (float(res["n_r"]), float(res["n_g"]), float(res["n_b"]))
            return (float(res[0]), float(res[1]), float(res[2]))
    except Exception:
        pass

    gid = (gem_id or "").lower()
    if "diamond" in gid and "black" not in gid:
        terms = _SELLMEIER_TABLE["diamond"]
        return (
            _eval_sellmeier(terms, 0.656),
            _eval_sellmeier(terms, 0.550),
            _eval_sellmeier(terms, 0.450),
        )
    if gid in ("ruby", "padparadscha") or gid.startswith("sapphire"):
        terms = _SELLMEIER_TABLE["corundum"]
        return (
            _eval_sellmeier(terms, 0.656),
            _eval_sellmeier(terms, 0.550),
            _eval_sellmeier(terms, 0.450),
        )
    if gid.startswith("spinel"):
        terms = _SELLMEIER_TABLE["spinel"]
        return (
            _eval_sellmeier(terms, 0.656),
            _eval_sellmeier(terms, 0.550),
            _eval_sellmeier(terms, 0.450),
        )
    if gid in ("amethyst", "citrine"):
        # Crystalline α-quartz o-wave Laurent polynomial (Monograph v2.0 p. 21, NOT fused silica!)
        def _eval_quartz_o(lam_um: float) -> float:
            l2 = lam_um * lam_um
            return math.sqrt(max(1.0, 2.3573 - 0.01170 * l2 + 0.01054 / l2 + 1.3414e-4 / (l2 ** 2) - 4.4537e-7 / (l2 ** 3)))

        return (_eval_quartz_o(0.656), _eval_quartz_o(0.550), _eval_quartz_o(0.450))
    if "fused_silica" in gid:
        terms = _SELLMEIER_TABLE["silica"]
        return (
            _eval_sellmeier(terms, 0.656),
            _eval_sellmeier(terms, 0.550),
            _eval_sellmeier(terms, 0.450),
        )

    # Monograph p. 21 Cauchy inverse: B = disp / 3.27035, A = n_D - B / 0.5893²
    b_coef = disp / 3.27035
    a_coef = n_d - b_coef / (0.5893 ** 2)
    return (
        a_coef + b_coef / (0.656 ** 2),
        a_coef + b_coef / (0.550 ** 2),
        a_coef + b_coef / (0.450 ** 2),
    )


def _load_material_tables():
    """Dynamically load gems & metals from cad.materials while keeping v2.0 specialty extras."""
    metal_hex = dict(_FALLBACK_METAL_HEX)
    gem_optics = dict(_FALLBACK_GEM_OPTICS)
    try:
        if str(BACKEND_DIR) not in sys.path:
            sys.path.insert(0, str(BACKEND_DIR))
        from cad.materials import GEMSTONES, METALS

        metal_hex = {k: v.color_hex for k, v in METALS.items()}
        for k, v in GEMSTONES.items():
            gem_optics[k] = (v.color_hex, float(v.ior), float(v.dispersion))
    except Exception as exc:
        print(f"[WARN] Could not import cad.materials ({exc}); using embedded 40+ gem table.")
    return metal_hex, gem_optics


METAL_HEX, GEM_OPTICS = _load_material_tables()
# Match longest gem IDs first so e.g. 'yellow_diamond' matches before 'diamond'
_GEM_IDS_BY_LEN = sorted(GEM_OPTICS.keys(), key=len, reverse=True)


def _hex_to_linear(h: str):
    h = h.lstrip("#")
    r, g, b = int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    return (r ** 2.2, g ** 2.2, b ** 2.2)


def _bmesh_cleanup_and_audit(obj) -> dict:
    """Non-destructive 3D-Print Toolbox cleanup + non-manifold/volume audit.
    Preserves Manifold3D's exact `nm_before == 0` topology: only invokes `remove_doubles`
    when non-manifold edges are actually detected, preventing micro-sliver collapse."""
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    nm_before = sum(1 for e in bm.edges if not e.is_manifold)
    if nm_before > 0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    nm_edges = sum(1 for e in bm.edges if not e.is_manifold)
    bad_contig = sum(1 for e in bm.edges if not e.is_contiguous)
    zero_faces = sum(1 for f in bm.faces if f.calc_area() < 1e-8)
    vol = abs(bm.calc_volume())

    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    return {
        "nm_before": nm_before,
        "non_manifold_edges": nm_edges,
        "bad_contiguous_edges": bad_contig,
        "zero_area_faces": zero_faces,
        "volume_raw": round(vol, 4),
    }


def make_metal_mat(name: str, hex_col: str, rough: float = 0.055):
    r, g, b = _hex_to_linear(hex_col)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (min(1.0, r * 1.06), min(1.0, g * 1.06), min(1.0, b * 1.06), 1.0)
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["Roughness"].default_value = rough
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.25
        bsdf.inputs["Coat Roughness"].default_value = 0.02
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_diamond_mat(
    name: str = "Diamond_Dispersion",
    ior: float = 2.417,
    disp: float = 0.044,
    body_rgb: tuple[float, float, float] | None = None,
    rough: float = 0.003,
    abs_density: float = 0.0,
    gem_id: str = "diamond",
    vol_color_override: tuple[float, float, float] | None = None,
    vol_scatter_cfg: tuple[tuple[float, float, float], float, float] | None = None,
):
    """3-band Sellmeier/Laurent/Cauchy RGB dispersion Glass BSDFs at (656nm, 550nm, 450nm) mixed via
    exact Fresnel(IOR) with mirror Glossy BSDF + exact millimeter Beer-Lambert VolumeAbsorption
    (Monograph v2.0 Ch. 2, 5 & 7.2)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")

    n_r, n_g, n_b = compute_rgb_iors(gem_id or name, ior, disp)
    use_pure_vol = vol_color_override is not None and abs_density > 0.0
    tint_r, tint_g, tint_b = (1.0, 1.0, 1.0) if (body_rgb is None or use_pure_vol) else body_rgb

    def _band(base_r, base_g, base_b, band_ior):
        gnode = nt.nodes.new("ShaderNodeBsdfGlass")
        gnode.inputs["Color"].default_value = (
            min(1.0, base_r * (0.35 + 0.65 * tint_r)),
            min(1.0, base_g * (0.35 + 0.65 * tint_g)),
            min(1.0, base_b * (0.35 + 0.65 * tint_b)),
            1.0,
        )
        gnode.inputs["Roughness"].default_value = rough
        gnode.inputs["IOR"].default_value = band_ior
        return gnode

    gr = _band(1.0, 0.02, 0.02, n_r)
    gg = _band(0.02, 1.0, 0.02, n_g)
    gb = _band(0.02, 0.02, 1.0, n_b)

    a1 = nt.nodes.new("ShaderNodeAddShader")
    a2 = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(gr.outputs["BSDF"], a1.inputs[0])
    nt.links.new(gg.outputs["BSDF"], a1.inputs[1])
    nt.links.new(a1.outputs["Shader"], a2.inputs[0])
    nt.links.new(gb.outputs["BSDF"], a2.inputs[1])

    glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
    glossy.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    glossy.inputs["Roughness"].default_value = rough
    fresnel = nt.nodes.new("ShaderNodeFresnel")
    fresnel.inputs["IOR"].default_value = n_g
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fresnel.outputs["Fac"], mix.inputs["Fac"])
    nt.links.new(a2.outputs["Shader"], mix.inputs[1])
    nt.links.new(glossy.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])

    # Volume absorption + optional jardin/velvet scatter + optional Cr3+/UV fluorescence
    gid_l = (gem_id or name).lower()
    vol_out = None
    if abs_density > 0.0 and (vol_color_override is not None or body_rgb is not None):
        vc = vol_color_override if vol_color_override is not None else body_rgb
        vol = nt.nodes.new("ShaderNodeVolumeAbsorption")
        vol.inputs["Color"].default_value = (max(0.02, vc[0]), max(0.02, vc[1]), max(0.02, vc[2]), 1.0)
        vol.inputs["Density"].default_value = abs_density
        vol_out = vol.outputs["Volume"]
    if vol_scatter_cfg is not None:
        sc_col, sc_dens, sc_aniso = vol_scatter_cfg
        vsc = nt.nodes.new("ShaderNodeVolumeScatter")
        vsc.inputs["Color"].default_value = (sc_col[0], sc_col[1], sc_col[2], 1.0)
        vsc.inputs["Density"].default_value = sc_dens
        vsc.inputs["Anisotropy"].default_value = sc_aniso
        if vol_out is not None:
            vadd_s = nt.nodes.new("ShaderNodeAddShader")
            nt.links.new(vol_out, vadd_s.inputs[0])
            nt.links.new(vsc.outputs["Volume"], vadd_s.inputs[1])
            vol_out = vadd_s.outputs["Shader"]
        else:
            vol_out = vsc.outputs["Volume"]
    if gid_l in _FLUORESCENCE_PROFILES:
        fcol, fstr = _FLUORESCENCE_PROFILES[gid_l]
        emit = nt.nodes.new("ShaderNodeEmission")
        emit.inputs["Color"].default_value = fcol
        emit.inputs["Strength"].default_value = fstr
        if vol_out is not None:
            vadd = nt.nodes.new("ShaderNodeAddShader")
            nt.links.new(vol_out, vadd.inputs[0])
            nt.links.new(emit.outputs["Emission"], vadd.inputs[1])
            vol_out = vadd.outputs["Shader"]
        else:
            vol_out = emit.outputs["Emission"]
    if vol_out is not None:
        nt.links.new(vol_out, out.inputs["Volume"])
    return mat


def make_gem_mat(name: str, hex_col: str, ior: float, disp: float = 0.018, gem_id: str = ""):
    """Physically calibrated Cycles shader per gemstone optical family (Monograph v2.0)."""
    r, g, b = _hex_to_linear(hex_col)
    gid = (gem_id or name).lower()
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b

    # Black diamond / opaque dark adamantine crystal
    if "black_diamond" in gid or (r < 0.03 and g < 0.03 and b < 0.03 and "opal_black" not in gid):
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (0.02, 0.022, 0.028, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.15
        bsdf.inputs["Roughness"].default_value = 0.03
        bsdf.inputs["IOR"].default_value = ior
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 1.0
            bsdf.inputs["Coat Roughness"].default_value = 0.01
        return mat

    # Pearl (nacre multilayer orient luster)
    if "pearl" in gid:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.35
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.15
        ramp.color_ramp.elements[0].color = (min(1.0, r * 1.02), min(1.0, g * 0.99), min(1.0, b * 0.97), 1.0)
        ramp.color_ramp.elements[1].position = 0.85
        ramp.color_ramp.elements[1].color = (0.98, 0.86, 0.90, 1.0)
        e_mid = ramp.color_ramp.elements.new(0.55)
        e_mid.color = (0.86, 0.98, 0.95, 1.0)
        nt.links.new(lw.outputs["Facing"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.12
        bsdf.inputs["IOR"].default_value = 1.53
        if "Subsurface Weight" in bsdf.inputs:
            bsdf.inputs["Subsurface Weight"].default_value = 0.55
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.85
            bsdf.inputs["Coat Roughness"].default_value = 0.06
        return mat

    # Labradorite (Belcour & Barla thin-film blue-green-gold metallic sheen)
    if "labradorite" in gid:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.42
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.10
        ramp.color_ramp.elements[0].color = (0.04, 0.16, 0.65, 1.0)
        ramp.color_ramp.elements[1].position = 0.88
        ramp.color_ramp.elements[1].color = (0.88, 0.68, 0.12, 1.0)
        e_mid = ramp.color_ramp.elements.new(0.48)
        e_mid.color = (0.05, 0.68, 0.56, 1.0)
        nt.links.new(lw.outputs["Facing"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Metallic"].default_value = 0.35
        bsdf.inputs["Roughness"].default_value = 0.08
        bsdf.inputs["IOR"].default_value = 1.563
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.90
            bsdf.inputs["Coat Roughness"].default_value = 0.03
        if "Emission Color" in bsdf.inputs:
            nt.links.new(ramp.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = 0.22
        return mat

    # Sunstone (translucent peach-copper + Voronoi copper micro-flake glints)
    if "sunstone" in gid:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = 280.0
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = (0.95, 0.42, 0.12, 1.0)
        ramp.color_ramp.elements[1].position = 0.16
        ramp.color_ramp.elements[1].color = (r, g, b, 1.0)
        nt.links.new(vor.outputs["Distance"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.06
        bsdf.inputs["IOR"].default_value = 1.542
        if "Transmission Weight" in bsdf.inputs:
            bsdf.inputs["Transmission Weight"].default_value = 0.65
        if "Metallic" in bsdf.inputs:
            mramp = nt.nodes.new("ShaderNodeValToRGB")
            mramp.color_ramp.elements[0].position = 0.0
            mramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
            mramp.color_ramp.elements[1].position = 0.14
            mramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
            nt.links.new(vor.outputs["Distance"], mramp.inputs["Fac"])
            nt.links.new(mramp.outputs["Color"], bsdf.inputs["Metallic"])
        return mat

    # Lapis Lazuli (deep ultramarine matte + gold pyrite Voronoi specks)
    if "lapis_lazuli" in gid:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = 190.0
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = (0.85, 0.66, 0.22, 1.0)
        ramp.color_ramp.elements[1].position = 0.12
        ramp.color_ramp.elements[1].color = (r, g, b, 1.0)
        nt.links.new(vor.outputs["Distance"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.26
        bsdf.inputs["IOR"].default_value = 1.50
        mramp = nt.nodes.new("ShaderNodeValToRGB")
        mramp.color_ramp.elements[0].position = 0.0
        mramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
        mramp.color_ramp.elements[1].position = 0.11
        mramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
        nt.links.new(vor.outputs["Distance"], mramp.inputs["Fac"])
        nt.links.new(mramp.outputs["Color"], bsdf.inputs["Metallic"])
        return mat

    # Turquoise (cryptocrystalline waxy ceramic)
    if "turquoise" in gid:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (r, g, b, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.22
        bsdf.inputs["IOR"].default_value = 1.61
        if "Subsurface Weight" in bsdf.inputs:
            bsdf.inputs["Subsurface Weight"].default_value = 0.18
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.15
        return mat

    # Jadeite, Nephrite & Moonstone: waxy translucent subsurface shaders
    if "jadeite" in gid or "nephrite" in gid or "moonstone" in gid:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (r, g, b, 1.0)
        if "nephrite" in gid:
            bsdf.inputs["Roughness"].default_value = 0.14
            bsdf.inputs["IOR"].default_value = 1.615
            if "Subsurface Weight" in bsdf.inputs:
                bsdf.inputs["Subsurface Weight"].default_value = 0.78
        elif "jadeite" in gid:
            bsdf.inputs["Roughness"].default_value = 0.08
            bsdf.inputs["IOR"].default_value = 1.66
            if "Subsurface Weight" in bsdf.inputs:
                bsdf.inputs["Subsurface Weight"].default_value = 0.65
        else:
            bsdf.inputs["Roughness"].default_value = 0.06
            bsdf.inputs["IOR"].default_value = 1.52
            if "Subsurface Weight" in bsdf.inputs:
                bsdf.inputs["Subsurface Weight"].default_value = 0.65
        if "Subsurface Scale" in bsdf.inputs:
            bsdf.inputs["Subsurface Scale"].default_value = 0.004
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.35
            bsdf.inputs["Coat Roughness"].default_value = 0.04
        return mat

    # Opal White & Opal Black (Modified Bragg's Law FCC silica sphere play-of-color)
    if "opal" in gid or ior <= 1.48:
        is_black_opal = "opal_black" in gid or lum < 0.08
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")

        glass = nt.nodes.new("ShaderNodeBsdfGlass")
        if is_black_opal:
            glass.inputs["Color"].default_value = (0.04, 0.05, 0.08, 1.0)
            glass.inputs["Roughness"].default_value = 0.05
        else:
            glass.inputs["Color"].default_value = (min(1.0, r * 0.9 + 0.1), min(1.0, g * 0.9 + 0.1), min(1.0, b * 0.9 + 0.1), 1.0)
            glass.inputs["Roughness"].default_value = 0.055
        glass.inputs["IOR"].default_value = 1.45

        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.48 if is_black_opal else 0.45
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        elems = ramp.color_ramp.elements
        elems[0].position = 0.08
        elems[0].color = (0.12, 0.72, 1.0, 1.0) if is_black_opal else (0.35, 0.85, 0.95, 1.0)
        elems[1].position = 0.90
        elems[1].color = (1.0, 0.22, 0.35, 1.0) if is_black_opal else (0.98, 0.42, 0.62, 1.0)
        e_mid1 = ramp.color_ramp.elements.new(0.36)
        e_mid1.color = (0.18, 1.0, 0.45, 1.0) if is_black_opal else (0.45, 0.98, 0.60, 1.0)
        e_mid2 = ramp.color_ramp.elements.new(0.64)
        e_mid2.color = (1.0, 0.72, 0.12, 1.0) if is_black_opal else (1.0, 0.78, 0.28, 1.0)
        nt.links.new(lw.outputs["Facing"], ramp.inputs["Fac"])

        emit = nt.nodes.new("ShaderNodeEmission")
        emit.inputs["Strength"].default_value = 0.95 if is_black_opal else 0.55
        nt.links.new(ramp.outputs["Color"], emit.inputs["Color"])

        mix_play = nt.nodes.new("ShaderNodeMixShader")
        mix_play.inputs["Fac"].default_value = 0.48 if is_black_opal else 0.28
        nt.links.new(glass.outputs["BSDF"], mix_play.inputs[1])
        nt.links.new(emit.outputs["Emission"], mix_play.inputs[2])

        glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
        glossy.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        glossy.inputs["Roughness"].default_value = 0.05 if is_black_opal else 0.055
        fresnel = nt.nodes.new("ShaderNodeFresnel")
        fresnel.inputs["IOR"].default_value = 1.45
        mix_f = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(fresnel.outputs["Fac"], mix_f.inputs["Fac"])
        nt.links.new(mix_play.outputs["Shader"], mix_f.inputs[1])
        nt.links.new(glossy.outputs["BSDF"], mix_f.inputs[2])
        nt.links.new(mix_f.outputs["Shader"], out.inputs["Surface"])
        return mat

    # Transparent Faceted Gems (White Diamond, Fancy Diamonds, Corundum, Spinel, Beryl,
    # Garnet, Tourmaline, Tanzanite, Quartz, Topaz, Zircon, Demantoid, Sphene, Benitoite):
    # ALL use true 3-band Sellmeier/Laurent/Cauchy RGB dispersion + exact mm Beer-Lambert VolumeAbsorption!
    is_colorless_white = gid in ("diamond", "cz", "moissanite") or (r > 0.78 and g > 0.78 and b > 0.78 and gid not in _SPECIES_SIGMA_MM_INV)
    if is_colorless_white:
        return make_diamond_mat(
            name=name,
            ior=ior,
            disp=disp,
            body_rgb=None,
            rough=0.003,
            abs_density=0.0,
            gem_id=gid,
        )

    sigma_mm = _SPECIES_SIGMA_MM_INV.get(gid) or _fallback_sigma_mm_from_linear_rgb(r, g, b)
    vol_col, vol_density = _sigma_mm_to_cycles_volume(sigma_mm)
    glass_rough = (
        0.003 if ior >= 2.10
        else (0.005 if ior >= 1.70 else (0.012 if "emerald" in gid else 0.008))
    )
    scatter_cfg = None
    if "emerald" in gid:
        scatter_cfg = ((0.18, 0.82, 0.45), 11.0, 0.48)  # Delicate Colombian emerald jardin
    elif "cornflower" in gid:
        scatter_cfg = ((0.35, 0.56, 0.98), 10.0, 0.52)  # Micro-rutile velvet silk halo

    return make_diamond_mat(
        name=name,
        ior=ior,
        disp=disp,
        body_rgb=(r, g, b),
        rough=glass_rough,
        abs_density=vol_density,
        gem_id=gid,
        vol_color_override=vol_col,
        vol_scatter_cfg=scatter_cfg,
    )


def _detect_gem_id_from_name(name_lower: str, default_gem_id: str) -> str:
    for gid in _GEM_IDS_BY_LEN:
        if gid in name_lower:
            return gid
    if "_main_" in name_lower:
        return default_gem_id
    return "diamond"


def configure_optix_gpu(scene, samples: int, res_x: int, res_y: int, exposure: float = -0.15):
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 10
    scene.cycles.transmission_bounces = 10
    scene.cycles.glossy_bounces = 6
    scene.cycles.diffuse_bounces = 2
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        found = False
        for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
            try:
                prefs.compute_device_type = backend
                prefs.get_devices()
                if [d for d in prefs.devices if d.type == backend]:
                    for d in prefs.devices:
                        d.use = (d.type == backend)
                    scene.cycles.device = "GPU"
                    found = True
                    break
            except Exception:
                continue
        if not found:
            prefs.compute_device_type = "NONE"
            scene.cycles.device = "CPU"
    except Exception:
        scene.cycles.device = "CPU"

    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.exposure = exposure


def _clear_studio_rig(scene):
    for obj in list(bpy.data.objects):
        if obj.name.startswith("Studio_") or obj.type == "LIGHT":
            bpy.data.objects.remove(obj, do_unlink=True)


def _add_area_light(scene, name, loc, tgt, energy, sx, sy, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, type="AREA")
    ld.energy = energy
    ld.shape = "RECTANGLE"
    ld.size = sx
    ld.size_y = sy
    ld.color = color
    lo = bpy.data.objects.new(name, ld)
    scene.collection.objects.link(lo)
    lo.location = loc
    lo.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return lo


def build_light_catalog_studio(scene):
    """Clean luxury light-gray studio (#EAECEF) matching the v4 boutique catalog thumbnails.
    Uses bright soft strips + controlled mid-gray world flags so polished platinum/gold
    retains jewel-like contrast instead of flattening to clay."""
    _clear_studio_rig(scene)

    bpy.ops.mesh.primitive_plane_add(size=1.2, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "Studio_Floor_Catalog"
    fmat = bpy.data.materials.new("Catalog_Cyclorama_Floor")
    fmat.use_nodes = True
    bsdf = fmat.node_tree.nodes.get("Principled BSDF")
    r, g, b = _hex_to_linear("#EAECEF")
    bsdf.inputs["Base Color"].default_value = (r, g, b, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.72
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.14
    floor.data.materials.append(fmat)

    world = bpy.data.worlds.new("Catalog_World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (r, g, b, 1.0)
    bg.inputs["Strength"].default_value = 0.92

    t = (0.0, 0.0, 0.013)
    # Key/fill softboxes for crisp boutique illumination + soft contact shadow
    _add_area_light(scene, "Key_Soft", (-0.09, -0.09, 0.13), t, 0.36, 0.09, 0.07, (1.0, 0.995, 0.99))
    _add_area_light(scene, "Fill_Soft", (0.12, -0.07, 0.09), t, 0.18, 0.10, 0.08, (0.96, 0.98, 1.0))
    _add_area_light(scene, "Strip_Top1", (0.042, -0.022, 0.14), t, 0.55, 0.012, 0.085, (1.0, 1.0, 1.0))
    _add_area_light(scene, "Strip_Top2", (-0.045, 0.032, 0.13), t, 0.40, 0.014, 0.075, (1.0, 0.99, 0.97))
    _add_area_light(scene, "Rim_Back", (0.0, 0.11, 0.075), t, 0.42, 0.11, 0.04, (1.0, 1.0, 1.0))


def build_burgundy_velvet_studio(scene):
    """Iconic dark burgundy luxury velvet hero stage for storefront hero & dual-compare renders."""
    _clear_studio_rig(scene)

    bpy.ops.mesh.primitive_plane_add(size=0.8, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "Studio_Floor_Velvet"
    fmat = bpy.data.materials.new("Velvet_Floor")
    fmat.use_nodes = True
    bsdf = fmat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.032, 0.005, 0.008, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.36
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.22
    floor.data.materials.append(fmat)

    world = bpy.data.worlds.new("Velvet_World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.04, 0.006, 0.010, 1.0)
    bg.inputs["Strength"].default_value = 0.22

    t = (0.0, 0.0, 0.013)
    _add_area_light(scene, "Key", (-0.09, -0.10, 0.11), t, 0.38, 0.075, 0.055, (1.0, 0.99, 0.97))
    _add_area_light(scene, "Fill", (0.12, -0.08, 0.08), t, 0.22, 0.085, 0.06, (0.94, 0.97, 1.0))
    _add_area_light(scene, "Strip1", (0.045, -0.025, 0.14), t, 0.42, 0.010, 0.08, (1.0, 1.0, 1.0))
    _add_area_light(scene, "Strip2", (-0.045, 0.030, 0.13), t, 0.32, 0.012, 0.07, (1.0, 0.98, 0.96))
    _add_area_light(scene, "Rim", (0.0, 0.11, 0.07), t, 0.45, 0.10, 0.035, (1.0, 0.96, 0.96))


def polish_one_preset(pdir: Path) -> dict:
    spec = json.loads((pdir / "ring_spec.json").read_text(encoding="utf-8"))
    pid = spec["preset_id"]
    metal_id = spec["metal_id"]
    metal_finish = spec.get("metal_finish", "polished")
    main_gem_id = spec["main_stone"]["gem_id"]

    fin_glb = pdir / "finished_assembly.glb"
    cast_glbs = list(pdir.glob("casting_shrink*.glb"))
    cast_glb = cast_glbs[0] if cast_glbs else None

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    # Step 1: Import Finished GLB in native mm, run non-destructive bmesh audit & normals
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(fin_glb))
    fin_objs = [o for o in bpy.data.objects if o not in before]
    fin_meshes = [o for o in fin_objs if o.type == "MESH"]

    fin_audit = {}
    for o in fin_meshes:
        ln = o.name.lower()
        if "metal" in ln:
            fin_audit = _bmesh_cleanup_and_audit(o)
            o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
            o.data.update()
        else:
            o.data.polygons.foreach_set("use_smooth", [False] * len(o.data.polygons))
            o.data.update()

    # Re-export Blender-cleaned GLB in original mm scale for Web Three.js
    bpy.ops.object.select_all(action="DESELECT")
    for o in fin_objs:
        o.select_set(True)
    polished_glb = pdir / "finished_polished.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(polished_glb),
        use_selection=True,
        export_format="GLB",
        export_normals=True,
        export_image_format="NONE",
    )

    # Step 2: Import Casting GLB, run non-destructive audit & export polished STL in mm
    cast_audit = {}
    cast_objs = []
    cast_meshes = []
    if cast_glb and cast_glb.exists():
        before_c = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(cast_glb))
        cast_objs = [o for o in bpy.data.objects if o not in before_c]
        cast_meshes = [o for o in cast_objs if o.type == "MESH"]
        for o in cast_meshes:
            cast_audit = _bmesh_cleanup_and_audit(o)
            o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
            o.data.update()
        if cast_meshes:
            try:
                bpy.ops.object.select_all(action="DESELECT")
                for o in cast_meshes:
                    o.select_set(True)
                bpy.ops.wm.stl_export(
                    filepath=str(pdir / "casting_polished.stl"),
                    export_selected_objects=True,
                )
            except Exception:
                pass

    # Step 3: Build optical shaders for metal + all gems present
    metal_hex = METAL_HEX.get(metal_id, "#E3E7EC")
    metal_rough = 0.18 if metal_finish == "satin" else 0.055
    mat_metal = make_metal_mat(f"Metal_{metal_id}", metal_hex, rough=metal_rough)
    mat_cast = make_metal_mat("Casting_Metal", "#C6CBD4", rough=0.24)
    mat_cache: dict[str, bpy.types.Material] = {}

    def _get_gem_mat(gid: str):
        if gid not in mat_cache:
            ghex, gior, gdisp = GEM_OPTICS.get(gid, ("#F5F8FF", 2.417, 0.044))
            mat_cache[gid] = make_gem_mat(f"Gem_{gid}", ghex, gior, disp=gdisp, gem_id=gid)
        return mat_cache[gid]

    fin_root = bpy.data.objects.new("Finished_Ring_Root", None)
    scene.collection.objects.link(fin_root)
    for o in fin_objs:
        if o.parent is None:
            o.parent = fin_root
    fin_root.rotation_euler = (-math.pi * 0.5, 0.0, math.radians(-22.0))
    fin_root.scale = (0.001, 0.001, 0.001)
    bpy.context.view_layer.update()
    min_z = min((m.matrix_world @ Vector(c)).z for m in fin_meshes for c in m.bound_box)
    fin_root.location.z = -min_z

    for m in fin_meshes:
        ln = m.name.lower()
        m.data.materials.clear()
        if "metal" in ln:
            m.data.materials.append(mat_metal)
        else:
            gid = _detect_gem_id_from_name(ln, main_gem_id)
            m.data.materials.append(_get_gem_mat(gid))

    if cast_objs:
        cast_root = bpy.data.objects.new("Casting_Model_Root", None)
        scene.collection.objects.link(cast_root)
        for o in cast_objs:
            if o.parent is None:
                o.parent = cast_root
        cast_root.rotation_euler = (-math.pi * 0.5, 0.0, math.radians(-22.0))
        cast_root.scale = (0.001, 0.001, 0.001)
        bpy.context.view_layer.update()
        c_min_z = min((m.matrix_world @ Vector(c)).z for m in cast_meshes for c in m.bound_box)
        cast_root.location = (0.028, 0.0, -c_min_z)
        for m in cast_meshes:
            m.data.materials.clear()
            m.data.materials.append(mat_cast)
            m.hide_render = True

    # Camera setup
    cd = bpy.data.cameras.new("Cam_Thumb")
    cd.lens = 90.0
    cd.clip_start = 0.001
    cam = bpy.data.objects.new("Cam_Thumb", cd)
    scene.collection.objects.link(cam)
    cam.location = (0.024, -0.064, 0.052)
    cam.rotation_euler = (Vector((0.0, 0.0, 0.013)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam

    # Step 4: Clean luxury light-gray studio thumbnail (420x420, 20 OptiX adaptive samples)
    build_light_catalog_studio(scene)
    configure_optix_gpu(scene, samples=20, res_x=420, res_y=420, exposure=-0.35)
    thumb_path = pdir / "thumb.png"
    scene.render.filepath = str(thumb_path)
    bpy.ops.render.render(write_still=True)

    # Step 5: Hero preset dark burgundy luxury velvet hero + dual finished-vs-casting compare
    if pid == "spinel_double_halo_7x8":
        build_burgundy_velvet_studio(scene)
        configure_optix_gpu(scene, samples=40, res_x=1200, res_y=900, exposure=-0.15)
        cam.location = (0.026, -0.072, 0.056)
        cam.rotation_euler = (Vector((0.0, 0.0, 0.013)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        cd.lens = 90.0
        scene.render.filepath = str(pdir / "blender_hero_render.png")
        bpy.ops.render.render(write_still=True)

        if cast_meshes:
            for m in cast_meshes:
                m.hide_render = False
            cam.location = (0.014, -0.105, 0.072)
            cam.rotation_euler = (Vector((0.014, 0.0, 0.012)) - cam.location).to_track_quat("-Z", "Y").to_euler()
            cd.lens = 80.0
            scene.render.filepath = str(pdir / "blender_dual_compare.png")
            bpy.ops.render.render(write_still=True)

    # Keep casting visible in saved .blend for interactive inspection
    for m in cast_meshes:
        m.hide_render = False
    bpy.ops.wm.save_as_mainfile(filepath=str(pdir / "ring_studio.blend"))

    return {
        "preset_id": pid,
        "finished_bmesh_audit": fin_audit,
        "casting_bmesh_audit": cast_audit,
        "thumb": str(thumb_path),
        "polished_glb": str(polished_glb),
    }


def main():
    results = []
    for pdir in sorted(PRESETS_ROOT.iterdir()):
        if pdir.is_dir() and (pdir / "ring_spec.json").exists() and (pdir / "finished_assembly.glb").exists():
            res = polish_one_preset(pdir)
            results.append(res)
            fa = res["finished_bmesh_audit"]
            ca = res["casting_bmesh_audit"]
            print(
                f"[BLENDER POLISHED] {res['preset_id']:30s} | "
                f"fin_nm={fa.get('non_manifold_edges')} cast_nm={ca.get('non_manifold_edges')} "
                f"bad_contig={ca.get('bad_contiguous_edges')} zero_f={ca.get('zero_area_faces')}"
            )
    (PRESETS_ROOT / "blender_polish_report.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"BLENDER_POLISH_ALL_DONE ({len(results)} presets)")


if __name__ == "__main__":
    main()
