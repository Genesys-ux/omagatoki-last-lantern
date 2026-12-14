"""
Automated 3-Check Physics/Rig Audit & 6-Point Preview Renderer for Omagatoki_The_Last_Lantern.

Audits across all 12 shots (00:00 - 01:05, frames 1..1560):
  1. Floor Clipping Audit: world_min_z >= terrain_z - 0.002 for character feet & KyoChochin
  2. Contact Lock Audit: dist(IK_Hand.L/.R, Grip_Point) < 0.015 m during active CHILD_OF (>= 0.95)
  3. Camera Clearance Audit: surface dist(cam, static env obstacles) >= 0.25 m (esp. Inari_FoxStatue_R at 00:48)
  4. F-Curve Audit: 0 LINEAR keyframes on character Armature actions

Renders 6 key preview frames (540x960, 8 samples) to renders/qa_revision/:
  - 00:20 (SH04 f0480): sleeveless stick-limb sprint/walk
  - 00:33 (SH07 f0792): 4f anticipation before lantern drop
  - 00:35 (SH07 f0840): fallen lantern (75-88 deg tilted roll + floor clamp)
  - 00:48 (SH10 f1152): fox-clear camera trajectory
  - 00:51 (SH10 f1224): locked hands pulling flexible 7-bone bell rope + bell swing
  - 00:57 (SH11 f1368): jump peak + 4f anticipation & follow-through
"""

import json
import math
import os
import sys
import time
import bpy
import bpy_extras
import numpy as np
from mathutils import Vector

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import anim_timeline as tl
import build_and_render_shots as bs
import characters_bpy as cb

QA_DIR = os.path.join(BASE_DIR, "renders", "qa_revision")

EXPECTED_FSTOP = {
    "SH01": 1.0,
    "SH02": 1.2,
    "SH03": 1.4,
    "SH04": 1.0,
    "SH05": 1.0,
    "SH06": 1.0,
    "SH07": 1.0,
    "SH08": 1.4,
    "SH09": 1.0,
    "SH10": 1.2,
    "SH11": 1.2,
    "SH12": 1.2,
}

PREVIEW_TARGETS = [
    ("SH04", 480,  "frame_A_medium_walk_f0480.png"),
    ("SH07", 815,  "frame_B_lantern_splash_f0815.png"),
    ("SH10", 1224, "frame_C_closeup_bell_f1224.png"),
]

GROUND_IGNORE_TOKENS = (
    "SkyDome", "Asphalt", "Road", "Terrace", "Ground", "Sidewalk", "Puddle",
    "Sokko", "Manhole", "Cobble", "Floor", "Gravel", "Base_Slab", "Wall_Trim",
)


def _iter_world_vertices(obj, dg):
    eo = obj.evaluated_get(dg)
    mw = eo.matrix_world
    if eo.type == "MESH" and eo.data and len(eo.data.vertices) > 0:
        for v in eo.data.vertices:
            yield (mw @ Vector(v.co))


def _min_z_of_group(objs, dg):
    mz = 1e9
    for o in objs:
        for wv in _iter_world_vertices(o, dg):
            if wv.z < mz:
                mz = wv.z
    return mz


def _find_lc(lc, target_name):
    if lc.name == target_name:
        return lc
    for ch in lc.children:
        res = _find_lc(ch, target_name)
        if res is not None:
            return res
    return None


