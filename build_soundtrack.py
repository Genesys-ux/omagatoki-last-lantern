"""
Omagatoki: The Last Lantern — 65.000 s Japanese SFX & Twilight Score Master Mixer

Menghasilkan track master audio sinematik 48 kHz stereo (exact 65.000 s):
  1. Ambience pascahujan (tetesan atap + higurashi senja + dengung vending/AC)
  2. Foley & SFX presisi sinkron anim_timeline.SFX_CUES (splash, fumikiri KAN-KAN-KAN,
     langkah lari jika-tabi, gemuruh kereta viaduct L->R, skid + heartbeat + bamboo catch,
     lonceng suzu, dua tepukan Shinto + hening, nyala kitsunebi, fūrin kaca)
  3. Skor musik pentatonik Jepang (Yo / Hirajoshi D minor): drone, taiko pulse, koto & strings swell
  4. Sidechain ducking -7 dB saat 3 baris Voiceover agar dialog tetap sangat jernih
  5. Mastering 2-pass ffmpeg loudnorm (-14 LUFS, -1.0 dBTP) -> WAV & M4A

Jalankan:
    python build_soundtrack.py
"""

import json
import math
import os
import subprocess
import wave
import numpy as np
from scipy import signal

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR = os.path.join(BASE_DIR, "audio")

import sys
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
from anim_timeline import SFX_CUES, TOTAL_DURATION

SR = 48000
N_SAMPLES = int(round(TOTAL_DURATION * SR))  # 3,120,000 exact


