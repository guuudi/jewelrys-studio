"""
Blender Cycles Luxury Jewelry Studio Scene Builder & Renderer.
Loads the v2 parametric ring (Finished + Casting GLBs), applies optical
dispersion diamond / volume-absorption spinel / polished PT950 shaders,
saves an interactive `.blend` file, and renders Cycles hero & dual-version shots.
"""
import math
from pathlib import Path

import bpy
from mathutils import Vector


OUT_DIR = Path(r"d:\Gemini\珠宝建模设计\output\spinel_double_halo_7x8")
FIN_GLB = OUT_DIR / "finished_assembly.glb"
CAST_GLB = OUT_DIR / "casting_shrink1p5pct.glb"
BLEND_OUT = OUT_DIR / "ring_studio.blend"
HERO_PNG = OUT_DIR / "blender_hero_render.png"
DUAL_PNG = OUT_DIR / "blender_dual_compare.png"


def clear_all() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_platinum_material(name: str = "PT950_Platinum"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.91, 0.92, 0.94, 1.0)
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["Roughness"].default_value = 0.055
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.25
        bsdf.inputs["Coat Roughness"].default_value = 0.02
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_diamond_dispersion_material(name: str = "Diamond_Dispersion"):
    """Real Blender Cycles 3-channel chromatic dispersion glass shader (IOR 2.417)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")

    # R, G, B glass shaders with realistic diamond dispersion spread
    glass_r = nt.nodes.new("ShaderNodeBsdfGlass")
    glass_r.inputs["Color"].default_value = (1.0, 0.04, 0.04, 1.0)
    glass_r.inputs["Roughness"].default_value = 0.004
    glass_r.inputs["IOR"].default_value = 2.392

    glass_g = nt.nodes.new("ShaderNodeBsdfGlass")
    glass_g.inputs["Color"].default_value = (0.04, 1.0, 0.04, 1.0)
    glass_g.inputs["Roughness"].default_value = 0.004
    glass_g.inputs["IOR"].default_value = 2.417

    glass_b = nt.nodes.new("ShaderNodeBsdfGlass")
    glass_b.inputs["Color"].default_value = (0.04, 0.04, 1.0, 1.0)
    glass_b.inputs["Roughness"].default_value = 0.004
    glass_b.inputs["IOR"].default_value = 2.452

    add_rg = nt.nodes.new("ShaderNodeAddShader")
    add_rgb = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(glass_r.outputs["BSDF"], add_rg.inputs[0])
    nt.links.new(glass_g.outputs["BSDF"], add_rg.inputs[1])
    nt.links.new(add_rg.outputs["Shader"], add_rgb.inputs[0])
    nt.links.new(glass_b.outputs["BSDF"], add_rgb.inputs[1])

    # Subtle glossy crown reflection boost for crisp white table sparkle
    glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
    glossy.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    glossy.inputs["Roughness"].default_value = 0.005

    fresnel = nt.nodes.new("ShaderNodeFresnel")
    fresnel.inputs["IOR"].default_value = 2.417

    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fresnel.outputs["Fac"], mix.inputs["Fac"])
    nt.links.new(add_rgb.outputs["Shader"], mix.inputs[1])
    nt.links.new(glossy.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_red_spinel_material(name: str = "Red_Spinel_Optical"):
    """Physically refractive Red Spinel (IOR 1.718) with Beer-Lambert Volume Absorption."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")

    glass = nt.nodes.new("ShaderNodeBsdfGlass")
    glass.inputs["Color"].default_value = (1.0, 0.24, 0.22, 1.0)
    glass.inputs["Roughness"].default_value = 0.006
    glass.inputs["IOR"].default_value = 1.718

    glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
    glossy.inputs["Color"].default_value = (1.0, 0.85, 0.85, 1.0)
    glossy.inputs["Roughness"].default_value = 0.01

    fresnel = nt.nodes.new("ShaderNodeFresnel")
    fresnel.inputs["IOR"].default_value = 1.718

    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fresnel.outputs["Fac"], mix.inputs["Fac"])
    nt.links.new(glass.outputs["BSDF"], mix.inputs[1])
    nt.links.new(glossy.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])

    # Volume absorption gives rich luminous pigeon-blood red interior depth
    vol = nt.nodes.new("ShaderNodeVolumeAbsorption")
    vol.inputs["Color"].default_value = (0.96, 0.05, 0.06, 1.0)
    vol.inputs["Density"].default_value = 160.0  # In meters (7mm stone = 0.007m)
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    return mat


