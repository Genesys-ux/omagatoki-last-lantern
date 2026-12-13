"""
Omagatoki: The Last Lantern — GitHub Actions Chunk Renderer (30-Runner Parallel Pipeline)

Merender irisan frame berurutan (1..1560 @ 24 fps) sesuai indeks --chunk dan --total-chunks,
mendukung lintas-batas antar shot beserta cloth-physics pre-roll deterministik.

Contoh (GitHub Actions):
    blender --background --python render_github_chunk.py -- --chunk 0 --total-chunks 30 --res 1080x1920 --samples 10 --out-dir frames_out
"""

import argparse
import json
import os
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import anim_timeline as tl
import build_and_render_shots as bas


def compute_chunk_range(chunk_idx, total_chunks, total_frames=tl.TOTAL_FRAMES):
    if chunk_idx < 0 or chunk_idx >= total_chunks:
        raise ValueError(f"chunk must be in [0, {total_chunks - 1}], got {chunk_idx}")
    base = total_frames // total_chunks
    rem = total_frames % total_chunks
    start_f = 1 + chunk_idx * base + min(chunk_idx, rem)
    count = base + (1 if chunk_idx < rem else 0)
    end_f = start_f + count - 1
    return start_f, end_f


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Omagatoki GitHub Chunk Renderer")
    parser.add_argument("--chunk", type=int, required=True)
    parser.add_argument("--total-chunks", type=int, default=30)
    parser.add_argument("--res", default="1080x1920")
    parser.add_argument("--samples", type=int, default=10)
    parser.add_argument("--out-dir", default="frames_out")
    parser.add_argument("--skip-existing", action="store_true")
    args = parser.parse_args(argv)

    start_f, end_f = compute_chunk_range(args.chunk, args.total_chunks)
    if start_f > end_f:
        print(f"Chunk {args.chunk}: empty slice, nothing to render.")
        return

    res_x, res_y = map(int, args.res.lower().split("x"))
    os.makedirs(args.out_dir, exist_ok=True)

    with open(bas.VO_TIMINGS_PATH, "r", encoding="utf-8") as f:
        vt = json.load(f)
    vo_lines = {ln["shot_id"]: ln for ln in vt["lines"]}

    print(
        f"Chunk {args.chunk}/{args.total_chunks - 1}: rendering frames {start_f}..{end_f} "
        f"({end_f - start_f + 1} frames) @ {res_x}x{res_y}, {args.samples} samples",
        flush=True,
    )

    t_chunk = time.time()
    for sm in tl.SHOTS:
        sid = sm["id"]
        s_f, e_f = sm["start_f"], sm["end_f"]
        ov_s = max(start_f, s_f)
        ov_e = min(end_f, e_f)
        if ov_s > ov_e:
            continue

        target_frames = [
            f for f in range(ov_s, ov_e + 1)
            if not (args.skip_existing and os.path.exists(os.path.join(args.out_dir, f"frame_{f:04d}.png")))
        ]
        if not target_frames:
            print(f"[{sid}] All frames {ov_s}..{ov_e} exist -> skipping.", flush=True)
            continue

        t_build = time.time()
        scene, keep_transp = bas.SHOT_BUILDERS[sid](vo_lines)
        pre_s = bas.configure_cloth_preroll(scene, s_f, e_f)
        bas.apply_fast_cycles(scene, res_x, res_y, args.samples, keep_transparent=keep_transp)
        print(
            f"[{sid}] Built shot scene ({time.time() - t_build:.1f}s) | cloth pre-roll f{pre_s} -> render {ov_s}..{ov_e}",
            flush=True,
        )

        target_set = set(target_frames)
        max_f = max(target_frames)
        for f in range(pre_s, max_f + 1):
            scene.frame_set(f)
            if f in target_set:
                t_f = time.time()
                out_path = os.path.join(args.out_dir, f"frame_{f:04d}.png")
                scene.render.filepath = out_path
                bas.bpy.ops.render.render(write_still=True)
                print(f"[{sid}] Rendered frame_{f:04d}.png ({time.time() - t_f:.2f}s)", flush=True)

    print(f"Chunk {args.chunk} finished cleanly in {time.time() - t_chunk:.1f}s", flush=True)


if __name__ == "__main__":
    main()
