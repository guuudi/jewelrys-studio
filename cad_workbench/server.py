"""
Track-B Isolated CAD Debugging Workbench Server (Port 8775).

- Calls main workbench presets & models (`source="main"`) in strictly read-only mode
  (never mutates main `backend/cad/` or `output/presets_v3/` during debugging).
- Dynamically loads & hot-reloads `cad_workbench/sandbox_cad/` (`source="sandbox"`)
  for rapid structural CAD iteration and QA verification.
- Serves local Three.js directly from `frontend/node_modules/three` (100% offline, zero CDN).
- Provides a guarded Sync API (`sync_manager.py`) to push ONLY verified Track-B CAD files
  and verified preset artifacts back to the main workbench upon explicit confirmation.
"""
from __future__ import annotations

from dataclasses import asdict
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

WORKBENCH_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = WORKBENCH_ROOT.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
MAIN_PRESETS_OUT = PROJECT_ROOT / "output" / "presets_v3"
THREE_VENDOR_DIR = PROJECT_ROOT / "frontend" / "node_modules" / "three"
STATIC_DIR = WORKBENCH_ROOT / "static"
OUTPUT_DIR = WORKBENCH_ROOT / "output"
BLENDER_BIN = Path(os.environ.get("BLENDER_PATH", r"D:\Blender\blender.exe"))
CLAY_SCRIPT = WORKBENCH_ROOT / "clay_render.py"