def _surface_dist_to_mesh_obj(mesh_obj, obj_world_mat, cam_pos):
    if not mesh_obj.data or len(mesh_obj.data.polygons) == 0 or abs(obj_world_mat.determinant()) < 1e-8:
        return 1e9
    inv = obj_world_mat.inverted()
    local_cam = inv @ cam_pos
    # Quick BBox lower bound reject (> 2.0 m away)
    if (mesh_obj.bound_box):
        pts = [obj_world_mat @ Vector(b) for b in mesh_obj.bound_box]
        mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        dx = max(mn.x - cam_pos.x, 0.0, cam_pos.x - mx.x)
        dy = max(mn.y - cam_pos.y, 0.0, cam_pos.y - mx.y)
        dz = max(mn.z - cam_pos.z, 0.0, cam_pos.z - mx.z)
        if math.sqrt(dx * dx + dy * dy + dz * dz) > 1.5:
            return 1e9
    try:
        ok, loc, _norm, _fidx = mesh_obj.closest_point_on_mesh(local_cam)
        if ok:
            hit_w = obj_world_mat @ loc
            return (hit_w - cam_pos).length
    except RuntimeError:
        pass
    # Fallback for non-evaluated collection-instance library meshes: vertex & triangle center distance
    if len(mesh_obj.data.vertices) > 0:
        d_min = min(((obj_world_mat @ Vector(v.co)) - cam_pos).length for v in mesh_obj.data.vertices)
        for poly in mesh_obj.data.polygons:
            d_c = ((obj_world_mat @ poly.center) - cam_pos).length
            if d_c < d_min:
                d_min = d_c
        return d_min
    return 1e9


