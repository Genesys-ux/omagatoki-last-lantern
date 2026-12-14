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
import bmesh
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


def setup_cam_dof(scene, cam, fstop, target_rig=None, bone_name="Head", static_keys=None, blend_target=None, blend_keys=None):
    """Enable cinematic DOF with dynamic Cam_Focus_Target Empty + aperture_blades=6."""
    col_rig = bpy.data.collections.get("Col_Rig_And_Lights") or scene.collection
    focus_empty = bpy.data.objects.get("Cam_Focus_Target")
    if not focus_empty:
        focus_empty = bpy.data.objects.new("Cam_Focus_Target", None)
        col_rig.objects.link(focus_empty)
    focus_empty.constraints.clear()

    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = focus_empty
    cam.data.dof.aperture_fstop = float(fstop)
    cam.data.dof.aperture_blades = 6
    cam.data.dof.aperture_ratio = 1.0
    for vl in scene.view_layers:
        vl.use_pass_z = True

    if target_rig is not None:
        con1 = focus_empty.constraints.new("COPY_LOCATION")
        con1.name = "Focus_Subject"
        con1.target = target_rig["armature"]
        con1.subtarget = bone_name
        con1.head_tail = 0.5 if bone_name == "Head" else 0.0
        con1.influence = 1.0

    if blend_target is not None and blend_keys:
        con2 = focus_empty.constraints.new("COPY_LOCATION")
        con2.name = "Focus_Secondary"
        con2.target = blend_target
        for fk, inf in blend_keys:
            con2.influence = float(inf)
            con2.keyframe_insert("influence", frame=fk)
        set_fcurves_interp(focus_empty, "BEZIER")
    elif static_keys:
        for fk, loc in static_keys:
            focus_empty.location = Vector(loc)
            focus_empty.keyframe_insert("location", frame=fk)
        set_fcurves_interp(focus_empty, "BEZIER")
    return focus_empty