for p in (str(WORKBENCH_ROOT), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import sync_manager

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
(OUTPUT_DIR / "main").mkdir(parents=True, exist_ok=True)
(OUTPUT_DIR / "sandbox").mkdir(parents=True, exist_ok=True)

_BUILD_LOCK = threading.Lock()

app = FastAPI(title="MeetJewelry Track-B CAD Workbench", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

if THREE_VENDOR_DIR.exists():
    app.mount("/vendor/three", StaticFiles(directory=str(THREE_VENDOR_DIR)), name="three_vendor")


def _load_cad_engine(source: str, hot_reload: bool = False):
    """
    Import either main (`cad.*` from `backend/cad`) or isolated Track-B sandbox (`sandbox_cad.*`).
    When `hot_reload=True` for `sandbox`, reloads all Track-B modules in topological order.
    """
    pkg = "sandbox_cad" if source == "sandbox" else "cad"
    mod_order = (
        "schema",
        "materials",
        "gems",
        "layout_solver",
        "mesh_audit",
        "ring_builder",
        "presets",
        "drawing_export",
    )
    loaded: Dict[str, Any] = {}
    for name in mod_order:
        full = f"{pkg}.{name}"
        if hot_reload and full in sys.modules:
            loaded[name] = importlib.reload(sys.modules[full])
        else:
            loaded[name] = importlib.import_module(full)
    return loaded


def _deep_merge(base: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class BuildRequest(BaseModel):
    preset_id: str = "emerald_baguette_three_stone"
    source: str = "sandbox"  # "main" | "sandbox"
    spec_override: Optional[Dict[str, Any]] = None
    force_rebuild: bool = True
    use_existing_main_cache: bool = False


class ClayRenderRequest(BaseModel):
    preset_id: str = "emerald_baguette_three_stone"
    source: str = "sandbox"
    mode: str = "finished"  # "finished" | "casting"
    hide_gems: bool = False


class SyncPushRequest(BaseModel):
    mode: str = "code"  # "code" | "preset" | "both"
    preset_id: Optional[str] = None
    files: Optional[List[str]] = None


class SyncPullRequest(BaseModel):
    include_allowlist: bool = False


def _find_glb_files(folder: Path) -> Dict[str, Optional[str]]:
    fin = folder / "finished_assembly.glb"
    cast_candidates = sorted(folder.glob("casting_shrink*.glb"))
    cast = cast_candidates[0] if cast_candidates else None
    clay = folder / "clay_4view.png"
    return {
        "finished_glb": fin.name if fin.exists() else None,
        "casting_glb": cast.name if cast else None,
        "clay_4view": clay.name if clay.exists() else None,
    }


def _copy_main_preset_readonly(preset_id: str) -> Optional[Dict[str, Any]]:
    """Load prebuilt main workbench artifacts read-only into `cad_workbench/output/main/<preset_id>`."""
    src_dir = MAIN_PRESETS_OUT / preset_id
    fin_glb = src_dir / "finished_assembly.glb"
    rep_path = src_dir / "report.json"
    spec_path = src_dir / "ring_spec.json"
    if not (fin_glb.exists() and rep_path.exists() and spec_path.exists()):
        return None

    dst_dir = OUTPUT_DIR / "main" / preset_id
    dst_dir.mkdir(parents=True, exist_ok=True)
    for pat in ("finished_assembly.glb", "casting_shrink*.glb", "ring_spec.json", "report.json"):
        for f in src_dir.glob(pat):
            shutil.copy2(f, dst_dir / f.name)

    report = json.loads(rep_path.read_text(encoding="utf-8"))
    summary = report.get("summary") or report
    spec_dict = json.loads(spec_path.read_text(encoding="utf-8"))
    glbs = _find_glb_files(dst_dir)
    ts = int(time.time() * 1000)
    return {
        "preset_id": preset_id,
        "source": "main",
        "from_main_cache": True,
        "build_time_s": 0.0,
        "spec": spec_dict,
        "metrics": {
            "metal_id": spec_dict.get("metal_id", "PT950"),
            "metal_weight_g": summary.get("metal_weight_g", 0.0),
            "casting_weight_g": summary.get("casting_weight_g", 0.0),
            "wax_weight_g": summary.get("wax_weight_g", 0.0),
            "total_stone_count": summary.get("total_stone_count", 0),
            "total_carat": summary.get("total_carat", 0.0),
            "top_height_mm": summary.get("top_height_mm", 0.0),
            "inner_diameter_mm": summary.get("inner_diameter_mm", 16.84),
            "overall_bbox_mm": summary.get("overall_bbox_mm", [0, 0, 0]),
            "elevation_levels_mm": summary.get("elevation_levels_mm", {}),
        },
        "audit": report.get("audit"),
        "warnings": report.get("warnings", []),
        "urls": {
            "finished_glb": f"/files/main/{preset_id}/{glbs['finished_glb']}?v={ts}" if glbs["finished_glb"] else None,
            "casting_glb": f"/files/main/{preset_id}/{glbs['casting_glb']}?v={ts}" if glbs["casting_glb"] else None,
            "clay_4view": f"/files/main/{preset_id}/{glbs['clay_4view']}?v={ts}" if glbs["clay_4view"] else None,
        },
    }


@app.get("/")
def serve_index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/presets")
def api_list_presets():
    eng = _load_cad_engine("sandbox", hot_reload=False)
    presets = eng["presets"].get_presets()
    cat_labels = eng["presets"].PRESET_CATEGORY_LABELS

    items = []
    for sp in presets:
        main_ready = (MAIN_PRESETS_OUT / sp.preset_id / "finished_assembly.glb").exists()
        sand_meta_p = OUTPUT_DIR / "sandbox" / sp.preset_id / "sandbox_meta.json"
        sand_passed: Optional[bool] = None
        if sand_meta_p.exists():
            try:
                sand_passed = bool(json.loads(sand_meta_p.read_text(encoding="utf-8")).get("audit", {}).get("passed"))
            except Exception:
                sand_passed = None
        items.append({
            "preset_id": sp.preset_id,
            "name_zh": sp.name_zh,
            "category": sp.category,
            "category_zh": cat_labels.get(sp.category, sp.category),
            "metal_id": sp.metal_id,
            "cluster_count": sp.main_stone.cluster_count,
            "cut": sp.main_stone.cut,
            "shoulder_style": sp.shank.shoulder_style,
            "basket_style": sp.basket.style,
            "main_ready": main_ready,
            "sandbox_passed": sand_passed,
        })

    return {
        "presets": items,
        "categories": cat_labels,
        "blender_available": BLENDER_BIN.exists(),
        "sync": sync_manager.get_sync_diff(),
    }


@app.post("/api/build")
def api_build(req: BuildRequest):
    if req.source not in ("main", "sandbox"):
        raise HTTPException(status_code=400, detail="source 必须为 'main' 或 'sandbox'")

    with _BUILD_LOCK:
        # Fast path: load existing main workbench model directly when no parameter override is requested
        if req.source == "main" and req.use_existing_main_cache and not req.spec_override:
            cached = _copy_main_preset_readonly(req.preset_id)
            if cached is not None:
                return cached

        t0 = time.perf_counter()
        eng = _load_cad_engine(req.source, hot_reload=(req.source == "sandbox"))
        preset_map = {p.preset_id: p for p in eng["presets"].get_presets()}
        if req.preset_id not in preset_map:
            raise HTTPException(status_code=404, detail=f"未找到预设: {req.preset_id}")

        base_spec = preset_map[req.preset_id]
        spec_dict = base_spec.to_dict()
        if req.spec_override:
            spec_dict = _deep_merge(spec_dict, req.spec_override)
        spec = eng["schema"].RingSpec.from_dict(spec_dict)

        out_dir = OUTPUT_DIR / req.source / req.preset_id
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "ring_spec.json").write_text(spec.to_json(), encoding="utf-8")

        layout = eng["layout_solver"].solve_ring_layout(spec)
        metrics = eng["ring_builder"].build_and_export_ring(layout, out_dir)

        # Also generate BOM/DXF/SVG/report for sandbox so sync-preset is self-contained
        if req.source == "sandbox":
            try:
                de = eng["drawing_export"]
                de.export_stone_map_dxf(layout, out_dir / "stone_map.dxf")
                de.export_stone_map_svg(layout, out_dir / "stone_map.svg")
                report = de.export_stone_bom(layout, metrics, out_dir / "stone_bom.csv", out_dir / "report.json")
                if metrics.audit:
                    report["audit"] = metrics.audit.to_dict()
                (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception as exc:
                layout.warnings.append(f"图纸附属导出跳过: {exc}")

        dt = round(time.perf_counter() - t0, 2)
        audit_dict = metrics.audit.to_dict() if metrics.audit else None
        glbs = _find_glb_files(out_dir)
        ts = int(time.time() * 1000)

        payload = {
            "preset_id": req.preset_id,
            "source": req.source,
            "from_main_cache": False,
            "build_time_s": dt,
            "spec": spec.to_dict(),
            "metrics": {
                "metal_id": metrics.metal_id,
                "metal_name_zh": metrics.metal_name_zh,
                "metal_volume_mm3": metrics.metal_volume_mm3,
                "metal_weight_g": metrics.metal_weight_g,
                "casting_weight_g": metrics.casting_weight_g,
                "wax_weight_g": metrics.wax_weight_g,
                "total_stone_count": layout.total_stone_count,
                "total_carat": layout.total_carat,
                "top_height_mm": metrics.top_height_mm,
                "inner_diameter_mm": metrics.inner_diameter_mm,
                "overall_bbox_mm": list(metrics.overall_bbox_mm),
                "casting_triangle_count": metrics.casting_triangle_count,
                "elevation_levels_mm": metrics.elevation_levels_mm,
            },
            "audit": audit_dict,
            "warnings": layout.warnings,
            "urls": {
                "finished_glb": f"/files/{req.source}/{req.preset_id}/{glbs['finished_glb']}?v={ts}" if glbs["finished_glb"] else None,
                "casting_glb": f"/files/{req.source}/{req.preset_id}/{glbs['casting_glb']}?v={ts}" if glbs["casting_glb"] else None,
                "clay_4view": f"/files/{req.source}/{req.preset_id}/{glbs['clay_4view']}?v={ts}" if glbs["clay_4view"] else None,
            },
        }
        (out_dir / "sandbox_meta.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return payload


@app.post("/api/render-clay")
def api_render_clay(req: ClayRenderRequest):
    if not BLENDER_BIN.exists():
        raise HTTPException(status_code=503, detail=f"未检测到 Blender: {BLENDER_BIN}")
    out_dir = OUTPUT_DIR / req.source / req.preset_id
    glbs = _find_glb_files(out_dir)
    glb_name = glbs["casting_glb"] if req.mode == "casting" else glbs["finished_glb"]
    if not glb_name:
        raise HTTPException(status_code=404, detail="请先构建该预设模型后再生成 Blender 灰模四视图")

    glb_path = out_dir / glb_name
    label = f"{req.preset_id} [{req.source.upper()} / {req.mode}] · Track-B Gray Clay QA"
    cmd = [
        str(BLENDER_BIN),
        "-b",
        "--factory-startup",
        "--python",
        str(CLAY_SCRIPT),
        "--",
        "--glb",
        str(glb_path),
        "--out",
        str(out_dir),
        "--label",
        label,
        "--res",
        "760",
    ]
    if req.hide_gems:
        cmd.append("--hide-gems")

    t0 = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        raise HTTPException(status_code=500, detail=f"Blender 渲染失败: {(proc.stderr or proc.stdout)[-600:]}")

    # Compose 2x2 labeled sheet via project venv Pillow (Blender's bundled Python may omit PIL)
    sheet_path = out_dir / "clay_4view.png"
    try:
        from PIL import Image, ImageDraw

        panel_specs = [
            ("1. Front View (XZ Ring Profile)", out_dir / "clay_front.png"),
            ("2. Side View (YZ Shoulder & Head)", out_dir / "clay_side.png"),
            ("3. 45-deg Macro (Gallery & Shoulder)", out_dir / "clay_macro45.png"),
            ("4. Underside 45-deg (Azure & Bridge)", out_dir / "clay_underside.png"),
        ]
        if all(p.exists() for _, p in panel_specs):
            imgs = [(t, Image.open(p).convert("RGB")) for t, p in panel_specs]
            w, h = imgs[0][1].size
            pad, top_h, lbl_h = 16, 44, 26
            canvas = Image.new("RGB", (w * 2 + pad * 3, h * 2 + pad * 3 + top_h + lbl_h * 2), (238, 241, 245))
            draw = ImageDraw.Draw(canvas)
            draw.text((pad, 14), label, fill=(24, 30, 38))
            positions = [
                (pad, top_h),
                (pad * 2 + w, top_h),
                (pad, top_h + lbl_h + h + pad),
                (pad * 2 + w, top_h + lbl_h + h + pad),
            ]
            for (t, im), (px, py) in zip(imgs, positions):
                draw.text((px + 4, py + 4), t, fill=(40, 48, 58))
                canvas.paste(im, (px, py + lbl_h))
                draw.rectangle([px, py + lbl_h, px + w - 1, py + lbl_h + h - 1], outline=(188, 196, 208), width=1)
            canvas.save(sheet_path)
    except Exception:
        pass

    ts = int(time.time() * 1000)
    return {
        "ok": True,
        "render_time_s": round(time.perf_counter() - t0, 2),
        "clay_4view_url": f"/files/{req.source}/{req.preset_id}/clay_4view.png?v={ts}",
        "panels": {
            "front": f"/files/{req.source}/{req.preset_id}/clay_front.png?v={ts}",
            "side": f"/files/{req.source}/{req.preset_id}/clay_side.png?v={ts}",
            "macro45": f"/files/{req.source}/{req.preset_id}/clay_macro45.png?v={ts}",
            "underside": f"/files/{req.source}/{req.preset_id}/clay_underside.png?v={ts}",
        },
    }


@app.get("/api/sync/status")
def api_sync_status():
    return sync_manager.get_sync_diff()


@app.post("/api/sync/pull")
def api_sync_pull(req: SyncPullRequest):
    with _BUILD_LOCK:
        return sync_manager.pull_from_main(include_allowlist=req.include_allowlist)


@app.post("/api/sync/push")
def api_sync_push(req: SyncPushRequest):
    with _BUILD_LOCK:
        results: Dict[str, Any] = {}
        try:
            if req.mode in ("code", "both"):
                results["code"] = sync_manager.sync_code_to_main(req.files)
            if req.mode in ("preset", "both"):
                if not req.preset_id:
                    raise ValueError("同步单款模型时必须提供 preset_id")
                results["preset"] = sync_manager.sync_preset_artifacts_to_main(req.preset_id, require_audit_pass=True)
        except (ValueError, FileNotFoundError, RuntimeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "results": results, "sync": sync_manager.get_sync_diff()}


@app.get("/files/{source}/{preset_id}/{filename}")
def serve_output_file(source: str, preset_id: str, filename: str):
    if source not in ("main", "sandbox") or "/" in preset_id or "\\" in preset_id or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="非法路径")
    fpath = OUTPUT_DIR / source / preset_id / filename
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(fpath, headers={"Cache-Control": "no-store"})
