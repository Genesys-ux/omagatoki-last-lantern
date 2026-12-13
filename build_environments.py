"""
Omagatoki: The Last Lantern — Master 3D Environment Builder & Multi-Angle Evaluator
Membangun & menyimpan 2 file .blend siap animasi:
  - blend/env_yokocho_twilight.blend (Babak I & II: SH01-SH10)
  - blend/env_yokocho_climax.blend   (Babak III: SH11-SH12 penyalaan Kitsunebi)

Serta merender 2 lembar grid evaluasi 2x2 (1440x1080) & 2 uji Value Separation grayscale:
  - renders/env_yokocho_twilight_eval.png + renders/value_check_twilight.png
  - renders/env_yokocho_climax_eval.png   + renders/value_check_climax.png

Jalankan:
    blender --background --python build_environments.py -- --samples 18
"""

import argparse
import math
import os
import sys
import bpy

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from env_common import (
    ensure_col,
    move_to_col,
    point_camera_at,
    prepare_cycles_render,
    reset_env_scene,
    save_grayscale_value_check,
    save_grid_2x2,
)
from env_yokocho import audit_anti_clipping, build_env_yokocho
from characters_bpy import build_character, setup_4layer_3d_compositor


def _add_cam(scene, name="Eval_Cam"):
    cd = bpy.data.cameras.new(name)
    cam = bpy.data.objects.new(name, cd)
    col_rig = ensure_col("Col_Rig_And_Lights", scene=scene)
    move_to_col(cam, col_rig)
    scene.camera = cam
    return cam


def _render_panel(scene, cam, cam_loc, target_loc, lens, out_path):
    point_camera_at(cam, cam_loc, target_loc, lens=lens)
    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)
    print("Rendered panel:", out_path)
    return out_path


def run_twilight(blend_dir, render_dir, samples=18, build_only=False):
    scene = reset_env_scene(720, 540)
    info = build_env_yokocho(scene, mode="twilight")
    scene.frame_start = 1
    scene.frame_end = 1560
    for f in range(1, 25):
        scene.frame_set(f)
    audit_anti_clipping(scene)
    tz = info["terrain_z"]
    cam = _add_cam(scene)
    point_camera_at(cam, (0.0, -2.5, 1.55), (0.0, 21.0, 1.8), lens=32.0)

    bpy.ops.file.pack_all()
    bp = os.path.join(blend_dir, "env_yokocho_twilight.blend")
    bpy.ops.wm.save_as_mainfile(filepath=bp, compress=True)
    print("Saved blend:", bp)
    if build_only:
        return

    prepare_cycles_render(scene, samples=samples, keep_transparent=False)
    # Panel 1: SH01 Puddle POV 35mm (low angle reflecting lanterns, cables & twilight sky)
    p1 = _render_panel(scene, cam, (0.15, -0.45, 0.24), (0.0, 12.0, 1.45), 35.0, os.path.join(render_dir, "_tmp_tw_1.png"))
    # Panel 2: SH04-SH07 Corridor & Drainage Corner 28mm (vending, crates, sokkō grate, noren)
    p2 = _render_panel(scene, cam, (0.55, 4.2, 1.35), (-0.45, 15.5, 1.35), 28.0, os.path.join(render_dir, "_tmp_tw_2.png"))
    # Panel 3: SH08-SH09 Inari Torii & Gādo-shita Viaduct Approach 45mm
    p3 = _render_panel(scene, cam, (-0.35, 13.8, 1.42), (0.0, 23.5, 1.75), 45.0, os.path.join(render_dir, "_tmp_tw_3.png"))

    # Panel 4: 4-View-Layer Character Integration (Renji + Izakaya Master + Commuter NPC)
    cols = setup_4layer_3d_compositor(scene, env_collections=[info["root_col"]], composite_env_pass=True)
    build_character("renji", location=(0.0, 6.2, tz(0.0, 6.2)), rot_z=math.radians(14.0), collections=cols, single_layer_3d=False)
    build_character("izakaya_master", location=(-1.18, 8.8, tz(-1.18, 8.8)), rot_z=math.radians(-48.0), collections=cols, single_layer_3d=False)
    build_character("commuter_npc", location=(0.95, 10.6, tz(0.95, 10.6)), rot_z=math.radians(165.0), collections=cols, single_layer_3d=False)
    prepare_cycles_render(scene, samples=samples, keep_transparent=True)
    p4 = _render_panel(scene, cam, (0.35, 1.85, 1.28), (0.0, 7.6, 1.08), 35.0, os.path.join(render_dir, "_tmp_tw_4.png"))

    val_fp = os.path.join(render_dir, "value_check_twilight.png")
    save_grayscale_value_check(p4, val_fp)
    print("Saved value check:", val_fp)

    out_grid = os.path.join(render_dir, "env_yokocho_twilight_eval.png")
    save_grid_2x2(p1, p2, p3, p4, out_grid)
    for tmp in (p1, p2, p3, p4):
        if os.path.exists(tmp):
            os.remove(tmp)
    print("Saved twilight grid:", out_grid)