def animate_locomotion(rig, path_fn, mode="run", f_start=1, f_end=48, on_twos=False):
    """
    Locomotion 4-fase (Contact -> Down -> Passing -> Up) berbasis Armature IK:
    - Step dunia nyata tanpa foot sliding (IK_Foot terkunci di terrain_z selama stance)
    - Foot Roll tumit-ujung kaki presisi (world_min_z >= terrain_z)
    - Bounce Pelvis 3-5%, counter-rotation Chest ±6-8 deg, Head lag 2-3 frame
    - 100% BEZIER F-curves (Zero LINEAR / Zero CONSTANT body keys).
    """
    arm_obj = rig["armature"]
    root = rig["root"]
    pb = arm_obj.pose.bones
    hs = rig.get("h_scale", 1.0)
    is_run = (mode == "run")
    fps = 24.0
    t_half = 9 if is_run else 14
    leg_len = 0.55 * hs
    bounce_amp = (0.048 if is_run else 0.036) * leg_len

    # Generate planted world-space footstep anchors alternating L and R
    total_f = max(1, f_end - f_start)
    n_steps = max(2, int(math.ceil(total_f / float(t_half))) + 2)
    step_events = {"L": [], "R": []}
    for k in range(-1, n_steps + 1):
        fk = f_start + k * t_half
        fc = max(f_start, min(f_end, fk))
        px, py, yaw = path_fn(fc)
        if fk != fc:
            # Extrapolate cleanly outside window so start/end strides match direction
            px0, py0, _ = path_fn(f_start)
            px1, py1, _ = path_fn(min(f_end, f_start + 6))
            vx = (px1 - px0) / max(1.0, float(min(f_end, f_start + 6) - f_start))
            vy = (py1 - py0) / max(1.0, float(min(f_end, f_start + 6) - f_start))
            if fk > f_end:
                pxe, pye, _ = path_fn(f_end)
                pxs, pys, _ = path_fn(max(f_start, f_end - 6))
                vx = (pxe - pxs) / max(1.0, float(f_end - max(f_start, f_end - 6)))
                vy = (pye - pys) / max(1.0, float(f_end - max(f_start, f_end - 6)))
                px, py = pxe + vx * (fk - f_end), pye + vy * (fk - f_end)
            else:
                px, py = px0 + vx * (fk - f_start), py0 + vy * (fk - f_start)
        side = "L" if (k % 2 == 0) else "R"
        sg = -1.0 if side == "L" else 1.0
        fx = px + (0.074 * hs) * sg * math.cos(yaw)
        fy = py + (0.074 * hs) * sg * math.sin(yaw)
        fz = terrain_z(fy) + 0.042 * hs
        step_events[side].append((fk, Vector((fx, fy, fz))))

    def _eval_foot_world(side, f):
        evs = step_events[side]
        for i in range(len(evs) - 1):
            f0, p0 = evs[i]
            f1, p1 = evs[i + 1]
            if f0 <= f <= f1:
                mid_f = f0 + t_half * 0.45  # stance ends, swing begins
                if f <= mid_f:
                    # Planted stance! Zero foot sliding, roll transitions heel-strike -> flat -> push-off
                    u_st = (f - f0) / max(1.0, mid_f - f0)
                    heel_x = math.radians(12.0) * max(0.0, 1.0 - u_st * 3.5)
                    roll_x = -math.radians(18.0) * max(0.0, (u_st - 0.65) / 0.35)
                    return p0, heel_x, roll_x
                else:
                    # Swing phase with smooth arc
                    u_sw = (f - mid_f) / max(1.0, f1 - mid_f)
                    u_s = u_sw * u_sw * (3.0 - 2.0 * u_sw)
                    pos = p0.lerp(p1, u_s)
                    pos.z = max(p0.z, p1.z) + (0.115 if is_run else 0.068) * hs * (math.sin(u_sw * math.pi) ** 0.85)
                    heel_x = math.radians(10.0) * max(0.0, (u_sw - 0.70) / 0.30)
                    roll_x = -math.radians(14.0) * max(0.0, 1.0 - u_sw * 2.5)
                    return pos, heel_x, roll_x
        return evs[-1][1], 0.0, 0.0

    pose_info = cb.get_pose_data(
        rig["cfg"]["pose"], rig["cfg"]["handprop"], rig["cfg"].get("bodyWidth", 0.82)
    )
    rest_arm = rig["rest_arm"]

    step_f = 2
    frames = list(range(f_start, f_end + 1, step_f))
    if frames[-1] != f_end:
        frames.append(f_end)

    for f in frames:
        t = (f - f_start) / fps
        ph = t * (math.pi * fps / t_half)
        px, py, yaw = path_fn(f)
        gz = terrain_z(py)
        lat = (0.015 if is_run else 0.010) * hs * math.sin(ph)

        root.location = Vector((px, py, gz))
        root.rotation_euler = (0.0, 0.0, yaw)
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)
        bpy.context.view_layer.update()

        # Pelvis 3-5% bounce (local Y = world +Z!) & lateral shift (local X)
        pelv_z = -bounce_amp * (0.5 - 0.5 * math.cos(2.0 * ph))
        pb["Pelvis"].location = (lat, pelv_z, 0.0)
        pb["Pelvis"].rotation_euler = (0.0, 0.042 * math.sin(ph), 0.024 * math.sin(ph))
        pb["Pelvis"].keyframe_insert("location", frame=f)
        pb["Pelvis"].keyframe_insert("rotation_euler", frame=f)

        # Chest ±6 deg yaw counter-rotation (local Y = world +Z!) + forward sprint lean (local X) + tilt (local Z)
        lean_x = 0.095 if is_run else 0.032
        c_yaw = math.radians(-7.5 if is_run else -6.0) * math.sin(ph)
        pb["Spine_1"].rotation_euler = (lean_x * 0.45, c_yaw * 0.4, 0.015 * math.sin(ph))
        pb["Spine_2"].rotation_euler = (lean_x * 0.55, c_yaw * 0.6, 0.015 * math.sin(ph))
        pb["Chest"].rotation_euler = (0.015, c_yaw, 0.018 * math.sin(ph))
        for bn in ("Spine_1", "Spine_2", "Chest"):
            pb[bn].keyframe_insert("rotation_euler", frame=f)

        # Head follow-through (2-3 frames lagging behind chest)
        ph_lag = ph - (math.pi * 2.5 / t_half)
        pb["Head"].rotation_euler = (-0.05 if is_run else -0.018, 0.045 * math.sin(ph_lag), 0.020 * math.cos(ph_lag))
        pb["Head"].keyframe_insert("rotation_euler", frame=f)

        # World-locked IK Feet + Foot Roll
        for s in ("L", "R"):
            wpos, hx, rx = _eval_foot_world(s, f)
            cb.set_pose_bone_world_pos(arm_obj, f"IK_Foot.{s}", wpos)
            pb[f"Foot_Heel.{s}"].rotation_euler = (hx, 0.0, 0.0)
            pb[f"Foot_Roll.{s}"].rotation_euler = (rx, 0.0, 0.0)
            pb[f"IK_Foot.{s}"].keyframe_insert("location", frame=f)
            pb[f"Foot_Heel.{s}"].keyframe_insert("rotation_euler", frame=f)
            pb[f"Foot_Roll.{s}"].keyframe_insert("rotation_euler", frame=f)

        # Arm swing if NOT holding KyoChochin via CHILD_OF
        has_chochin = rig.get("chochin_root") is not None
        if not has_chochin:
            for side_idx, s in enumerate(("L", "R")):
                if (s == "L" and pose_info["closedL"]) or (s == "R" and pose_info["closedR"]):
                    continue
                p_arm = ph + (math.pi if side_idx == 0 else 0.0)
                sw = math.sin(p_arm)
                base_h = Vector(pose_info[f"hand{s}"]) * hs
                rest_h = Vector(rest_arm[s]["wr"]) * hs
                off = Vector((0.0, (-0.16 if is_run else -0.10) * hs * sw, (0.065 if is_run else 0.030) * hs * max(0.0, sw)))
                m_loc = pb[f"IK_Hand.{s}"].bone.matrix_local
                pb[f"IK_Hand.{s}"].location = m_loc.to_3x3().inverted() @ ((base_h + off) - rest_h)
                pb[f"IK_Hand.{s}"].keyframe_insert("location", frame=f)

    set_fcurves_interp(root, "BEZIER")
    cb.set_armature_bezier_fcurves(arm_obj)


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
    arm_obj = rig["armature"]
    pb = arm_obj.pose.bones
    for f in range(f_start, f_end + 1, 3):
        t = (f - f_start) / 24.0
        b = math.sin(t * 2.1)
        pb["Spine_1"].rotation_euler = (0.012 * amp * (0.5 + 0.5 * b), 0.0, 0.006 * math.sin(t * 0.9))
        pb["Spine_2"].rotation_euler = (0.014 * amp * (0.5 + 0.5 * b), 0.0, 0.008 * math.sin(t * 0.9))
        pb["Chest"].rotation_euler = (0.010 * amp * b, 0.0, 0.008 * math.sin(t * 0.9))
        pb["Head"].rotation_euler = (-0.018 * amp * math.sin(t * 2.1 - 0.4), 0.012 * math.cos(t * 0.8), 0.0)
        for bn in ("Spine_1", "Spine_2", "Chest", "Head"):
            pb[bn].keyframe_insert("rotation_euler", frame=f)
    cb.set_armature_bezier_fcurves(arm_obj)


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

    # Cinematic 2.5D Motion Blur (CENTER keeps multi-layer outlines locked onto fast moving meshes)
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.40
    scene.render.motion_blur_position = "CENTER"
    if hasattr(scene.eevee, "use_motion_blur"):
        scene.eevee.use_motion_blur = True
    if hasattr(scene.eevee, "motion_blur_steps"):
        scene.eevee.motion_blur_steps = 6
    if hasattr(scene.eevee, "motion_blur_max"):
        scene.eevee.motion_blur_max = 32
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = max(64, int(samples))
    if hasattr(scene.eevee, "bokeh_max_size"):
        scene.eevee.bokeh_max_size = 120.0
    if hasattr(scene.eevee, "use_bokeh_high_quality_slight_defocus"):
        scene.eevee.use_bokeh_high_quality_slight_defocus = True

    scene.cycles.samples = int(samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.06
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO"
    scene.cycles.denoising_prefilter = "FAST"
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 4
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 16
    scene.cycles.sample_clamp_indirect = 10.0
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False

    for vl in scene.view_layers:
        vl.use_pass_z = True
    if keep_transparent:
        for vl in scene.view_layers:
            if vl.name != "VL_Body":
                vl.samples = max(8, int(samples))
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

    cam = setup_vertical_camera(scene, "Cam_SH01", lens_mm=35.0, fstop=1.0, use_dof=True)
    # Static 1.5s reflection hold -> slow push-in + 5 deg micro tilt-up
    keyframe_cam(cam, 1,   (0.12, -0.35, 0.24), (0.0, 12.0, 1.55))
    keyframe_cam(cam, 36,  (0.12, -0.35, 0.24), (0.0, 12.0, 1.55))
    keyframe_cam(cam, 108, (0.10,  0.08, 0.30), (0.0, 12.0, 2.28))
    finalize_cam_curves(cam)
    setup_cam_dof(scene, cam, fstop=1.0, static_keys=[(1, (0.12, 2.25, 0.05)), (36, (0.12, 2.25, 0.05)), (108, (0.0, 9.0, 1.40))])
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
    # Impact settle knee/pelvis dip f109 -> f122 (feet strictly grounded at z=0.000!) then steady breathing
    arm_r = renji["armature"]
    pb_r = arm_r.pose.bones
    for f, pz, rx, hr in ((109, -0.052, 0.08, 0.02), (118, 0.0, 0.02, -0.04), (160, 0.005, 0.025, 0.0), (240, 0.0, 0.015, 0.0)):
        pb_r["Pelvis"].location = (0.0, pz, 0.0)
        pb_r["Chest"].rotation_euler = (rx, 0.0, 0.0)
        pb_r["Head"].rotation_euler = (hr, 0.0, 0.0)
        pb_r["Pelvis"].keyframe_insert("location", frame=f)
        pb_r["Chest"].keyframe_insert("rotation_euler", frame=f)
        pb_r["Head"].keyframe_insert("rotation_euler", frame=f)
    cb.set_armature_bezier_fcurves(arm_r)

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

    cam = setup_vertical_camera(scene, "Cam_SH02", lens_mm=50.0, fstop=1.2, use_dof=True)
    keyframe_cam(cam, 109, (0.08,  0.88, 0.22), (0.0, 2.60, 0.14))
    keyframe_cam(cam, 128, (0.12,  0.35, 0.58), (0.0, 2.60, 0.68))
    keyframe_cam(cam, 158, (0.14, -0.42, 1.02), (0.0, 2.60, 0.96))
    keyframe_cam(cam, 240, (0.14, -0.62, 1.05), (0.0, 2.60, 0.98))
    finalize_cam_curves(cam)
    setup_cam_dof(scene, cam, fstop=1.2, target_rig=renji, bone_name="Head")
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

    cam = setup_vertical_camera(scene, "Cam_SH03", lens_mm=65.0, fstop=1.4, use_dof=True)
    keyframe_cam(cam, 241, (0.16, 1.56, 0.90), (0.0, 2.86, 0.86))
    keyframe_cam(cam, 270, (0.14, 1.40, 0.96), (0.0, 2.92, 0.94))
    keyframe_cam(cam, 286, (0.14, 0.78, 1.24), (0.0, 3.20, 1.20))
    keyframe_cam(cam, 360, (0.12, 0.66, 1.24), (0.0, 3.20, 1.20))
    finalize_cam_curves(cam)
    setup_cam_dof(scene, cam, fstop=1.4, target_rig=renji, bone_name="Head")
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
    arm_iz = izakaya["armature"]
    pb_iz = arm_iz.pose.bones
    base_ik_iz = pb_iz["IK_Hand.R"].location.copy()
    for f in range(361, 517, 6):
        ang = math.sin((f - 361) * 0.35)
        pb_iz["IK_Hand.R"].location = base_ik_iz + Vector((0.025 * ang, 0.035 * ang, 0.045 * abs(ang)))
        pb_iz["IK_Hand.R"].rotation_euler = (0.0, 0.0, 0.25 * ang)
        pb_iz["IK_Hand.R"].keyframe_insert("location", frame=f)
        pb_iz["IK_Hand.R"].keyframe_insert("rotation_euler", frame=f)
    cb.set_armature_bezier_fcurves(arm_iz)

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
    cam = setup_vertical_camera(scene, "Cam_SH04", lens_mm=40.0, fstop=1.0, use_dof=True)
    for f in (361, 415, 465, 516):
        _, ry, _ = path_renji(f)
        keyframe_cam(cam, f, (1.15, ry + 2.35, 1.18), (-0.42, ry - 0.15, 1.02))
    finalize_cam_curves(cam)
    setup_cam_dof(scene, cam, fstop=1.0, target_rig=renji, bone_name="Head")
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

    cam = setup_vertical_camera(scene, "Cam_SH05", lens_mm=30.0, fstop=1.0, use_dof=True)
    for f in (517, 560, 604, 648):
        rx, ry, _ = path_renji(f)
        keyframe_cam(cam, f, (0.72, ry + 2.55, 0.58), (rx - 0.45, ry - 0.25, 1.18), roll_deg=6.0)
    finalize_cam_curves(cam)
    setup_cam_dof(scene, cam, fstop=1.0, target_rig=renji, bone_name="Head")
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

    animate_locomotion(renji, path_renji, mode="run", f_start=649, f_end=728, on_twos=False)
    arm_r, root = renji["armature"], renji["root"]
    pb_r = arm_r.pose.bones
    for f, pz, rx in ((728, -0.02, 0.08), (748, -0.10, 0.24), (780, -0.06, 0.16)):
        px, py, yaw = path_renji(f)
        root.location = Vector((px, py, terrain_z(py)))
        root.rotation_euler = (0.0, 0.0, yaw)
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)
        pb_r["Pelvis"].location = (0.0, pz, 0.0)
        pb_r["Chest"].rotation_euler = (rx, 0.0, 0.0)
        pb_r["Pelvis"].keyframe_insert("location", frame=f)
        pb_r["Chest"].keyframe_insert("rotation_euler", frame=f)
    set_fcurves_interp(root, "BEZIER")
    cb.set_armature_bezier_fcurves(arm_r)

    cam = setup_vertical_camera(scene, "Cam_SH06", lens_mm=30.0, fstop=1.0, use_dof=True)
    keyframe_cam(cam, 649, (0.42, 11.4, 9.4), (0.0, 29.0, 9.4), roll_deg=0.0)
    keyframe_cam(cam, 676, (0.42, 12.2, 8.6), (0.0, 28.0, 8.2), roll_deg=0.4)
    keyframe_cam(cam, 706, (0.45, 17.5, 1.48), (-0.28, 13.7, 1.05), roll_deg=-1.2)
    keyframe_cam(cam, 780, (0.48, 17.8, 1.18), (-0.38, 14.2, 1.00), roll_deg=0.8)
    finalize_cam_curves(cam)
    setup_cam_dof(scene, cam, fstop=1.0, target_rig=renji, bone_name="Head")
    return scene, True


