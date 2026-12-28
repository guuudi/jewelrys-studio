"""
Track-B CAD Sandbox <-> Main Workbench Safe Sync Manager.

Enforces strict file ownership boundaries:
- ONLY allowlisted Track-B CAD files may ever be pushed to `backend/cad/`.
- Frozen shared contracts (`schema.py`, `materials.py`, `__init__.py`),
  `backend/api/server.py`, and `frontend/` are NEVER modified on push.
- Automatic timestamped backups are created in `cad_workbench/output/.backups/`
  before any pull or push operation.
"""
from __future__ import annotations

from datetime import datetime
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import sys
from typing import Any, Dict, List, Optional

WORKBENCH_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = WORKBENCH_ROOT.parent
MAIN_CAD_DIR = PROJECT_ROOT / "backend" / "cad"
SANDBOX_CAD_DIR = WORKBENCH_ROOT / "sandbox_cad"
MAIN_PRESETS_OUT = PROJECT_ROOT / "output" / "presets_v3"
SANDBOX_OUT_DIR = WORKBENCH_ROOT / "output" / "sandbox"
BACKUP_ROOT = WORKBENCH_ROOT / "output" / ".backups"

# Strictly owned Track-B writable CAD files
SYNC_ALLOWLIST: tuple[str, ...] = (
    "gems.py",
    "layout_solver.py",
    "ring_builder.py",
    "mesh_audit.py",
    "presets.py",
    "drawing_export.py",
    "audit_all_presets.py",
)

# Frozen contracts — mirrored read-only from main, NEVER pushed back
FROZEN_MAIN_FILES: tuple[str, ...] = (
    "schema.py",
    "materials.py",
    "__init__.py",
)

# Artifacts eligible for single-preset sync to main `output/presets_v3/<preset_id>/`
PRESET_SYNC_PATTERNS: tuple[str, ...] = (
    "finished_assembly.glb",
    "finished_metal.stl",
    "finished_gems.stl",
    "casting_shrink*.glb",
    "casting_shrink*.stl",
    "casting_shrink*.3mf",
    "ring_spec.json",
    "report.json",
    "stone_bom.csv",
    "stone_map.dxf",
    "stone_map.svg",
    "production_sheet.png",
)


