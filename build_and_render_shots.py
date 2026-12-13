"""
Omagatoki: The Last Lantern — Master 12-Shot 3D Animation Builder & Keyframe/Full Renderer

Membangun 12 scene Blender 24 fps siap produksi (`blend/shots/SH01.blend` .. `SH12.blend`)
di atas environment 3D (`env_yokocho_twilight.blend` / `env_yokocho_climax.blend`) dan
rig 2.5D (`characters_bpy.py`) menggunakan format vertikal 9:16 + 4-Layer Compositor + Cloth Physics.

Mode eksekusi:
  - Animatic Keyframes (37 hero beat keyframes):
      blender --background --python build_and_render_shots.py -- --mode animatic --res 540x960 --samples 8 --skip-existing
  - Full Render (12 fps on-twos atau 24 fps penuh, resumable):
      blender --background --python build_and_render_shots.py -- --mode full --step 2 --res 540x960 --samples 8 --skip-existing
"""

import argparse
import json
import math
import os
import sys
import time
import bpy
from mathutils import Euler, Vector

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import anim_timeline as tl
import characters_bpy as cb
import env_common as ec

TWILIGHT_BLEND = os.path.join(BASE_DIR, "blend", "env_yokocho_twilight.blend")
CLIMAX_BLEND = os.path.join(BASE_DIR, "blend", "env_yokocho_climax.blend")
VO_TIMINGS_PATH = os.path.join(BASE_DIR, "audio", "vo_timings.json")
SHOTS_BLEND_DIR = os.path.join(BASE_DIR, "blend", "shots")
ANIMATIC_FRAMES_DIR = os.path.join(BASE_DIR, "renders", "animatic_frames")
FULL_FRAMES_DIR = os.path.join(BASE_DIR, "renders", "frames")

# Hero animatic beat keyframes per shot (sum = 37 keyframes, zero hold > 2.2s)
ANIMATIC_KEYFRAMES = {
    "SH01": [15, 55, 98],
    "SH02": [112, 155, 220],
    "SH03": [255, 287, 316],
    "SH04": [378, 440, 498],
    "SH05": [530, 582, 635],
    "SH06": [666, 712, 762],
    "SH07": [798, 842, 868],
    "SH08": [935, 985],
    "SH09": [1028, 1072, 1114],
    "SH10": [1148, 1180, 1215, 1234],
    "SH11": [1284, 1328, 1378, 1424],
    "SH12": [1455, 1495, 1540],
}


# ====================================================================
# SHARED GEOMETRY, CAMERA, ANIMATION & CYCLES HELPERS
# ====================================================================
def face_rot_z(x0, y0, tx, ty):
    """characters_bpy rot_z=0 menghadap -Y; arahkan wajah karakter ke titik (tx, ty)."""
    return math.atan2(tx - x0, -(ty - y0))


def terrain_z(y):
    if y >= 22.8:
        return 0.16
    if y >= 21.3:
        return 0.08
    return 0.0


def set_fcurves_interp(obj_or_data, interp="BEZIER"):
    if not obj_or_data or not obj_or_data.animation_data or not obj_or_data.animation_data.action:
        return
    for fc in obj_or_data.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = interp
            if interp == "BEZIER":
                kp.handle_left_type = "AUTO_CLAMPED"
                kp.handle_right_type = "AUTO_CLAMPED"


def setup_vertical_camera(scene, name, lens_mm, fstop=2.8, use_dof=False):
    cd = bpy.data.cameras.new(name)
    cam = bpy.data.objects.new(name, cd)
    col_rig = bpy.data.collections.get("Col_Rig_And_Lights") or scene.collection
    col_rig.objects.link(cam)
    cam.data.sensor_fit = "VERTICAL"
    cam.data.sensor_height = 36.0
    cam.data.lens = float(lens_mm)
    cam.data.clip_start = 0.05
    cam.data.clip_end = 450.0
    cam.data.dof.use_dof = bool(use_dof)
    cam.data.dof.aperture_fstop = float(fstop)
    scene.camera = cam
    return cam


def keyframe_cam(cam, frame, loc, target, lens=None, roll_deg=0.0, focus_dist=None):
    v_loc = Vector(loc)
    v_tgt = Vector(target)
    d = (v_tgt - v_loc).normalized()
    q = d.to_track_quat("-Z", "Y")
    if abs(roll_deg) > 1e-4:
        q = q @ Euler((0.0, 0.0, math.radians(roll_deg)), "XYZ").to_quaternion()
    cam.location = v_loc
    cam.rotation_euler = q.to_euler()
    cam.keyframe_insert("location", frame=frame)
    cam.keyframe_insert("rotation_euler", frame=frame)
    if lens is not None:
        cam.data.lens = float(lens)
        cam.data.keyframe_insert("lens", frame=frame)
    if focus_dist is not None and cam.data.dof.use_dof:
        cam.data.dof.focus_distance = float(focus_dist)
        cam.data.dof.keyframe_insert("focus_distance", frame=frame)


def finalize_cam_curves(cam):
    set_fcurves_interp(cam, "BEZIER")
    set_fcurves_interp(cam.data, "BEZIER")


