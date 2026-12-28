"""
Blender 5.x Cycles OptiX Luxury 360° Jewelry Showcase Video Renderer.
Loads the calibrated `ring_studio.blend`, adds smooth 6-second choreography:
  - 0.0s–3.8s (frames 1–92): Hero 360° turntable showcase of the Finished 7x8mm
    Red Spinel Double-Halo ring (showing 57-facet fire, 24 tapered baguettes,
    32 dispersion melee, eagle claws, and bright-cut pavé shank).
  - 3.8s–6.0s (frames 93–144): Smooth camera pull-back revealing the Finished Ring
    side-by-side with the +1.5% Shrinkage Casting Model rotating together.
Outputs H.264 MP4 (`showcase_turntable.mp4`) directly via Blender FFmpeg.
"""
import math
from pathlib import Path

import bpy
from mathutils import Vector


OUT_DIR = Path(r"d:\Gemini\珠宝建模设计\output\spinel_double_halo_7x8")
BLEND_IN = OUT_DIR / "ring_studio.blend"
VIDEO_OUT = OUT_DIR / "showcase_turntable.mp4"


def _ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def main() -> None:
    bpy.ops.wm.open_mainfile(filepath=str(BLEND_IN))
    scene = bpy.context.scene

    fin_root = bpy.data.objects.get("Finished_Ring_Root")
    cast_root = bpy.data.objects.get("Casting_Model_1p5pct_Root")
    cam = bpy.data.objects.get("Camera_Hero")
    if not (fin_root and cast_root and cam):
        raise RuntimeError("Missing expected objects in ring_studio.blend")

    # Unhide all casting meshes for animation
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = False
            o.hide_viewport = False

    # Position casting ring cleanly off to the right (+28mm) so Hero solo view frames only Finished ring,
    # then camera glides smoothly to center both rings side-by-side!
    cast_root.location.x = 0.032

    # Track-to target empty for rock-steady, silky-smooth camera framing
    cam_target = bpy.data.objects.new("Cam_LookTarget", None)
    scene.collection.objects.link(cam_target)
    cam_target.location = (0.0, 0.0, 0.013)

    # Clear existing rotation on camera & bind TRACK_TO constraint
    cam.constraints.clear()
    track = cam.constraints.new(type="TRACK_TO")
    track.target = cam_target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"
    cam.data.lens = 85.0
    scene.camera = cam

    total_frames = 96  # 4.0s silky 24fps clip (Hero 360° + Dual Finished/Casting reveal)
    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.render.fps = 24

    # Animate every frame cleanly via keyframes (compatible with Blender 5.x slotted Actions)
    for f in range(1, total_frames + 1):
        u = (f - 1) / (total_frames - 1)  # 0.0 -> 1.0

        # Smooth continuous turntable rotation on both rings (360° across full clip)
        rot_z = math.radians(-25.0) + 2.0 * math.pi * u
        fin_root.rotation_euler.z = rot_z
        fin_root.keyframe_insert(data_path="rotation_euler", index=2, frame=f)

        cast_root.rotation_euler.z = rot_z
        cast_root.keyframe_insert(data_path="rotation_euler", index=2, frame=f)

        if f <= 62:
            # Phase 1 (0..2.6s): Hero solo closeup with gentle elevation wave
            p = (f - 1) / 61.0
            elev_wave = 0.008 * math.sin(2.0 * math.pi * p)
            cam.location = (0.022, -0.068, 0.052 + elev_wave)
            cam_target.location = (0.0, 0.0, 0.013)
            cast_root.location.x = 0.068
        else:
            # Phase 2 (2.6..4.0s): Smooth pull-back revealing Finished vs Casting side-by-side!
            p = _ease_in_out((f - 62) / (total_frames - 62))
            cam.location = (
                0.022 * (1 - p) + 0.015 * p,
                -0.068 * (1 - p) + (-0.106) * p,
                0.052 * (1 - p) + 0.072 * p,
            )
            cam_target.location = (0.015 * p, 0.0, 0.013 * (1 - p) + 0.012 * p)
            cast_root.location.x = 0.068 * (1 - p) + 0.030 * p

        cam.keyframe_insert(data_path="location", frame=f)
        cam_target.keyframe_insert(data_path="location", frame=f)
        cast_root.keyframe_insert(data_path="location", index=0, frame=f)

    # Configure fast, crisp Cycles OptiX GPU animation rendering
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPTIX"
    except Exception:
        pass
    scene.cycles.max_bounces = 8
    scene.cycles.transmission_bounces = 8
    scene.cycles.glossy_bounces = 4
    scene.cycles.diffuse_bounces = 2
    if hasattr(scene.render, "use_persistent_data"):
        scene.render.use_persistent_data = True

    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100

    # H.264 MP4 output via Blender built-in FFmpeg (Blender 5.x uses media_type='VIDEO')
    if hasattr(scene.render.image_settings, "media_type"):
        scene.render.image_settings.media_type = "VIDEO"
    else:
        scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.ffmpeg.ffmpeg_preset = "GOOD"
    scene.render.filepath = str(VIDEO_OUT)

    bpy.ops.render.render(animation=True)
    print(f"SHOWCASE_VIDEO_DONE: {VIDEO_OUT}")


if __name__ == "__main__":
    main()