def build_sh07(vo_lines):
    """SH07 (781-912): Skid -> 4f Anticipation (f792) -> Drop Lantern at 00:33.5 (f804) -> Quadratic Gravity + Damped Bounce/Roll (75-88 deg) + Ripple + Flicker."""
    scene, env_col, cols = open_env_for_shot("SH07", with_characters=True)
    scene.frame_start, scene.frame_end = 781, 912

    renji = cb.build_character(
        "renji",
        override={"pose": "lantern_cradle", "expr": "shock_catch"},
        location=(-0.82, 14.05, 0.0),
        rot_z=math.radians(160.0),
        collections=cols,
        single_layer_3d=False,
    )
    cb.apply_natural_face_anim(renji, frame_start=781, frame_end=912, talking=False)

    root = renji["root"]
    arm_r = renji["armature"]
    pb_r = arm_r.pose.bones
    lan_root = renji["chochin_root"]
    lan_hinge = renji["chochin_hinge"]
    con_chest = renji["chochin_chest_con"]
    grip_cons = renji["grip_cons"]

    # Skid trajectory f781..f803 -> Anticipation squat f792..f796 -> Release at f804 -> Crouch settle
    body_beats = [
        # f,   root_xy,         yaw,                   pelv_z, ch_rx,   h_rx,  fL_off,                fR_off
        (781, (-0.82, 14.05), math.radians(160.0),  -0.02,  0.10, -0.04, (0.0,  0.00, 0.00), (0.0,  0.00, 0.00)),
        (792, (-0.90, 14.32), math.radians(154.0),  -0.085,-0.08,  0.06, (0.0,  0.02, 0.00), (0.0, -0.02, 0.00)),  # 4f Anticipation Squat starts (00:33)
        (796, (-0.94, 14.44), math.radians(150.0),  -0.110,-0.14,  0.08, (0.0,  0.03, 0.00), (0.0, -0.03, 0.00)),  # Anticipation trough
        (803, (-1.00, 14.56), math.radians(146.0),  -0.030, 0.22, -0.08, (0.0,  0.00, 0.00), (0.0,  0.02, 0.00)),  # Slip lunge -> Release
        (816, (-1.04, 14.64), math.radians(143.0),  -0.125, 0.36, -0.14, (0.0,  0.00, 0.00), (0.0,  0.02, 0.00)),
        (840, (-1.06, 14.68), math.radians(142.0),  -0.135, 0.38, -0.18, (0.0,  0.00, 0.00), (0.0,  0.02, 0.00)),  # Watching lantern hit & roll (00:35)
        (865, (-1.07, 14.69), math.radians(142.0),  -0.120, 0.34, -0.15, (0.0,  0.00, 0.00), (0.0,  0.02, 0.00)),
        (912, (-1.07, 14.69), math.radians(144.0),  -0.095, 0.28, -0.10, (0.0,  0.00, 0.00), (0.0,  0.02, 0.00)),
    ]
    for f, (rx, ry), yaw, pz, ch_rx, h_rx, fL_off, fR_off in body_beats:
        root.location = Vector((rx, ry, terrain_z(ry)))
        root.rotation_euler = (0.0, 0.0, yaw)
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)
        pb_r["Pelvis"].location = (0.0, pz, 0.0)
        sq_xy = 1.03 if pz < -0.09 else 1.0
        sq_y = 0.95 if pz < -0.09 else 1.0
        pb_r["Spine_1"].scale = (sq_xy, sq_y, sq_xy)
        pb_r["Spine_2"].scale = (sq_xy, sq_y, sq_xy)
        pb_r["Pelvis"].keyframe_insert("location", frame=f)
        pb_r["Spine_1"].keyframe_insert("scale", frame=f)
        pb_r["Spine_2"].keyframe_insert("scale", frame=f)
        pb_r["Spine_1"].rotation_euler = (ch_rx * 0.45, 0.0, 0.0)
        pb_r["Spine_2"].rotation_euler = (ch_rx * 0.55, 0.0, 0.0)
        pb_r["Chest"].rotation_euler = (ch_rx, 0.0, 0.0)
        for bn in ("Spine_1", "Spine_2", "Chest"):
            pb_r[bn].keyframe_insert("rotation_euler", frame=f)
        # Head settles 2-3 frames slower (explicit delayed follow-through)
        pb_r["Head"].rotation_euler = (h_rx, 0.0, 0.0)
        pb_r["Head"].keyframe_insert("rotation_euler", frame=min(912, f + 3 if f >= 803 else f))
        pb_r["IK_Foot.L"].location = fL_off
        pb_r["IK_Foot.R"].location = fR_off
        pb_r["IK_Foot.L"].keyframe_insert("location", frame=f)
        pb_r["IK_Foot.R"].keyframe_insert("location", frame=f)

    # Keep lan_root at local chest offset while Follow_Chest == 1.0 (f781..803), snapshot world pose at f803, then drop from f804!
    local_carry = lan_root.location.copy()
    lan_root.location = local_carry
    lan_root.rotation_euler = (0.0, 0.0, 0.0)
    lan_root.keyframe_insert("location", frame=781)
    lan_root.keyframe_insert("rotation_euler", frame=781)
    lan_root.keyframe_insert("location", frame=803)
    lan_root.keyframe_insert("rotation_euler", frame=803)

    # Strict Contact Lock until 00:33.5 (f804): Follow_Chest + Grip_Chochin 1.0 -> 0.0
    for con in [con_chest, grip_cons["L"], grip_cons["R"]]:
        con.influence = 1.0
        con.keyframe_insert("influence", frame=781)
        con.keyframe_insert("influence", frame=803)
        con.influence = 0.0
        con.keyframe_insert("influence", frame=804)
        con.keyframe_insert("influence", frame=912)
    set_fcurves_interp(lan_root, "CONSTANT")

    # Capture exact release world state of lantern & hands at f803
    scene.frame_set(803)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    mw_rel = lan_root.evaluated_get(dg).matrix_world.copy()
    p_rel = mw_rel.translation.copy()
    eul_rel = mw_rel.to_euler()
    gL_rel = renji["grip_L"].evaluated_get(dg).matrix_world.translation.copy()
    gR_rel = renji["grip_R"].evaluated_get(dg).matrix_world.translation.copy()
    scene.frame_set(802)
    bpy.context.view_layer.update()
    p_prev = lan_root.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.copy()

    # Keyframe IK_Hand.L/.R = (0,0,0) CONSTANT across f781..803 while CHILD_OF == 1.0 so GripDist == 0.0000m,
    # then switch seamlessly at f804 to exact release world position so hands NEVER snap back to A-pose!
    pb_r["IK_Hand.L"].location = (0.0, 0.0, 0.0)
    pb_r["IK_Hand.R"].location = (0.0, 0.0, 0.0)
    pb_r["IK_Hand.L"].keyframe_insert("location", frame=781)
    pb_r["IK_Hand.R"].keyframe_insert("location", frame=781)
    pb_r["IK_Hand.L"].keyframe_insert("location", frame=803)
    pb_r["IK_Hand.R"].keyframe_insert("location", frame=803)

    scene.frame_set(804)
    bpy.context.view_layer.update()
    cb.set_pose_bone_world_pos(arm_r, "IK_Hand.L", gL_rel)
    cb.set_pose_bone_world_pos(arm_r, "IK_Hand.R", gR_rel)
    loc_rel_L = pb_r["IK_Hand.L"].location.copy()
    loc_rel_R = pb_r["IK_Hand.R"].location.copy()
    for f, p_l, p_r in (
        (804, loc_rel_L, loc_rel_R),
        (808, loc_rel_L + Vector((-0.07, -0.04, 0.06)), loc_rel_R + Vector((0.07, -0.04, 0.06))),
        (820, loc_rel_L + Vector((-0.09,  0.04, -0.10)), loc_rel_R + Vector((0.09,  0.04, -0.10))),
        (842, loc_rel_L + Vector((-0.09,  0.04, -0.11)), loc_rel_R + Vector((0.09,  0.04, -0.11))),
        (912, loc_rel_L + Vector((-0.06,  0.04, -0.09)), loc_rel_R + Vector((0.06,  0.04, -0.09))),
    ):
        pb_r["IK_Hand.L"].location = p_l
        pb_r["IK_Hand.R"].location = p_r
        pb_r["IK_Hand.L"].keyframe_insert("location", frame=f)
        pb_r["IK_Hand.R"].keyframe_insert("location", frame=f)

    # Quadratic gravity drop from f804 clearly beside Renji's feet (~0.28m screen-right) + damped bounce & 83-deg tilted roll
    g = 9.81
    f_drop_start = 804
    f_impact1 = 812    # ~0.33s quadratic fall -> first asphalt hit
    f_impact2 = 820    # settles down onto side & rolls
    f_roll_end = 860

    x_imp1, y_imp1 = -1.30, 14.56
    fwd_vel = Vector((
        (x_imp1 - p_rel.x) / ((f_impact1 - f_drop_start) / 24.0),
        (y_imp1 - p_rel.y) / ((f_impact1 - f_drop_start) / 24.0),
        0.0,
    ))
    x_imp2 = x_imp1 - 0.055
    y_imp2 = y_imp1 - 0.045

    for f in range(804, 913, 2):
        if f <= f_impact1:
            t = (f - f_drop_start) / 24.0
            u = (f - f_drop_start) / float(f_impact1 - f_drop_start)
            z_quad = max(0.0, p_rel.z * (1.0 - (u * u)))
            px_l = p_rel.x + fwd_vel.x * t
            py_l = p_rel.y + fwd_vel.y * t
            tilt_x = eul_rel.x + math.radians(26.0) * (u * u)
            roll_y = eul_rel.y + math.radians(18.0) * u
            yaw_z = eul_rel.z
        elif f <= f_impact2:
            u = (f - f_impact1) / float(f_impact2 - f_impact1)
            z_quad = 0.075 * (1.0 - (2.0 * u - 1.0) ** 2)
            px_l = x_imp1 + (x_imp2 - x_imp1) * u
            py_l = y_imp1 + (y_imp2 - y_imp1) * u
            tilt_x = eul_rel.x + math.radians(26.0 + 57.0 * u)  # Reaches 83 deg side tilt!
            roll_y = eul_rel.y + math.radians(18.0 + 35.0 * u)
            yaw_z = eul_rel.z + math.radians(14.0 * u)
        elif f <= f_roll_end:
            u = (f - f_impact2) / float(f_roll_end - f_impact2)
            damped = 1.0 - math.exp(-4.2 * u)
            z_quad = 0.004 * max(0.0, 1.0 - u * 4.0)
            px_l = x_imp2 - 0.070 * damped
            py_l = y_imp2 - 0.055 * damped
            tilt_x = eul_rel.x + math.radians(83.0)               # Resting cleanly tilted 83 deg (in 75-88 range!)
            roll_y = eul_rel.y + math.radians(53.0 + 95.0 * damped)
            yaw_z = eul_rel.z + math.radians(14.0 + 18.0 * damped)
        else:
            px_l = x_imp2 - 0.070
            py_l = y_imp2 - 0.055
            z_quad = 0.0
            tilt_x = eul_rel.x + math.radians(83.0)
            roll_y = eul_rel.y + math.radians(148.0)
            yaw_z = eul_rel.z + math.radians(32.0)

        lan_root.location = Vector((px_l, py_l, z_quad))
        lan_root.rotation_euler = (tilt_x, roll_y, yaw_z)
        cb.clamp_meshes_world_min_z(lan_root, renji["lantern_meshes"], floor_z=0.0)
        lan_root.keyframe_insert("location", frame=f)
        lan_root.keyframe_insert("rotation_euler", frame=f)

        # Hinged bamboo hoop handle flops 2-3 frames lagging body impact
        if f <= 814:
            lan_hinge.rotation_euler = (0.0, 0.0, 0.0)
        elif f <= 828:
            uh = (f - 814) / 14.0
            lan_hinge.rotation_euler = (math.radians(74.0) * math.sin(uh * math.pi * 0.5), 0.0, math.radians(16.0) * uh)
        else:
            lan_hinge.rotation_euler = (math.radians(74.0), 0.0, math.radians(16.0))
        lan_hinge.keyframe_insert("rotation_euler", frame=f)

    # 5-frame impact flicker on lantern Point Light & dedicated Paper Emission shader (never below 1.25)
    l_light = renji.get("lantern_light")
    if l_light:
        for fk_l, en_l in ((781, 0.0), (811, 0.0), (812, 36.0), (813, 4.0), (814, 28.0), (815, 6.0), (817, 0.0), (912, 0.0)):
            l_light.data.energy = en_l
            l_light.data.keyframe_insert("energy", frame=fk_l)
    l_mat = renji.get("lantern_body_mat")
    if l_mat and l_mat.use_nodes:
        emit_nd = next((nd for nd in l_mat.node_tree.nodes if nd.type == "EMISSION"), None)
        if emit_nd and "Strength" in emit_nd.inputs:
            for fk_m, st_m in ((781, 1.25), (811, 1.25), (812, 2.5), (813, 1.35), (814, 2.2), (815, 1.45), (817, 1.25), (912, 1.25)):
                emit_nd.inputs["Strength"].default_value = st_m
                emit_nd.inputs["Strength"].keyframe_insert("default_value", frame=fk_m)

    set_fcurves_interp(root, "BEZIER")
    set_fcurves_interp(lan_hinge, "BEZIER")
    cb.set_armature_bezier_fcurves(arm_r)
    # Keep CONSTANT at f781..803 on IK_Hand.L/.R while CHILD_OF == 1.0, and BEZIER from f804+
    if arm_r.animation_data and arm_r.animation_data.action:
        for fc in arm_r.animation_data.action.fcurves:
            if "IK_Hand" in fc.data_path and "location" in fc.data_path:
                for kp in fc.keyframe_points:
                    if kp.co[0] < 804:
                        kp.interpolation = "CONSTANT"
    # Keep BEZIER only from f804+ on lan_root so f781..803 stays exact CONSTANT local_carry!
    if lan_root.animation_data and lan_root.animation_data.action:
        for fc in lan_root.animation_data.action.fcurves:
            if "constraints" not in fc.data_path:
                for kp in fc.keyframe_points:
                    if kp.co[0] >= 804:
                        kp.interpolation = "BEZIER"
                        kp.handle_left_type = "AUTO_CLAMPED"
                        kp.handle_right_type = "AUTO_CLAMPED"
                    else:
                        kp.interpolation = "CONSTANT"

    # Evaluate EXACT world impact centroid (impact_x, impact_y, impact_z) from Chochin_Body at f_impact1 (f812)
    scene.frame_set(f_impact1)
    bpy.context.view_layer.update()
    dg_imp = bpy.context.evaluated_depsgraph_get()
    cb_imp = bpy.data.objects.get("renji_Chochin_Body")
    if cb_imp:
        ecb_imp = cb_imp.evaluated_get(dg_imp)
        v_pts = [ecb_imp.matrix_world @ v.co for v in ecb_imp.data.vertices]
        c_imp = sum(v_pts, Vector((0.0, 0.0, 0.0))) / max(1, len(v_pts))
        impact_x, impact_y = float(c_imp.x), float(c_imp.y)
    else:
        ew_imp = lan_root.evaluated_get(dg_imp).matrix_world.translation
        impact_x, impact_y = float(ew_imp.x), float(ew_imp.y)
    impact_z = float(terrain_z(impact_y))
    scene["sh07_impact_pos"] = [impact_x, impact_y, impact_z]

    # Shared 2-layer water splash shader (Glossy + Translucent + warm Fresnel Rim Emission + animatable Water_Alpha)
    def _make_water_splash_mat(mat_name, rim_hex="#FFEAD0", rim_str=0.50, core_str=0.08):
        mat = bpy.data.materials.new(mat_name)
        mat.use_nodes = True
        nd, lk = mat.node_tree.nodes, mat.node_tree.links
        nd.clear()
        out = nd.new("ShaderNodeOutputMaterial")
        pbsdf = nd.new("ShaderNodeBsdfPrincipled")
        pbsdf.inputs["Base Color"].default_value = (*ec.hex_to_linear("#CFE8FF"), 1.0)
        pbsdf.inputs["Roughness"].default_value = 0.03
        pbsdf.inputs["IOR"].default_value = 1.333
        if "Transmission Weight" in pbsdf.inputs:
            pbsdf.inputs["Transmission Weight"].default_value = 0.88
        if "Specular IOR Level" in pbsdf.inputs:
            pbsdf.inputs["Specular IOR Level"].default_value = 0.90

        lw = nd.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.22
        mr = nd.new("ShaderNodeMapRange")
        mr.clamp = True
        mr.inputs["From Min"].default_value = 0.0
        mr.inputs["From Max"].default_value = 1.0
        mr.inputs["To Min"].default_value = float(core_str)
        mr.inputs["To Max"].default_value = float(rim_str)
        em = nd.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (*ec.hex_to_linear(rim_hex), 1.0)
        lk.new(lw.outputs["Fresnel"], mr.inputs["Value"])
        lk.new(mr.outputs["Result"], em.inputs["Strength"])

        add_sh = nd.new("ShaderNodeAddShader")
        lk.new(pbsdf.outputs["BSDF"], add_sh.inputs[0])
        lk.new(em.outputs["Emission"], add_sh.inputs[1])

        transp = nd.new("ShaderNodeBsdfTransparent")
        val = nd.new("ShaderNodeValue")
        val.name = "Water_Alpha"
        val.outputs[0].default_value = 1.0
        mix_sh = nd.new("ShaderNodeMixShader")
        lk.new(val.outputs[0], mix_sh.inputs["Fac"])
        lk.new(transp.outputs["BSDF"], mix_sh.inputs[1])
        lk.new(add_sh.outputs["Shader"], mix_sh.inputs[2])
        lk.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
        return mat, val

    def _kf_water_alpha(mat, val_node, frame, alpha_val):
        val_node.outputs[0].default_value = float(alpha_val)
        val_node.outputs[0].keyframe_insert("default_value", frame=frame)

    col_dyn = bpy.data.collections.get("Col_Env_Dynamic_Animated") or env_col

    # LAYER 1A: 3D Stylized Splash Crown (12 curved outward peaks, translucent glass/water + warm lantern rim)
    crown_mat, crown_alpha = _make_water_splash_mat("Mat_SH07_SplashCrown", rim_hex="#FFE2B8", rim_str=0.52, core_str=0.06)
    bm_cr = bmesh.new()
    nu_cr, nv_cr = 60, 7
    rings_cr = []
    for j in range(nv_cr):
        v = j / float(nv_cr - 1)
        row = []
        for i in range(nu_cr):
            ang = (i / float(nu_cr)) * 2.0 * math.pi
            peak_env = 0.38 + 0.62 * max(0.0, math.cos(12.0 * ang + 0.35 * math.sin(3.0 * ang))) ** 1.6
            r_cur = 0.095 + 0.130 * (v ** 1.15) * (0.72 + 0.42 * peak_env) + 0.032 * (v ** 2.4)
            z_cur = 0.005 + (0.125 + 0.135 * peak_env) * (math.sin(v * math.pi * 0.56))
            row.append(bm_cr.verts.new((r_cur * math.cos(ang), r_cur * math.sin(ang), z_cur)))
        rings_cr.append(row)
    for j in range(nv_cr - 1):
        for i in range(nu_cr):
            inext = (i + 1) % nu_cr
            bm_cr.faces.new((rings_cr[j][i], rings_cr[j][inext], rings_cr[j + 1][inext], rings_cr[j + 1][i]))
    bmesh.ops.recalc_face_normals(bm_cr, faces=bm_cr.faces)
    m_cr = bpy.data.meshes.new("SH07_Splash_Crown_M")
    bm_cr.to_mesh(m_cr); bm_cr.free()
    crown_obj = bpy.data.objects.new("SH07_Splash_Crown", m_cr)
    crown_obj.location = (impact_x, impact_y, impact_z)
    crown_obj.data.materials.append(crown_mat)
    crown_obj.visible_shadow = False
    s_cr = crown_obj.modifiers.new("Solid", "SOLIDIFY")
    s_cr.thickness = 0.004; s_cr.offset = 0.0
    bpy.context.collection.objects.link(crown_obj)
    cb.set_smooth(crown_obj)
    ec.move_to_col(crown_obj, col_dyn)
    for fk_c, sc_c, alp_c, hide_c in (
        (781, (0.15, 0.15, 0.10), 0.0, True),
        (f_impact1 - 1, (0.15, 0.15, 0.10), 0.0, True),
        (f_impact1, (0.22, 0.22, 0.30), 0.72, False),
        (f_impact1 + 3, (1.10, 1.10, 1.14), 0.76, False),
        (f_impact1 + 5, (1.35, 1.35, 1.18), 0.68, False),
        (f_impact1 + 9, (1.50, 1.50, 0.42), 0.32, False),
        (f_impact1 + 12, (1.62, 1.62, 0.06), 0.0, True),
        (912, (1.62, 1.62, 0.06), 0.0, True),
    ):
        crown_obj.scale = sc_c
        crown_obj.hide_viewport = hide_c
        crown_obj.hide_render = hide_c
        crown_obj.keyframe_insert("scale", frame=fk_c)
        crown_obj.keyframe_insert("hide_viewport", frame=fk_c)
        crown_obj.keyframe_insert("hide_render", frame=fk_c)
        _kf_water_alpha(crown_mat, crown_alpha, fk_c, alp_c)
    set_fcurves_interp(crown_obj, "BEZIER")
    set_fcurves_interp(crown_mat.node_tree, "BEZIER")

    # LAYER 1B: 18 Parabolic Elongated Icosphere Water Droplets orbiting impact point (f812..826)
    drop_mat, drop_alpha = _make_water_splash_mat("Mat_SH07_SplashDrop", rim_hex="#FFE8C6", rim_str=0.68, core_str=0.14)
    _kf_water_alpha(drop_mat, drop_alpha, 781, 1.0)
    for d_i in range(18):
        ang_d = (d_i / 18.0) * 2.0 * math.pi + 0.17 * (d_i % 3)
        r0_d = 0.09 + 0.04 * ((d_i % 4) / 3.0)
        vh_d = 0.72 + 0.72 * ((d_i * 7 % 11) / 10.0)
        vz_d = 1.60 + 0.95 * ((d_i * 5 % 9) / 8.0)
        rad_s = 0.012 + 0.006 * ((d_i % 3) / 2.0)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=rad_s, location=(impact_x, impact_y, impact_z + 0.03))
        dr = bpy.context.active_object
        dr.name = f"SH07_Splash_Drop_{d_i:02d}"
        dr.scale = (0.60, 0.60, 2.0)
        dr.data.materials.append(drop_mat)
        dr.visible_shadow = False
        cb.set_smooth(dr)
        ec.move_to_col(dr, col_dyn)
        vx, vy = math.cos(ang_d) * vh_d, math.sin(ang_d) * vh_d
        x0_d, y0_d, z0_d = impact_x + math.cos(ang_d) * r0_d, impact_y + math.sin(ang_d) * r0_d, impact_z + 0.03
        for fk_h in (781, f_impact1 - 1):
            dr.location = (x0_d, y0_d, z0_d)
            dr.hide_viewport = True; dr.hide_render = True
            dr.keyframe_insert("location", frame=fk_h)
            dr.keyframe_insert("hide_viewport", frame=fk_h)
            dr.keyframe_insert("hide_render", frame=fk_h)
        hit_floor = False
        for df in range(0, 16):
            fd = f_impact1 + df
            td = df / 24.0
            xd = x0_d + vx * td
            yd = y0_d + vy * td
            zd = z0_d + vz_d * td - 0.5 * g * (td * td)
            vz_cur = vz_d - g * td
            vel_v = Vector((vx, vy, vz_cur))
            if zd <= impact_z + 0.005 and df > 1:
                dr.location = (xd, yd, impact_z + 0.002)
                dr.hide_viewport = True; dr.hide_render = True
                dr.keyframe_insert("location", frame=fd)
                dr.keyframe_insert("hide_viewport", frame=fd)
                dr.keyframe_insert("hide_render", frame=fd)
                hit_floor = True
                break
            dr.location = (xd, yd, zd)
            dr.rotation_euler = vel_v.normalized().to_track_quat("Z", "Y").to_euler()
            dr.hide_viewport = False; dr.hide_render = False
            dr.keyframe_insert("location", frame=fd)
            dr.keyframe_insert("rotation_euler", frame=fd)
            dr.keyframe_insert("hide_viewport", frame=fd)
            dr.keyframe_insert("hide_render", frame=fd)
        if not hit_floor:
            dr.hide_viewport = True; dr.hide_render = True
            dr.keyframe_insert("hide_viewport", frame=f_impact1 + 15)
            dr.keyframe_insert("hide_render", frame=f_impact1 + 15)
        set_fcurves_interp(dr, "BEZIER")

    # LAYER 2: 3 Concentric Bright-Rim Water Ripples (staggered f812, f816, f820; radius 0.15m -> 1.10m, BEZIER EASE_OUT)
    for r_i in range(3):
        rip_mat, rip_alpha = _make_water_splash_mat(f"Mat_SH07_Ripple_{r_i}", rim_hex="#FFF2DC", rim_str=0.95, core_str=0.55)
        bpy.ops.mesh.primitive_torus_add(
            major_segments=48, minor_segments=10, major_radius=1.0, minor_radius=0.011,
            location=(impact_x, impact_y, impact_z + 0.004),
        )
        ring = bpy.context.active_object
        ring.name = f"SH07_ImpactRipple_{r_i}"
        ring.data.materials.append(rip_mat)
        ring.visible_shadow = False
        cb.set_smooth(ring)
        ec.move_to_col(ring, col_dyn)
        f0_r = f_impact1 + r_i * 4
        for fk_r, sc_xy, sc_z, alp_r, hide_r in (
            (781, 0.15, 0.22, 0.0, True),
            (f0_r - 1, 0.15, 0.22, 0.0, True),
            (f0_r, 0.15, 0.22, 0.85, False),
            (f0_r + 10, 0.68, 0.18, 0.45, False),
            (f0_r + 26, 1.10, 0.12, 0.0, True),
            (912, 1.10, 0.12, 0.0, True),
        ):
            ring.scale = (sc_xy, sc_xy, sc_z)
            ring.hide_viewport = hide_r
            ring.hide_render = hide_r
            ring.keyframe_insert("scale", frame=fk_r)
            ring.keyframe_insert("hide_viewport", frame=fk_r)
            ring.keyframe_insert("hide_render", frame=fk_r)
            _kf_water_alpha(rip_mat, rip_alpha, fk_r, alp_r)
        set_fcurves_interp(ring, "BEZIER")
        set_fcurves_interp(rip_mat.node_tree, "BEZIER")

    # Wide low-angle ground camera showing full slip, drop, 83-deg tilted roll, 2-layer splash & Renji
    cam = setup_vertical_camera(scene, "Cam_SH07", lens_mm=36.0, fstop=1.0, use_dof=True)
    keyframe_cam(cam, 781, (0.58, 17.55, 0.38), (-0.98, 14.55, 0.72))
    keyframe_cam(cam, 804, (0.46, 17.38, 0.32), (-1.05, 14.66, 0.62))
    keyframe_cam(cam, 840, (0.34, 17.22, 0.26), (-1.12, 14.76, 0.42))
    keyframe_cam(cam, 912, (0.36, 17.20, 0.28), (-1.10, 14.74, 0.48))
    finalize_cam_curves(cam)
    # Shift focus smoothly halfway between Renji's Head and fallen KyoChochin during 00:34-00:37 (f812..888)
    setup_cam_dof(
        scene, cam, fstop=1.0, target_rig=renji, bone_name="Head",
        blend_target=lan_root, blend_keys=[(781, 0.0), (804, 0.0), (812, 0.55), (888, 0.50), (912, 0.25)],
    )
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

    cam = setup_vertical_camera(scene, "Cam_SH08", lens_mm=72.0, fstop=1.4, use_dof=True)
    keyframe_cam(cam, 913,  (0.24, 14.95, 1.44), (-0.14, 20.6, 1.54))
    keyframe_cam(cam, 945,  (0.20, 15.20, 1.43), (-0.08, 20.6, 1.56))
    keyframe_cam(cam, 1008, (0.14, 15.65, 1.42), (0.0,   20.6, 1.60))
    finalize_cam_curves(cam)
    torii_anchor = bpy.data.objects.new("SH08_Torii_Anchor", None)
    torii_anchor.location = (0.0, 20.6, 1.60)
    (bpy.data.collections.get("Col_Rig_And_Lights") or scene.collection).objects.link(torii_anchor)
    setup_cam_dof(scene, cam, fstop=1.4, target_rig=renji, bone_name="Head", blend_target=torii_anchor, blend_keys=[(913, 0.0), (945, 0.25), (1008, 0.85)])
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

    cam = setup_vertical_camera(scene, "Cam_SH09", lens_mm=32.0, fstop=1.0, use_dof=True)
    for f in (1009, 1050, 1090, 1128):
        _, ry, _ = path_renji(f)
        keyframe_cam(cam, f, (0.52, ry - 2.65, 1.32), (0.0, ry + 1.80, 1.18))
    finalize_cam_curves(cam)
    setup_cam_dof(scene, cam, fstop=1.0, target_rig=renji, bone_name="Head")
    return scene, True


