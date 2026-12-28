"""
FastAPI backend for MeetJewelry-style Parametric Jewelry Workbench (v4).
Connects the Web Three.js Storefront to our Python CAD engine (`Shapely` + `Manifold3D` + `ezdxf`),
2-page A4 PDF / ZIP factory drawing pipeline, persisted design schemes,
and optional local Blender 5.x Cycles OptiX GPU Studio renderer.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
OUTPUT_ROOT = PROJECT_ROOT / "output"
PRESETS_V3_ROOT = OUTPUT_ROOT / "presets_v3"
JOBS_ROOT = OUTPUT_ROOT / "jobs"
SCHEMES_PATH = OUTPUT_ROOT / "schemes.json"
JOBS_ROOT.mkdir(parents=True, exist_ok=True)

_SCHEMES_LOCK = threading.Lock()
_JOB_LOCKS_GUARD = threading.Lock()
_JOB_LOCKS: Dict[str, threading.Lock] = {}
_PRESET_INDEX_LOCK = threading.Lock()
_PRESET_HASH_INDEX: Optional[Dict[str, Path]] = None

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from cad import materials as _materials_mod
from cad.drawing_export import (
    export_production_a4_pdf_and_pages,
    export_production_zip,
    export_stone_bom,
    export_stone_map_dxf,
    export_stone_map_svg,
    generate_sku_code,
)
from cad.layout_solver import solve_ring_layout
from cad.materials import GEMSTONES, HK_RING_SIZES_MM, METALS
from cad.presets import get_presets
from cad.ring_builder import BuildMetrics, build_and_export_ring
from cad.schema import RingSpec

BLENDER_BIN = Path(os.environ.get("BLENDER_PATH", r"D:\Blender\blender.exe"))
BLENDER_DYNAMIC_SCRIPT = BACKEND_DIR / "blender" / "render_dynamic.py"

app = FastAPI(title="Parametric Jewelry Workbench API", version="4.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def _no_cache_index_html(request, call_next):
    response = await call_next(request)
    if request.url.path in ("/", "/index.html"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
    return response


def _canonicalize_spec(spec: RingSpec) -> RingSpec:
    """
    Coerce JSON-roundtripped numeric fields back to exact Python float/int types
    matching dataclass definitions so JS `7` == Python `7.0` for deterministic
    `_spec_hash` and `generate_sku_code` parity across all 24 `presets_v3` presets.
    """
    ms = spec.main_stone
    ms.width_x_mm = float(ms.width_x_mm)
    ms.length_y_mm = float(ms.length_y_mm)
    ms.depth_mm = float(ms.depth_mm)
    ms.elevation_mm = float(ms.elevation_mm)
    ms.prong_count = int(ms.prong_count)
    ms.prong_diameter_mm = float(ms.prong_diameter_mm)
    ms.cluster_count = int(ms.cluster_count)
    ms.cluster_side_ratio = float(ms.cluster_side_ratio)

    for h in spec.halos:
        h.enabled = bool(h.enabled)
        h.stone_diameter_mm = float(h.stone_diameter_mm)
        h.baguette_length_mm = float(h.baguette_length_mm)
        h.baguette_target_width_mm = float(h.baguette_target_width_mm)
        h.stone_gap_mm = float(h.stone_gap_mm)
        h.radial_gap_mm = float(h.radial_gap_mm)
        h.z_drop_mm = float(h.z_drop_mm)
        h.deck_thickness_mm = float(h.deck_thickness_mm)
        h.prong_diameter_mm = float(h.prong_diameter_mm)
        h.tilt_deg = float(h.tilt_deg)
        if h.stone_count_override is not None:
            h.stone_count_override = int(h.stone_count_override)

    bk = spec.basket
    bk.gallery_rail_thickness_mm = float(bk.gallery_rail_thickness_mm)
    bk.gallery_rail_width_mm = float(bk.gallery_rail_width_mm)
    bk.gallery_drop_mm = float(bk.gallery_drop_mm)
    bk.curve_factor = float(bk.curve_factor)

    sh = spec.shank
    sh.hk_size = float(sh.hk_size)
    sh.bottom_thickness_mm = float(sh.bottom_thickness_mm)
    sh.shoulder_thickness_mm = float(sh.shoulder_thickness_mm)
    sh.bottom_width_mm = float(sh.bottom_width_mm)
    sh.shoulder_width_mm = float(sh.shoulder_width_mm)
    sh.side_stone_count_per_side = int(sh.side_stone_count_per_side)
    sh.side_stone_diameter_mm = float(sh.side_stone_diameter_mm)
    sh.side_stone_gap_mm = float(sh.side_stone_gap_mm)
    sh.side_prong_diameter_mm = float(sh.side_prong_diameter_mm)
    sh.side_end_diameter_mm = float(sh.side_end_diameter_mm)
    sh.side_rows = int(sh.side_rows)

    cs = spec.casting
    cs.shrinkage_pct = float(cs.shrinkage_pct)
    cs.casting_prong_extra_height_mm = float(cs.casting_prong_extra_height_mm)
    cs.seat_cut_radial_oversize_mm = float(cs.seat_cut_radial_oversize_mm)
    cs.azure_hole_ratio = float(cs.azure_hole_ratio)
    cs.min_wall_warning_mm = float(cs.min_wall_warning_mm)
    return spec


def _compute_canonical_sku(spec: RingSpec) -> str:
    """Always compute deterministic SKU from canonical spec geometry/materials (ignoring stale sku_code)."""
    _canonicalize_spec(spec)
    prev = getattr(spec, "sku_code", "")
    spec.sku_code = ""
    try:
        return generate_sku_code(spec)
    finally:
        spec.sku_code = prev


def _spec_hash(spec: RingSpec) -> str:
    _canonicalize_spec(spec)
    payload = spec.to_dict()
    payload.pop("sku_code", None)
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:12]


def _get_job_lock(job_id: str) -> threading.Lock:
    with _JOB_LOCKS_GUARD:
        lock = _JOB_LOCKS.get(job_id)
        if lock is None:
            lock = threading.Lock()
            _JOB_LOCKS[job_id] = lock
        return lock


def _get_preset_hash_index(force_refresh: bool = False) -> Dict[str, Path]:
    """O(1) lookup from deterministic RingSpec hash -> pre-rendered `output/presets_v3/<id>`."""
    global _PRESET_HASH_INDEX
    with _PRESET_INDEX_LOCK:
        if _PRESET_HASH_INDEX is not None and not force_refresh:
            return _PRESET_HASH_INDEX
        index: Dict[str, Path] = {}
        if PRESETS_V3_ROOT.exists():
            for pdir in sorted(PRESETS_V3_ROOT.iterdir()):
                if not pdir.is_dir():
                    continue
                spec_file = pdir / "ring_spec.json"
                report_file = pdir / "report.json"
                has_glb = (pdir / "finished_polished.glb").exists() or (pdir / "finished_assembly.glb").exists()
                if not (spec_file.exists() and report_file.exists() and has_glb):
                    continue
                try:
                    p_spec = RingSpec.from_dict(json.loads(spec_file.read_text(encoding="utf-8")))
                    index[_spec_hash(p_spec)] = pdir
                except Exception:
                    continue
        _PRESET_HASH_INDEX = index
        return index


def _resolve_job_source(job_id: str) -> Tuple[Optional[Path], bool]:
    """Resolve `job_id` to `(directory, is_preset_v3)` without duplicating preset files."""
    if not job_id or "/" in job_id or "\\" in job_id or ".." in job_id:
        return None, False
    job_dir = (JOBS_ROOT / job_id).resolve()
    if str(job_dir).startswith(str(JOBS_ROOT.resolve())) and (
        (job_dir / "report.json").exists() or (job_dir / "ring_spec.json").exists()
    ):
        return job_dir, False
    preset_dir = _get_preset_hash_index().get(job_id)
    if preset_dir is not None and preset_dir.exists():
        return preset_dir, True
    return None, False


def _has_core_preview_assets(source_dir: Path) -> bool:
    return (source_dir / "report.json").exists() and (
        (source_dir / "finished_polished.glb").exists()
        or (source_dir / "finished_assembly.glb").exists()
    )


def _has_delivery_assets(source_dir: Path, is_preset: bool = False) -> bool:
    base_ok = (
        (source_dir / "production_page1.png").exists()
        and (source_dir / "production_page2.png").exists()
        and (source_dir / "production_drawing.pdf").exists()
        and (source_dir / "stone_map.dxf").exists()
    )
    if is_preset:
        # Preset ZIP is bundled lazily into JOBS_ROOT/<job_id> on download so presets_v3 stays read-only
        return base_ok
    return base_ok and (source_dir / "production_pack.zip").exists()


def _build_files_urls(
    job_id: str,
    source_dir: Path,
    report: Dict[str, Any],
    url_prefix: str,
) -> Dict[str, str]:
    files_urls: Dict[str, str] = {}
    for key, fpath in report.get("exported_files", {}).items():
        fname = Path(fpath).name
        if (source_dir / fname).exists():
            files_urls[key] = f"{url_prefix}/{fname}"

    # Always prefer Blender-polished GLB when present
    if (source_dir / "finished_polished.glb").exists():
        files_urls["finished_glb"] = f"{url_prefix}/finished_polished.glb"
    elif (source_dir / "finished_assembly.glb").exists():
        files_urls["finished_glb"] = f"{url_prefix}/finished_assembly.glb"

    if (source_dir / "stone_bom.csv").exists():
        files_urls["stone_bom_csv"] = f"{url_prefix}/stone_bom.csv"
    if (source_dir / "ring_spec.json").exists():
        files_urls["ring_spec_json"] = f"{url_prefix}/ring_spec.json"
    if (source_dir / "stone_map.dxf").exists():
        files_urls["stone_map_dxf"] = f"{url_prefix}/stone_map.dxf"
    else:
        # On-demand DXF endpoint via /api/jobs/{job_id}/stone_map.dxf
        files_urls["stone_map_dxf"] = f"/api/jobs/{job_id}/stone_map.dxf"
    if (source_dir / "stone_map.svg").exists():
        files_urls["stone_map_svg"] = f"{url_prefix}/stone_map.svg"
    if (source_dir / "production_page1.png").exists():
        files_urls["production_page1_png"] = f"{url_prefix}/production_page1.png"
    if (source_dir / "production_page2.png").exists():
        files_urls["production_page2_png"] = f"{url_prefix}/production_page2.png"
    if (source_dir / "production_sheet.png").exists():
        files_urls["production_sheet_png"] = f"{url_prefix}/production_sheet.png"
    if (source_dir / "production_drawing.pdf").exists():
        files_urls["production_pdf"] = f"{url_prefix}/production_drawing.pdf"
    else:
        files_urls["production_pdf"] = f"/api/jobs/{job_id}/production_drawing.pdf"

    # ZIP always goes through the dedicated download endpoint (handles lazy bundling cleanly)
    files_urls["production_zip"] = f"/api/jobs/{job_id}/production_pack.zip"

    if (source_dir / "blender_hero_render.png").exists():
        files_urls["blender_hero_png"] = f"{url_prefix}/blender_hero_render.png"
    elif (source_dir / "thumb.png").exists():
        files_urls["blender_hero_png"] = f"{url_prefix}/thumb.png"
    if (source_dir / "blender_dual_compare.png").exists():
        files_urls["blender_dual_png"] = f"{url_prefix}/blender_dual_compare.png"
    if (source_dir / "ring_studio.blend").exists():
        files_urls["blender_blend"] = f"{url_prefix}/ring_studio.blend"

    return files_urls


def _reconstruct_metrics_from_report(
    spec: RingSpec,
    report: Dict[str, Any],
    job_dir: Path,
) -> BuildMetrics:
    """Reconstruct BuildMetrics from report.json so lazy A4 PDF/DXF generation skips Manifold3D."""
    summary = report.get("summary") or {}
    metal = METALS.get(spec.metal_id, METALS["PT950"])
    weight_g = float(summary.get("metal_weight_g") or 0.0)
    casting_weight_g = float(
        report.get("casting_weight_g") or summary.get("casting_weight_g") or weight_g
    )
    wax_weight_g = float(report.get("wax_weight_g") or summary.get("wax_weight_g") or 0.0)
    density = max(0.1, float(metal.density))
    metal_vol = (weight_g / density) * 1000.0
    casting_vol = (casting_weight_g / density) * 1000.0
    bbox_raw = summary.get("overall_bbox_mm") or [20.0, 16.0, 22.0]
    bbox = (
        float(bbox_raw[0]) if len(bbox_raw) > 0 else 20.0,
        float(bbox_raw[1]) if len(bbox_raw) > 1 else 16.0,
        float(bbox_raw[2]) if len(bbox_raw) > 2 else 22.0,
    )

    exported_files = dict(report.get("exported_files") or {})
    # Ensure exported_files point to existing local paths inside job_dir
    for key, fname in (
        ("finished_metal_stl", "finished_metal.stl"),
        ("finished_gems_stl", "finished_gems.stl"),
        ("finished_glb", "finished_assembly.glb"),
    ):
        if key not in exported_files or not Path(exported_files[key]).exists():
            cand = job_dir / fname
            if cand.exists():
                exported_files[key] = str(cand)
    if "casting_stl" not in exported_files or not Path(exported_files["casting_stl"]).exists():
        matches = sorted(job_dir.glob("casting_shrink*.stl")) or sorted(job_dir.glob("casting*.stl"))
        if matches:
            exported_files["casting_stl"] = str(matches[0])

    return BuildMetrics(
        metal_id=spec.metal_id,
        metal_name_zh=str(summary.get("metal_name_zh") or metal.name_zh),
        metal_volume_mm3=metal_vol,
        metal_weight_g=weight_g,
        casting_shrinkage_pct=float(
            summary.get("casting_shrinkage_pct", spec.casting.shrinkage_pct)
        ),
        casting_volume_mm3=casting_vol,
        casting_weight_g=casting_weight_g,
        casting_is_watertight=bool(summary.get("casting_is_watertight", True)),
        casting_component_count=1,
        casting_triangle_count=0,
        top_height_mm=float(summary.get("top_height_mm") or 5.5),
        inner_diameter_mm=float(summary.get("inner_diameter_mm") or 16.84),
        bottom_thickness_mm=float(
            summary.get("bottom_thickness_mm", spec.shank.bottom_thickness_mm)
        ),
        shoulder_width_mm=float(
            summary.get("shoulder_width_mm", spec.shank.shoulder_width_mm)
        ),
        overall_bbox_mm=bbox,
        exported_files=exported_files,
        audit=None,
        wax_weight_g=wax_weight_g,
        elevation_levels_mm=dict(summary.get("elevation_levels_mm") or {}),
    )


def _ensure_delivery_assets(
    job_id: str,
    source_dir: Path,
    is_preset: bool,
    need_zip: bool = False,
) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """
    Lazily ensure DXF, 2-page A4 PNG/PDF, and (optionally) production_pack.zip exist.
    Serialized per job_id so parallel UI requests never collide.
    """
    lock = _get_job_lock(job_id)
    with lock:
        report_path = source_dir / "report.json"
        spec_path = source_dir / "ring_spec.json"
        if not report_path.exists() or not spec_path.exists():
            raise HTTPException(status_code=404, detail="Job not found; build the ring first.")

        report = json.loads(report_path.read_text(encoding="utf-8"))
        spec = RingSpec.from_dict(json.loads(spec_path.read_text(encoding="utf-8")))
        sku_code = str(report.get("sku_code") or generate_sku_code(spec))

        if is_preset:
            # Presets already ship with PDF/PNG/DXF; only bundle ZIP into JOBS_ROOT/<job_id> if requested
            if need_zip:
                zip_dir = JOBS_ROOT / job_id
                zip_dir.mkdir(parents=True, exist_ok=True)
                zip_target = zip_dir / "production_pack.zip"
                if not zip_target.exists():
                    # Build zip reading directly from preset_dir, then move into JOBS_ROOT/<job_id>
                    # (never mutate presets_v3!)
                    tmp_dir = zip_dir / "_zip_stage"
                    tmp_dir.mkdir(parents=True, exist_ok=True)
                    try:
                        # Copy/link only the files needed for ZIP bundling
                        for cand in source_dir.iterdir():
                            if cand.is_file() and cand.suffix.lower() in (
                                ".pdf",
                                ".dxf",
                                ".svg",
                                ".csv",
                                ".json",
                                ".png",
                                ".stl",
                                ".3mf",
                                ".glb",
                            ) and not cand.name.startswith("blender_"):
                                dst = tmp_dir / cand.name
                                if not dst.exists():
                                    shutil.copy2(cand, dst)
                        built_zip = Path(export_production_zip(tmp_dir, sku_code, None))
                        shutil.move(str(built_zip), str(zip_target))
                    finally:
                        shutil.rmtree(tmp_dir, ignore_errors=True)
            url_prefix = f"/api/presets_v3/{source_dir.name}"
            return report, _build_files_urls(job_id, source_dir, report, url_prefix)

        # Custom job in JOBS_ROOT/<job_id>
        need_dxf = not (source_dir / "stone_map.dxf").exists()
        need_pdf = not (
            (source_dir / "production_page1.png").exists()
            and (source_dir / "production_page2.png").exists()
            and (source_dir / "production_drawing.pdf").exists()
        )

        if need_dxf or need_pdf:
            layout = solve_ring_layout(spec)
            metrics = _reconstruct_metrics_from_report(spec, report, source_dir)
            if need_dxf:
                dxf_path = export_stone_map_dxf(layout, source_dir / "stone_map.dxf")
                metrics.exported_files["stone_map_dxf"] = dxf_path
            if need_pdf:
                pdf_assets = export_production_a4_pdf_and_pages(
                    layout, metrics, source_dir, report=report
                )
                metrics.exported_files.update(pdf_assets)
            report["sku_code"] = sku_code
            report["exported_files"] = metrics.exported_files
            report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        if (need_zip or not (source_dir / "production_pack.zip").exists()) and (
            source_dir / "production_drawing.pdf"
        ).exists():
            zip_path = export_production_zip(source_dir, sku_code, report)
            exp = dict(report.get("exported_files") or {})
            exp["production_zip"] = zip_path
            report["exported_files"] = exp
            report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        return report, _build_files_urls(job_id, source_dir, report, f"/api/jobs/{job_id}")


def _get_hk_size_table() -> Dict[str, Dict[str, Any]]:
    """Return full half-size HK ring size table with graceful fallback."""
    info = getattr(_materials_mod, "HK_RING_SIZES_INFO", None)
    if isinstance(info, dict) and info:
        return info
    table: Dict[str, Dict[str, Any]] = {}
    for hk, diam in sorted(HK_RING_SIZES_MM.items()):
        us = round((3.0 + (hk - 6.0) * (8.0 / 18.0)) * 4.0) / 4.0
        table[str(hk)] = {
            "hk": float(hk),
            "diameter_mm": round(float(diam), 2),
            "circumference_mm": round(math.pi * float(diam), 1),
            "us": us,
        }
    return table


def _normalize_scheme_entry(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Keep full field parity between frontend (`name`, `saved_at`, `thumbnail`) and backend (`name_zh`, `created_at`, `thumb_url`)."""
    spec_dict = raw.get("spec") if isinstance(raw.get("spec"), dict) else {}
    name = str(
        raw.get("name")
        or raw.get("name_zh")
        or spec_dict.get("name_zh")
        or "定制方案"
    ).strip()
    saved_at = str(
        raw.get("saved_at")
        or raw.get("created_at")
        or datetime.now(timezone.utc).strftime("%Y/%m/%d %H:%M:%S")
    ).strip()
    created_at = str(raw.get("created_at") or datetime.now(timezone.utc).isoformat()).strip()
    thumb = str(raw.get("thumbnail") or raw.get("thumb_url") or "")
    sku_code = str(raw.get("sku_code") or spec_dict.get("sku_code") or "").strip().upper()
    scheme_id = str(raw.get("id") or f"sch_{uuid.uuid4().hex[:10]}")
    return {
        "id": scheme_id,
        "name": name,
        "name_zh": name,
        "saved_at": saved_at,
        "created_at": created_at,
        "sku_code": sku_code,
        "job_id": str(raw.get("job_id") or ""),
        "spec": spec_dict,
        "summary": raw.get("summary") or {},
        "thumbnail": thumb or None,
        "thumb_url": thumb,
    }