def _sha256(path: Path) -> str:
    if not path.exists():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_backup_dir(tag: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    bdir = BACKUP_ROOT / f"{stamp}_{tag}"
    bdir.mkdir(parents=True, exist_ok=True)
    return bdir


def get_sync_diff() -> Dict[str, Any]:
    """Return structured diff summary between `sandbox_cad/` and `backend/cad/`."""
    files_report: List[Dict[str, Any]] = []
    modified_files: List[str] = []

    for fname in SYNC_ALLOWLIST:
        main_p = MAIN_CAD_DIR / fname
        sand_p = SANDBOX_CAD_DIR / fname
        h_main = _sha256(main_p)
        h_sand = _sha256(sand_p)
        changed = bool(h_sand) and (h_main != h_sand)
        added = 0
        removed = 0
        diff_preview = ""
        if changed:
            modified_files.append(fname)
            main_lines = main_p.read_text(encoding="utf-8").splitlines() if main_p.exists() else []
            sand_lines = sand_p.read_text(encoding="utf-8").splitlines()
            udiff = list(
                difflib.unified_diff(
                    main_lines,
                    sand_lines,
                    fromfile=f"main/backend/cad/{fname}",
                    tofile=f"sandbox_cad/{fname}",
                    lineterm="",
                    n=2,
                )
            )
            for line in udiff:
                if line.startswith("+") and not line.startswith("+++"):
                    added += 1
                elif line.startswith("-") and not line.startswith("---"):
                    removed += 1
            diff_preview = "\n".join(udiff[:160])

        files_report.append({
            "file": fname,
            "changed": changed,
            "lines_added": added,
            "lines_removed": removed,
            "main_sha8": h_main[:8],
            "sandbox_sha8": h_sand[:8],
            "diff_preview": diff_preview,
        })

    frozen_drift: List[str] = []
    for fname in FROZEN_MAIN_FILES:
        if _sha256(MAIN_CAD_DIR / fname) != _sha256(SANDBOX_CAD_DIR / fname):
            frozen_drift.append(fname)

    return {
        "allowlist": list(SYNC_ALLOWLIST),
        "frozen_files": list(FROZEN_MAIN_FILES),
        "frozen_drift": frozen_drift,
        "modified_count": len(modified_files),
        "modified_files": modified_files,
        "files": files_report,
    }


def pull_from_main(include_allowlist: bool = False) -> Dict[str, Any]:
    """
    Sync frozen contracts from `backend/cad/` into `sandbox_cad/`.
    If `include_allowlist=True`, also resets editable sandbox CAD files to main (with backup).
    """
    SANDBOX_CAD_DIR.mkdir(parents=True, exist_ok=True)
    targets = list(FROZEN_MAIN_FILES) + (list(SYNC_ALLOWLIST) if include_allowlist else [])
    bdir = _make_backup_dir("pull_sandbox")
    copied: List[str] = []
    for fname in targets:
        src = MAIN_CAD_DIR / fname
        dst = SANDBOX_CAD_DIR / fname
        if not src.exists():
            continue
        if dst.exists():
            shutil.copy2(dst, bdir / fname)
        shutil.copy2(src, dst)
        copied.append(fname)
    return {
        "ok": True,
        "copied": copied,
        "backup_dir": str(bdir),
    }


def sync_code_to_main(files: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Push ONLY verified allowlisted CAD files from `sandbox_cad/` to `backend/cad/`.
    Never touches frozen contracts (`schema.py`, `materials.py`), `server.py`, or `frontend/`.
    """
    status = get_sync_diff()
    if status["frozen_drift"]:
        raise RuntimeError(
            f"检测到冻结契约文件与主工作台不一致: {status['frozen_drift']}，请先执行 pull_from_main 对齐冻结契约。"
        )

    requested = list(files) if files else list(status["modified_files"])
    invalid = [f for f in requested if f not in SYNC_ALLOWLIST]
    if invalid:
        raise ValueError(f"禁止同步非轨道B独占文件: {invalid}")

    if not requested:
        return {"ok": True, "synced": [], "backup_dir": "", "message": "沙盒与主工作台代码完全一致，无需同步。"}

    bdir = _make_backup_dir("push_main_cad")
    synced: List[str] = []
    for fname in requested:
        src = SANDBOX_CAD_DIR / fname
        dst = MAIN_CAD_DIR / fname
        if not src.exists():
            continue
        if dst.exists():
            shutil.copy2(dst, bdir / fname)
        shutil.copy2(src, dst)
        synced.append(fname)

    return {
        "ok": True,
        "synced": synced,
        "backup_dir": str(bdir),
        "message": f"已安全同步 {len(synced)} 个 CAD 模块至主工作台 backend/cad/。",
    }


def sync_preset_artifacts_to_main(preset_id: str, require_audit_pass: bool = True) -> Dict[str, Any]:
    """
    Copy verified sandbox artifacts for a single `preset_id` to `output/presets_v3/<preset_id>/`.
    Blocks sync if sandbox QA report did not pass (when `require_audit_pass=True`).
    """
    src_dir = SANDBOX_OUT_DIR / preset_id
    if not src_dir.exists():
        raise FileNotFoundError(f"沙盒尚未构建预设 {preset_id}，请先在沙盒中构建并验收。")

    audit_path = src_dir / "sandbox_meta.json"
    if require_audit_pass:
        if not audit_path.exists():
            raise RuntimeError(f"缺少沙盒模检记录 {audit_path.name}，已阻止同步。")
        meta = json.loads(audit_path.read_text(encoding="utf-8"))
        audit = meta.get("audit") or {}
        if not audit.get("passed"):
            issues = audit.get("notes") or audit.get("gallery_issues") or ["未通过模检"]
            raise RuntimeError(f"预设 {preset_id} 沙盒模检未通过，已阻止同步至主工作台: {issues[:3]}")

    dst_dir = MAIN_PRESETS_OUT / preset_id
    dst_dir.mkdir(parents=True, exist_ok=True)
    bdir = _make_backup_dir(f"push_preset_{preset_id}")

    copied: List[str] = []
    for pat in PRESET_SYNC_PATTERNS:
        for fpath in src_dir.glob(pat):
            if not fpath.is_file():
                continue
            target = dst_dir / fpath.name
            if target.exists():
                shutil.copy2(target, bdir / fpath.name)
            shutil.copy2(fpath, target)
            copied.append(fpath.name)

    return {
        "ok": True,
        "preset_id": preset_id,
        "copied": sorted(set(copied)),
        "target_dir": str(dst_dir),
        "backup_dir": str(bdir),
        "message": f"已将 {preset_id} 的 {len(copied)} 个已验收模型/图纸文件同步至主工作台。",
    }


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else "status"
    if cmd == "status":
        print(json.dumps(get_sync_diff(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "pull":
        reset_all = "--all" in args
        print(json.dumps(pull_from_main(include_allowlist=reset_all), ensure_ascii=False, indent=2))
        return 0
    if cmd == "push-code":
        target_files = [a for a in args[1:] if not a.startswith("--")] or None
        print(json.dumps(sync_code_to_main(target_files), ensure_ascii=False, indent=2))
        return 0
    if cmd == "push-preset":
        if len(args) < 2:
            print("Usage: sync_manager.py push-preset <preset_id>", file=sys.stderr)
            return 2
        print(json.dumps(sync_preset_artifacts_to_main(args[1]), ensure_ascii=False, indent=2))
        return 0
    print("Unknown command. Use: status | pull [--all] | push-code [files...] | push-preset <preset_id>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
