"""
Voiceover Master Generator for "Omagatoki: The Last Lantern" (65.000 s @ 48 kHz Stereo, 24 fps)

Menghasilkan:
  1. Klip VO per baris (48 kHz 16-bit Stereo):
     - audio/vo_01_grandfather_sh01.wav
     - audio/vo_02_renji_sh03.wav
     - audio/vo_03_grandfather_sh11.wav
  2. Preview reel seluruh dialog berurutan untuk audit cepat:
     - audio/vo_preview_reel.wav & audio/vo_preview_reel.mp3
  3. Master VO timeline 65.000 s tepat (3,120,000 samples @ 48 kHz Stereo):
     - audio/omagatoki_vo_65s.wav & audio/omagatoki_vo_65s.m4a
  4. Sinkronisasi frame & WordBoundary tepat untuk animasi bibir & SFX ducking:
     - audio/vo_timings.json
"""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import wave
import numpy as np
from scipy import signal

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from anim_timeline import FPS, SHOTS, TOTAL_DURATION, TOTAL_FRAMES

SR = 48000
TOTAL_SAMPLES = int(round(TOTAL_DURATION * SR))  # 3,120,000 samples = 65.000 s

AUDIO_DIR = os.path.join(BASE_DIR, "audio")
TMP_VO_DIR = os.path.join(AUDIO_DIR, "_tmp_vo")

VOICE_PROFILES = {
    "SH01": {
        "speaker": "grandfather",
        "voice": "en-US-BrianMultilingualNeural",
        "rate": "-4%",
        "pitch": "-10Hz",
        "tts_text": "They call twilight tah-soh-gah-reh the hour you can no longer read a face.",
        "gain_db": 0.0,
        "clip_name": "vo_01_grandfather_sh01.wav",
    },
    "SH03": {
        "speaker": "renji",
        "voice": "en-US-AndrewMultilingualNeural",
        "rate": "-5%",
        "pitch": "+3Hz",
        "tts_text": "Not yet. Don't go dark yet.",
        "gain_db": -0.3,
        "clip_name": "vo_02_renji_sh03.wav",
    },
    "SH11": {
        "speaker": "grandfather",
        "voice": "en-US-BrianMultilingualNeural",
        "rate": "-12%",
        "pitch": "-9Hz",
        "tts_text": "Yet the alley always remembers who still keeps its light.",
        "gain_db": -1.2,
        "clip_name": "vo_03_grandfather_sh11.wav",
    },
}


def _run_ffmpeg(args):
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"] + args
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {' '.join(cmd)}\n{res.stderr}")