def build_sh10(vo_lines):
    """SH10 (1129-1272): Fox-clear Camera (00:48) -> Hang Chochin -> Locked Flexible 7-Bone Bell Rope Whip Pull (00:51) -> Pendulum Bell & Shide."""
    scene, env_col, cols = open_env_for_shot("SH10", with_characters=True)
    scene.frame_start, scene.frame_end = 1129, 1272

    renji = cb.build_character(
        "renji",
        override={"pose": "lantern_cradle", "expr": "reverent_calm"},
        location=(0.0, 22.08, terrain_z(22.08)),
        rot_z=math.pi,
        collections=cols,
        single_layer_3d=False,
    )
    cb.apply_natural_face_anim(renji, frame_start=1129, frame_end=1272, talking=False)

    root = renji["root"]
    arm_r = renji["armature"]
    pb_r = arm_r.pose.bones
    lan_root = renji["chochin_root"]
    con_chest = renji["chochin_chest_con"]
    grip_cons = renji["grip_cons"]
    rope_grip = bpy.data.objects.get("Shrine_Rope_Grip")
    rope_arm = bpy.data.objects.get("Arm_Shrine_BellRope")
    bell_piv = bpy.data.objects.get("Shrine_Bell_Pivot")

    # 1. Step toward shrine hook (f1129..1178), then stand cleanly 0.34m behind pulled bell rope (0.16, 22.18 -> grip 0.28, 22.52)
    for f, x_r, y_r, yaw in (
        (1129, 0.00, 22.08, math.pi),
        (1152, -0.06, 22.12, math.radians(174.0)),
        (1178, 0.06, 22.16, math.radians(176.0)),
        (1196, 0.16, 22.18, math.radians(178.0)),
        (1272, 0.16, 22.18, math.radians(178.0)),
    ):
        root.location = Vector((x_r, y_r, terrain_z(y_r)))
        root.rotation_euler = (0.0, 0.0, yaw)
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)
    set_fcurves_interp(root, "BEZIER")

    # Lift lantern cleanly from chest (Follow_Chest off at 1136) onto left shrine hook (-0.28, 22.68, 1.32)
    local_carry_10 = lan_root.location.copy()
    lan_root.location = local_carry_10
    lan_root.rotation_euler = (0.0, 0.0, 0.0)
    lan_root.keyframe_insert("location", frame=1129)
    lan_root.keyframe_insert("rotation_euler", frame=1129)
    lan_root.keyframe_insert("location", frame=1135)
    lan_root.keyframe_insert("rotation_euler", frame=1135)

    scene.frame_set(1135)
    bpy.context.view_layer.update()
    p_l0 = lan_root.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.copy()

    con_chest.influence = 1.0
    con_chest.keyframe_insert("influence", frame=1129)
    con_chest.keyframe_insert("influence", frame=1135)
    con_chest.influence = 0.0
    con_chest.keyframe_insert("influence", frame=1136)
    con_chest.keyframe_insert("influence", frame=1272)

    lan_root.location = p_l0
    lan_root.rotation_euler = (0.0, 0.0, math.pi)
    lan_root.keyframe_insert("location", frame=1136)
    lan_root.keyframe_insert("rotation_euler", frame=1136)
    lan_root.location = Vector((-0.28, 22.68, 1.32))
    lan_root.keyframe_insert("location", frame=1170)
    lan_root.keyframe_insert("location", frame=1272)
    if lan_root.animation_data and lan_root.animation_data.action:
        for fc in lan_root.animation_data.action.fcurves:
            if "constraints" not in fc.data_path:
                for kp in fc.keyframe_points:
                    kp.interpolation = "CONSTANT" if kp.co[0] < 1136 else "BEZIER"

    for s in ("L", "R"):
        c_gc = grip_cons[s]
        c_gc.influence = 1.0
        c_gc.keyframe_insert("influence", frame=1129)
        c_gc.keyframe_insert("influence", frame=1170)
        c_gc.influence = 0.0
        c_gc.keyframe_insert("influence", frame=1171)
        c_gc.keyframe_insert("influence", frame=1272)
        pb_r[f"IK_Hand.{s}"].location = (0.0, 0.0, 0.0)
        pb_r[f"IK_Hand.{s}"].keyframe_insert("location", frame=1129)
        pb_r[f"IK_Hand.{s}"].keyframe_insert("location", frame=1170)

    # Snapshot exact world hand positions right before releasing lantern at f1170 -> apply to f1171!
    scene.frame_set(1170)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    gL_hook = renji["grip_L"].evaluated_get(dg).matrix_world.translation.copy()
    gR_hook = renji["grip_R"].evaluated_get(dg).matrix_world.translation.copy()
    scene.frame_set(1171)
    bpy.context.view_layer.update()
    cb.set_pose_bone_world_pos(arm_r, "IK_Hand.L", gL_hook)
    cb.set_pose_bone_world_pos(arm_r, "IK_Hand.R", gR_hook)
    pb_r["IK_Hand.L"].keyframe_insert("location", frame=1171)
    pb_r["IK_Hand.R"].keyframe_insert("location", frame=1171)

    # 2. Strict Contact Lock of BOTH IK_Hand.L & IK_Hand.R to stacked Shrine_Rope_Grip_L / _R across f1206..1236 (including 00:51 = f1224!)
    if rope_grip:
        col_dyn = bpy.data.collections.get("Col_Env_Dynamic_Animated") or env_col
        grip_rope_L = bpy.data.objects.new("Shrine_Rope_Grip_L", None)
        grip_rope_L.location = (0.0, 0.0, 0.036)
        grip_rope_L.parent = rope_grip
        col_dyn.objects.link(grip_rope_L)

        grip_rope_R = bpy.data.objects.new("Shrine_Rope_Grip_R", None)
        grip_rope_R.location = (0.0, 0.0, -0.036)
        grip_rope_R.parent = rope_grip
        col_dyn.objects.link(grip_rope_R)

        # Animate Shrine_Rope_Grip: stationary -> 4f Anticipation (f1215..1219) -> 5f Curved Whip Pull (peaking f1224 = 00:51) -> release return
        grip_beats = [
            (1129, (0.28, 22.68, 1.12)),
            (1214, (0.28, 22.68, 1.12)),
            (1219, (0.28, 22.64, 1.14)),   # 4f Anticipation tension
            (1221, (0.28, 22.54, 0.99)),   # Whip arc backward-downward (36 cm in front of Renji)
            (1224, (0.28, 22.52, 1.04)),   # 00:51 Peak whip pull (C/S wave on 7-bone rope, clear of torso/chin)
            (1228, (0.28, 22.60, 1.13)),   # Snap forward-upward
            (1236, (0.28, 22.68, 1.12)),
            (1248, (0.28, 22.71, 1.12)),
            (1272, (0.28, 22.68, 1.12)),
        ]
        for fk_g, gpos in grip_beats:
            rope_grip.location = Vector(gpos)
            rope_grip.keyframe_insert("location", frame=fk_g)
        set_fcurves_interp(rope_grip, "BEZIER")

        rope_cons = cb.bind_ik_hands_to_world_target(renji, grip_rope_L, grip_rope_R, con_name="Rope_Grip", fade_in=(1198, 1206))
        for s in ("L", "R"):
            rope_cons[s].influence = 0.0
            rope_cons[s].keyframe_insert("influence", frame=1129)
            rope_cons[s].keyframe_insert("influence", frame=1198)
            rope_cons[s].influence = 1.0
            rope_cons[s].keyframe_insert("influence", frame=1206)
            rope_cons[s].keyframe_insert("influence", frame=1236)
            rope_cons[s].influence = 0.0
            rope_cons[s].keyframe_insert("influence", frame=1240)
            rope_cons[s].keyframe_insert("influence", frame=1272)
            pb_r[f"IK_Hand.{s}"].location = (0.0, 0.0, 0.0)
            pb_r[f"IK_Hand.{s}"].keyframe_insert("location", frame=1206)
            pb_r[f"IK_Hand.{s}"].keyframe_insert("location", frame=1236)

        # Snapshot hand release coordinates at f1236 -> apply to f1237 for seamless clap transition!
        scene.frame_set(1236)
        bpy.context.view_layer.update()
        dg2 = bpy.context.evaluated_depsgraph_get()
        gL_r = grip_rope_L.evaluated_get(dg2).matrix_world.translation.copy()
        gR_r = grip_rope_R.evaluated_get(dg2).matrix_world.translation.copy()
        scene.frame_set(1237)
        bpy.context.view_layer.update()
        cb.set_pose_bone_world_pos(arm_r, "IK_Hand.L", gL_r)
        cb.set_pose_bone_world_pos(arm_r, "IK_Hand.R", gR_r)
        pb_r["IK_Hand.L"].keyframe_insert("location", frame=1237)
        pb_r["IK_Hand.R"].keyframe_insert("location", frame=1237)

        # 2-3 frame whip tail inertia on lower Rope_5..Rope_7 (S-curve follow-through)
        if rope_arm:
            for r_bn, delay, amp_s in (("Rope_5", 1, 0.28), ("Rope_6", 2, 0.42), ("Rope_7", 3, 0.55)):
                if r_bn in rope_arm.pose.bones:
                    r_pb = rope_arm.pose.bones[r_bn]
                    for fk_r, ang_r in ((1214, 0.0), (1219 + delay, -0.4 * amp_s), (1224 + delay, 1.0 * amp_s), (1231 + delay, -0.5 * amp_s), (1242 + delay, 0.15 * amp_s), (1260, 0.0)):
                        r_pb.rotation_euler = (ang_r, 0.0, 0.0)
                        r_pb.keyframe_insert("rotation_euler", frame=fk_r)
            cb.set_armature_bezier_fcurves(rope_arm)

    # 3. Torso anticipation, pull lean, bow & 2x sharp prayer claps (f1242..1272)
    torso_beats = [
        (1129, 0.00, 0.00,  0.00),
        (1170, 0.00, 0.12, -0.04),
        (1215, 0.00, -0.06, 0.04),
        (1219, -0.03, -0.14, 0.06),   # 4f Anticipation lean back
        (1224, -0.02,  0.10, -0.04),  # Whip pull follow-through
        (1242, 0.00,  0.04, 0.00),
        (1254, -0.02, 0.42, -0.12),   # Deep reverent bow
        (1272, 0.00,  0.06, 0.00),
    ]
    for fk_t, pz, ch_rx, h_rx in torso_beats:
        pb_r["Pelvis"].location = (0.0, pz, 0.0)
        pb_r["Pelvis"].keyframe_insert("location", frame=fk_t)
        pb_r["Spine_1"].rotation_euler = (ch_rx * 0.45, 0.0, 0.0)
        pb_r["Spine_2"].rotation_euler = (ch_rx * 0.55, 0.0, 0.0)
        pb_r["Chest"].rotation_euler = (ch_rx, 0.0, 0.0)
        for bn in ("Spine_1", "Spine_2", "Chest"):
            pb_r[bn].keyframe_insert("rotation_euler", frame=fk_t)
        pb_r["Head"].rotation_euler = (h_rx, 0.0, 0.0)
        pb_r["Head"].keyframe_insert("rotation_euler", frame=min(1272, fk_t + 2))

    # Hand poses outside active CHILD_OF locks (prayer claps f1240..1272)
    for fk_h, l_off, r_off in (
        (1240, (-0.08, -0.14, 0.25), (0.08, -0.14, 0.25)),
        (1246, ( 0.06, -0.18, 0.30), (-0.06, -0.18, 0.30)), # Clap 1
        (1251, (-0.08, -0.16, 0.28), (0.08, -0.16, 0.28)),
        (1256, ( 0.06, -0.18, 0.30), (-0.06, -0.18, 0.30)), # Clap 2
    ):
        pb_r["IK_Hand.L"].location = l_off
        pb_r["IK_Hand.R"].location = r_off
        pb_r["IK_Hand.L"].keyframe_insert("location", frame=fk_h)
        pb_r["IK_Hand.R"].keyframe_insert("location", frame=fk_h)

    # 4. Damped Pendulum on Shrine_Bell_Pivot (theta(t) = A * exp(-zeta*t) * sin(omega*t), A = 22 deg) + 2f delayed Shide flutter
    if bell_piv:
        amp_rad = math.radians(22.0)
        zeta, omega = 2.4, 14.5
        for f_b in range(1222, 1273, 2):
            t_b = max(0.0, (f_b - 1222) / 24.0)
            theta = amp_rad * math.exp(-zeta * t_b) * math.sin(omega * t_b)
            bell_piv.rotation_euler = (theta, 0.0, 0.0)
            bell_piv.keyframe_insert("rotation_euler", frame=f_b)
        set_fcurves_interp(bell_piv, "BEZIER")

    for sh_i in range(4):
        sh_o = bpy.data.objects.get(f"Shrine_Shide_{sh_i}")
        if sh_o:
            f0_s = 1224 + 2 + sh_i  # 2+ frames after bell whip
            for f_s in range(f0_s, 1273, 3):
                t_s = max(0.0, (f_s - f0_s) / 24.0)
                ang_s = math.radians(16.0) * math.exp(-1.8 * t_s) * math.sin(11.0 * t_s + sh_i * 0.6)
                sh_o.rotation_euler = (ang_s * 0.6, ang_s, 0.0)
                sh_o.keyframe_insert("rotation_euler", frame=f_s)
            set_fcurves_interp(sh_o, "BEZIER")

    cb.set_armature_bezier_fcurves(arm_r)

    # Fox & StoneToro-clear Orbital Camera (>= 0.30m clear of ALL courtyard obstacles, dramatic f/1.2 DOF on Head/Rope)
    cam = setup_vertical_camera(scene, "Cam_SH10", lens_mm=30.0, fstop=1.2, use_dof=True)
    keyframe_cam(cam, 1129, (0.48, 20.82, 1.28), (0.04, 22.45, 1.16), lens=32.0)  # >= 0.45m clear of Torii_R pillars!
    keyframe_cam(cam, 1152, (0.50, 21.32, 1.28), (0.14, 22.52, 1.15), lens=32.0)  # 00:48: >= 0.35m clear of FoxStatue_R & StoneToro_R!
    keyframe_cam(cam, 1185, (0.56, 22.42, 1.26), (0.22, 22.58, 1.18), lens=30.0)  # >= 0.35m clear inside courtyard!
    keyframe_cam(cam, 1224, (1.28, 23.02, 1.24), (0.18, 22.42, 1.14), lens=28.0)  # 00:51: full side profile of Renji + curved rope + brass bell + Shide!
    keyframe_cam(cam, 1272, (1.18, 23.22, 1.22), (0.12, 22.30, 1.14), lens=30.0)
    finalize_cam_curves(cam)
    setup_cam_dof(
        scene, cam, fstop=1.2, target_rig=renji, bone_name="Head",
        blend_target=rope_grip, blend_keys=[(1129, 0.0), (1198, 0.0), (1214, 0.35), (1236, 0.35), (1250, 0.0)],
    )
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
    arm_r = renji["armature"]
    pb_r = arm_r.pose.bones
    gz_r = terrain_z(21.85)

    # Renji turn to face spirits & camera by f1340 -> 4f Anticipation Squat (f1358-1362) -> Joyful Jump Peak at 00:57 (f1368) -> Settle + 3f follow-through!
    jump_beats = [
        # f,     dz,     yaw,                   pz,      squash_z, ch_rx,   h_lag_f, h_rx,  arm_up, foot_tuck
        (1273, 0.00, math.pi,                 0.00,   1.00,     0.02,   1273,    0.00,  0.00,   0.00),
        (1306, 0.00, math.radians(95.0),      0.00,   1.00,     0.02,   1306,    0.00,  0.00,   0.00),
        (1340, 0.00, math.radians(22.0),      0.00,   1.00,     0.02,   1340,   -0.04,  0.00,   0.00),
        (1357, 0.00, math.radians(18.0),      0.00,   1.00,     0.02,   1357,   -0.02,  0.00,   0.00),
        (1359, 0.00, math.radians(18.0),     -0.09,   0.95,     0.14,   1360,    0.04, -0.06,   0.00),  # 4f Anticipation squat
        (1361, 0.00, math.radians(18.0),     -0.125,  0.92,     0.20,   1362,    0.08, -0.10,   0.00),  # Anticipation trough
        (1368, 0.34, math.radians(14.0),      0.04,   1.05,    -0.10,   1371,   -0.14,  1.00,   0.04),  # 00:57 (f1368) JUMP APEX facing front, chin UP, arms raised!
        (1374, 0.00, math.radians(10.0),     -0.08,   0.94,     0.14,   1377,    0.06,  0.22,   0.00),  # Landing impact & settle
        (1380, 0.00, math.radians(8.0),       0.00,   1.00,     0.02,   1383,   -0.02,  0.04,   0.00),  # Head & hands stop 3f later
        (1440, 0.00, math.radians(4.0),       0.00,   1.00,     0.02,   1440,    0.00,  0.00,   0.00),
    ]
    for f, dz, rz, pz, sqz, ch_rx, h_f, h_rx, arm_up, ft_tuck in jump_beats:
        r_root.location = Vector((0.0, 21.85, gz_r + dz))
        r_root.rotation_euler = (0.0, 0.0, rz)
        r_root.keyframe_insert("location", frame=f)
        r_root.keyframe_insert("rotation_euler", frame=f)
        pb_r["Pelvis"].location = (0.0, pz, 0.0)
        sq_xy = 1.0 / math.sqrt(max(0.85, sqz))
        pb_r["Spine_1"].scale = (sq_xy, sqz, sq_xy)
        pb_r["Spine_2"].scale = (sq_xy, sqz, sq_xy)
        pb_r["Pelvis"].keyframe_insert("location", frame=f)
        pb_r["Spine_1"].keyframe_insert("scale", frame=f)
        pb_r["Spine_2"].keyframe_insert("scale", frame=f)
        pb_r["Spine_1"].rotation_euler = (ch_rx * 0.45, 0.0, 0.0)
        pb_r["Spine_2"].rotation_euler = (ch_rx * 0.55, 0.0, 0.0)
        pb_r["Chest"].rotation_euler = (ch_rx, 0.0, 0.0)
        for bn in ("Spine_1", "Spine_2", "Chest"):
            pb_r[bn].keyframe_insert("rotation_euler", frame=f)
        # Head & Hand follow-through stop 2-3 frames later than Chest (local IK_Hand: +X_L outward, +Y forward, +Z up)
        pb_r["Head"].rotation_euler = (h_rx, 0.0, 0.0)
        pb_r["Head"].keyframe_insert("rotation_euler", frame=h_f)
        pb_r["IK_Hand.L"].location = ( 0.14 * arm_up, 0.14 * arm_up, 0.85 * arm_up)
        pb_r["IK_Hand.R"].location = (-0.14 * arm_up, 0.14 * arm_up, 0.85 * arm_up)
        pb_r["IK_Hand.L"].keyframe_insert("location", frame=h_f)
        pb_r["IK_Hand.R"].keyframe_insert("location", frame=h_f)
        # Clean uncrossed stance/tuck (local IK_Foot: -X = world +X)
        pb_r["IK_Foot.L"].location = ( 0.03 * (1.0 if ft_tuck > 0 else 0.0), 0.0, ft_tuck)
        pb_r["IK_Foot.R"].location = (-0.03 * (1.0 if ft_tuck > 0 else 0.0), 0.0, ft_tuck)
        pb_r["IK_Foot.L"].keyframe_insert("location", frame=f)
        pb_r["IK_Foot.R"].keyframe_insert("location", frame=f)
    set_fcurves_interp(r_root, "BEZIER")
    cb.set_armature_bezier_fcurves(arm_r)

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
        kr, ka = k_rig["root"], k_rig["armature"]
        kpb = ka.pose.bones
        base_loc = kr.location.copy()
        # Synchronized bow at f1321 (2f before VO f1323), graceful float ascent (strictly dz >= 0.0)
        for f, dz, bow in (
            (1273, 0.00, 0.0),
            (1292, 0.00, 0.0),
            (1321, 0.00, 0.0),
            (1342, 0.00, 0.36),
            (1366, 0.00, 0.04),
            (1440, 0.52 if k_i == 0 else 0.64, 0.0),
        ):
            kr.location = base_loc + Vector((0.0, 0.0, dz))
            kr.keyframe_insert("location", frame=f)
            kpb["Spine_1"].rotation_euler = (bow * 0.45, 0.0, 0.0)
            kpb["Spine_2"].rotation_euler = (bow * 0.55, 0.0, 0.0)
            kpb["Chest"].rotation_euler = (bow, 0.0, 0.0)
            for bn in ("Spine_1", "Spine_2", "Chest"):
                kpb[bn].keyframe_insert("rotation_euler", frame=f)
        set_fcurves_interp(kr, "BEZIER")
        cb.set_armature_bezier_fcurves(ka)

    cam = setup_vertical_camera(scene, "Cam_SH11", lens_mm=32.0, fstop=1.2, use_dof=True)
    keyframe_cam(cam, 1273, (0.10, 17.50, 0.92), (0.0, 22.0, 1.25))
    keyframe_cam(cam, 1330, (0.12, 16.20, 0.72), (0.0, 21.8, 1.22))
    keyframe_cam(cam, 1440, (0.15, 14.60, 0.52), (0.0, 21.5, 1.15))
    finalize_cam_curves(cam)
    mid_torii = bpy.data.objects.new("Mid_Torii_Focus", None)
    mid_torii.location = (0.0, 19.65, 1.35)
    (bpy.data.collections.get("Col_Rig_And_Lights") or scene.collection).objects.link(mid_torii)
    setup_cam_dof(scene, cam, fstop=1.2, target_rig=renji, bone_name="Head", blend_target=mid_torii, blend_keys=[(1273, 0.35), (1440, 0.35)])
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

    cam = setup_vertical_camera(scene, "Cam_SH12", lens_mm=35.0, fstop=1.2, use_dof=True)
    keyframe_cam(cam, 1441, (0.14, 19.95, 1.44), (0.0, 21.65, 1.38), lens=35.0)
    keyframe_cam(cam, 1468, (0.16, 19.80, 1.46), (0.0, 21.65, 1.40), lens=35.0)
    keyframe_cam(cam, 1508, (0.28, 15.20, 5.40), (0.0, 35.00, 6.20), lens=26.0)
    keyframe_cam(cam, 1560, (0.35,  9.50, 9.80), (0.0, 48.00, 9.20), lens=24.0)
    finalize_cam_curves(cam)
    sky_anchor = bpy.data.objects.new("SH12_Sky_Anchor", None)
    sky_anchor.location = (0.0, 35.0, 6.20)
    (bpy.data.collections.get("Col_Rig_And_Lights") or scene.collection).objects.link(sky_anchor)
    setup_cam_dof(scene, cam, fstop=1.2, target_rig=renji, bone_name="Head", blend_target=sky_anchor, blend_keys=[(1441, 0.0), (1468, 0.0), (1560, 0.85)])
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
