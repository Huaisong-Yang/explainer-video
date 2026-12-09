#!/usr/bin/env python3
"""Pure-Python meditative ambient BGM synthesizer (48kHz stereo WAV).

Combines Karplus-Strong sparse pentatonic guqin-style plucked harmonics, a soft
warm Om-frequency harmonic pad, and gentle Tibetan singing-bowl chimes at scene
transitions. Zero external audio dependencies (`math`, `random`, `array`, `wave`).
"""

from __future__ import annotations

import argparse
import array
import json
import math
import random
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg

SAMPLE_RATE = 48000

# D-pentatonic meditative scale frequencies (Hz): D3, E3, F#3, A3, B3, D4, E4, A4
PENTATONIC_HZ = [146.83, 164.81, 185.00, 220.00, 246.94, 293.66, 329.63, 440.00]


def _karplus_strong_pluck(freq_hz: float, dur_sec: float, amp: float, rng: random.Random) -> list[float]:
    """Synthesize a warm, mellow guqin-like plucked harmonic note."""
    n_samples = int(dur_sec * SAMPLE_RATE)
    period = max(2, int(round(SAMPLE_RATE / freq_hz)))

    # Smooth initial noise excitation via 3-pass moving average for warm silk-string tone
    buf = [rng.uniform(-1.0, 1.0) for _ in range(period)]
    for _ in range(3):
        buf = [0.25 * buf[(i - 1) % period] + 0.5 * buf[i] + 0.25 * buf[(i + 1) % period] for i in range(period)]

    out = [0.0] * n_samples
    decay = 0.9978 if freq_hz < 250 else 0.9968
    attack_len = int(0.018 * SAMPLE_RATE)
    tail_len = int(0.4 * SAMPLE_RATE)

    idx = 0
    for i in range(n_samples):
        nxt = (idx + 1) % period
        val = decay * 0.5 * (buf[idx] + buf[nxt])
        buf[idx] = val
        idx = nxt

        env = 1.0
        if i < attack_len:
            env = i / attack_len
        elif i > n_samples - tail_len:
            env = max(0.0, (n_samples - i) / tail_len)
        out[i] = val * amp * env
    return out


def _mute_gain(t: float, mute_windows: list[tuple[float, float]]) -> float:
    """Return smooth 0..1 gain factor, ramping down 0.6s before and up 0.8s after mute windows."""
    if not mute_windows:
        return 1.0
    gain = 1.0
    fade_down = 0.60
    fade_up = 0.80
    for start_t, end_t in mute_windows:
        if start_t <= t <= end_t:
            return 0.0
        if start_t - fade_down <= t < start_t:
            gain = min(gain, max(0.0, (start_t - t) / fade_down))
        elif end_t < t <= end_t + fade_up:
            gain = min(gain, max(0.0, (t - end_t) / fade_up))
    return gain


