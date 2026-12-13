"""
Omagatoki: The Last Lantern — Contact Sheet QA & 65.000 s 9:16 Animatic MP4 Assembler

Fungsi:
  1. (--contact-sheet) Merakit grid 4x3 `renders/storyboard_contact_sheet_9x16.png`
     dari 1 hero beat per shot + menghitung & mencetak rata-rata luma (target 100-130/255).
  2. (--build-mp4) Merakit 37 keyframe berdurasi presisi (1,560 frame = 65.000 s @ 24 fps),
     melakukan upscale bersih 540x960 -> 720x1280, menambahkan title card SH12 ("OMAGATOKI:
     THE LAST LANTERN" / "逢魔時 — 最後の提灯") & fade-to-black, lalu menggabungkan dengan
     `audio/omagatoki_master_65s.wav` -> `renders/omagatoki_animatic_65s_9x16.mp4` + strip QC.

Jalankan:
    python assemble_animatic.py --contact-sheet
    python assemble_animatic.py --build-mp4
"""

import argparse
import os
import subprocess
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
import anim_timeline as tl

FRAMES_DIR = os.path.join(BASE_DIR, "renders", "animatic_frames")
RENDERS_DIR = os.path.join(BASE_DIR, "renders")
MASTER_WAV = os.path.join(BASE_DIR, "audio", "omagatoki_master_65s.wav")
CONTACT_OUT = os.path.join(RENDERS_DIR, "storyboard_contact_sheet_9x16.png")
MP4_OUT = os.path.join(RENDERS_DIR, "omagatoki_animatic_65s_9x16.mp4")
VERIFY_STRIP_OUT = os.path.join(RENDERS_DIR, "animatic_mp4_verify.png")

# Exact 37 beat schedule summing to 1,560 frames (65.000 s @ 24 fps)
BEAT_SCHEDULE = [
    ("SH01", 15, 36), ("SH01", 55, 36), ("SH01", 98, 36),
    ("SH02", 112, 34), ("SH02", 155, 48), ("SH02", 220, 50),
    ("SH03", 255, 35), ("SH03", 287, 36), ("SH03", 316, 49),
    ("SH04", 378, 52), ("SH04", 440, 52), ("SH04", 498, 52),
    ("SH05", 530, 44), ("SH05", 582, 44), ("SH05", 635, 44),
    ("SH06", 666, 44), ("SH06", 712, 44), ("SH06", 762, 44),
    ("SH07", 798, 44), ("SH07", 842, 44), ("SH07", 868, 44),
    ("SH08", 935, 48), ("SH08", 985, 48),
    ("SH09", 1028, 40), ("SH09", 1072, 40), ("SH09", 1114, 40),
    ("SH10", 1148, 36), ("SH10", 1180, 36), ("SH10", 1215, 36), ("SH10", 1234, 36),
    ("SH11", 1284, 42), ("SH11", 1328, 42), ("SH11", 1378, 42), ("SH11", 1424, 42),
    ("SH12", 1455, 32), ("SH12", 1495, 40), ("SH12", 1540, 48),
]

HERO_FRAME_PER_SHOT = {
    "SH01": 55,  "SH02": 220, "SH03": 287, "SH04": 440,
    "SH05": 582, "SH06": 666, "SH07": 842, "SH08": 985,
    "SH09": 1072,"SH10": 1234,"SH11": 1328,"SH12": 1540,
}


def load_font(paths, size):
    for p in paths:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def build_contact_sheet():
    shot_meta = {s["id"]: s for s in tl.SHOTS}
    cw, ch = 360, 640
    cols_n, rows_n = 4, 3
    sheet = Image.new("RGB", (cw * cols_n, ch * rows_n), (18, 18, 22))
    draw = ImageDraw.Draw(sheet)
    font_lbl = load_font(
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\georgiab.ttf"], 18
    )

    lumas = []
    for idx, sm in enumerate(tl.SHOTS):
        sid = sm["id"]
        hf = HERO_FRAME_PER_SHOT[sid]
        fp = os.path.join(FRAMES_DIR, f"{sid}_f{hf:04d}.png")
        if not os.path.exists(fp):
            raise FileNotFoundError(f"Missing hero keyframe: {fp}")
        im = Image.open(fp).convert("RGB")
        arr = np.asarray(im, dtype=np.float32)
        luma = float(np.mean(0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]))
        lumas.append((sid, luma))

        tile = im.resize((cw, ch), Image.Resampling.LANCZOS)
        r_i, c_i = divmod(idx, cols_n)
        x0, y0 = c_i * cw, r_i * ch
        sheet.paste(tile, (x0, y0))

        badge = f"{sid} ({sm['lens_mm']}mm) | Luma {luma:.0f}"
        draw.rectangle([x0 + 8, y0 + 8, x0 + 235, y0 + 36], fill=(16, 14, 20))
        draw.text((x0 + 14, y0 + 13), badge, fill=(255, 244, 220), font=font_lbl)
        print(f"QA {sid} f{hf:04d}: mean_luma = {luma:.1f}/255")

    mean_all = sum(l for _, l in lumas) / len(lumas)
    print(f"QA Overall Mean Luma (12 hero shots): {mean_all:.1f}/255 (Target 100-130)")
    sheet.save(CONTACT_OUT)
    print("Saved contact sheet:", CONTACT_OUT)