def run_climax(blend_dir, render_dir, samples=18, build_only=False):
    scene = reset_env_scene(720, 540)
    info = build_env_yokocho(scene, mode="climax")
    scene.frame_start = 1
    scene.frame_end = 1560
    for f in range(1, 25):
        scene.frame_set(f)
    audit_anti_clipping(scene)
    tz = info["terrain_z"]
    cam = _add_cam(scene)
    point_camera_at(cam, (0.0, 16.5, 1.25), (0.0, 23.0, 1.35), lens=32.0)

    bpy.ops.file.pack_all()
    bp = os.path.join(blend_dir, "env_yokocho_climax.blend")
    bpy.ops.wm.save_as_mainfile(filepath=bp, compress=True)
    print("Saved blend:", bp)
    if build_only:
        return

    # Panel 2: SH12 Soaring Crane Ascent past kawara roofs, gādo-shita viaduct + commuter train & Tokyo dusk skyline
    prepare_cycles_render(scene, samples=samples, keep_transparent=False)
    p2 = _render_panel(scene, cam, (0.4, 10.5, 9.2), (0.0, 48.0, 8.8), 24.0, os.path.join(render_dir, "_tmp_cl_2.png"))

    # Panel 4: Hero Inari Shrine Close-up + Lit Lantern + Mossy Fox Statues
    p4 = _render_panel(scene, cam, (0.45, 19.6, 1.35), (0.0, 23.0, 1.18), 40.0, os.path.join(render_dir, "_tmp_cl_4.png"))

    # Panel 1: SH11 Wide Low-Angle Shrine with 4-View-Layer Characters (Renji Lit + Kitsune Leader & Attendant)
    cols = setup_4layer_3d_compositor(scene, env_collections=[info["root_col"]], composite_env_pass=True)
    build_character("renji_lit", location=(0.0, 21.55, tz(0.0, 21.55)), rot_z=math.radians(172.0), collections=cols, single_layer_3d=False)
    build_character("kitsune_leader", location=(-1.05, 19.6, tz(-1.05, 19.6)), rot_z=math.radians(-48.0), collections=cols, single_layer_3d=False)
    build_character("kitsune_attendant", location=(1.05, 19.4, tz(1.05, 19.4)), rot_z=math.radians(48.0), collections=cols, single_layer_3d=False)
    prepare_cycles_render(scene, samples=samples, keep_transparent=True)
    p1 = _render_panel(scene, cam, (0.15, 15.8, 0.72), (0.0, 21.8, 1.18), 32.0, os.path.join(render_dir, "_tmp_cl_1.png"))

    val_fp = os.path.join(render_dir, "value_check_climax.png")
    save_grayscale_value_check(p1, val_fp)
    print("Saved value check:", val_fp)

    out_grid = os.path.join(render_dir, "env_yokocho_climax_eval.png")
    save_grid_2x2(p1, p2, val_fp, p4, out_grid)
    for tmp in (p1, p2, p4):
        if os.path.exists(tmp):
            os.remove(tmp)
    print("Saved climax grid:", out_grid)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Omagatoki: The Last Lantern 3D Environment Builder")
    parser.add_argument("--env", choices=["all", "twilight", "climax"], default="all")
    parser.add_argument("--samples", type=int, default=18)
    parser.add_argument("--build-only", action="store_true", help="Hanya membangun dan menyimpan .blend tanpa merender grid QA")
    args = parser.parse_args(argv)

    blend_dir = os.path.join(BASE_DIR, "blend")
    render_dir = os.path.join(BASE_DIR, "renders")
    os.makedirs(blend_dir, exist_ok=True)
    os.makedirs(render_dir, exist_ok=True)

    if args.env in ("all", "twilight"):
        run_twilight(blend_dir, render_dir, samples=args.samples, build_only=args.build_only)
    if args.env in ("all", "climax"):
        run_climax(blend_dir, render_dir, samples=args.samples, build_only=args.build_only)


if __name__ == "__main__":
    main()