def _read_wav_f32(path):
    with wave.open(path, "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sw != 2:
        raise RuntimeError(f"Expected 16-bit PCM in {path}, got {sw * 8}-bit")
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        arr = arr.reshape(-1, ch).mean(axis=1)
    if sr != SR:
        n_out = int(round(len(arr) * SR / sr))
        arr = np.interp(np.linspace(0, len(arr) - 1, n_out), np.arange(len(arr)), arr).astype(np.float32)
    return arr


def _write_wav_mono_f32(path, mono):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pcm = (np.clip(mono, -0.99, 0.99) * 32767.0).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def _write_wav_stereo_f32(path, stereo):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pcm = (np.clip(stereo, -0.99, 0.99) * 32767.0).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def _trim_silence(mono, thresh=0.010, pad_s=0.025):
    mask = np.abs(mono) > thresh
    if not np.any(mask):
        return mono, 0.0
    idx = np.flatnonzero(mask)
    pad = int(pad_s * SR)
    i0 = max(0, int(idx[0]) - pad)
    i1 = min(len(mono), int(idx[-1]) + pad)
    out = mono[i0:i1].copy()
    fade_n = min(int(0.008 * SR), len(out) // 6)
    if fade_n > 1:
        out[:fade_n] *= np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
        out[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)
    return out, i0 / float(SR)


def _cinematic_stereo_polish(mono, speaker):
    """Subtle stereo room depth (~4% wet early reflections) while keeping voice centered & crisp."""
    n = len(mono)
    # Soft de-esser / high-air smoothing & subtle room tail
    d1 = int(0.011 * SR)
    d2 = int(0.019 * SR)
    refl_l = np.zeros(n, dtype=np.float32)
    refl_r = np.zeros(n, dtype=np.float32)
    if n > d2:
        sos_lp = signal.butter(2, 3400.0, btype="lowpass", fs=SR, output="sos")
        warm = signal.sosfilt(sos_lp, mono).astype(np.float32)
        refl_l[d1:] += warm[:-d1] * 0.038
        refl_r[d2:] += warm[:-d2] * 0.036
    left = mono + refl_l
    right = mono + refl_r
    st = np.stack([left, right], axis=1)
    # Peak safety ceiling <= -1.2 dBTP (~0.871)
    pk = float(np.max(np.abs(st)))
    ceil = 10.0 ** (-1.2 / 20.0)
    if pk > ceil:
        st = st * (ceil / pk)
    return st


async def _tts_single(text, voice, rate_str, pitch_str, mp3_path):
    import edge_tts

    comm = edge_tts.Communicate(
        text,
        voice=voice,
        rate=rate_str,
        pitch=pitch_str,
        boundary="WordBoundary",
    )
    words = []
    with open(mp3_path, "wb") as f:
        async for chunk in comm.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                f.write(chunk["data"])
            elif ctype == "WordBoundary":
                off_s = float(chunk.get("offset", 0)) / 10_000_000.0
                dur_s = max(0.05, float(chunk.get("duration", 1_000_000)) / 10_000_000.0)
                wtxt = str(chunk.get("text", "")).strip()
                if wtxt:
                    words.append({"word": wtxt, "offset_s": off_s, "dur_s": dur_s})
    return words


async def build_all():
    os.makedirs(AUDIO_DIR, exist_ok=True)
    os.makedirs(TMP_VO_DIR, exist_ok=True)

    master_stereo = np.zeros((TOTAL_SAMPLES, 2), dtype=np.float32)
    preview_chunks = []
    timings = []
    all_words = []

    for sh in SHOTS:
        sid = sh["id"]
        if not sh.get("vo_text"):
            continue

        prof = VOICE_PROFILES[sid]
        speaker = prof["speaker"]
        vo_start_s = float(sh["vo_start_s"])
        vo_max_end_s = float(sh["vo_max_end_s"])
        max_dur_s = vo_max_end_s - vo_start_s

        mp3_raw = os.path.join(TMP_VO_DIR, f"{sid}_raw.mp3")
        wav_raw = os.path.join(TMP_VO_DIR, f"{sid}_raw.wav")
        wav_eq = os.path.join(TMP_VO_DIR, f"{sid}_eq.wav")
        wav_fit = os.path.join(TMP_VO_DIR, f"{sid}_fit.wav")

        words = await _tts_single(
            prof["tts_text"],
            prof["voice"],
            prof["rate"],
            prof["pitch"],
            mp3_raw,
        )
        _run_ffmpeg(["-i", mp3_raw, "-ar", str(SR), "-ac", "1", wav_raw])

        # Gentle broadcast voice EQ + compression tailored to speaker
        if speaker == "grandfather":
            af = (
                "highpass=f=75,"
                "equalizer=f=160:t=q:w=1.1:g=1.8,"
                "equalizer=f=2800:t=q:w=1.4:g=1.2,"
                "acompressor=threshold=-20dB:ratio=2.6:attack=12:release=140:makeup=2dB"
            )
        else:
            af = (
                "highpass=f=85,"
                "equalizer=f=220:t=q:w=1.2:g=1.0,"
                "equalizer=f=3200:t=q:w=1.3:g=1.6,"
                "acompressor=threshold=-19dB:ratio=2.4:attack=10:release=120:makeup=2dB"
            )
        _run_ffmpeg(["-i", wav_raw, "-af", af, "-ar", str(SR), "-ac", "1", wav_eq])

        eq_arr = _read_wav_f32(wav_eq)
        trimmed, trim_off_s = _trim_silence(eq_arr)
        cur_dur = len(trimmed) / float(SR)

        if cur_dur > max_dur_s:
            tempo = min(1.28, max(1.01, (cur_dur / max_dur_s) * 1.02))
            _write_wav_mono_f32(wav_eq, trimmed)
            _run_ffmpeg(["-i", wav_eq, "-filter:a", f"atempo={tempo:.4f}", "-ar", str(SR), "-ac", "1", wav_fit])
            final_mono = _read_wav_f32(wav_fit)
        else:
            tempo = 1.0
            final_mono = trimmed

        # Normalize RMS cleanly + apply character mood gain_db
        rms = float(np.sqrt(np.mean(final_mono ** 2) + 1e-9))
        target_rms = 0.21 * (10.0 ** (prof["gain_db"] / 20.0))
        if rms > 1e-4:
            final_mono = final_mono * (target_rms / rms)

        final_st = _cinematic_stereo_polish(final_mono, speaker)
        final_dur = len(final_st) / float(SR)

        # Save clean individual clip
        clip_path = os.path.join(AUDIO_DIR, prof["clip_name"])
        _write_wav_stereo_f32(clip_path, final_st)

        # Place on 65.000 s master VO timeline
        i0 = int(round(vo_start_s * SR))
        i1 = min(TOTAL_SAMPLES, i0 + len(final_st))
        master_stereo[i0:i1] += final_st[: (i1 - i0)]

        # Append to preview reel with 0.85 s gap
        preview_chunks.append(final_st)
        preview_chunks.append(np.zeros((int(0.85 * SR), 2), dtype=np.float32))

        # Project WordBoundary events to exact global 65s timeline & 24fps frames
        shot_words = []
        if not words:
            toks = sh["vo_text"].split()
            step_s = final_dur / max(1, len(toks))
            for k, tok in enumerate(toks):
                ws = vo_start_s + k * step_s
                we = ws + step_s * 0.92
                wf0 = max(1, int(round(ws * FPS)) + 1)
                wf1 = max(wf0 + 1, int(round(we * FPS)) + 1)
                wrec = {
                    "word": tok,
                    "start_s": round(ws, 4),
                    "end_s": round(we, 4),
                    "start_f": wf0,
                    "end_f": wf1,
                    "reaction_f": max(1, wf0 - 2),
                }
                shot_words.append(wrec)
                all_words.append({"shot_id": sid, "speaker": speaker, **wrec})
        else:
            # Merge hyphenated sub-tokens (e.g. "tah-soh-gah-reh") into canonical "tasogare"
            merged_words = []
            i_w = 0
            while i_w < len(words):
                w = words[i_w]
                if sid == "SH01" and w["word"].lower() == "tah":
                    j_w = i_w
                    end_off = w["offset_s"] + w["dur_s"]
                    while j_w + 1 < len(words) and words[j_w + 1]["word"].lower() in ("soh", "gah", "reh"):
                        j_w += 1
                        end_off = words[j_w]["offset_s"] + words[j_w]["dur_s"]
                    merged_words.append({
                        "word": "tasogare",
                        "offset_s": w["offset_s"],
                        "dur_s": max(0.05, end_off - w["offset_s"]),
                    })
                    i_w = j_w + 1
                    continue
                if w["word"].lower().startswith("tah-") and sid == "SH01":
                    merged_words.append({"word": "tasogare", "offset_s": w["offset_s"], "dur_s": w["dur_s"]})
                else:
                    merged_words.append(w)
                i_w += 1

            for w in merged_words:
                rel_s = max(0.0, (w["offset_s"] - trim_off_s) / tempo)
                dur_s = min(final_dur - rel_s, w["dur_s"] / tempo)
                ws = vo_start_s + rel_s
                we = min(vo_start_s + final_dur, ws + max(0.05, dur_s))
                wf0 = max(1, int(round(ws * FPS)) + 1)
                wf1 = max(wf0 + 1, int(round(we * FPS)) + 1)
                wrec = {
                    "word": w["word"],
                    "start_s": round(ws, 4),
                    "end_s": round(we, 4),
                    "start_f": wf0,
                    "end_f": wf1,
                    "reaction_f": max(1, wf0 - 2),
                }
                shot_words.append(wrec)
                all_words.append({"shot_id": sid, "speaker": speaker, **wrec})

        end_s = vo_start_s + final_dur
        start_f = int(round(vo_start_s * FPS)) + 1
        end_f = int(round(end_s * FPS)) + 1
        timings.append({
            "shot_id": sid,
            "speaker": speaker,
            "voice": prof["voice"],
            "mood": sh["vo_mood"],
            "text": sh["vo_text"],
            "word_count": len(shot_words),
            "clip_file": prof["clip_name"],
            "shot_window_s": [sh["start_s"], sh["end_s"]],
            "start_s": round(vo_start_s, 4),
            "end_s": round(end_s, 4),
            "duration_s": round(final_dur, 4),
            "start_f": start_f,
            "end_f": end_f,
            "reaction_pre_cue_f": max(1, start_f - 2),
            "tempo_adjust": round(tempo, 4),
            "words": shot_words,
        })

    # Write 65.000 s master WAV & M4A
    master_wav = os.path.join(AUDIO_DIR, "omagatoki_vo_65s.wav")
    master_m4a = os.path.join(AUDIO_DIR, "omagatoki_vo_65s.m4a")
    _write_wav_stereo_f32(master_wav, master_stereo)
    _run_ffmpeg(["-i", master_wav, "-c:a", "aac", "-b:a", "256k", master_m4a])

    # Write preview reel WAV & MP3 (remove trailing 0.85s pad, add 0.25s lead/tail)
    lead_pad = np.zeros((int(0.25 * SR), 2), dtype=np.float32)
    preview_arr = np.concatenate([lead_pad] + preview_chunks[:-1] + [lead_pad], axis=0)
    prev_wav = os.path.join(AUDIO_DIR, "vo_preview_reel.wav")
    prev_mp3 = os.path.join(AUDIO_DIR, "vo_preview_reel.mp3")
    _write_wav_stereo_f32(prev_wav, preview_arr)
    _run_ffmpeg(["-i", prev_wav, "-c:a", "libmp3lame", "-b:a", "256k", prev_mp3])

    # Write vo_timings.json
    timings_out = {
        "title": "Omagatoki: The Last Lantern",
        "fps": FPS,
        "total_frames": TOTAL_FRAMES,
        "total_duration_s": TOTAL_DURATION,
        "sample_rate_hz": SR,
        "total_vo_lines": len(timings),
        "total_words": sum(t["word_count"] for t in timings),
        "lines": timings,
        "words_flat": all_words,
    }
    timings_path = os.path.join(AUDIO_DIR, "vo_timings.json")
    with open(timings_path, "w", encoding="utf-8") as f:
        json.dump(timings_out, f, indent=2, ensure_ascii=False)

    # Clean up temporary intermediate folder
    if os.path.exists(TMP_VO_DIR):
        shutil.rmtree(TMP_VO_DIR, ignore_errors=True)

    print("Built Omagatoki Voiceover Master:")
    print(f"  Master WAV : {master_wav} ({TOTAL_DURATION:.3f}s)")
    print(f"  Master M4A : {master_m4a}")
    print(f"  Preview    : {prev_wav} / {prev_mp3}")
    print(f"  Timings    : {timings_path} ({timings_out['total_words']} words across {len(timings)} lines)")
    for t in timings:
        print(f"    {t['shot_id']} [{t['speaker']}] {t['start_s']:.2f}s->{t['end_s']:.2f}s (Fr {t['start_f']}->{t['end_f']}): {t['text']}")


if __name__ == "__main__":
    asyncio.run(build_all())