def _load_schemes() -> List[Dict[str, Any]]:
    with _SCHEMES_LOCK:
        if not SCHEMES_PATH.exists():
            return []
        try:
            data = json.loads(SCHEMES_PATH.read_text(encoding="utf-8"))
            if not isinstance(data, list):
                return []
            return [_normalize_scheme_entry(item) for item in data if isinstance(item, dict)]
        except Exception:
            return []


def _save_schemes(schemes: List[Dict[str, Any]]) -> None:
    with _SCHEMES_LOCK:
        SCHEMES_PATH.parent.mkdir(parents=True, exist_ok=True)
        SCHEMES_PATH.write_text(json.dumps(schemes, ensure_ascii=False, indent=2), encoding="utf-8")


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "version": "4.1.0",
        "preset_fast_path_count": len(_get_preset_hash_index()),
        "blender_available": BLENDER_BIN.exists(),
        "blender_path": str(BLENDER_BIN) if BLENDER_BIN.exists() else "",
        "showcase_video": "/api/output/spinel_double_halo_7x8/showcase_turntable.mp4"
        if (OUTPUT_ROOT / "spinel_double_halo_7x8" / "showcase_turntable.mp4").exists()
        else None,
    }


@app.get("/api/catalog")
def get_catalog() -> Dict[str, Any]:
    presets = get_presets()
    preset_dicts: List[Dict[str, Any]] = []
    preset_thumbs: Dict[str, str] = {}
    for p in presets:
        _canonicalize_spec(p)
        d = p.to_dict()
        d["sku_code"] = _compute_canonical_sku(p)
        preset_dicts.append(d)
        tpath = PRESETS_V3_ROOT / p.preset_id / "thumb.png"
        if tpath.exists():
            preset_thumbs[p.preset_id] = f"/api/presets_v3/{p.preset_id}/thumb.png"
    return {
        "presets": preset_dicts,
        "preset_thumbs": preset_thumbs,
        "gemstones": [asdict(g) for g in GEMSTONES.values()],
        "metals": [asdict(m) for m in METALS.values()],
        "hk_sizes": HK_RING_SIZES_MM,
        "hk_size_table": _get_hk_size_table(),
        "blender_available": BLENDER_BIN.exists(),
        "showcase_video_url": "/api/output/spinel_double_halo_7x8/showcase_turntable.mp4"
        if (OUTPUT_ROOT / "spinel_double_halo_7x8" / "showcase_turntable.mp4").exists()
        else None,
    }


