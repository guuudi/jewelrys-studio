"""
Industrial Gray-Clay 4-View CAD Inspection Renderer (Headless Blender).

Renders any GLB ring model (main workbench or Track-B sandbox) in pure matte industrial clay
to inspect structural topology without gemstone sparkle or metal reflection distractions:
  1. Front View (XZ ring plane: gallery arcade, shoulder arch, finger bore)
  2. Side View  (YZ profile: head width, side-stone height chain, shank taper)
  3. 45° Macro Close-up (zoomed on main+side gallery, seat cuts, shoulder junction)
  4. Underside 45° View (open azure light windows, under-bridge, lower seat collars)

Outputs individual PNGs + a combined 2x2 labeled sheet (`clay_4view.png`).
Usage:
  blender.exe -b --python clay_render.py -- --glb <path.glb> --out <out_dir> [--hide-gems] [--label "text"]
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
import sys

import bpy
from mathutils import Euler, Vector


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    p = argparse.ArgumentParser()
    p.add_argument("--glb", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--hide-gems", action="store_true")
    p.add_argument("--label", default="Track-B Industrial Gray Clay Inspection")
    p.add_argument("--res", type=int, default=800)
    return p.parse_args(argv)


def _clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _make_clay_material(name: str, rgba: tuple[float, float, float, float], roughness: float = 0.56, alpha: float = 1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")

    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.32
    if alpha < 0.99 and "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha
    return mat


def _setup_lighting_and_world() -> None:
    scene = bpy.context.scene
    world = bpy.data.worlds.new("ClayWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.91, 0.92, 0.94, 1.0)
        bg.inputs["Strength"].default_value = 0.55

    def add_area(name: str, loc: tuple[float, float, float], target: tuple[float, float, float], energy: float, size: float, color=(1.0, 1.0, 1.0)):
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.energy = energy
        ldata.size = size
        ldata.color = color
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        scene.collection.objects.link(lobj)
        lobj.location = Vector(loc)
        direction = Vector(target) - lobj.location
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    # Neutral studio 3-point + underside fill lighting for zero-glare structural clarity
    add_area("KeyLight", (24.0, -30.0, 32.0), (0.0, 0.0, 6.0), 4200.0, 18.0, (1.0, 0.99, 0.97))
    add_area("FillLight", (-28.0, -18.0, 18.0), (0.0, 0.0, 4.0), 2100.0, 22.0, (0.95, 0.97, 1.0))
    add_area("RimLight", (6.0, 30.0, 26.0), (0.0, 0.0, 8.0), 2600.0, 16.0, (1.0, 1.0, 1.0))
    add_area("BottomFill", (0.0, -12.0, -28.0), (0.0, 0.0, 4.0), 1600.0, 24.0, (0.97, 0.98, 1.0))


def _configure_render(res: int) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 20
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.render.resolution_x = res
    scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.0


def _world_bounds(objs: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for obj in objs:
        if obj.type != "MESH" or obj.hide_render:
            continue
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            lo.x = min(lo.x, wc.x)
            lo.y = min(lo.y, wc.y)
            lo.z = min(lo.z, wc.z)
            hi.x = max(hi.x, wc.x)
            hi.y = max(hi.y, wc.y)
            hi.z = max(hi.z, wc.z)
    return lo, hi


def _aim_camera(cam_obj: bpy.types.Object, loc: Vector, target: Vector, ortho_scale: float | None = None, lens: float = 85.0) -> None:
    cam_obj.location = loc
    direction = target - loc
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    if ortho_scale is not None:
        cam_obj.data.type = "ORTHO"
        cam_obj.data.ortho_scale = ortho_scale
    else:
        cam_obj.data.type = "PERSP"
        cam_obj.data.lens = lens
    cam_obj.data.clip_start = 0.1
    cam_obj.data.clip_end = 500.0


def _compose_2x2_sheet(panel_paths: list[tuple[str, Path]], out_path: Path, header: str) -> None:
    try:
        from PIL import Image, ImageDraw
    except Exception:
        # Fallback: copy macro view if Pillow isn't in Blender's Python
        return

    imgs = [(title, Image.open(p).convert("RGB")) for title, p in panel_paths]
    w, h = imgs[0][1].size
    pad = 16
    top_h = 48
    lbl_h = 28
    canvas = Image.new("RGB", (w * 2 + pad * 3, h * 2 + pad * 3 + top_h + lbl_h * 2), (242, 244, 247))
    draw = ImageDraw.Draw(canvas)
    draw.text((pad, 14), header, fill=(30, 36, 44))

    positions = [
        (pad, top_h),
        (pad * 2 + w, top_h),
        (pad, top_h + lbl_h + h + pad),
        (pad * 2 + w, top_h + lbl_h + h + pad),
    ]
    for (title, im), (px, py) in zip(imgs, positions):
        draw.text((px + 4, py + 4), title, fill=(45, 52, 62))
        canvas.paste(im, (px, py + lbl_h))
        draw.rectangle([px, py + lbl_h, px + w - 1, py + lbl_h + h - 1], outline=(195, 202, 212), width=1)

    canvas.save(out_path)


def main() -> None:
    args = _parse_args()
    glb_path = Path(args.glb).resolve()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    _clear_scene()
    bpy.ops.import_scene.gltf(filepath=str(glb_path))

    # NOTE: Blender glTF importer automatically converts glTF Y-up -> Blender Z-up by rotating +90° around X.
    # Our GLB is already written in CAD Z-up (1 unit = 1 mm, +Z head, Y finger axis), so glTF import
    # turns our CAD +Z into Blender -Y and CAD Y into Blender +Z. Reset root rotation so CAD axes stay exact!
    for obj in list(bpy.context.scene.objects):
        if obj.parent is None:
            obj.rotation_mode = "XYZ"
            obj.rotation_euler = Euler((-math.pi * 0.5, 0.0, 0.0), "XYZ")
    bpy.context.view_layer.update()

    metal_clay = _make_clay_material("MetalClay", (0.64, 0.66, 0.69, 1.0), roughness=0.52)
    main_gem_clay = _make_clay_material("MainGemClay", (0.28, 0.44, 0.39, 1.0), roughness=0.22)
    side_gem_clay = _make_clay_material("SideGemClay", (0.76, 0.80, 0.85, 1.0), roughness=0.20)

    mesh_objs: list[bpy.types.Object] = []
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        name_l = obj.name.lower()
        is_gem = name_l.startswith("gems_")
        if is_gem and args.hide_gems:
            obj.hide_render = True
            obj.hide_viewport = True
            continue
        obj.data.materials.clear()
        if not is_gem:
            obj.data.materials.append(metal_clay)
            # Smooth shading on metal clay with auto angle look via mesh smooth
            for poly in obj.data.polygons:
                poly.use_smooth = True
        elif "gems_main" in name_l:
            obj.data.materials.append(main_gem_clay)
        else:
            obj.data.materials.append(side_gem_clay)
        mesh_objs.append(obj)

    lo, hi = _world_bounds(mesh_objs)
    center = (lo + hi) * 0.5
    span = hi - lo
    head_target = Vector((0.0, 0.0, hi.z - min(4.2, span.z * 0.22)))
    side_macro_target = Vector((span.x * 0.14, 0.0, hi.z - min(3.6, span.z * 0.19)))

    _setup_lighting_and_world()
    _configure_render(args.res)

    cam_data = bpy.data.cameras.new("ClayCam")
    cam_obj = bpy.data.objects.new("ClayCam", cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj

    ortho_full = max(span.x, span.z) * 1.24
    ortho_side = max(span.y, span.z) * 1.24

    views = [
        ("1. Front View (XZ Ring Profile)", out_dir / "clay_front.png", Vector((center.x, -48.0, center.z)), center, ortho_full, 85.0),
        ("2. Side View (YZ Shoulder & Head)", out_dir / "clay_side.png", Vector((48.0, center.y, center.z)), center, ortho_side, 85.0),
        ("3. 45-deg Macro (Gallery & Shoulder)", out_dir / "clay_macro45.png", side_macro_target + Vector((15.5, -16.5, 7.5)), side_macro_target, None, 105.0),
        ("4. Underside 45-deg (Azure & Bridge)", out_dir / "clay_underside.png", head_target + Vector((13.0, -17.0, -14.5)), head_target + Vector((0.0, 0.0, -1.6)), None, 85.0),
    ]

    rendered: list[tuple[str, Path]] = []
    for title, pth, loc, tgt, ortho, lens in views:
        _aim_camera(cam_obj, loc, tgt, ortho_scale=ortho, lens=lens)
        bpy.context.scene.render.filepath = str(pth)
        bpy.ops.render.render(write_still=True)
        rendered.append((title, pth))

    _compose_2x2_sheet(rendered, out_dir / "clay_4view.png", args.label)
    print(f"CLAY_RENDER_OK: {out_dir / 'clay_4view.png'}")


if __name__ == "__main__":
    main()