def make_casting_wax_or_raw_metal_material(name: str = "Casting_Raw_PT950"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.78, 0.80, 0.84, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.92
    bsdf.inputs["Roughness"].default_value = 0.24
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def import_ring_glb(glb_path: Path, collection_name: str, scale_m: float = 0.001):
    col = bpy.data.collections.new(collection_name)
    bpy.context.scene.collection.children.link(col)

    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    imported = [o for o in bpy.data.objects if o not in before]

    # Create parent empty to orient and position cleanly
    root = bpy.data.objects.new(f"{collection_name}_Root", None)
    col.objects.link(root)

    meshes = []
    for o in imported:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
        if o.parent is None:
            o.parent = root
        if o.type == "MESH":
            meshes.append(o)

    # Undo glTF Y-up -> Z-up auto-rotation (-90 deg around X) so ring stands upright (+Z = head)
    root.rotation_euler = (-math.pi * 0.5, 0.0, 0.0)
    root.scale = (scale_m, scale_m, scale_m)
    bpy.context.view_layer.update()

    # Compute world bbox and rest ring bottom cleanly on z = 0
    min_z = 1e9
    for m in meshes:
        for corner in m.bound_box:
            wc = m.matrix_world @ Vector(corner)
            if wc.z < min_z:
                min_z = wc.z
    root.location.z = -min_z
    bpy.context.view_layer.update()
    return root, meshes


def apply_materials_and_shading(meshes, mat_metal, mat_diamond, mat_spinel, is_casting: bool = False):
    for obj in meshes:
        lname = obj.name.lower()
        mesh = obj.data
        if is_casting or "metal" in lname:
            # Smooth-shade metal with clean crease normals
            mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
            mesh.materials.clear()
            mesh.materials.append(mat_metal)
        elif "spinel" in lname:
            # Flat-shade every single facet for razor-sharp gem reflections
            mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
            mesh.materials.clear()
            mesh.materials.append(mat_spinel)
        else:
            mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
            mesh.materials.clear()
            mesh.materials.append(mat_diamond)
        mesh.update()


def build_luxury_studio() -> None:
    scene = bpy.context.scene

    # Dark burgundy glossy reflective studio floor (physical low specular so casting model pops!)
    bpy.ops.mesh.primitive_plane_add(size=0.8, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "Studio_Floor"
    fmat = bpy.data.materials.new("Burgundy_Velvet_Floor")
    fmat.use_nodes = True
    bsdf = fmat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.032, 0.004, 0.007, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.36
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.22
    floor.data.materials.append(fmat)

    # Deep luxury burgundy dark-studio world (gives rich contrast in platinum reflections!)
    world = bpy.data.worlds.new("Jewelry_Studio_World")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    bg = wnt.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.04, 0.006, 0.010, 1.0)
    bg.inputs["Strength"].default_value = 0.22

    def add_area_light(name, loc, target, energy, size_x, size_y, color=(1.0, 1.0, 1.0)):
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.energy = energy
        ldata.shape = "RECTANGLE"
        ldata.size = size_x
        ldata.size_y = size_y
        ldata.color = color
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        scene.collection.objects.link(lobj)
        lobj.location = loc
        direction = Vector(target) - Vector(loc)
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return lobj

    target = (0.010, 0.0, 0.013)
    # Physically calibrated macro-jewelry softboxes (at ~10-15cm distance, 0.2-0.5W is ideal!)
    add_area_light("Key_Softbox", (-0.09, -0.10, 0.11), target, energy=0.38, size_x=0.075, size_y=0.055, color=(1.0, 0.99, 0.97))
    add_area_light("Fill_Softbox", (0.12, -0.08, 0.08), target, energy=0.22, size_x=0.085, size_y=0.06, color=(0.94, 0.97, 1.0))
    # Crisp overhead diamond-sparkle strip lights (offset off table specular angle so spinel shows deep red fire!)
    add_area_light("Sparkle_Strip_1", (0.045, -0.025, 0.14), target, energy=0.42, size_x=0.010, size_y=0.08, color=(1.0, 1.0, 1.0))
    add_area_light("Sparkle_Strip_2", (-0.045, 0.030, 0.13), target, energy=0.32, size_x=0.012, size_y=0.07, color=(1.0, 0.98, 0.96))
    # Rim backlight separating platinum & red spinel from dark burgundy backdrop
    add_area_light("Rim_Backlight", (0.01, 0.11, 0.07), target, energy=0.45, size_x=0.10, size_y=0.035, color=(1.0, 0.96, 0.96))


def configure_cycles(samples: int = 48, res_x: int = 1200, res_y: int = 900) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 14
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 8
    scene.cycles.transmission_bounces = 12
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.volume_bounces = 2
    scene.cycles.sample_clamp_indirect = 10.0

    # Auto-detect GPU if available, cleanly fallback to CPU
    device_set = False
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
            try:
                prefs.compute_device_type = backend
                prefs.get_devices()
                gpu_devs = [d for d in prefs.devices if d.type == backend]
                if gpu_devs:
                    for d in prefs.devices:
                        d.use = (d.type == backend)
                    scene.cycles.device = "GPU"
                    device_set = True
                    break
            except Exception:
                continue
        if not device_set:
            prefs.compute_device_type = "NONE"
            scene.cycles.device = "CPU"
    except Exception:
        scene.cycles.device = "CPU"

    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.exposure = -0.15


def add_camera(name: str, loc, target, lens_mm: float = 85.0):
    cdata = bpy.data.cameras.new(name)
    cdata.lens = lens_mm
    cdata.clip_start = 0.001
    cdata.clip_end = 10.0
    cobj = bpy.data.objects.new(name, cdata)
    bpy.context.scene.collection.objects.link(cobj)
    cobj.location = loc
    direction = Vector(target) - Vector(loc)
    cobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return cobj


def main() -> None:
    clear_all()
    build_luxury_studio()

    mat_pt = make_platinum_material()
    mat_dia = make_diamond_dispersion_material()
    mat_sp = make_red_spinel_material()
    mat_cast = make_casting_wax_or_raw_metal_material()

    # Import Finished ring centered at origin, rotated gently for dramatic 3/4 view
    fin_root, fin_meshes = import_ring_glb(FIN_GLB, "Finished_Ring", scale_m=0.001)
    apply_materials_and_shading(fin_meshes, mat_pt, mat_dia, mat_sp, is_casting=False)
    fin_root.rotation_euler.z = math.radians(-22.0)

    # Import Casting ring (hidden for hero shot, visible for dual comparison & in saved .blend!)
    cast_root, cast_meshes = import_ring_glb(CAST_GLB, "Casting_Model_1p5pct", scale_m=0.001)
    apply_materials_and_shading(cast_meshes, mat_cast, mat_dia, mat_sp, is_casting=True)
    cast_root.location.x = 0.028  # 28mm to the right for clean side-by-side inspection
    cast_root.rotation_euler.z = math.radians(-22.0)

    configure_cycles(samples=48, res_x=1200, res_y=900)

    # Camera 1: Hero beauty shot of Finished ring (full ring cleanly framed)
    cam_hero = add_camera("Camera_Hero", loc=(0.026, -0.072, 0.056), target=(0.0, 0.0, 0.013), lens_mm=90.0)
    # Camera 2: Side-by-side Finished + Casting comparison (both full rings framed cleanly)
    cam_dual = add_camera("Camera_Dual_Compare", loc=(0.014, -0.105, 0.072), target=(0.014, 0.0, 0.012), lens_mm=80.0)

    scene = bpy.context.scene

    # Hide casting model for solo hero render
    for o in cast_meshes:
        o.hide_render = True
    scene.camera = cam_hero
    scene.render.filepath = str(HERO_PNG)
    bpy.ops.render.render(write_still=True)

    # Unhide casting model for dual comparison render AND keep visible in saved .blend!
    for o in cast_meshes:
        o.hide_render = False
    scene.camera = cam_dual
    scene.render.filepath = str(DUAL_PNG)
    bpy.ops.render.render(write_still=True)

    # Save ready-to-open interactive .blend file (set active camera to Dual so user sees both!)
    scene.camera = cam_dual
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_OUT))
    print(f"BLENDER_STUDIO_DONE: {BLEND_OUT} | {HERO_PNG} | {DUAL_PNG}")


if __name__ == "__main__":
    main()