def read_wav_stereo(path):
    with wave.open(path, "rb") as wf:
        ch = wf.getnchannels()
        sr = wf.getframerate()
        sw = wf.getsampwidth()
        n = wf.getnframes()
        raw = wf.readframes(n)
    if sw != 2:
        raise ValueError(f"Expected 16-bit WAV, got {sw * 8}-bit: {path}")
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch == 1:
        arr = np.stack([arr, arr], axis=1)
    else:
        arr = arr.reshape(-1, ch)[:, :2]
    if sr != SR:
        g = math.gcd(SR, sr)
        arr = signal.resample_poly(arr, SR // g, sr // g, axis=0).astype(np.float32)
    return arr


def write_wav_stereo(path, data):
    clipped = np.clip(data, -0.9999, 0.9999)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def add_stereo(buf, start_s, sig_mono_or_stereo, gain=1.0, pan=0.0):
    """Mixes a mono (N,) or stereo (N,2) signal into buf (N_SAMPLES, 2) with equal-power pan [-1..+1]."""
    i0 = int(round(start_s * SR))
    if i0 >= N_SAMPLES:
        return
    if sig_mono_or_stereo.ndim == 1:
        ang = (max(-1.0, min(1.0, pan)) + 1.0) * (math.pi * 0.25)
        l_g, r_g = math.cos(ang), math.sin(ang)
        stereo = np.stack([sig_mono_or_stereo * l_g, sig_mono_or_stereo * r_g], axis=1)
    else:
        stereo = sig_mono_or_stereo
    src_off = 0
    if i0 < 0:
        src_off = -i0
        i0 = 0
    n_rem = min(N_SAMPLES - i0, stereo.shape[0] - src_off)
    if n_rem > 0:
        buf[i0:i0 + n_rem] += stereo[src_off:src_off + n_rem] * float(gain)


def bp_filter(x, lo_hz, hi_hz, order=3):
    nyq = 0.5 * SR
    lo = max(10.0, lo_hz) / nyq
    hi = min(SR * 0.48, hi_hz) / nyq
    sos = signal.butter(order, [lo, hi], btype="bandpass", output="sos")
    return signal.sosfilt(sos, x).astype(np.float32)


def lp_filter(x, hi_hz, order=3):
    sos = signal.butter(order, min(SR * 0.48, hi_hz) / (0.5 * SR), btype="lowpass", output="sos")
    return signal.sosfilt(sos, x).astype(np.float32)


def hp_filter(x, lo_hz, order=2):
    sos = signal.butter(order, max(10.0, lo_hz) / (0.5 * SR), btype="highpass", output="sos")
    return signal.sosfilt(sos, x).astype(np.float32)


def karplus_koto(freq, dur_s=2.4, brightness=0.45, detune_cents=4.0, rng=None):
    """Synthesizes a warm resonant Japanese koto/shamisen string pluck."""
    rng = rng or np.random.default_rng(7)
    n = int(dur_s * SR)
    out = np.zeros(n, dtype=np.float32)
    for c_off in (-detune_cents, detune_cents):
        f = freq * (2.0 ** (c_off / 1200.0))
        period = max(4, int(round(SR / f)))
        exc = rng.standard_normal(period).astype(np.float32)
        exc = lp_filter(exc, 2400.0 + 3000.0 * brightness, order=2)
        y = np.zeros(n, dtype=np.float32)
        y[:period] = exc
        damping = 0.9965 - 0.002 * (f / 880.0)
        b = 0.35 + 0.45 * brightness
        for i in range(period, n):
            y[i] = damping * (b * y[i - period] + (1.0 - b) * y[i - period - 1])
        out += y * 0.5
    t = np.arange(n, dtype=np.float32) / SR
    env = np.minimum(1.0, t / 0.004) * np.exp(-t / max(0.35, dur_s * 0.45))
    return (out * env).astype(np.float32)


def synth_ambience(rng):
    sfx = np.zeros((N_SAMPLES, 2), dtype=np.float32)
    t_all = np.arange(N_SAMPLES, dtype=np.float32) / SR

    # 1. Soft post-rain evening air noise bed (stereo decorrelated pink-ish air)
    for ch in range(2):
        wn = rng.standard_normal(N_SAMPLES).astype(np.float32)
        air = bp_filter(wn, 140.0, 1800.0, order=2) * 0.015
        sfx[:, ch] += air

    # 2. Higurashi evening cicadas (Tanna japonensis) calling in Act I (0-10.5s) and returning SH12 (60.2-64.6s)
    def build_higurashi(dur_s):
        n = int(dur_s * SR)
        t = np.arange(n, dtype=np.float32) / SR
        # Characteristic descending "kana-kana-kana" pulse train around 3.9-4.4 kHz
        pulse_rate = 10.5 - 2.2 * (t / dur_s)
        phase_p = np.cumsum(pulse_rate / SR) * 2.0 * math.pi
        am = np.clip(0.5 + 0.55 * np.sin(phase_p), 0.0, 1.0) ** 1.8
        f_carr = 4250.0 - 420.0 * (t / dur_s)
        ph_c = np.cumsum(f_carr / SR) * 2.0 * math.pi
        call = (0.7 * np.sin(ph_c) + 0.3 * np.sin(2.0 * ph_c + 0.4)) * am
        env = np.minimum(1.0, t / 0.35) * np.minimum(1.0, (dur_s - t) / 0.5)
        return (call * env * 0.032).astype(np.float32)

    add_stereo(sfx, 0.15, build_higurashi(3.6), gain=0.85, pan=-0.35)
    add_stereo(sfx, 4.90, build_higurashi(4.2), gain=0.70, pan=0.40)
    add_stereo(sfx, 60.4, build_higurashi(3.9), gain=0.65, pan=-0.25)

    # 3. Post-rain resonant eave water drips (hero drip at 1.67s in SH01 puddle POV!)
    def water_drip(f0=1150.0, dur=0.14):
        n = int(dur * SR)
        t = np.arange(n, dtype=np.float32) / SR
        freq = f0 * np.exp(t * 7.5)
        ph = np.cumsum(freq / SR) * 2.0 * math.pi
        return (np.sin(ph) * np.exp(-t * 36.0) * np.minimum(1.0, t / 0.002)).astype(np.float32)

    drip_times = [
        (0.85, 1080.0, 0.04, -0.3),
        (1.67, 1260.0, 0.14, 0.05),   # Hero puddle ripple drip SH01
        (2.45, 980.0, 0.05, 0.4),
        (3.85, 1140.0, 0.05, -0.2),
        (7.20, 1020.0, 0.04, 0.3),
        (37.40, 1180.0, 0.07, -0.35),
        (39.60, 1060.0, 0.06, 0.2),
        (41.10, 1240.0, 0.05, -0.15),
        (59.80, 1190.0, 0.05, 0.3),
    ]
    for dt_s, df, dg, dp in drip_times:
        add_stereo(sfx, dt_s, water_drip(df), gain=dg, pan=dp)

    # 4. Vending machine 120 Hz subtle electric hum during SH04-SH05 corridor
    hum_n = int(12.0 * SR)
    th = np.arange(hum_n, dtype=np.float32) / SR
    hum = (0.65 * np.sin(2 * math.pi * 120.0 * th) + 0.35 * np.sin(2 * math.pi * 240.0 * th))
    hum *= np.minimum(1.0, th / 1.5) * np.minimum(1.0, (12.0 - th) / 1.5) * 0.012
    add_stereo(sfx, 15.0, hum.astype(np.float32), gain=1.0, pan=0.45)

    return sfx


def synth_hero_sfx(rng):
    sfx = np.zeros((N_SAMPLES, 2), dtype=np.float32)

    # 1. SH02 Splash (4.50s): wet jika-tabi thud + water spray burst
    sp_n = int(0.95 * SR)
    tsp = np.arange(sp_n, dtype=np.float32) / SR
    thud = np.sin(2 * math.pi * (140.0 * np.exp(-tsp * 18.0) + 42.0) * tsp) * np.exp(-tsp * 15.0) * 0.32
    spray = bp_filter(rng.standard_normal(sp_n).astype(np.float32), 750.0, 4800.0, order=2)
    spray *= np.minimum(1.0, tsp / 0.012) * np.exp(-tsp * 5.2) * 0.42
    splash_sig = (thud + spray).astype(np.float32)
    add_stereo(sfx, SFX_CUES["splash_sh02"], splash_sig, gain=0.95, pan=0.05)

    # 2. SH03 Fumikiri railway crossing bell (10.20 - 14.80s): iconic Japanese KAN-KAN-KAN!
    def bell_hit(dur=0.55):
        n = int(dur * SR)
        t = np.arange(n, dtype=np.float32) / SR
        s = (
            0.50 * np.sin(2 * math.pi * 692.0 * t) * np.exp(-t * 5.5)
            + 0.38 * np.sin(2 * math.pi * 748.0 * t) * np.exp(-t * 6.2)
            + 0.25 * np.sin(2 * math.pi * 1396.0 * t) * np.exp(-t * 9.5)
            + 0.16 * np.sin(2 * math.pi * 2120.0 * t) * np.exp(-t * 14.0)
        )
        return (s * np.minimum(1.0, t / 0.002)).astype(np.float32)

    for k in range(10):
        t_bell = SFX_CUES["fumikiri_sh03"] + k * 0.45
        if t_bell < 14.75:
            add_stereo(sfx, t_bell, bell_hit(), gain=0.14, pan=0.62)

    # 3. SH04-SH06 Sprint Wet Footsteps & Noren Cloth Rustles (15.1s - 32.8s)
    def footstep(wet=True, heavy=1.0):
        n = int(0.18 * SR)
        t = np.arange(n, dtype=np.float32) / SR
        heel = np.sin(2 * math.pi * (120.0 * np.exp(-t * 25.0) + 55.0) * t) * np.exp(-t * 24.0) * 0.18
        noise = bp_filter(rng.standard_normal(n).astype(np.float32), 900.0, 3800.0 if wet else 2200.0, order=2)
        noise *= np.minimum(1.0, t / 0.004) * np.exp(-t * (16.0 if wet else 26.0)) * (0.16 if wet else 0.08)
        return ((heel + noise) * heavy).astype(np.float32)

    t_step = 15.20
    alt = 0
    while t_step < 32.90:
        # Step faster up to 27s then slightly braced under viaduct
        step_dt = 0.27 if t_step < 27.0 else 0.32
        add_stereo(sfx, t_step, footstep(wet=True, heavy=0.85), gain=0.65, pan=(-0.12 if alt % 2 == 0 else 0.12))
        t_step += step_dt
        alt += 1

    # Noren cloth flutter whooshes as Renji sprints past storefronts
    for nw_t in (17.2, 20.1, 23.6):
        wn_n = int(0.42 * SR)
        tw = np.arange(wn_n, dtype=np.float32) / SR
        whoosh = bp_filter(rng.standard_normal(wn_n).astype(np.float32), 280.0, 1600.0, order=2)
        whoosh *= np.sin(math.pi * tw / 0.42) ** 1.5 * 0.16
        add_stereo(sfx, nw_t, whoosh, gain=1.0, pan=0.25 if nw_t < 21 else -0.25)

    # 4. SH06 Roaring Viaduct Commuter Train Pass-by (27.40 - 32.40s, stereo L->R pan)
    tr_dur = 5.0
    tr_n = int(tr_dur * SR)
    t_tr = np.arange(tr_n, dtype=np.float32) / SR
    tr_noise = rng.standard_normal(tr_n).astype(np.float32)
    rumble = lp_filter(tr_noise, 210.0, order=3) * 0.48
    wind_rush = bp_filter(tr_noise, 400.0, 2600.0, order=2) * 0.24
    # Rhythmic steel rail clack-clack ("ga-tan go-ton")
    clack = np.zeros(tr_n, dtype=np.float32)
    for kc in np.arange(0.35, 4.4, 0.36):
        for dbl in (0.0, 0.09):
            c_idx = int((kc + dbl) * SR)
            cn = int(0.08 * SR)
            if c_idx + cn < tr_n:
                tc = np.arange(cn, dtype=np.float32) / SR
                cl = bp_filter(rng.standard_normal(cn).astype(np.float32), 500.0, 1900.0, order=2) * np.exp(-tc * 34.0) * 0.45
                clack[c_idx:c_idx + cn] += cl
    # Swell envelope & stereo pan sweep -0.8 -> +0.85
    tr_env = np.sin(math.pi * np.clip(t_tr / tr_dur, 0.0, 1.0)) ** 1.15
    tr_mono = (rumble + wind_rush + clack) * tr_env
    pan_sweep = np.linspace(-0.80, 0.85, tr_n, dtype=np.float32)
    ang = (pan_sweep + 1.0) * (math.pi * 0.25)
    tr_stereo = np.stack([tr_mono * np.cos(ang), tr_mono * np.sin(ang)], axis=1)
    add_stereo(sfx, SFX_CUES["train_sh06"], tr_stereo, gain=0.90)

    # 5. SH07 Wet Steel Grate Skid (33.20s) + Slow-Mo Heartbeat + Bamboo Catch (35.80s)
    sk_n = int(0.65 * SR)
    tsk = np.arange(sk_n, dtype=np.float32) / SR
    skid_scrape = bp_filter(rng.standard_normal(sk_n).astype(np.float32), 650.0, 3200.0, order=3)
    skid_scrape *= np.minimum(1.0, tsk / 0.015) * np.exp(-tsk * 4.5) * 0.34
    grate_clang = (0.3 * np.sin(2 * math.pi * 310.0 * tsk) + 0.2 * np.sin(2 * math.pi * 528.0 * tsk)) * np.exp(-tsk * 14.0)
    add_stereo(sfx, SFX_CUES["skid_sh07"], (skid_scrape + grate_clang).astype(np.float32), gain=0.95, pan=-0.22)

    # Low slow-mo heartbeat thump ("lub-dub")
    def heartbeat():
        n = int(0.45 * SR)
        t = np.arange(n, dtype=np.float32) / SR
        p1 = np.sin(2 * math.pi * 52.0 * t) * np.exp(-t * 16.0)
        t2 = np.maximum(0.0, t - 0.16)
        p2 = np.where(t >= 0.16, np.sin(2 * math.pi * 46.0 * t2) * np.exp(-t2 * 18.0) * 0.72, 0.0)
        return ((p1 + p2) * 0.42).astype(np.float32)

    add_stereo(sfx, 34.05, heartbeat(), gain=0.95, pan=0.0)
    add_stereo(sfx, 34.95, heartbeat(), gain=0.80, pan=0.0)

    # Crisp bamboo lantern catch tap (35.80s)
    ct_n = int(0.28 * SR)
    tct = np.arange(ct_n, dtype=np.float32) / SR
    bamboo_tap = (
        0.45 * np.sin(2 * math.pi * 420.0 * tct) * np.exp(-tct * 28.0)
        + 0.30 * np.sin(2 * math.pi * 890.0 * tct) * np.exp(-tct * 34.0)
        + 0.20 * np.sin(2 * math.pi * 112.0 * tct) * np.exp(-tct * 22.0)
    )
    cloth_catch = bp_filter(rng.standard_normal(ct_n).astype(np.float32), 300.0, 1800.0, order=2) * np.exp(-tct * 18.0) * 0.18
    add_stereo(sfx, SFX_CUES["catch_sh07"], (bamboo_tap + cloth_catch).astype(np.float32), gain=0.95, pan=-0.10)

    # 6. SH09 Slow Reverent Footsteps on Wet Stone under Torii (42.3 - 46.7s)
    for idx_s, ts_w in enumerate(np.arange(42.35, 46.60, 0.54)):
        add_stereo(sfx, float(ts_w), footstep(wet=True, heavy=0.55), gain=0.55, pan=(-0.08 if idx_s % 2 == 0 else 0.08))

    # 7. SH10 Suzu Shrine Bell Rattle (49.00s) + Two Sharp Shinto Claps (51.30s & 51.95s)
    bz_n = int(1.65 * SR)
    tbz = np.arange(bz_n, dtype=np.float32) / SR
    suzu = np.zeros(bz_n, dtype=np.float32)
    for r_i in range(14):
        rt = r_i * 0.095 + rng.uniform(-0.015, 0.015)
        rn = int(0.24 * SR)
        ri = int(max(0, rt) * SR)
        if ri + rn < bz_n:
            tr = np.arange(rn, dtype=np.float32) / SR
            ring = (
                0.4 * np.sin(2 * math.pi * rng.uniform(2100, 2600) * tr)
                + 0.35 * np.sin(2 * math.pi * rng.uniform(3400, 4200) * tr)
                + 0.25 * np.sin(2 * math.pi * rng.uniform(4900, 5800) * tr)
            ) * np.exp(-tr * 16.0)
            suzu[ri:ri + rn] += ring * (1.0 - 0.55 * (r_i / 14.0))
    add_stereo(sfx, SFX_CUES["bell_sh10"], (suzu * 0.24).astype(np.float32), gain=0.90, pan=0.14)

    def shinto_clap():
        n = int(0.85 * SR)
        t = np.arange(n, dtype=np.float32) / SR
        crack = bp_filter(rng.standard_normal(n).astype(np.float32), 700.0, 5200.0, order=2) * np.exp(-t * 42.0) * 0.65
        snap_body = bp_filter(rng.standard_normal(n).astype(np.float32), 300.0, 1400.0, order=2) * np.exp(-t * 28.0) * 0.35
        # Courtyard stone echo tail
        tail = bp_filter(rng.standard_normal(n).astype(np.float32), 450.0, 2400.0, order=2) * np.exp(-np.maximum(0.0, t - 0.04) * 5.8) * 0.14
        tail[:int(0.04 * SR)] = 0.0
        return (crack + snap_body + tail).astype(np.float32)

    add_stereo(sfx, SFX_CUES["clap1_sh10"], shinto_clap(), gain=0.92, pan=-0.06)
    add_stereo(sfx, SFX_CUES["clap2_sh10"], shinto_clap(), gain=0.95, pan=0.06)

    # 8. SH11 Kitsunebi Ignition Bloom (53.05s): warm FWOOSH + ascending spiritual harmonic shimmer
    ig_n = int(2.20 * SR)
    tig = np.arange(ig_n, dtype=np.float32) / SR
    fwoosh = bp_filter(rng.standard_normal(ig_n).astype(np.float32), 160.0, 1250.0, order=2)
    fwoosh *= np.minimum(1.0, tig / 0.12) * np.exp(-tig * 2.2) * 0.42
    shimmer = (
        0.22 * np.sin(2 * math.pi * 587.33 * tig)
        + 0.18 * np.sin(2 * math.pi * 880.00 * tig)
        + 0.14 * np.sin(2 * math.pi * 1174.66 * tig)
    ) * np.minimum(1.0, tig / 0.18) * np.exp(-tig * 1.35) * 0.30
    add_stereo(sfx, SFX_CUES["kitsunebi_ignite_sh11"], (fwoosh + shimmer).astype(np.float32), gain=0.95, pan=0.0)

    # 9. SH12 Edo Glass Fūrin Wind Chime (61.50s)
    fr_n = int(2.60 * SR)
    tfr = np.arange(fr_n, dtype=np.float32) / SR
    furin = (
        0.55 * np.sin(2 * math.pi * 2948.0 * tfr) * np.exp(-tfr * 2.3)
        + 0.32 * np.sin(2 * math.pi * 5860.0 * tfr) * np.exp(-tfr * 4.2)
        + 0.18 * np.sin(2 * math.pi * 4320.0 * tfr) * np.exp(-tfr * 3.1)
    ) * np.minimum(1.0, tfr / 0.003) * 0.24
    # Gentle second tiny chime brush at 62.35s
    add_stereo(sfx, SFX_CUES["furin_sh12"], furin.astype(np.float32), gain=0.90, pan=0.22)
    add_stereo(sfx, SFX_CUES["furin_sh12"] + 0.85, (furin * 0.45).astype(np.float32), gain=0.80, pan=-0.18)

    return sfx


def synth_musical_score(rng):
    """Original Japanese Twilight Score (D Yo / Hirajoshi pentatonic: D, E, G, A, B)."""
    mus = np.zeros((N_SAMPLES, 2), dtype=np.float32)
    t_all = np.arange(N_SAMPLES, dtype=np.float32) / SR

    def add_warm_pad(start_s, dur_s, freqs, amp=0.06):
        n = int(dur_s * SR)
        t = np.arange(n, dtype=np.float32) / SR
        env = np.minimum(1.0, t / 0.85) * np.minimum(1.0, (dur_s - t) / 1.1)
        sig_l = np.zeros(n, dtype=np.float32)
        sig_r = np.zeros(n, dtype=np.float32)
        for fi, f in enumerate(freqs):
            vib = 0.002 * np.sin(2 * math.pi * (4.2 + 0.3 * fi) * t)
            ph_l = 2 * math.pi * f * (1.0 - 0.0012 + vib) * t
            ph_r = 2 * math.pi * f * (1.0 + 0.0012 + vib) * t
            sig_l += (0.72 * np.sin(ph_l) + 0.20 * np.sin(2 * ph_l) + 0.08 * np.sin(3 * ph_l)) / len(freqs)
            sig_r += (0.72 * np.sin(ph_r) + 0.20 * np.sin(2 * ph_r) + 0.08 * np.sin(3 * ph_r)) / len(freqs)
        stereo = np.stack([sig_l * env * amp, sig_r * env * amp], axis=1)
        add_stereo(mus, start_s, stereo, gain=1.0)

    # Act I (0-15s): Mysterious twilight drone & sparse gentle koto notes
    add_warm_pad(0.0, 14.8, [146.83, 220.00, 293.66], amp=0.055)
    act1_koto = [
        (0.20, 293.66, 3.0, -0.30, 0.14),   # D4
        (2.35, 329.63, 2.8, 0.25, 0.12),    # E4
        (5.10, 440.00, 3.2, -0.20, 0.15),   # A4
        (7.40, 392.00, 2.8, 0.30, 0.13),    # G4
        (9.80, 293.66, 3.2, 0.0, 0.15),     # D4
        (13.85, 493.88, 2.4, 0.20, 0.13),   # B4 resolve after Renji's line
    ]
    for ts, f, dur, p, g in act1_koto:
        add_stereo(mus, ts, karplus_koto(f, dur_s=dur, brightness=0.38, rng=rng), gain=g, pan=p)

    # Act II Chase (15.0-33.2s): Low taiko pulse + rhythmic pentatonic ostinato (drops out for SH07 slow-mo!)
    def taiko_hit(freq=68.0, dur=0.45):
        n = int(dur * SR)
        t = np.arange(n, dtype=np.float32) / SR
        f = freq * (1.0 + 0.7 * np.exp(-t * 28.0))
        ph = np.cumsum(f / SR) * 2.0 * math.pi
        body = np.sin(ph) * np.exp(-t * 7.5) * 0.55
        skin = bp_filter(rng.standard_normal(n).astype(np.float32), 180.0, 900.0, order=2) * np.exp(-t * 24.0) * 0.25
        return (body + skin).astype(np.float32)

    chase_notes = [293.66, 329.63, 392.00, 440.00, 392.00, 329.63, 493.88, 440.00]
    beat_dt = 0.375  # 160 BPM energetic drive
    t_b = 15.00
    b_i = 0
    while t_b < 33.0:
        if b_i % 2 == 0:
            add_stereo(mus, t_b, taiko_hit(66.0 if b_i % 4 == 0 else 78.0), gain=0.22 if t_b > 21.0 else 0.16, pan=0.0)
        f_n = chase_notes[b_i % len(chase_notes)] * (1.0 if t_b < 24.0 else 1.5)
        add_stereo(mus, t_b, karplus_koto(f_n, dur_s=0.9, brightness=0.62, rng=rng), gain=0.14, pan=0.35 * math.sin(b_i))
        t_b += beat_dt
        b_i += 1

    # Breath recovery SH08-SH09 (36.5-48.2s): Tender reflective warmth before prayer silence
    add_warm_pad(36.5, 11.5, [146.83, 220.00, 329.63, 440.00], amp=0.050)
    for ts, f, p in [(37.2, 293.66, -0.25), (39.4, 392.00, 0.22), (42.8, 440.00, -0.18), (45.2, 587.33, 0.20)]:
        add_stereo(mus, ts, karplus_koto(f, dur_s=3.2, brightness=0.35, rng=rng), gain=0.14, pan=p)

    # Note: 48.5 - 53.05s stays quiet for sacred bell + claps + breathless stillness!

    # Act III Kitsunebi Awakening & Finale (53.05 - 64.90s): Warm radiant emotional Japanese swell
    add_warm_pad(53.05, 11.75, [146.83, 220.00, 293.66, 440.00, 587.33], amp=0.115)
    add_warm_pad(54.20, 10.50, [246.94, 329.63, 659.25], amp=0.065)  # E/B luminous upper fifths
    finale_arp = [
        (53.12, 293.66, -0.35, 0.16), (53.34, 440.00, -0.15, 0.16), (53.56, 587.33, 0.15, 0.18),
        (53.78, 659.25, 0.35, 0.18),  (54.05, 880.00, 0.0, 0.19),   (54.45, 783.99, -0.25, 0.16),
        (56.00, 587.33, -0.30, 0.13), (57.40, 659.25, 0.25, 0.13),  (59.10, 880.00, 0.0, 0.19),
        (59.55, 783.99, -0.20, 0.17), (60.10, 659.25, 0.22, 0.17),  (60.85, 587.33, -0.15, 0.18),
        (62.20, 440.00, 0.18, 0.16),  (63.10, 587.33, 0.0, 0.15),
    ]
    for ts, f, p, g in finale_arp:
        add_stereo(mus, ts, karplus_koto(f, dur_s=3.4, brightness=0.48, rng=rng), gain=g, pan=p)

    # Clean fade-out last 0.6s
    fade_n = int(0.6 * SR)
    mus[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)[:, None]
    return mus


def build_ducking_envelope(vo_timings):
    env = np.ones(N_SAMPLES, dtype=np.float32)
    t_all = np.arange(N_SAMPLES, dtype=np.float32) / SR
    duck_target = 10.0 ** (-7.5 / 20.0)  # -7.5 dB during speech for crystal-clear VO
    for line in vo_timings["lines"]:
        s = max(0.0, float(line["start_s"]) - 0.12)
        e = min(TOTAL_DURATION, float(line["end_s"]) + 0.18)
        in_win = (t_all >= s) & (t_all <= e)
        w = np.ones(N_SAMPLES, dtype=np.float32)
        w[in_win] = duck_target
        # Smooth ramps 120ms in / 200ms out
        r_in = (t_all >= s - 0.12) & (t_all < s)
        if np.any(r_in):
            u = (t_all[r_in] - (s - 0.12)) / 0.12
            w[r_in] = 1.0 + (duck_target - 1.0) * (0.5 - 0.5 * np.cos(math.pi * u))
        r_out = (t_all > e) & (t_all <= e + 0.22)
        if np.any(r_out):
            u = (t_all[r_out] - e) / 0.22
            w[r_out] = duck_target + (1.0 - duck_target) * (0.5 - 0.5 * np.cos(math.pi * u))
        env = np.minimum(env, w)
    return env[:, None]


def main():
    os.makedirs(AUDIO_DIR, exist_ok=True)
    vo_wav_path = os.path.join(AUDIO_DIR, "omagatoki_vo_65s.wav")
    timings_path = os.path.join(AUDIO_DIR, "vo_timings.json")
    raw_mix_path = os.path.join(AUDIO_DIR, "_raw_master_mix.wav")
    master_wav = os.path.join(AUDIO_DIR, "omagatoki_master_65s.wav")
    master_m4a = os.path.join(AUDIO_DIR, "omagatoki_master_65s.m4a")

    with open(timings_path, "r", encoding="utf-8") as f:
        vo_timings = json.load(f)

    vo = read_wav_stereo(vo_wav_path)
    if vo.shape[0] < N_SAMPLES:
        vo = np.pad(vo, ((0, N_SAMPLES - vo.shape[0]), (0, 0)))
    else:
        vo = vo[:N_SAMPLES]

    rng = np.random.default_rng(2026)
    amb = synth_ambience(rng)
    hero = synth_hero_sfx(rng)
    score = synth_musical_score(rng)

    duck = build_ducking_envelope(vo_timings)
    bed = (amb + hero * 0.95 + score * 0.90) * duck

    # Final gentle musical soft-knee limiter (tames transient peaks > 0.72 so loudnorm hits -14.0 LUFS cleanly)
    mix = vo * 1.05 + bed
    peak = float(np.max(np.abs(mix)))
    if peak > 0.72:
        mix = 0.72 * np.tanh(mix / 0.72)

    # Hard fade to zero on last 250ms to prevent end click
    end_f = int(0.25 * SR)
    mix[-end_f:] *= np.linspace(1.0, 0.0, end_f, dtype=np.float32)[:, None]

    write_wav_stereo(raw_mix_path, mix)
    print(f"Wrote pre-master WAV: {raw_mix_path} (pre-norm peak={peak:.3f})")

    # Two-pass ffmpeg loudnorm (-14 LUFS, -1.0 dBTP)
    p1 = subprocess.run(
        [
            "ffmpeg", "-y", "-i", raw_mix_path,
            "-af", "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json",
            "-f", "null", "NUL",
        ],
        capture_output=True, text=True, check=True,
    )
    js_start = p1.stderr.rfind("{")
    js_end = p1.stderr.find("}", js_start) + 1
    stats = json.loads(p1.stderr[js_start:js_end])
    ln_filter = (
        f"loudnorm=I=-14:TP=-1.0:LRA=11:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}:linear=true"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", raw_mix_path,
            "-af", f"{ln_filter},apad=whole_dur={TOTAL_DURATION:.3f},atrim=0:{TOTAL_DURATION:.3f}",
            "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", master_wav,
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", master_wav,
            "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2", master_m4a,
        ],
        check=True,
    )
    if os.path.exists(raw_mix_path):
        os.remove(raw_mix_path)
    print("Mastered:", master_wav, "and", master_m4a)


if __name__ == "__main__":
    main()