def animate_locomotion(rig, path_fn, mode="run", f_start=1, f_end=48, on_twos=True):
    """
    Menggabungkan gerak translasi + terrain_z + ayunan vertikal biomekanik kaki/lengan
    (bebas foot sliding & tidak menimpa posisi dunia).
    """
    root = rig["root"]
    piv_torso, piv_head = rig["piv_torso"], rig["piv_head"]
    shL, shR = rig["piv_armUpperL"], rig["piv_armUpperR"]
    base_shL, base_shR = shL.location.copy(), shR.location.copy()
    pose_info = cb.get_pose_data(
        rig["cfg"]["pose"], rig["cfg"]["handprop"], rig["cfg"].get("bodyWidth", 0.82)
    )

    fps, L1, L2, HIP_Z, ANKLE_H = 24.0, 0.280, 0.270, 0.592, 0.042
    fk_foot_z = lambda hrx, krx: HIP_Z - L1 * math.cos(hrx) - L2 * math.cos(hrx + krx) - ANKLE_H
    is_run = (mode == "run")
    step = 2 if on_twos else 1

    frames = list(range(f_start, f_end + 1, step))
    if frames[-1] != f_end:
        frames.append(f_end)

    for f in frames:
        t = (f - f_start) / fps
        wL = t * (8.4 if is_run else 5.0)
        wR = wL + math.pi

        def _leg(ph, sg):
            hrx = (-0.62 * math.sin(ph) + 0.08) if is_run else (-0.36 * math.sin(ph) + 0.04)
            swk = max(0.0, math.cos(ph - (0.45 if is_run else 0.35))) ** (1.25 if is_run else 1.40)
            chk = max(0.0, math.sin(ph - 0.55)) ** 2.0
            krx = (0.12 + 1.14 * swk + 0.20 * chk) if is_run else (0.06 + 0.74 * swk + 0.14 * chk)
            frx = max(-0.32, min(0.44, -(hrx + krx) * 0.78 - 0.20 * (max(0.0, math.sin(ph)) ** 2.2)))
            return (hrx, 0.0, sg * 0.025), (krx, 0.0, 0.0), (frx, 0.0, 0.0)

        luL, llL, ftL = _leg(wL, -1)
        luR, llR, ftR = _leg(wR, 1)
        fl = (0.028 * max(0.0, math.sin(2 * wL - 0.8))) if is_run else 0.0
        rz = -min(fk_foot_z(luL[0], llL[0]), fk_foot_z(luR[0], llR[0])) + fl
        lat = (0.016 if is_run else 0.012) * math.sin(wL)

        px, py, yaw = path_fn(f)
        gz = terrain_z(py)
        # Apply perpendicular lateral sway in world XY
        sx_off = lat * math.cos(yaw)
        sy_off = lat * math.sin(yaw)

        root.location = Vector((px + sx_off, py + sy_off, gz + rz * root.scale.z))
        root.rotation_euler = (0.0, 0.0, yaw)
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)

        piv_torso.rotation_euler = (
            0.14 if is_run else 0.055,
            0.036 * math.sin(wL),
            (-0.10 if is_run else -0.07) * math.sin(wL),
        )
        piv_torso.keyframe_insert("rotation_euler", frame=f)
        piv_head.rotation_euler = (
            -0.07 if is_run else -0.025 * abs(math.sin(wL)),
            0.024 * math.cos(wL),
            (0.06 if is_run else 0.04) * math.sin(wL),
        )
        piv_head.keyframe_insert("rotation_euler", frame=f)

        rig["piv_legUpperL"].rotation_euler = luL
        rig["piv_legLowerL"].rotation_euler = llL
        rig["piv_footL"].rotation_euler = ftL
        rig["piv_legUpperR"].rotation_euler = luR
        rig["piv_legLowerR"].rotation_euler = llR
        rig["piv_footR"].rotation_euler = ftR
        for p in (
            rig["piv_legUpperL"], rig["piv_legLowerL"], rig["piv_footL"],
            rig["piv_legUpperR"], rig["piv_legLowerR"], rig["piv_footR"],
        ):
            p.keyframe_insert("rotation_euler", frame=f)

        def _arm(ph, closed, sg):
            phO = ph + math.pi
            sw = math.sin(phO)
            if closed:
                return (
                    (sw * 0.04, -sg * 0.02, 0.0),
                    (0.0, 0.0, 0.0),
                    (0.0, 0.0, 0.0),
                    Vector((0.0, 0.0, 0.004 * max(0.0, sw))),
                )
            urx = (-0.52 if is_run else -0.32) * sw
            el = (
                (-0.70 - 0.30 * (max(0.0, sw + 0.3) ** 1.2))
                if is_run
                else (-0.12 - 0.38 * (max(0.0, math.sin(phO + 0.35)) ** 1.3))
            )
            return (
                (urx, -sg * 0.03, 0.0),
                (min(0.0, el), 0.0, 0.0),
                (-0.10 * math.cos(phO), 0.0, 0.0),
                Vector((0.0, -0.008 * sw, 0.006 * max(0.0, sw))),
            )

        auL, alL, hL, cL = _arm(wL, pose_info["closedL"], -1)
        auR, alR, hR, cR = _arm(wR, pose_info["closedR"], 1)
        shL.location = base_shL + cL
        shR.location = base_shR + cR
        shL.keyframe_insert("location", frame=f)
        shR.keyframe_insert("location", frame=f)
        shL.rotation_euler = auL
        rig["piv_armLowerL"].rotation_euler = alL
        rig["piv_handL"].rotation_euler = hL
        shR.rotation_euler = auR
        rig["piv_armLowerR"].rotation_euler = alR
        rig["piv_handR"].rotation_euler = hR
        for p in (
            shL, rig["piv_armLowerL"], rig["piv_handL"],
            shR, rig["piv_armLowerR"], rig["piv_handR"],
        ):
            p.keyframe_insert("rotation_euler", frame=f)

    interp_mode = "CONSTANT" if on_twos else "BEZIER"
    for obj in [
        root, piv_torso, piv_head,
        shL, rig["piv_armLowerL"], rig["piv_handL"],
        shR, rig["piv_armLowerR"], rig["piv_handR"],
        rig["piv_legUpperL"], rig["piv_legLowerL"], rig["piv_footL"],
        rig["piv_legUpperR"], rig["piv_legLowerR"], rig["piv_footR"],
    ]:
        set_fcurves_interp(obj, interp_mode)


def apply_word_lipsync(rig, vo_line, f_start, f_end):
    """Menyinkronkan viseme mulut & reaksi mata/alis tepat berdasarkan vo_timings.json."""
    piv_gaze = rig["piv_gaze"]
    piv_browL, piv_browR = rig["piv_browL"], rig["piv_browR"]
    base_bL, base_bR = piv_browL.location.copy(), piv_browR.location.copy()
    words = vo_line.get("words", []) if vo_line else []

    def viseme_for_word(w, u):
        vis = cb._text_to_visemes(w)
        idx = min(len(vis) - 1, int(u * len(vis)))
        return vis[idx]

    for f in range(f_start, f_end + 1):
        t_s = f / 24.0
        blink = (f % 42) in (14, 15, 16, 17) and not (280 <= f <= 334)
        for o in rig["eye_open_objs"]:
            cb._set_const_vis(o, f, blink)
        for o in rig["eye_blink_objs"]:
            cb._set_const_vis(o, f, not blink)

        vis_active = "rest"
        for wd in words:
            if wd["start_s"] <= t_s <= wd["end_s"]:
                u = (t_s - wd["start_s"]) / max(0.04, wd["end_s"] - wd["start_s"])
                vis_active = viseme_for_word(wd["word"], u)
                break
        for vid, objs in rig["viseme_groups"].items():
            show = (vid == vis_active)
            for o in objs:
                cb._set_const_vis(o, f, not show)

        # Reaction cue 2 frames before speech onset
        resolve_shift = 0.0
        if vo_line and f >= int(vo_line["reaction_pre_cue_f"]):
            resolve_shift = -0.004
        if f % 2 == 1:
            piv_gaze.location = Vector((0.006 * math.sin(t_s * 1.4), 0.0, 0.003 * math.cos(t_s * 1.1)))
            piv_gaze.keyframe_insert("location", frame=f)
            piv_browL.location = base_bL + Vector((0, 0, resolve_shift + 0.002 * math.sin(t_s * 1.8)))
            piv_browR.location = base_bR + Vector((0, 0, resolve_shift + 0.002 * math.cos(t_s * 1.6)))
            piv_browL.keyframe_insert("location", frame=f)
            piv_browR.keyframe_insert("location", frame=f)