def synthesize_bgm(
    duration_sec: float,
    out_path: Path,
    chime_times: list[float] | None = None,
    mute_windows: list[tuple[float, float]] | None = None,
) -> Path:
    """Synthesize a sparse guqin + warm Om pad + bowl chime soundscape (48kHz stereo WAV)."""
    total_samples = max(SAMPLE_RATE, int(round(duration_sec * SAMPLE_RATE)))
    chimes = sorted(t for t in (chime_times or [0.0]) if 0.0 <= t < duration_sec - 1.5)
    mutes = sorted(mute_windows or [])
    rng = random.Random(20261209)

    two_pi = 2.0 * math.pi
    f_om = 146.83  # D3 tuned to match pentatonic guqin resonance
    f_fifth = 220.00
    f_sub = 73.42

    # Bowl partials tuned gently
    b_p1 = 293.66
    b_p2 = 798.50
    b_p3 = 1560.0

    # Schedule sparse meditative guqin notes every ~3.2–5.2s
    pluck_buf_l = [0.0] * total_samples
    pluck_buf_r = [0.0] * total_samples
    pattern = [0, 3, 4, 2, 5, 3, 1, 0, 4, 6, 5, 3]
    t_cursor = 1.4
    p_idx = 0
    while t_cursor < duration_sec - 2.5:
        freq = PENTATONIC_HZ[pattern[p_idx % len(pattern)]]
        note = _karplus_strong_pluck(freq, dur_sec=4.8, amp=0.14, rng=rng)
        pan = 0.5 + 0.16 * math.sin(p_idx * 1.3)
        start_s = int(t_cursor * SAMPLE_RATE)
        end_s = min(total_samples, start_s + len(note))
        for k in range(end_s - start_s):
            s_val = note[k]
            pluck_buf_l[start_s + k] += s_val * (1.0 - pan * 0.35)
            pluck_buf_r[start_s + k] += s_val * (0.65 + pan * 0.35)
        t_cursor += 3.4 + (p_idx % 3) * 0.9
        p_idx += 1

    fade_in_samples = int(2.2 * SAMPLE_RATE)
    fade_out_samples = int(3.2 * SAMPLE_RATE)
    chime_window = int(6.0 * SAMPLE_RATE)
    chime_sample_indices = [int(round(t * SAMPLE_RATE)) for t in chimes]

    pcm = array.array("h")
    chunk_size = 48000
    chime_ptr = 0
    n_chimes = len(chime_sample_indices)

    for start_idx in range(0, total_samples, chunk_size):
        end_idx = min(total_samples, start_idx + chunk_size)
        while chime_ptr < n_chimes and chime_sample_indices[chime_ptr] + chime_window < start_idx:
            chime_ptr += 1

        active_chimes: list[int] = []
        k = chime_ptr
        while k < n_chimes and chime_sample_indices[k] < end_idx:
            active_chimes.append(chime_sample_indices[k])
            k += 1

        for i in range(start_idx, end_idx):
            t = i / SAMPLE_RATE
            breath = 0.72 + 0.28 * math.sin(two_pi * (1.0 / 13.0) * t - 0.5)
            pan_mod = 0.06 * math.sin(two_pi * (1.0 / 19.0) * t)

            # Soft low-frequency ambient pad (much gentler than raw sine drone)
            pad = (
                0.36 * math.sin(two_pi * f_om * t)
                + 0.22 * math.sin(two_pi * f_sub * t)
                + 0.10 * math.sin(two_pi * f_fifth * t)
            ) * breath * 0.11

            bowl_l = 0.0
            bowl_r = 0.0
            for c_start in active_chimes:
                dt_samples = i - c_start
                if 0 <= dt_samples < chime_window:
                    dt = dt_samples / SAMPLE_RATE
                    attack = min(1.0, dt / 0.04)
                    env_low = attack * math.exp(-dt * 0.78)
                    env_mid = attack * math.exp(-dt * 1.25)
                    env_hi = attack * math.exp(-dt * 2.10)
                    shimmer = 1.0 + 0.10 * math.sin(two_pi * 1.5 * dt)
                    val = (
                        0.42 * env_low * math.sin(two_pi * b_p1 * dt) * shimmer
                        + 0.18 * env_mid * math.sin(two_pi * b_p2 * dt)
                        + 0.06 * env_hi * math.sin(two_pi * b_p3 * dt)
                    ) * 0.16
                    bowl_l += val * 0.96
                    bowl_r += val * 1.04

            env = 1.0
            if i < fade_in_samples:
                env *= i / fade_in_samples
            rem = total_samples - 1 - i
            if rem < fade_out_samples:
                env *= rem / fade_out_samples
            if mutes:
                env *= _mute_gain(t, mutes)

            left = (pad * (1.0 - pan_mod) + pluck_buf_l[i] + bowl_l) * env
            right = (pad * (1.0 + pan_mod) + pluck_buf_r[i] + bowl_r) * env

            pcm.append(max(-32767, min(32767, int(left * 32767))))
            pcm.append(max(-32767, min(32767, int(right * 32767))))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())

    print(f"[saved] {out_path} ({duration_sec:.2f}s, {len(chimes)} bowl chimes, guqin+pad)")
    return out_path


def synthesize_audition_bgm(out_mp3: Path, duration_sec: float = 24.0) -> Path:
    """Export a 24s audition MP3 of the upgraded guqin + bowl BGM."""
    tmp_wav = out_mp3.with_suffix(".wav")
    synthesize_bgm(duration_sec, tmp_wav, chime_times=[0.5, 12.5])
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([ff, "-y", "-i", str(tmp_wav), "-b:a", "192k", str(out_mp3)], check=True, capture_output=True)
    tmp_wav.unlink(missing_ok=True)
    print(f"[audition] {out_mp3.name}")
    return out_mp3


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthesize meditative guqin & bowl BGM")
    parser.add_argument("--manifest", type=Path, required=True, help="Path to audio_manifest.json")
    parser.add_argument("--out", type=Path, required=True, help="Output WAV path")
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    duration = float(manifest["total_duration_sec"])
    chimes = [float(s["start_sec"]) + 0.15 for s in manifest.get("scenes", [])]
    synthesize_bgm(duration, args.out, chime_times=chimes)


if __name__ == "__main__":
    main()