@app.post("/api/layout")
def preview_layout(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Ultra-fast (<50ms) layout & stone count/carat preview without running 3D booleans."""
    try:
        spec = _canonicalize_spec(RingSpec.from_dict(payload))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid RingSpec: {exc}") from exc

    layout = solve_ring_layout(spec)
    return {
        "sku_code": _compute_canonical_sku(spec),
        "total_stone_count": layout.total_stone_count,
        "total_carat": layout.total_carat,
        "inner_diameter_mm": round(layout.inner_radius_mm * 2.0, 2),
        "halo_max_x_mm": layout.halo_max_x_mm,
        "halo_max_y_mm": layout.halo_max_y_mm,
        "warnings": layout.warnings,
        "stones_summary": [
            {
                "id": s.stone_id,
                "group": s.group,
                "gem_id": s.gem_id,
                "cut": s.cut,
                "width_mm": s.width_mm,
                "length_mm": s.length_mm,
                "carat": s.carat,
            }
            for s in layout.stones
        ],
    }


@app.post("/api/build")
def build_ring(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Build dual-version 3D jewelry package (v4.1):
    - Fast Path 1: Pre-rendered `presets_v3/<id>` hash hit (<15 ms, zero CAD rebuild!)
    - Fast Path 2: Cached `output/jobs/<job_id>` hit (<15 ms)
    - Interactive Fast Preview (`include_delivery=False`, default):
      Runs CAD + Finished/Casting GLB/STL/3MF + 11-check QA + BOM + Stone Map SVG,
      deferring heavy 2-page A4 matplotlib PDF/PNG & ZIP to `POST /api/jobs/{job_id}/delivery`.
    """
    t0 = time.perf_counter()
    include_delivery = bool(payload.get("include_delivery", False))
    try:
        spec = _canonicalize_spec(RingSpec.from_dict(payload))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid RingSpec: {exc}") from exc

    sku_code = _compute_canonical_sku(spec)
    if hasattr(spec, "sku_code"):
        spec.sku_code = sku_code

    job_id = _spec_hash(spec)

    # FAST PATH 1: Exact match against pre-rendered Blender-polished `presets_v3`
    preset_dir = _get_preset_hash_index().get(job_id)
    if preset_dir is not None and _has_core_preview_assets(preset_dir):
        report = json.loads((preset_dir / "report.json").read_text(encoding="utf-8"))
        sku_code = report.get("sku_code") or sku_code
        url_prefix = f"/api/presets_v3/{preset_dir.name}"
        files_urls = _build_files_urls(job_id, preset_dir, report, url_prefix)
        svg_path = preset_dir / "stone_map.svg"
        svg_content = svg_path.read_text(encoding="utf-8") if svg_path.exists() else ""
        return {
            "job_id": job_id,
            "sku_code": sku_code,
            "build_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "cache_hit": "preset_v3",
            "delivery_ready": _has_delivery_assets(preset_dir, is_preset=True),
            "spec": spec.to_dict(),
            "report": report,
            "files": files_urls,
            "stone_map_svg": svg_content,
        }

    # FAST PATH 2 / INTERACTIVE BUILD inside `output/jobs/<job_id>`
    job_dir = JOBS_ROOT / job_id
    report_path = job_dir / "report.json"
    cache_hit = "job_cache"

    if not _has_core_preview_assets(job_dir):
        lock = _get_job_lock(job_id)
        with lock:
            if not _has_core_preview_assets(job_dir):
                cache_hit = "built"
                job_dir.mkdir(parents=True, exist_ok=True)
                (job_dir / "ring_spec.json").write_text(spec.to_json(), encoding="utf-8")

                layout = solve_ring_layout(spec)
                metrics = build_and_export_ring(layout, job_dir)
                svg_path = export_stone_map_svg(layout, job_dir / "stone_map.svg")
                metrics.exported_files["stone_map_svg"] = svg_path
                report = export_stone_bom(layout, metrics, job_dir / "stone_bom.csv", report_path)
                report["sku_code"] = sku_code
                report["exported_files"] = metrics.exported_files

                if include_delivery:
                    dxf_path = export_stone_map_dxf(layout, job_dir / "stone_map.dxf")
                    metrics.exported_files["stone_map_dxf"] = dxf_path
                    pdf_assets = export_production_a4_pdf_and_pages(
                        layout, metrics, job_dir, report=report
                    )
                    metrics.exported_files.update(pdf_assets)
                    report["exported_files"] = metrics.exported_files
                    zip_path = export_production_zip(job_dir, sku_code, report)
                    metrics.exported_files["production_zip"] = zip_path
                    report["exported_files"] = metrics.exported_files

                report_path.write_text(
                    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
                )

    if include_delivery and not _has_delivery_assets(job_dir, is_preset=False):
        report, files_urls = _ensure_delivery_assets(job_id, job_dir, is_preset=False, need_zip=True)
        sku_code = report.get("sku_code") or sku_code
    else:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        sku_code = report.get("sku_code") or sku_code
        files_urls = _build_files_urls(job_id, job_dir, report, f"/api/jobs/{job_id}")

    svg_path = job_dir / "stone_map.svg"
    svg_content = svg_path.read_text(encoding="utf-8") if svg_path.exists() else ""

    return {
        "job_id": job_id,
        "sku_code": sku_code,
        "build_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "cache_hit": cache_hit,
        "delivery_ready": _has_delivery_assets(job_dir, is_preset=False),
        "spec": spec.to_dict(),
        "report": report,
        "files": files_urls,
        "stone_map_svg": svg_content,
    }


@app.post("/api/jobs/{job_id}/delivery")
def prepare_delivery_pack(job_id: str) -> Dict[str, Any]:
    """Lazily generate 2-page A4 PDF/PNG, DXF stone map, and ZIP bundle for a built job."""
    t0 = time.perf_counter()
    source_dir, is_preset = _resolve_job_source(job_id)
    if source_dir is None:
        raise HTTPException(status_code=404, detail="Job not found")

    report, files_urls = _ensure_delivery_assets(job_id, source_dir, is_preset=is_preset, need_zip=False)
    sku_code = str(report.get("sku_code") or f"MJ-{job_id[:8].upper()}")
    return {
        "job_id": job_id,
        "sku_code": sku_code,
        "delivery_ready": True,
        "build_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "files": files_urls,
    }


@app.get("/api/jobs/{job_id}/production_pack.zip")
def download_production_pack(job_id: str):
    """Serve cached factory production pack ZIP (generating PDF/DXF/ZIP lazily if needed)."""
    source_dir, is_preset = _resolve_job_source(job_id)
    if source_dir is None:
        raise HTTPException(status_code=404, detail="Job not found")

    report, _ = _ensure_delivery_assets(job_id, source_dir, is_preset=is_preset, need_zip=True)
    sku_code = str(report.get("sku_code") or f"MJ-{job_id[:8].upper()}")
    zip_path = (JOBS_ROOT / job_id / "production_pack.zip")
    if not zip_path.exists():
        raise HTTPException(status_code=404, detail="Production pack unavailable for this job")

    return FileResponse(
        str(zip_path),
        media_type="application/zip",
        filename=f"{sku_code}_production_pack.zip",
    )


# ---------------------------------------------------------------------------
# User-Saved Design Schemes (persisted to output/schemes.json)
# ---------------------------------------------------------------------------

@app.get("/api/schemes")
def list_schemes() -> Dict[str, Any]:
    return {"schemes": _load_schemes()}


@app.post("/api/schemes")
def save_scheme(payload: Dict[str, Any]) -> Dict[str, Any]:
    raw_spec = payload.get("spec")
    if not isinstance(raw_spec, dict):
        raise HTTPException(status_code=400, detail="Missing 'spec' object")
    try:
        spec = _canonicalize_spec(RingSpec.from_dict(raw_spec))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid RingSpec: {exc}") from exc

    sku_code = str(payload.get("sku_code") or _compute_canonical_sku(spec)).strip().upper()
    if hasattr(spec, "sku_code"):
        spec.sku_code = sku_code

    name = str(payload.get("name") or payload.get("name_zh") or spec.name_zh or "定制方案").strip()
    spec.name_zh = name
    scheme_id = str(payload.get("id") or f"sch_{uuid.uuid4().hex[:10]}")
    now_iso = datetime.now(timezone.utc).isoformat()
    saved_at = str(payload.get("saved_at") or datetime.now().strftime("%Y/%m/%d %H:%M:%S")).strip()
    thumb = str(payload.get("thumbnail") or payload.get("thumb_url") or "")

    entry = _normalize_scheme_entry(
        {
            "id": scheme_id,
            "name": name,
            "name_zh": name,
            "saved_at": saved_at,
            "created_at": now_iso,
            "sku_code": sku_code,
            "job_id": payload.get("job_id") or _spec_hash(spec),
            "spec": spec.to_dict(),
            "summary": payload.get("summary") or {},
            "thumbnail": thumb,
            "thumb_url": thumb,
        }
    )

    schemes = _load_schemes()
    schemes = [s for s in schemes if s.get("id") != scheme_id]
    schemes.insert(0, entry)
    _save_schemes(schemes)
    return {"scheme": entry, "total": len(schemes)}


@app.delete("/api/schemes/{scheme_id}")
def delete_scheme(scheme_id: str) -> Dict[str, Any]:
    schemes = _load_schemes()
    new_schemes = [s for s in schemes if s.get("id") != scheme_id]
    if len(new_schemes) == len(schemes):
        raise HTTPException(status_code=404, detail=f"Scheme '{scheme_id}' not found")
    _save_schemes(new_schemes)
    return {"status": "deleted", "id": scheme_id, "total": len(new_schemes)}


@app.post("/api/render-blender/{job_id}")
def render_blender_studio(job_id: str) -> Dict[str, Any]:
    """Run local Blender Cycles OptiX GPU studio render on a built job."""
    if not BLENDER_BIN.exists():
        raise HTTPException(status_code=503, detail=f"Blender not found at {BLENDER_BIN}")

    source_dir, is_preset = _resolve_job_source(job_id)
    if source_dir is None:
        raise HTTPException(status_code=404, detail="Job not found; build the ring first.")

    # If preset already has Blender renders, return immediately without re-rendering
    if is_preset and (source_dir / "blender_hero_render.png").exists():
        url_prefix = f"/api/presets_v3/{source_dir.name}"
        return {
            "job_id": job_id,
            "render_ms": 0.0,
            "blender_hero_png": f"{url_prefix}/blender_hero_render.png",
            "blender_dual_png": f"{url_prefix}/blender_dual_compare.png"
            if (source_dir / "blender_dual_compare.png").exists()
            else None,
            "blender_blend": f"{url_prefix}/ring_studio.blend"
            if (source_dir / "ring_studio.blend").exists()
            else None,
        }

    job_dir = JOBS_ROOT / job_id
    if is_preset:
        job_dir.mkdir(parents=True, exist_ok=True)
        for cand in source_dir.iterdir():
            if cand.is_file() and cand.suffix.lower() in (".json", ".glb", ".stl", ".3mf"):
                dst = job_dir / cand.name
                if not dst.exists():
                    shutil.copy2(cand, dst)

    spec_path = job_dir / "ring_spec.json"
    if not spec_path.exists():
        raise HTTPException(status_code=404, detail="Job not found; build the ring first.")

    spec = RingSpec.from_dict(json.loads(spec_path.read_text(encoding="utf-8")))
    metal = METALS.get(spec.metal_id, METALS["PT950"])
    main_gem = GEMSTONES.get(spec.main_stone.gem_id, GEMSTONES["spinel_red"])

    t0 = time.perf_counter()
    env = os.environ.copy()
    env["TEMP"] = str(PROJECT_ROOT / ".cache" / "tmp")
    env["TMP"] = str(PROJECT_ROOT / ".cache" / "tmp")
    cmd = [
        str(BLENDER_BIN),
        "-b",
        "--factory-startup",
        "--python",
        str(BLENDER_DYNAMIC_SCRIPT),
        "--",
        str(job_dir),
        metal.color_hex,
        main_gem.color_hex,
        str(main_gem.ior),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, env=env)
    if proc.returncode != 0 or not (job_dir / "blender_hero_render.png").exists():
        raise HTTPException(status_code=500, detail=f"Blender render failed: {proc.stderr[-500:]}")

    return {
        "job_id": job_id,
        "render_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "blender_hero_png": f"/api/jobs/{job_id}/blender_hero_render.png?t={int(time.time())}",
        "blender_dual_png": f"/api/jobs/{job_id}/blender_dual_compare.png?t={int(time.time())}",
        "blender_blend": f"/api/jobs/{job_id}/ring_studio.blend",
    }


@app.post("/api/open-blender/{job_id}")
def open_in_desktop_blender(job_id: str) -> Dict[str, Any]:
    """Launch desktop Blender GUI with the generated `.blend` studio file."""
    if not BLENDER_BIN.exists():
        raise HTTPException(status_code=503, detail="Blender not installed")
    source_dir, is_preset = _resolve_job_source(job_id)
    if source_dir is None:
        raise HTTPException(status_code=404, detail="Job not found")
    blend_path = source_dir / "ring_studio.blend"
    if not blend_path.exists():
        render_blender_studio(job_id)
        blend_path = (JOBS_ROOT / job_id / "ring_studio.blend") if not is_preset else blend_path
    subprocess.Popen([str(BLENDER_BIN), str(blend_path)])
    return {"status": "opened", "blend_path": str(blend_path)}


@app.get("/api/jobs/{job_id}/{filename}")
def serve_job_file(job_id: str, filename: str):
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    source_dir, is_preset = _resolve_job_source(job_id)
    if source_dir is None:
        raise HTTPException(status_code=404, detail="Job not found")

    target = (source_dir / filename).resolve()
    if not str(target).startswith(str(source_dir.resolve())):
        raise HTTPException(status_code=400, detail="Invalid path")

    # Lazy on-demand generation if user directly downloads PDF/PNG/DXF before opening DeliveryModal
    if not target.exists() and filename in (
        "production_drawing.pdf",
        "production_page1.png",
        "production_page2.png",
        "production_sheet.png",
        "stone_map.dxf",
    ):
        _ensure_delivery_assets(job_id, source_dir, is_preset=is_preset, need_zip=False)

    if not target.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(target))


@app.get("/api/presets_v3/{preset_id}/{filename}")
def serve_preset_v3_file(preset_id: str, filename: str):
    target = (PRESETS_V3_ROOT / preset_id / filename).resolve()
    if not str(target).startswith(str(PRESETS_V3_ROOT.resolve())) or not target.exists():
        raise HTTPException(status_code=404, detail="Preset asset not found")
    return FileResponse(str(target))


@app.get("/api/output/{preset_id}/{filename}")
def serve_output_file(preset_id: str, filename: str):
    target = (OUTPUT_ROOT / preset_id / filename).resolve()
    if not str(target).startswith(str(OUTPUT_ROOT.resolve())) or not target.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(target))


# Serve built frontend static files when present (single-command production mode)
DIST_DIR = PROJECT_ROOT / "frontend" / "dist"
if DIST_DIR.exists():
    app.mount("/", StaticFiles(directory=str(DIST_DIR), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.server:app", host="127.0.0.1", port=8765, reload=False)