def animate_idle_breathe(rig, f_start, f_end, z_base=0.0, amp=1.0):
    piv_torso, piv_head = rig["piv_torso"], rig["piv_head"]
    for f in range(f_start, f_end + 1, 2):
        t = (f - f_start) / 24.0
        b = math.sin(t * 2.1)
        piv_torso.rotation_euler = (0.025 * amp * (0.5 + 0.5 * b), 0.0, 0.015 * math.sin(t * 0.9))
        piv_torso.keyframe_insert("rotation_euler", frame=f)
        piv_head.rotation_euler = (-0.018 * amp * b, 0.012 * math.cos(t * 0.8), 0.0)
        piv_head.keyframe_insert("rotation_euler", frame=f)
    set_fcurves_interp(piv_torso, "BEZIER")
    set_fcurves_interp(piv_head, "BEZIER")


def animate_fumikiri_blink(f_start, f_end):
    for lname, phase in (("Fumikiri_LampL", 0), ("Fumikiri_LampR", 1)):
        obj = bpy.data.objects.get(lname)
        if not obj:
            continue
        for f in range(f_start, f_end + 1, 4):
            on = ((f // 11) % 2) == phase
            s = 1.0 if on else 0.15
            obj.scale = (s, s, s)
            obj.keyframe_insert("scale", frame=f)


def configure_cloth_preroll(scene, start_f, end_f):
    pre_s = max(1, start_f - 18)
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        for mod in obj.modifiers:
            if mod.type == "CLOTH" and mod.point_cache:
                mod.point_cache.frame_start = pre_s
                mod.point_cache.frame_end = end_f
    return pre_s


def apply_fast_cycles(scene, res_x, res_y, samples, keep_transparent=True):
    cb.convert_materials_for_cycles_cel(scene)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.render.resolution_x = int(res_x)
    scene.render.resolution_y = int(res_y)
    scene.render.resolution_percentage = 100
    scene.render.fps = tl.FPS
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = bool(keep_transparent)
    scene.render.use_persistent_data = True

    scene.cycles.samples = int(samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.06
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO"
    scene.cycles.denoising_prefilter = "FAST"
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 1
    scene.cycles.transmission_bounces = 1
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 6
    scene.cycles.sample_clamp_indirect = 10.0
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False

    if keep_transparent:
        for vl in scene.view_layers:
            if vl.name != "VL_Body":
                vl.samples = 2
                if hasattr(vl, "cycles") and hasattr(vl.cycles, "use_denoising"):
                    vl.cycles.use_denoising = False


def open_env_for_shot(shot_id, with_characters=True):
    blend_path = CLIMAX_BLEND if shot_id in ("SH11", "SH12") else TWILIGHT_BLEND
    bpy.ops.wm.open_mainfile(filepath=blend_path)
    scene = bpy.context.scene
    env_col = bpy.data.collections.get("Col_Env") or scene.collection.children[0]
    cols = None
    if with_characters:
        cols = cb.setup_4layer_3d_compositor(
            scene, env_collections=[env_col], composite_env_pass=True
        )
    else:
        scene.use_nodes = False
        scene.render.film_transparent = False
    return scene, env_col, cols


# ====================================================================
# 12 SHOT BUILDERS (SH01 .. SH12)
# ====================================================================
def build_sh01(vo_lines):
    """SH01 (1-108): Extreme Low-Angle Puddle POV (35mm) + water drop ripple at f40."""
    scene, env_col, _ = open_env_for_shot("SH01", with_characters=False)
    scene.frame_start, scene.frame_end = 1, 108

    # Puddle concentric ripple rings around (0.12, 2.25, 0.005)
    rip_mat = ec.make_glass_mat("Mat_Puddle_Ripple", "#D6E8FF", ior=1.333, roughness=0.02)
    col_dyn = bpy.data.collections.get("Col_Env_Dynamic_Animated") or env_col
    for r_i, delay in enumerate((0, 6, 13)):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.14, minor_radius=0.0022, location=(0.12, 2.25, 0.005)
        )
        ring = bpy.context.active_object
        ring.name = f"SH01_Ripple_{r_i}"
        ring.data.materials.append(rip_mat)
        ec.move_to_col(ring, col_dyn)
        f_hit = 40 + delay
        for f_k, sc, hide in ((1, 0.05, True), (f_hit - 1, 0.05, True), (f_hit, 0.15, False), (f_hit + 24, 2.6, False), (f_hit + 28, 3.0, True)):
            ring.scale = (sc, sc, 0.3)
            ring.hide_viewport = hide
            ring.hide_render = hide
            ring.keyframe_insert("scale", frame=f_k)
            ring.keyframe_insert("hide_viewport", frame=f_k)
            ring.keyframe_insert("hide_render", frame=f_k)
        set_fcurves_interp(ring, "BEZIER")

    cam = setup_vertical_camera(scene, "Cam_SH01", lens_mm=35.0, fstop=2.0)
    # Static 1.5s reflection hold -> slow push-in + 5 deg micro tilt-up
    keyframe_cam(cam, 1,   (0.12, -0.35, 0.24), (0.0, 12.0, 1.55))
    keyframe_cam(cam, 36,  (0.12, -0.35, 0.24), (0.0, 12.0, 1.55))
    keyframe_cam(cam, 108, (0.10,  0.08, 0.30), (0.0, 12.0, 2.28))
    finalize_cam_curves(cam)
    return scene, False


def build_sh02(vo_lines):
    """SH02 (109-240): Splash at f109 -> whip-tilt up & dolly-back reveal of Renji (50mm)."""
    scene, env_col, cols = open_env_for_shot("SH02", with_characters=True)
    scene.frame_start, scene.frame_end = 109, 240

    renji = cb.build_character(
        "renji",
        override={"pose": "lantern_cradle", "expr": "deadpan_resolve"},
        location=(0.0, 2.60, 0.0),
        rot_z=math.radians(10.0),
        collections=cols,
        single_layer_3d=False,
    )
    cb.apply_natural_face_anim(renji, frame_start=109, frame_end=240, talking=False)
    # Impact settle knee/torso dip f109 -> f122 then steady breathing
    piv_t = renji["piv_torso"]
    root = renji["root"]
    for f, dz, rx in ((109, -0.055, 0.10), (118, 0.0, 0.02), (160, 0.008, 0.03), (240, 0.0, 0.02)):
        root.location = Vector((0.0, 2.60, dz))
        piv_t.rotation_euler = (rx, 0.0, 0.0)
        root.keyframe_insert("location", frame=f)
        piv_t.keyframe_insert("rotation_euler", frame=f)
    set_fcurves_interp(root, "BEZIER")
    set_fcurves_interp(piv_t, "BEZIER")

    # Water splash droplets erupting cleanly around landing foot at f109-132
    col_dyn = bpy.data.collections.get("Col_Env_Dynamic_Animated") or env_col
    drop_mat = ec.make_emissive_mat("Mat_Splash_Droplet", "#D8ECFF", strength=0.35, base_hex="#CFE6FF")
    for d_i in range(12):
        ang = (d_i / 12.0) * 2.0 * math.pi + 0.2
        rad0 = 0.09 + (d_i % 3) * 0.03
        rad_out = 0.30 + (d_i % 3) * 0.14
        h_peak = 0.24 + (d_i % 4) * 0.09
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.0085, location=(0.06, 2.52, 0.03))
        dr = bpy.context.active_object
        dr.name = f"SH02_Drop_{d_i}"
        dr.scale = (0.8, 0.8, 1.8)
        dr.data.materials.append(drop_mat)
        ec.move_to_col(dr, col_dyn)
        x0, y0 = 0.06, 2.52
        xa, ya = x0 + math.cos(ang) * rad0, y0 + math.sin(ang) * rad0
        x1, y1 = x0 + math.cos(ang) * rad_out, y0 + math.sin(ang) * rad_out
        dr.location = (xa, ya, 0.04)
        dr.keyframe_insert("location", frame=109)
        dr.location = (0.55 * xa + 0.45 * x1, 0.55 * ya + 0.45 * y1, h_peak)
        dr.keyframe_insert("location", frame=116)
        dr.location = (x1, y1, -0.02)
        dr.keyframe_insert("location", frame=130)
        set_fcurves_interp(dr, "BEZIER")

    cam = setup_vertical_camera(scene, "Cam_SH02", lens_mm=50.0, fstop=2.2)
    keyframe_cam(cam, 109, (0.08,  0.88, 0.22), (0.0, 2.60, 0.14))
    keyframe_cam(cam, 128, (0.12,  0.35, 0.58), (0.0, 2.60, 0.68))
    keyframe_cam(cam, 158, (0.14, -0.42, 1.02), (0.0, 2.60, 0.96))
    keyframe_cam(cam, 240, (0.14, -0.62, 1.05), (0.0, 2.60, 0.98))
    finalize_cam_curves(cam)
    return scene, True


def build_sh03(vo_lines):
    """SH03 (241-360): Macro Insert unlit chochin crest -> rack focus to Renji's eyes + VO lip-sync."""
    scene, env_col, cols = open_env_for_shot("SH03", with_characters=True)
    scene.frame_start, scene.frame_end = 241, 360

    renji = cb.build_character(
        "renji",
        override={"pose": "lantern_cradle", "expr": "deadpan_resolve"},
        location=(0.0, 3.20, 0.0),
        rot_z=math.radians(-10.0),
        collections=cols,
        single_layer_3d=False,
    )
    apply_word_lipsync(renji, vo_lines["SH03"], 241, 360)
    animate_idle_breathe(renji, 241, 360, amp=0.7)
    animate_fumikiri_blink(241, 360)

    cam = setup_vertical_camera(scene, "Cam_SH03", lens_mm=65.0, fstop=2.8, use_dof=True)
    keyframe_cam(cam, 241, (0.16, 1.56, 0.90), (0.0, 2.86, 0.86), focus_dist=1.32)
    keyframe_cam(cam, 270, (0.14, 1.40, 0.96), (0.0, 2.92, 0.94), focus_dist=1.55)
    keyframe_cam(cam, 286, (0.14, 0.78, 1.24), (0.0, 3.20, 1.20), focus_dist=2.42)
    keyframe_cam(cam, 360, (0.12, 0.66, 1.24), (0.0, 3.20, 1.20), focus_dist=2.54)
    finalize_cam_curves(cam)
    return scene, True


def build_sh04(vo_lines):
    """SH04 (361-516): Lateral Tracking Sprint framed cleanly against Machiya storefronts."""
    scene, env_col, cols = open_env_for_shot("SH04", with_characters=True)
    scene.frame_start, scene.frame_end = 361, 516

    renji = cb.build_character(
        "renji",
        override={"pose": "lantern_cradle", "expr": "sprint_grit"},
        location=(0.0, 4.0, 0.0),
        rot_z=math.pi,
        collections=cols,
        single_layer_3d=False,
    )
    cb.apply_natural_face_anim(renji, frame_start=361, frame_end=516, talking=False)

    def path_renji(f):
        u = (f - 361) / float(516 - 361)
        y = 4.0 + u * 7.2
        return (0.0, y, math.pi)

    animate_locomotion(renji, path_renji, mode="run", f_start=361, f_end=516, on_twos=True)

    izakaya = cb.build_character(
        "izakaya_master",
        location=(-1.22, 7.65, 0.0),
        rot_z=face_rot_z(-1.22, 7.65, 0.0, 7.8),
        collections=cols,
        single_layer_3d=False,
    )
    cb.apply_natural_face_anim(izakaya, frame_start=361, frame_end=516, talking=False, seed_offset=2.1)
    for f in range(361, 517, 6):
        ang = 0.25 * math.sin((f - 361) * 0.35)
        izakaya["piv_armLowerR"].rotation_euler = (-0.5 + ang, 0.0, 0.0)
        izakaya["piv_armLowerR"].keyframe_insert("rotation_euler", frame=f)

    commuter = cb.build_character(
        "commuter_npc",
        location=(1.02, 12.6, 0.0),
        rot_z=0.0,
        collections=cols,
        single_layer_3d=False,
    )
    cb.apply_natural_face_anim(commuter, frame_start=361, frame_end=516, talking=False, seed_offset=4.2)
    animate_locomotion(
        commuter,
        lambda f: (1.02, 12.6 - ((f - 361) / 155.0) * 2.2, 0.0),
        mode="walk", f_start=361, f_end=516, on_twos=True,
    )

    # Oblique lateral tracking facing left machiya walls (zero -Y horizon exposure)
    cam = setup_vertical_camera(scene, "Cam_SH04", lens_mm=40.0, fstop=2.8)
    for f in (361, 415, 465, 516):
        _, ry, _ = path_renji(f)
        keyframe_cam(cam, f, (1.15, ry + 2.35, 1.18), (-0.42, ry - 0.15, 1.02))
    finalize_cam_curves(cam)
    return scene, True


def build_sh05(vo_lines):
    """SH05 (517-648): Low-Angle Dynamic Chase with Dutch tilt 6 deg framed by Machiya & Denchu."""
    scene, env_col, cols = open_env_for_shot("SH05", with_characters=True)
    scene.frame_start, scene.frame_end = 517, 648

    renji = cb.build_character(
        "renji",
        override={"pose": "lantern_cradle", "expr": "sprint_grit"},
        location=(0.0, 10.4, 0.0),
        rot_z=math.pi,
        collections=cols,
        single_layer_3d=False,
    )
    cb.apply_natural_face_anim(renji, frame_start=517, frame_end=648, talking=False)

    def path_renji(f):
        u = (f - 517) / float(648 - 517)
        return (-0.12 * u, 10.4 + u * 4.1, math.pi)

    animate_locomotion(renji, path_renji, mode="run", f_start=517, f_end=648, on_twos=True)

    cam = setup_vertical_camera(scene, "Cam_SH05", lens_mm=30.0, fstop=4.0)
    for f in (517, 560, 604, 648):
        rx, ry, _ = path_renji(f)
        keyframe_cam(cam, f, (0.72, ry + 2.55, 0.58), (rx - 0.45, ry - 0.25, 1.18), roll_deg=6.0)
    finalize_cam_curves(cam)
    return scene, True


def build_sh06(vo_lines):
    """SH06 (649-780): High Crane Drop from Gado-Shita Viaduct + streaking 4-car JR Commuter Train."""
    scene, env_col, cols = open_env_for_shot("SH06", with_characters=True)
    scene.frame_start, scene.frame_end = 649, 780

    # Streak GadoShita_CommuterTrain right across central bridge gap around f666-685!
    train_root = bpy.data.objects.get("GadoShita_CommuterTrain")
    if train_root:
        train_root.location.x = -14.0
        train_root.keyframe_insert("location", frame=649)
        train_root.location.x = 2.0
        train_root.keyframe_insert("location", frame=668)
        train_root.location.x = 34.0
        train_root.keyframe_insert("location", frame=735)
        set_fcurves_interp(train_root, "BEZIER")

    col_rig = bpy.data.collections.get("Col_Rig_And_Lights") or env_col
    strobe = ec.add_point_light("Train_Strobe_Light", (0.0, 26.8, 9.6), "#FFBE55", 200.0, 1.5, col_rig)
    strobe.visible_glossy = False
    for f in range(649, 781, 4):
        flick = 650.0 if ((f // 4) % 2 == 0 and 655 <= f <= 740) else 120.0
        strobe.data.energy = flick
        strobe.data.keyframe_insert("energy", frame=f)

    wind = bpy.data.objects.get("Yokocho_Twilight_Wind")
    if wind and wind.field:
        for f, st in ((649, 4.0), (675, 18.0), (730, 12.0), (780, 4.5)):
            wind.field.strength = st
            wind.field.keyframe_insert("strength", frame=f)

    renji = cb.build_character(
        "renji",
        override={"pose": "lantern_cradle", "expr": "sprint_grit"},
        location=(-0.15, 12.8, 0.0),
        rot_z=math.pi,
        collections=cols,
        single_layer_3d=False,
    )
    cb.apply_natural_face_anim(renji, frame_start=649, frame_end=780, talking=False)

    def path_renji(f):
        u = (f - 649) / float(780 - 649)
        return (-0.15 - 0.25 * u, 12.8 + u * 1.4, math.radians(174.0))

    animate_locomotion(renji, path_renji, mode="run", f_start=649, f_end=728, on_twos=True)
    piv_t, root = renji["piv_torso"], renji["root"]
    for f, hz, rx in ((728, 0.0, 0.16), (748, -0.10, 0.36), (780, -0.06, 0.28)):
        px, py, yaw = path_renji(f)
        root.location = Vector((px, py, hz))
        root.rotation_euler = (0.0, 0.0, yaw)
        root.keyframe_insert("location", frame=f)
        piv_t.rotation_euler = (rx, 0.0, 0.0)
        piv_t.keyframe_insert("rotation_euler", frame=f)

    cam = setup_vertical_camera(scene, "Cam_SH06", lens_mm=30.0, fstop=2.8)
    keyframe_cam(cam, 649, (0.42, 11.4, 9.4), (0.0, 29.0, 9.4), roll_deg=0.0)
    keyframe_cam(cam, 676, (0.42, 12.2, 8.6), (0.0, 28.0, 8.2), roll_deg=0.4)
    keyframe_cam(cam, 706, (0.45, 17.5, 1.48), (-0.28, 13.7, 1.05), roll_deg=-1.2)
    keyframe_cam(cam, 780, (0.48, 17.8, 1.18), (-0.38, 14.2, 1.00), roll_deg=0.8)
    finalize_cam_curves(cam)
    return scene, True


def build_sh07(vo_lines):
    """SH07 (781-912): Ultra-Low Ground Slider skid at Sokko Grate -> Slow-Mo dive & catch."""
    scene, env_col, cols = open_env_for_shot("SH07", with_characters=True)
    scene.frame_start, scene.frame_end = 781, 912

    renji = cb.build_character(
        "renji",
        override={"pose": "lantern_cradle", "expr": "shock_catch"},
        location=(-0.82, 14.0, 0.0),
        rot_z=math.radians(160.0),
        collections=cols,
        single_layer_3d=False,
    )
    cb.apply_natural_face_anim(renji, frame_start=781, frame_end=912, talking=False)

    root = renji["root"]
    piv_t, piv_h = renji["piv_torso"], renji["piv_head"]
    shL, shR = renji["piv_armUpperL"], renji["piv_armUpperR"]
    luL, llL = renji["piv_legUpperL"], renji["piv_legLowerL"]
    luR, llR = renji["piv_legUpperR"], renji["piv_legLowerR"]
    lan = bpy.data.objects.get("renji_KyoChochin_Pivot")
    base_lan = lan.location.copy() if lan else Vector((0.0, -0.325, 0.840))

    # Keep lantern cleanly visible in front of reaching mitten hands over the Sokko grate!
    beats = [
        (781, (-0.82, 14.05, 0.0),  math.radians(160.0), (0.14, 0.0, 0.0), (-0.05, 0, 0),  (0.0, 0, 0),     (0.0, 0, 0),     -0.35, 0.45,  0.25, 0.15, (0.0, 0.0, 0.0)),
        (797, (-0.96, 14.48, 0.0),  math.radians(150.0), (-0.18, 0.12, 0.15),(0.10, 0, 0), (-0.25, 0, 0),   (-0.25, 0, 0),   -0.58, 0.22,  0.42, 0.55, (0.0, -0.10, 0.05)),
        (824, (-1.04, 14.62,-0.16), math.radians(144.0), (0.34, 0.05, 0.1), (-0.18, 0, 0), (-0.58, 0, 0.1), (-0.58, 0,-0.1), -0.82, 1.05,  0.35, 0.72, (-0.04, -0.26, -0.16)),
        (844, (-1.08, 14.68,-0.32), math.radians(142.0), (0.48, 0.0, 0.05), (-0.24, 0, 0), (-0.75, 0, 0.12),(-0.75, 0,-0.12),-0.95, 1.35,  0.42, 0.92, (-0.05, -0.34, -0.24)),
        (860, (-1.10, 14.70,-0.35), math.radians(142.0), (0.50, 0.0, 0.05), (-0.26, 0, 0), (-0.82, 0, 0.10),(-0.82, 0,-0.10),-1.00, 1.42,  0.45, 0.96, (-0.03, -0.28, -0.18)),
        (912, (-1.10, 14.70,-0.28), math.radians(144.0), (0.38, 0.0, 0.0), (-0.15, 0, 0), (-0.65, 0, 0.05),(-0.65, 0,-0.05),-0.88, 1.25,  0.38, 0.85, (0.0, -0.20, -0.12)),
    ]
    for f, rloc, rz, trot, hrot, sL, sR, uL, lL, uR, lR, loff in beats:
        root.location = Vector(rloc)
        root.rotation_euler = (0.0, 0.0, rz)
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)
        piv_t.rotation_euler = trot
        piv_t.keyframe_insert("rotation_euler", frame=f)
        piv_h.rotation_euler = hrot
        piv_h.keyframe_insert("rotation_euler", frame=f)
        shL.rotation_euler = sL
        shR.rotation_euler = sR
        shL.keyframe_insert("rotation_euler", frame=f)
        shR.keyframe_insert("rotation_euler", frame=f)
        luL.rotation_euler = (uL, 0.0, 0.0)
        llL.rotation_euler = (lL, 0.0, 0.0)
        luR.rotation_euler = (uR, 0.0, 0.0)
        llR.rotation_euler = (lR, 0.0, 0.0)
        for p in (luL, llL, luR, llR):
            p.keyframe_insert("rotation_euler", frame=f)
        if lan:
            lan.location = base_lan + Vector(loff)
            lan.keyframe_insert("location", frame=f)

    for ob in (root, piv_t, piv_h, shL, shR, luL, llL, luR, llR, lan):
        set_fcurves_interp(ob, "BEZIER")

    # Wide-enough ultra-low slider capturing FULL head, reaching hands, lantern & iron grate
    cam = setup_vertical_camera(scene, "Cam_SH07", lens_mm=38.0, fstop=2.4)
    keyframe_cam(cam, 781, (0.58, 17.55, 0.34), (-0.98, 14.55, 0.72))
    keyframe_cam(cam, 815, (0.45, 17.40, 0.28), (-1.10, 14.70, 0.62))
    keyframe_cam(cam, 860, (0.32, 17.25, 0.22), (-1.18, 14.78, 0.54))
    keyframe_cam(cam, 912, (0.35, 17.20, 0.26), (-1.15, 14.76, 0.58))
    finalize_cam_curves(cam)
    return scene, True


def build_sh08(vo_lines):
    """SH08 (913-1008): 85mm OTS Telephoto breathing & DOF rack focus from Renji onto Inari Torii."""
    scene, env_col, cols = open_env_for_shot("SH08", with_characters=True)
    scene.frame_start, scene.frame_end = 913, 1008

    renji = cb.build_character(
        "renji",
        override={"pose": "lantern_cradle", "expr": "deadpan_resolve"},
        location=(-0.38, 16.5, 0.0),
        rot_z=math.pi,
        collections=cols,
        single_layer_3d=False,
    )
    cb.apply_natural_face_anim(renji, frame_start=913, frame_end=1008, talking=False)
    animate_idle_breathe(renji, 913, 1008, amp=1.35)

    cam = setup_vertical_camera(scene, "Cam_SH08", lens_mm=72.0, fstop=3.2, use_dof=True)
    keyframe_cam(cam, 913,  (0.24, 14.95, 1.44), (-0.14, 20.6, 1.54), focus_dist=1.60)
    keyframe_cam(cam, 945,  (0.20, 15.20, 1.43), (-0.08, 20.6, 1.56), focus_dist=2.80)
    keyframe_cam(cam, 1008, (0.14, 15.65, 1.42), (0.0,   20.6, 1.60), focus_dist=4.95)
    finalize_cam_curves(cam)
    return scene, True


def build_sh09(vo_lines):
    """SH09 (1009-1128): 35mm Eye-Level Steadicam Glide following Renji under Torii & fox statues."""
    scene, env_col, cols = open_env_for_shot("SH09", with_characters=True)
    scene.frame_start, scene.frame_end = 1009, 1128

    renji = cb.build_character(
        "renji",
        override={"pose": "lantern_cradle", "expr": "deadpan_resolve"},
        location=(0.0, 18.6, 0.0),
        rot_z=math.pi,
        collections=cols,
        single_layer_3d=False,
    )
    cb.apply_natural_face_anim(renji, frame_start=1009, frame_end=1128, talking=False)

    def path_renji(f):
        u = (f - 1009) / float(1128 - 1009)
        return (0.0, 18.6 + u * 3.45, math.pi)

    animate_locomotion(renji, path_renji, mode="walk", f_start=1009, f_end=1128, on_twos=True)

    cam = setup_vertical_camera(scene, "Cam_SH09", lens_mm=32.0, fstop=2.8)
    for f in (1009, 1050, 1090, 1128):
        _, ry, _ = path_renji(f)
        keyframe_cam(cam, f, (0.52, ry - 2.65, 1.32), (0.0, ry + 1.80, 1.18))
    finalize_cam_curves(cam)
    return scene, True


def build_sh10(vo_lines):
    """SH10 (1129-1272): Intimate 42mm 90-deg Orbit — hang chochin, ring bell, bow & 2x prayer clap."""
    scene, env_col, cols = open_env_for_shot("SH10", with_characters=True)
    scene.frame_start, scene.frame_end = 1129, 1272

    renji = cb.build_character(
        "renji",
        override={"pose": "lantern_cradle", "expr": "reverent_calm"},
        location=(0.0, 22.08, 0.08),
        rot_z=math.pi,
        collections=cols,
        single_layer_3d=False,
    )
    cb.apply_natural_face_anim(renji, frame_start=1129, frame_end=1272, talking=False)

    piv_t = renji["piv_torso"]
    shL, elL, shR, elR = (
        renji["piv_armUpperL"], renji["piv_armLowerL"],
        renji["piv_armUpperR"], renji["piv_armLowerR"],
    )
    lan = bpy.data.objects.get("renji_KyoChochin_Pivot")
    base_lan = lan.location.copy() if lan else Vector((0.0, -0.325, 0.840))

    arm_beats = [
        (1129, (0.0, 0, 0), (-0.1, 0, 0),  (0.0, 0, 0),  (0.0, 0, 0),  (0.0, 0.0, 0.0)),
        (1152, (0.0, 0, 0), (-0.75, 0, 0.1),(-0.7, 0, 0),  (-0.5, 0, 0), (0.0, -0.18, 0.56)),
        (1168, (0.0, 0, 0), (-0.15, 0, 0),  (-0.85, 0, 0), (-0.7, 0, 0), (0.28, -0.26, 0.62)),
        (1176, (0.0, 0, 0), (0.05, 0, 0),   (-1.05, 0, 0), (-0.35, 0, 0),(0.28, -0.26, 0.62)),
        (1196, (0.44, 0, 0),(0.10, 0, 0),   (0.10, 0, 0),  (0.0, 0, 0),  (0.28, -0.26, 0.62)),
        (1214, (0.44, 0, 0),(0.10, 0, 0),   (0.10, 0, 0),  (0.0, 0, 0),  (0.28, -0.26, 0.62)),
        (1224, (0.04, 0, 0),(-0.55, 0, -0.3),(-0.55, 0, 0.3),(-0.4, 0, 0),(0.28, -0.26, 0.62)),
        (1230, (0.04, 0, 0),(-0.62, 0, 0.24),(-0.62, 0,-0.24),(-0.4, 0, 0),(0.28, -0.26, 0.62)),
        (1238, (0.04, 0, 0),(-0.55, 0, -0.2),(-0.55, 0, 0.2),(-0.4, 0, 0),(0.28, -0.26, 0.62)),
        (1246, (0.04, 0, 0),(-0.62, 0, 0.24),(-0.62, 0,-0.24),(-0.4, 0, 0),(0.28, -0.26, 0.62)),
        (1272, (0.04, 0, 0),(-0.62, 0, 0.24),(-0.62, 0,-0.24),(-0.4, 0, 0),(0.28, -0.26, 0.62)),
    ]
    for f, t_rot, sL, sR, eR, loff in arm_beats:
        piv_t.rotation_euler = t_rot
        shL.rotation_euler = sL
        shR.rotation_euler = sR
        elR.rotation_euler = eR
        for p in (piv_t, shL, shR, elR):
            p.keyframe_insert("rotation_euler", frame=f)
        if lan and f <= 1168:
            lan.location = base_lan + Vector(loff)
            lan.keyframe_insert("location", frame=f)

    for bname, amp in (("Shrine_Bell", 0.22), ("Shrine_BellRope", 0.14)):
        bobj = bpy.data.objects.get(bname)
        if bobj:
            for f, ph in ((1170, 0.0), (1176, 1.0), (1184, -0.8), (1192, 0.5), (1202, -0.25), (1216, 0.0)):
                bobj.rotation_euler = (amp * ph, 0.0, 0.0)
                bobj.keyframe_insert("rotation_euler", frame=f)
            set_fcurves_interp(bobj, "BEZIER")

    for ob in (piv_t, shL, shR, elR, lan):
        set_fcurves_interp(ob, "BEZIER")

    # 90-deg orbital arc sweeping around right side of courtyard so f1234 sees Renji's face & clapping hands!
    cam = setup_vertical_camera(scene, "Cam_SH10", lens_mm=40.0, fstop=2.2)
    keyframe_cam(cam, 1129, (1.28, 20.65, 1.28), (-0.06, 22.55, 1.22))
    keyframe_cam(cam, 1175, (1.62, 21.85, 1.24), (0.05,  22.55, 1.18))
    keyframe_cam(cam, 1225, (1.38, 23.18, 1.22), (0.0,   22.10, 1.15))
    keyframe_cam(cam, 1272, (1.18, 23.35, 1.22), (0.0,   22.10, 1.15))
    finalize_cam_curves(cam)
    return scene, True


def build_sh11(vo_lines):
    """SH11 (1273-1440): Kitsunebi Ignition & Kitsune Spirit Procession bowing inward + VO."""
    scene, env_col, cols = open_env_for_shot("SH11", with_characters=True)
    scene.frame_start, scene.frame_end = 1273, 1440

    # Animate Kitsunebi ignition light bloom (SFX 53.05s = f1274)
    kl = bpy.data.objects.get("Inari_Kitsunebi_Light")
    pb = bpy.data.objects.get("Inari_Puddle_Bounce")
    if kl:
        for f, e in ((1273, 12.0), (1284, 340.0), (1320, 285.0), (1440, 270.0)):
            kl.data.energy = e
            kl.data.keyframe_insert("energy", frame=f)
    if pb:
        for f, e in ((1273, 6.0), (1286, 145.0), (1440, 125.0)):
            pb.data.energy = e
            pb.data.keyframe_insert("energy", frame=f)

    # Animate golden Kitsunebi sparks blooming & swirling upward
    for sp_i in range(22):
        sp = bpy.data.objects.get(f"Kitsunebi_Spark_{sp_i}")
        if not sp:
            continue
        p0 = sp.location.copy()
        sp.scale = (0.02, 0.02, 0.02)
        sp.keyframe_insert("scale", frame=1273)
        sp.location = p0
        sp.keyframe_insert("location", frame=1273)
        sp.scale = (1.15, 1.15, 1.15)
        sp.keyframe_insert("scale", frame=1288 + (sp_i % 6) * 2)
        sp.location = p0 + Vector((0.18 * math.sin(sp_i), 0.12 * math.cos(sp_i), 1.15))
        sp.keyframe_insert("location", frame=1440)
        set_fcurves_interp(sp, "BEZIER")

    # Renji turning around toward spirit procession in relieved awe
    renji = cb.build_character(
        "renji_lit",
        override={"pose": "relaxed", "handprop": "none"},
        location=(0.0, 21.85, terrain_z(21.85)),
        rot_z=math.pi,
        collections=cols,
        single_layer_3d=False,
    )
    apply_word_lipsync(renji, vo_lines["SH11"], 1273, 1440)
    r_root = renji["root"]
    for f, rz in ((1273, math.pi), (1302, math.radians(156.0)), (1440, math.radians(144.0))):
        r_root.rotation_euler = (0.0, 0.0, rz)
        r_root.keyframe_insert("rotation_euler", frame=f)
    set_fcurves_interp(r_root, "BEZIER")

    # Kitsune Spirit Leader & Attendant facing INWARD toward Renji & Shrine!
    ldr_loc = (-0.88, 19.75, 0.0)
    att_loc = (0.88, 19.55, 0.0)
    leader = cb.build_character(
        "kitsune_leader",
        location=ldr_loc,
        rot_z=face_rot_z(ldr_loc[0], ldr_loc[1], 0.0, 21.85),
        collections=cols,
        single_layer_3d=False,
    )
    attendant = cb.build_character(
        "kitsune_attendant",
        location=att_loc,
        rot_z=face_rot_z(att_loc[0], att_loc[1], 0.0, 21.85),
        collections=cols,
        single_layer_3d=False,
    )
    for k_i, k_rig in enumerate((leader, attendant)):
        cb.apply_natural_face_anim(k_rig, frame_start=1273, frame_end=1440, talking=False, seed_offset=k_i * 1.7)
        kr, kt = k_rig["root"], k_rig["piv_torso"]
        base_loc = kr.location.copy()
        # Smooth materialization (rise slightly), synchronized bow at f1321 (2f before VO f1323), graceful float ascent
        for f, dz, bow in (
            (1273, -0.05, 0.0),
            (1292,  0.00, 0.0),
            (1321,  0.00, 0.0),
            (1342,  0.00, 0.36),
            (1366,  0.00, 0.04),
            (1440,  0.52 if k_i == 0 else 0.64, 0.0),
        ):
            kr.location = base_loc + Vector((0.0, 0.0, dz))
            kr.keyframe_insert("location", frame=f)
            kt.rotation_euler = (bow, 0.0, 0.0)
            kt.keyframe_insert("rotation_euler", frame=f)
        set_fcurves_interp(kr, "BEZIER")
        set_fcurves_interp(kt, "BEZIER")

    cam = setup_vertical_camera(scene, "Cam_SH11", lens_mm=32.0, fstop=2.0)
    keyframe_cam(cam, 1273, (0.10, 17.50, 0.92), (0.0, 22.0, 1.25))
    keyframe_cam(cam, 1330, (0.12, 16.20, 0.72), (0.0, 21.8, 1.22))
    keyframe_cam(cam, 1440, (0.15, 14.60, 0.52), (0.0, 21.5, 1.15))
    finalize_cam_curves(cam)
    return scene, True


def build_sh12(vo_lines):
    """SH12 (1441-1560): Close Smile of Renji (1.2s) -> Soaring Crane Ascent into Omagatoki Dusk Horizon."""
    scene, env_col, cols = open_env_for_shot("SH12", with_characters=True)
    scene.frame_start, scene.frame_end = 1441, 1560

    renji = cb.build_character(
        "renji_lit",
        override={"pose": "relaxed", "handprop": "none", "expr": "gentle_smile"},
        location=(0.0, 21.65, terrain_z(21.65)),
        rot_z=math.radians(-12.0),
        collections=cols,
        single_layer_3d=False,
    )
    cb.apply_natural_face_anim(renji, frame_start=1441, frame_end=1560, talking=False)
    animate_idle_breathe(renji, 1441, 1560, amp=0.8)

    # Peaceful distant train glide across viaduct
    train_root = bpy.data.objects.get("GadoShita_CommuterTrain")
    if train_root:
        train_root.location.x = -12.0
        train_root.keyframe_insert("location", frame=1441)
        train_root.location.x = 10.0
        train_root.keyframe_insert("location", frame=1560)
        set_fcurves_interp(train_root, "BEZIER")

    for sp_i in range(22):
        sp = bpy.data.objects.get(f"Kitsunebi_Spark_{sp_i}")
        if not sp:
            continue
        p0 = sp.location.copy()
        sp.location = p0 + Vector((0.0, 0.0, 0.8))
        sp.keyframe_insert("location", frame=1441)
        sp.location = p0 + Vector((0.15 * math.cos(sp_i), 0.1 * math.sin(sp_i), 3.4))
        sp.keyframe_insert("location", frame=1560)
        set_fcurves_interp(sp, "BEZIER")

    cam = setup_vertical_camera(scene, "Cam_SH12", lens_mm=35.0, fstop=3.2)
    keyframe_cam(cam, 1441, (0.14, 19.95, 1.44), (0.0, 21.65, 1.38), lens=35.0)
    keyframe_cam(cam, 1468, (0.16, 19.80, 1.46), (0.0, 21.65, 1.40), lens=35.0)
    keyframe_cam(cam, 1508, (0.28, 15.20, 5.40), (0.0, 35.00, 6.20), lens=26.0)
    keyframe_cam(cam, 1560, (0.35,  9.50, 9.80), (0.0, 48.00, 9.20), lens=24.0)
    finalize_cam_curves(cam)
    return scene, True


SHOT_BUILDERS = {
    "SH01": build_sh01, "SH02": build_sh02, "SH03": build_sh03, "SH04": build_sh04,
    "SH05": build_sh05, "SH06": build_sh06, "SH07": build_sh07, "SH08": build_sh08,
    "SH09": build_sh09, "SH10": build_sh10, "SH11": build_sh11, "SH12": build_sh12,
}


# ====================================================================
# RUNNER & CLI
# ====================================================================
def run_shot(shot_meta, vo_lines, args):
    sid = shot_meta["id"]
    start_f, end_f = shot_meta["start_f"], shot_meta["end_f"]
    res_x, res_y = map(int, args.res.lower().split("x"))

    if args.mode == "animatic":
        out_dir = ANIMATIC_FRAMES_DIR
        render_frames = ANIMATIC_KEYFRAMES[sid]
        frame_paths = {f: os.path.join(out_dir, f"{sid}_f{f:04d}.png") for f in render_frames}
    else:
        out_dir = os.path.join(FULL_FRAMES_DIR, sid)
        render_frames = list(range(start_f, end_f + 1, args.step))
        frame_paths = {f: os.path.join(out_dir, f"frame_{f:04d}.png") for f in render_frames}

    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(SHOTS_BLEND_DIR, exist_ok=True)
    shot_blend = os.path.join(SHOTS_BLEND_DIR, f"{sid}.blend")

    if args.skip_existing and os.path.exists(shot_blend) and all(os.path.exists(p) for p in frame_paths.values()):
        print(f"[{sid}] Already built & all {len(render_frames)} frames exist -> skipping.")
        return

    t0 = time.time()
    scene, keep_transp = SHOT_BUILDERS[sid](vo_lines)
    pre_s = configure_cloth_preroll(scene, start_f, end_f)
    apply_fast_cycles(scene, res_x, res_y, args.samples, keep_transparent=keep_transp)

    # Save ready-to-render shot .blend before rendering
    bpy.ops.wm.save_as_mainfile(filepath=shot_blend)
    print(f"[{sid}] Built & saved {os.path.basename(shot_blend)} ({time.time() - t0:.1f}s) | frames={render_frames}")

    # Step sequentially through pre-roll & target frames so Cloth Physics drapes cleanly
    pending_set = set(f for f, p in frame_paths.items() if not (args.skip_existing and os.path.exists(p)))
    if not pending_set:
        return
    max_f = max(pending_set)
    for f in range(pre_s, max_f + 1):
        scene.frame_set(f)
        if f in pending_set:
            t_f = time.time()
            scene.render.filepath = frame_paths[f]
            bpy.ops.render.render(write_still=True)
            print(f"[{sid}] Rendered f{f:04d} -> {os.path.basename(frame_paths[f])} ({time.time() - t_f:.2f}s)", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Omagatoki 12-Shot Builder & Renderer")
    parser.add_argument("--shots", default="all", help="Comma list e.g. SH01,SH02 or all")
    parser.add_argument("--mode", choices=["animatic", "full"], default="animatic")
    parser.add_argument("--step", type=int, default=2, help="Frame step for --mode full (2=12fps, 1=24fps)")
    parser.add_argument("--res", default="540x960")
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--skip-existing", action="store_true")
    args = parser.parse_args(argv)

    with open(VO_TIMINGS_PATH, "r", encoding="utf-8") as f:
        vt = json.load(f)
    vo_lines = {ln["shot_id"]: ln for ln in vt["lines"]}

    wanted = set(s["id"] for s in tl.SHOTS) if args.shots == "all" else set(s.strip().upper() for s in args.shots.split(","))
    t_all = time.time()
    for sm in tl.SHOTS:
        if sm["id"] in wanted:
            run_shot(sm, vo_lines, args)
    print(f"All requested shots finished in {time.time() - t_all:.1f}s")


if __name__ == "__main__":
    main()