def make_title_overlay_png(out_path, w=720, h=1280):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    f_en_main = load_font([r"C:\Windows\Fonts\georgia.ttf", r"C:\Windows\Fonts\cambria.ttc"], 52)
    f_en_sub = load_font([r"C:\Windows\Fonts\georgia.ttf", r"C:\Windows\Fonts\cambria.ttc"], 24)
    f_jp = load_font(
        [
            r"C:\Windows\Fonts\NotoSansJP-VariableFont_wght.ttf",
            r"C:\Windows\Fonts\YuGothM.ttc",
            r"C:\Windows\Fonts\YuGothR.ttc",
            r"C:\Windows\Fonts\msgothic.ttc",
        ],
        24,
    )

    def draw_centered(y, text, font, fill=(255, 244, 220, 255), shadow=(18, 12, 22, 225)):
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        x = (w - tw) // 2
        draw.text((x + 2, y + 3), text, font=font, fill=shadow)
        draw.text((x, y), text, font=font, fill=fill)

    draw_centered(148, "OMAGATOKI", f_en_main)
    draw_centered(212, "THE LAST LANTERN", f_en_sub, fill=(255, 214, 150, 250))
    draw_centered(250, "逢魔時  —  最後の提灯", f_jp, fill=(255, 232, 198, 245))
    img.save(out_path)
    return out_path


def build_mp4():
    total_f = sum(nf for _, _, nf in BEAT_SCHEDULE)
    assert total_f == tl.TOTAL_FRAMES, f"Schedule frame sum {total_f} != {tl.TOTAL_FRAMES}"

    concat_txt = os.path.join(RENDERS_DIR, "_animatic_concat.txt")
    title_png = os.path.join(RENDERS_DIR, "_title_overlay_720x1280.png")
    make_title_overlay_png(title_png, 720, 1280)

    lines = []
    for sid, fr, nf in BEAT_SCHEDULE:
        fp = os.path.join(FRAMES_DIR, f"{sid}_f{fr:04d}.png")
        if not os.path.exists(fp):
            raise FileNotFoundError(f"Missing frame for animatic: {fp}")
        dur_s = nf / float(tl.FPS)
        fp_esc = fp.replace("\\", "/")
        lines.append(f"file '{fp_esc}'")
        lines.append(f"duration {dur_s:.6f}")
    # Concat demuxer requires last file repeated once without duration
    last_sid, last_fr, _ = BEAT_SCHEDULE[-1]
    last_fp = os.path.join(FRAMES_DIR, f"{last_sid}_f{last_fr:04d}.png").replace("\\", "/")
    lines.append(f"file '{last_fp}'")
    with open(concat_txt, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # Upscale cleanly + gentle warm polish + title fade in/out (61.6-64.2s) + fade-to-black (64.3-65.0s)
    fc = (
        "[0:v]scale=720:1280:flags=lanczos,unsharp=3:3:0.35,setsar=1,format=rgba[bg];"
        "[1:v]format=rgba,fade=t=in:st=61.6:d=0.6:alpha=1,fade=t=out:st=63.8:d=0.5:alpha=1[tit];"
        "[bg][tit]overlay=0:0:shortest=1,format=yuv420p,fade=t=out:st=64.3:d=0.7[vout]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", concat_txt,
        "-loop", "1", "-t", f"{tl.TOTAL_DURATION:.3f}", "-i", title_png,
        "-i", MASTER_WAV,
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "2:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-r", str(tl.FPS), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-t", f"{tl.TOTAL_DURATION:.3f}",
        MP4_OUT,
    ]
    subprocess.run(cmd, check=True)
    for tmp in (concat_txt, title_png):
        if os.path.exists(tmp):
            os.remove(tmp)
    print("Saved 65s animatic MP4:", MP4_OUT)

    # Extract 4x3 visual verification strip from encoded MP4 including title card at 63.4s!
    sample_ts = [2.2, 7.0, 12.1, 18.2, 24.0, 29.5, 34.8, 40.5, 44.5, 51.4, 55.5, 63.4]
    cw, ch = 270, 480
    strip = Image.new("RGB", (cw * 4, ch * 3), (12, 12, 16))
    for i, ts in enumerate(sample_ts):
        tmp_f = os.path.join(RENDERS_DIR, f"_vstrip_{i}.png")
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", MP4_OUT, "-frames:v", "1", tmp_f],
            capture_output=True, check=True,
        )
        tile = Image.open(tmp_f).convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS)
        r_i, c_i = divmod(i, 4)
        strip.paste(tile, (c_i * cw, r_i * ch))
        os.remove(tmp_f)
    strip.save(VERIFY_STRIP_OUT)
    print("Saved MP4 verify strip:", VERIFY_STRIP_OUT)


def main():
    parser = argparse.ArgumentParser(description="Omagatoki Animatic Contact Sheet & MP4 Builder")
    parser.add_argument("--contact-sheet", action="store_true")
    parser.add_argument("--build-mp4", action="store_true")
    args = parser.parse_args()
    if args.contact_sheet:
        build_contact_sheet()
    if args.build_mp4:
        build_mp4()
    if not args.contact_sheet and not args.build_mp4:
        build_contact_sheet()
        build_mp4()


if __name__ == "__main__":
    main()