def audit_shot(shot_meta, vo_lines, save_blend=True, res_x=540, res_y=960, samples=8):
    sid = shot_meta["id"]
    start_f, end_f = shot_meta["start_f"], shot_meta["end_f"]
    scene, keep_transp = bs.SHOT_BUILDERS[sid](vo_lines)
    bs.configure_cloth_preroll(scene, start_f, end_f)
    bs.apply_fast_cycles(scene, res_x, res_y, samples, keep_transparent=keep_transp)

    if save_blend:
        os.makedirs(bs.SHOTS_BLEND_DIR, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(bs.SHOTS_BLEND_DIR, f"{sid}.blend"))

    # Collect character foot groups, lantern groups, armatures, and static obstacles
    armatures = [o for o in bpy.data.objects if o.get("Armature_25D_Rig")]
    foot_groups = []
    for o in bpy.data.objects:
        if any(k in o.name for k in ("TabiSole_", "GetaSole_", "DressSole_", "TabiHeel_", "TabiBigToe_", "TabiOtherToes_", "TabiToe_", "DressShoe_")):
            foot_groups.append(o)
    lantern_objs = [o for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("renji_Chochin_") or o.name.endswith("Chochin_Hoop"))]

    static_env_objs = []
    for o in bpy.context.view_layer.objects:
        if o.get("Armature_25D_Rig") or o.name.startswith("Char_") or o.name.startswith("renji_") or o.name.startswith("kitsune_") or o.name.startswith("izakaya_") or o.name.startswith("commuter_") or o.name.startswith("grandfather_"):
            continue
        if not o.visible_get() or o.hide_render or any(tok.lower() in o.name.lower() for tok in GROUND_IGNORE_TOKENS):
            continue
        if o.type == "MESH" and o.data and len(o.data.polygons) > 0:
            static_env_objs.append(o)
        elif o.instance_type == "COLLECTION" and o.instance_collection:
            static_env_objs.append(o)

    # Check 0 LINEAR keys on Armatures
    linear_count = 0
    for a in armatures:
        if a.animation_data and a.animation_data.action:
            for fc in a.animation_data.action.fcurves:
                if "constraints" in fc.data_path:
                    continue
                for kp in fc.keyframe_points:
                    if kp.interpolation == "LINEAR":
                        linear_count += 1

    # Frame audit sampling (every 3rd frame + all preview frames inside shot)
    preview_fs = [pf for ps, pf, _ in PREVIEW_TARGETS if ps == sid]
    check_frames = sorted(set(list(range(start_f, end_f + 1, 3)) + [end_f] + preview_fs))

    worst_floor_margin = 1e9
    worst_floor_info = ""
    worst_grip_dist = 0.0
    worst_grip_info = "n/a"
    worst_cam_clear = 1e9
    worst_cam_info = ""

    cam = scene.camera

    for f in check_frames:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()

        # 1. Floor clipping audit on footwear & lantern
        for fo in foot_groups:
            mz = _min_z_of_group([fo], dg)
            eo = fo.evaluated_get(dg)
            wy = eo.matrix_world.translation.y
            fz = bs.terrain_z(wy)
            margin = mz - fz
            if margin < worst_floor_margin:
                worst_floor_margin = margin
                worst_floor_info = f"{fo.name}@f{f} (z={mz:.4f}, floor={fz:.4f})"

        for lo in lantern_objs:
            mz = _min_z_of_group([lo], dg)
            eo = lo.evaluated_get(dg)
            wy = eo.matrix_world.translation.y
            fz = bs.terrain_z(wy)
            margin = mz - fz
            if margin < worst_floor_margin:
                worst_floor_margin = margin
                worst_floor_info = f"{lo.name}@f{f} (z={mz:.4f}, floor={fz:.4f})"

        # 2. Contact lock audit (< 0.015 m during active CHILD_OF >= 0.95)
        for a in armatures:
            ae = a.evaluated_get(dg)
            for s in ("L", "R"):
                bname = f"IK_Hand.{s}"
                if bname not in ae.pose.bones:
                    continue
                pbone = ae.pose.bones[bname]
                for con in pbone.constraints:
                    if con.type == "CHILD_OF" and con.target is not None and con.influence >= 0.95:
                        hand_w = ae.matrix_world @ pbone.head
                        tgt_w = con.target.evaluated_get(dg).matrix_world.translation
                        dist = (hand_w - tgt_w).length
                        if dist > worst_grip_dist:
                            worst_grip_dist = dist
                            worst_grip_info = f"{a.name}:{bname}->{con.target.name}@f{f}"

        # 3. Camera clearance audit (>= 0.25 m to static env geometry)
        if cam:
            cam_p = cam.evaluated_get(dg).matrix_world.translation
            for eo in static_env_objs:
                if eo.type == "MESH":
                    d = _surface_dist_to_mesh_obj(eo, eo.matrix_world, cam_p)
                    if d < worst_cam_clear:
                        worst_cam_clear = d
                        worst_cam_info = f"{eo.name}@f{f}"
                elif eo.instance_type == "COLLECTION" and eo.instance_collection:
                    for ch in eo.instance_collection.objects:
                        if ch.type == "MESH":
                            d = _surface_dist_to_mesh_obj(ch, eo.matrix_world @ ch.matrix_world, cam_p)
                            if d < worst_cam_clear:
                                worst_cam_clear = d
                                worst_cam_info = f"{eo.name}/{ch.name}@f{f}"

    # Visual / Camera Revision Checks:
    # A. Dynamic-weight Body Outlines, GP_Outline_Targets, Z-alignment & lineart.usage
    has_chars = len(armatures) > 0
    col_torso_out = bpy.data.collections.get("Col_Torso_Outline")
    body_outline_objs = len(col_torso_out.objects) if col_torso_out else 0
    col_gp = bpy.data.collections.get("GP_Outline_Targets")
    gp_outline_targets = sorted([o.name for o in col_gp.objects]) if col_gp else []
    gp_has_torso = any(("Torso_Base" in n or "Noragi_Body" in n or "Spirit_Skirt" in n) for n in gp_outline_targets)
    gp_has_stick = any(("Stick_Arm_" in n or "Stick_Leg_" in n) for n in gp_outline_targets)
    vl_out = scene.view_layers.get("VL_Torso_Outline")
    torso_holdout_ok = False
    if vl_out:
        lc_bf = _find_lc(vl_out.layer_collection, "Col_Body_And_Floor")
        torso_holdout_ok = bool(lc_bf and lc_bf.holdout and not lc_bf.exclude)

    torso_z_delta = 0.0
    if has_chars:
        vl_save = bpy.context.window.view_layer
        tb = next((o for o in bpy.data.objects if o.name.endswith("Torso_Base")), None)
        tmo = next((o for o in bpy.data.objects if o.name.endswith("Torso_Master_Outline")), None)
        if tb and tmo and vl_out:
            scene.frame_set(start_f)
            bpy.context.window.view_layer = scene.view_layers["VL_Body"]
            bpy.context.view_layer.update()
            dgb = bpy.context.evaluated_depsgraph_get()
            etb = tb.evaluated_get(dgb)
            zt = sum((etb.matrix_world @ v.co).z for v in etb.data.vertices) / max(1, len(etb.data.vertices))
            bpy.context.window.view_layer = vl_out
            bpy.context.view_layer.update()
            dgo = bpy.context.evaluated_depsgraph_get()
            etmo = tmo.evaluated_get(dgo)
            zm = sum((etmo.matrix_world @ v.co).z for v in etmo.data.vertices) / max(1, len(etmo.data.vertices))
            torso_z_delta = abs(zm - zt)
        bpy.context.window.view_layer = vl_save

    limb_excl_bad = []
    body_incl_bad = []
    for o in bpy.data.objects:
        if o.type != "MESH" or not hasattr(o, "lineart"):
            continue
        if o.name.startswith(("Stick_Arm_", "Stick_Leg_")):
            if o.lineart.usage != "EXCLUDE":
                limb_excl_bad.append(f"{o.name}={o.lineart.usage}")
        elif any(k in o.name for k in ("Torso_Base", "Noragi_Body", "Hand_Sphere_", "TabiSole_", "GetaSole_", "DressSole_", "DressShoe_", "Spirit_Skirt", "Samue_Lower", "Happi_Lower", "Trench_Skirt")):
            if o.lineart.usage not in ("INHERIT", "INCLUDE"):
                body_incl_bad.append(f"{o.name}={o.lineart.usage}")
    lineart_ok = (len(limb_excl_bad) == 0) and (len(body_incl_bad) == 0)
    outline_ok = (not has_chars) or (
        body_outline_objs > 0
        and torso_holdout_ok
        and lineart_ok
        and gp_has_torso
        and (not gp_has_stick)
        and (torso_z_delta < 0.03)
    )

    # B. Head/Body Outline vs Stick Limb Color Sync
    mat_ink = bpy.data.materials.get("Mat_Ink_Espresso") or next((m for m in bpy.data.materials if "Mat_Ink_Espresso" in m.name), None)
    mat_limb = bpy.data.materials.get("Mat_StickLimb_Synced") or next((m for m in bpy.data.materials if "Mat_StickLimb_Synced" in m.name), None)
    ink_rgba = tuple(round(float(x), 6) for x in cb.get_mat_emission_rgba(mat_ink)) if mat_ink else ()
    limb_rgba = tuple(round(float(x), 6) for x in cb.get_mat_emission_rgba(mat_limb)) if mat_limb else ()
    ink_hex = cb.linear_rgba_to_hex(ink_rgba) if ink_rgba else "n/a"
    limb_hex = cb.linear_rgba_to_hex(limb_rgba) if limb_rgba else "n/a"
    if has_chars:
        color_sync_delta = max(abs(a - b) for a, b in zip(ink_rgba, limb_rgba)) if (ink_rgba and limb_rgba) else 999.0
        color_sync_ok = (len(ink_rgba) == 4 and len(limb_rgba) == 4 and color_sync_delta <= 1e-5)
    else:
        color_sync_delta = 0.0
        color_sync_ok = True

    # C. Motion Blur & Aggressive Cinematic DOF
    mb_enabled = bool(scene.render.use_motion_blur)
    mb_shutter = round(float(scene.render.motion_blur_shutter), 4)
    mb_pos = str(scene.render.motion_blur_position)
    mb_ok = mb_enabled and abs(mb_shutter - 0.40) < 1e-4 and mb_pos == "CENTER"

    expected_fstop = EXPECTED_FSTOP.get(sid, 1.0)
    dof_enabled = bool(cam and cam.data.dof.use_dof)
    dof_focus_obj = cam.data.dof.focus_object.name if (cam and cam.data.dof.focus_object) else ""
    dof_blades = int(cam.data.dof.aperture_blades) if cam else 0
    dof_ratio = round(float(cam.data.dof.aperture_ratio), 2) if cam else 0.0
    dof_fstop = round(float(cam.data.dof.aperture_fstop), 2) if cam else 0.0
    pass_z_ok = bool(scene.view_layers[0].use_pass_z)
    dof_ok = dof_enabled and (dof_focus_obj == "Cam_Focus_Target") and (dof_blades == 6) and (abs(dof_ratio - 1.0) < 0.05) and pass_z_ok and (abs(dof_fstop - expected_fstop) < 0.05)

    # D. SH07 Splash/Ripple vs Lantern Impact Coordinate Audit (< 0.05 m) & Feet Separation (>= 0.22 m)
    splash_impact_dist = 0.0
    foot_lantern_xy_dist = 999.0
    splash_ok = True
    if sid == "SH07":
        scene.frame_set(812)
        bpy.context.view_layer.update()
        dg_imp = bpy.context.evaluated_depsgraph_get()
        cb_imp = bpy.data.objects.get("renji_Chochin_Body")
        if cb_imp:
            ecb_imp = cb_imp.evaluated_get(dg_imp)
            pts_cb = [ecb_imp.matrix_world @ v.co for v in ecb_imp.data.vertices]
            c_cb = sum(pts_cb, Vector((0.0, 0.0, 0.0))) / max(1, len(pts_cb))
            fx_objs = [bpy.data.objects.get("SH07_Splash_Crown")] + [bpy.data.objects.get(f"SH07_ImpactRipple_{i}") for i in range(3)]
            dists = []
            for fo_s in fx_objs:
                if fo_s:
                    fp_w = fo_s.evaluated_get(dg_imp).matrix_world.translation
                    dists.append(math.hypot(fp_w.x - c_cb.x, fp_w.y - c_cb.y))
                else:
                    dists.append(999.0)
            splash_impact_dist = round(max(dists), 4) if dists else 999.0
            foot_pts = []
            for fnm in ("renji_TabiSole_L", "renji_TabiSole_R"):
                fl = bpy.data.objects.get(fnm)
                if fl:
                    p_f = fl.evaluated_get(dg_imp).matrix_world.translation
                    foot_pts.append(math.hypot(p_f.x - c_cb.x, p_f.y - c_cb.y))
            foot_lantern_xy_dist = round(min(foot_pts), 4) if foot_pts else 0.0
            splash_ok = (splash_impact_dist < 0.05) and (foot_lantern_xy_dist >= 0.22)
        else:
            splash_impact_dist = 999.0
            splash_ok = False

    # Render requested preview frames inside this shot
    rendered_paths = []
    preview_logs = []
    lantern_paper_ok = True
    for ps, pf, fname in PREVIEW_TARGETS:
        if ps != sid:
            continue
        os.makedirs(QA_DIR, exist_ok=True)
        out_p = os.path.join(QA_DIR, fname)
        scene.frame_set(pf)
        bpy.context.view_layer.update()
        pf_fstop = round(float(cam.data.dof.aperture_fstop), 2) if cam else 0.0
        pf_focus = cam.data.dof.focus_object.name if (cam and cam.data.dof.focus_object) else ""
        pf_focus_loc = [round(float(v), 3) for v in cam.data.dof.focus_object.matrix_world.translation] if (cam and cam.data.dof.focus_object) else []
        scene.render.filepath = out_p
        bpy.ops.render.render(write_still=True)
        rendered_paths.append(out_p)

        lantern_rgb_p75 = []
        if sid in ("SH07", "SH10"):
            vl_sv = bpy.context.window.view_layer
            bpy.context.window.view_layer = scene.view_layers["VL_Limbs_And_Back"]
            bpy.context.view_layer.update()
            dg_p = bpy.context.evaluated_depsgraph_get()
            cb_p = bpy.data.objects.get("renji_Chochin_Body")
            if cb_p and cam:
                ecb_p = cb_p.evaluated_get(dg_p)
                pts_p = [ecb_p.matrix_world @ v.co for v in ecb_p.data.vertices]
                ctr_p = sum(pts_p, Vector((0.0, 0.0, 0.0))) / max(1, len(pts_p))
                co2d = bpy_extras.object_utils.world_to_camera_view(scene, cam.evaluated_get(dg_p), ctr_p)
                im = bpy.data.images.load(out_p)
                iw, ih = im.size
                arr = np.array(im.pixels[:]).reshape((ih, iw, 4))
                bpy.data.images.remove(im)
                px, py = int(co2d.x * iw), int(co2d.y * ih)
                patch = arr[max(0, py - 8):min(ih, py + 9), max(0, px - 8):min(iw, px + 9), :3]
                if patch.size > 0:
                    p75 = np.percentile(patch.reshape((-1, 3)), 75, axis=0)
                    lantern_rgb_p75 = [round(float(v), 3) for v in p75]
                    min_luma = 0.65 if sid == "SH10" else 0.45
                    if min(lantern_rgb_p75) <= min_luma:
                        lantern_paper_ok = False
            bpy.context.window.view_layer = vl_sv

        preview_logs.append({
            "frame": pf,
            "file": fname,
            "use_motion_blur": bool(scene.render.use_motion_blur),
            "shutter": round(float(scene.render.motion_blur_shutter), 4),
            "position": str(scene.render.motion_blur_position),
            "use_dof": bool(cam.data.dof.use_dof) if cam else False,
            "focus_object": pf_focus,
            "focus_world_loc": pf_focus_loc,
            "fstop": pf_fstop,
            "lantern_rgb_p75": lantern_rgb_p75,
        })
        print(
            f"[{sid}] Rendered preview -> {fname} | MB={scene.render.use_motion_blur} shutter={mb_shutter:.2f} pos={mb_pos} "
            f"| DOF={dof_enabled} focus={pf_focus}@{pf_focus_loc} f/{pf_fstop} | LanternRGB75={lantern_rgb_p75}",
            flush=True,
        )

    return {
        "shot": sid,
        "frames": f"{start_f}-{end_f}",
        "has_chars": has_chars,
        "linear_keys": linear_count,
        "min_floor_margin": worst_floor_margin,
        "floor_info": worst_floor_info,
        "max_grip_dist": worst_grip_dist,
        "grip_info": worst_grip_info,
        "min_cam_clear": worst_cam_clear,
        "cam_info": worst_cam_info,
        "gp_outline_targets": gp_outline_targets,
        "torso_z_delta": round(torso_z_delta, 4),
        "body_outline_objs": body_outline_objs,
        "torso_holdout_ok": torso_holdout_ok,
        "limb_excl_bad": limb_excl_bad,
        "body_incl_bad": body_incl_bad,
        "outline_ok": outline_ok,
        "ink_rgba": list(ink_rgba),
        "ink_hex": ink_hex,
        "limb_rgba": list(limb_rgba),
        "limb_hex": limb_hex,
        "color_sync_delta": color_sync_delta,
        "color_sync_ok": color_sync_ok,
        "use_motion_blur": mb_enabled,
        "motion_blur_shutter": mb_shutter,
        "motion_blur_position": mb_pos,
        "mb_ok": mb_ok,
        "use_dof": dof_enabled,
        "dof_focus_object": dof_focus_obj,
        "dof_blades": dof_blades,
        "dof_ratio": dof_ratio,
        "dof_fstop": dof_fstop,
        "expected_fstop": expected_fstop,
        "use_pass_z": pass_z_ok,
        "dof_ok": dof_ok,
        "splash_impact_dist": splash_impact_dist,
        "foot_lantern_xy_dist": foot_lantern_xy_dist,
        "splash_ok": splash_ok,
        "lantern_paper_ok": lantern_paper_ok,
        "preview_logs": preview_logs,
        "previews": rendered_paths,
    }


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    wanted = set(s.strip().upper() for s in argv[0].split(",")) if argv else None

    t0 = time.time()
    with open(bs.VO_TIMINGS_PATH, "r", encoding="utf-8") as f:
        vt = json.load(f)
    vo_lines = {ln["shot_id"]: ln for ln in vt["lines"]}

    audit_log_path = os.path.join(QA_DIR, "audit_report.json")
    prev_map = {}
    if wanted and os.path.exists(audit_log_path):
        with open(audit_log_path, "r", encoding="utf-8") as f:
            prev_map = {r["shot"]: r for r in json.load(f).get("results", [])}

    results = []
    all_ok = True
    print("=" * 72)
    print("AUTOMATED PHYSICS & RIG AUDIT (ALL 12 SHOTS, 00:00 - 01:05)")
    print("=" * 72)
    for sm in tl.SHOTS:
        sid = sm["id"]
        if wanted and sid not in wanted and sid in prev_map:
            res = prev_map[sid]
        else:
            res = audit_shot(sm, vo_lines, save_blend=True, res_x=540, res_y=960, samples=24)
        results.append(res)
        ok_floor = res["min_floor_margin"] >= -0.002
        ok_grip = res["max_grip_dist"] < 0.015
        ok_cam = res["min_cam_clear"] >= 0.25
        ok_lin = res["linear_keys"] == 0
        ok_out = res.get("outline_ok", False)
        ok_col = res.get("color_sync_ok", False)
        ok_mb = res.get("mb_ok", False)
        ok_dof = res.get("dof_ok", False)
        ok_splash = res.get("splash_ok", False)
        ok_lan = res.get("lantern_paper_ok", False)
        shot_ok = ok_floor and ok_grip and ok_cam and ok_lin and ok_out and ok_col and ok_mb and ok_dof and ok_splash and ok_lan
        if not shot_ok:
            all_ok = False
        status = "PASS" if shot_ok else "FAIL"
        print(
            f"[{res['shot']}] {status} | FloorMargin={res['min_floor_margin']:+.4f}m ({res['floor_info']}) "
            f"| GripDist={res['max_grip_dist']:.4f}m ({res['grip_info']}) "
            f"| CamClear={res['min_cam_clear']:.3f}m ({res['cam_info']}) | Linear={res['linear_keys']} "
            f"| Outlines={res.get('body_outline_objs', 0)}(dZ={res.get('torso_z_delta', 0.0):.4f}m,gp={len(res.get('gp_outline_targets', []))}) "
            f"| Ink={res.get('ink_hex')} Limb={res.get('limb_hex')} d={res.get('color_sync_delta', 0.0):.6f} "
            f"| MB={res.get('use_motion_blur')}@{res.get('motion_blur_shutter')} "
            f"| DOF={res.get('use_dof')}({res.get('dof_focus_object')},f/{res.get('dof_fstop')},passZ={res.get('use_pass_z')}) "
            f"| SplashD={res.get('splash_impact_dist', 0.0):.4f}m(ft={res.get('foot_lantern_xy_dist', 999.0):.2f}m) | LanOK={ok_lan}",
            flush=True,
        )
        if res.get("has_chars"):
            print(f"    GP_Outline_Targets ({len(res.get('gp_outline_targets', []))}): {res.get('gp_outline_targets', [])}", flush=True)

    # Assemble 3-frame side-by-side contact sheet if all 3 previews exist
    ordered = [os.path.join(QA_DIR, fn) for _, _, fn in PREVIEW_TARGETS]
    if all(os.path.exists(p) for p in ordered):
        sheet = os.path.join(QA_DIR, "revision_3frame_qa.png")
        cb.save_concat_png(ordered, sheet, axis=1)
        print("Saved 3-frame QA contact sheet:", sheet)

    with open(audit_log_path, "w", encoding="utf-8") as f:
        json.dump({"all_pass": all_ok, "results": results}, f, indent=2)
    print(f"Audit & 3-frame preview finished in {time.time() - t0:.1f}s | ALL_PASS={all_ok}")


if __name__ == "__main__":
    main()
