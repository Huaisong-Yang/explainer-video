#!/usr/bin/env python3
"""Pure-Python meditative ambient BGM synthesizer (48kHz stereo WAV).

Synthesizes a warm Om-frequency harmonic drone (136.1 Hz fundamental, gentle
fifth & octave) layered with soft Tibetan singing bowl chimes triggered at
scene transitions. Uses only the Python standard library (`math`, `struct`, `wave`).
"""

from __future__ import annotations

import argparse
import array
import json
import math
import wave
from pathlib import Path

SAMPLE_RATE = 48000


def synthesize_bgm(
    duration_sec: float,
    out_path: Path,
    chime_times: list[float] | None = None,
) -> Path:
    """Synthesize a calm meditative ambient soundscape and write 48kHz stereo WAV."""
    total_samples = max(SAMPLE_RATE, int(round(duration_sec * SAMPLE_RATE)))
    chimes = sorted(t for t in (chime_times or [0.0]) if 0.0 <= t < duration_sec - 1.5)

    # Precompute phase steps
    two_pi = 2.0 * math.pi
    f_om = 136.10  # Traditional C# Om frequency
    f_fifth = 204.15
    f_sub = 68.05
    f_oct = 272.20

    # Singing bowl partials (subtle harmonic overtones)
    b_p1 = 272.20
    b_p2 = 750.80
    b_p3 = 1468.00

    fade_in_samples = int(2.2 * SAMPLE_RATE)
    fade_out_samples = int(3.2 * SAMPLE_RATE)
    chime_window = int(6.5 * SAMPLE_RATE)
    chime_sample_indices = [int(round(t * SAMPLE_RATE)) for t in chimes]

    pcm = array.array("h")
    chunk_size = 48000  # 1 second chunks for fast processing & memory safety

    # Pre-build chime lookup pointer
    chime_ptr = 0
    n_chimes = len(chime_sample_indices)

    for start_idx in range(0, total_samples, chunk_size):
        end_idx = min(total_samples, start_idx + chunk_size)
        while chime_ptr < n_chimes and chime_sample_indices[chime_ptr] + chime_window < start_idx:
            chime_ptr += 1

        # Active chimes that overlap this chunk
        active_chimes: list[int] = []
        k = chime_ptr
        while k < n_chimes and chime_sample_indices[k] < end_idx:
            active_chimes.append(chime_sample_indices[k])
            k += 1

        for i in range(start_idx, end_idx):
            t = i / SAMPLE_RATE

            # Slow breathing LFO (12s period)
            breath = 0.78 + 0.22 * math.sin(two_pi * (1.0 / 12.0) * t - 0.5)
            # Gentle stereo drift (18s period)
            pan_mod = 0.08 * math.sin(two_pi * (1.0 / 18.0) * t)

            drone = (
                0.42 * math.sin(two_pi * f_om * t)
                + 0.20 * math.sin(two_pi * f_sub * t)
                + 0.14 * math.sin(two_pi * f_fifth * t + 0.3 * math.sin(two_pi * 0.15 * t))
                + 0.06 * math.sin(two_pi * f_oct * t)
            ) * breath * 0.22

            bowl_l = 0.0
            bowl_r = 0.0
            for c_start in active_chimes:
                dt_samples = i - c_start
                if 0 <= dt_samples < chime_window:
                    dt = dt_samples / SAMPLE_RATE
                    attack = min(1.0, dt / 0.035)
                    env_low = attack * math.exp(-dt * 0.72)
                    env_mid = attack * math.exp(-dt * 1.15)
                    env_hi = attack * math.exp(-dt * 1.85)
                    shimmer = 1.0 + 0.12 * math.sin(two_pi * 1.6 * dt)
                    val = (
                        0.45 * env_low * math.sin(two_pi * b_p1 * dt) * shimmer
                        + 0.22 * env_mid * math.sin(two_pi * b_p2 * dt)
                        + 0.08 * env_hi * math.sin(two_pi * b_p3 * dt)
                    ) * 0.24
                    bowl_l += val * 0.96
                    bowl_r += val * 1.04

            env = 1.0
            if i < fade_in_samples:
                env *= i / fade_in_samples
            rem = total_samples - 1 - i
            if rem < fade_out_samples:
                env *= rem / fade_out_samples

            left = (drone * (1.0 - pan_mod) + bowl_l) * env
            right = (drone * (1.0 + pan_mod) + bowl_r) * env

            l_int = max(-32767, min(32767, int(left * 32767)))
            r_int = max(-32767, min(32767, int(right * 32767)))
            pcm.append(l_int)
            pcm.append(r_int)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())

    print(f"[saved] {out_path} ({duration_sec:.2f}s, {len(chimes)} bowl chimes)")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthesize meditative ambient BGM")
    parser.add_argument("--manifest", type=Path, required=True, help="Path to audio_manifest.json")
    parser.add_argument("--out", type=Path, required=True, help="Output WAV path")
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    duration = float(manifest["total_duration_sec"])
    chimes = [float(s["start_sec"]) + 0.15 for s in manifest.get("scenes", [])]
    synthesize_bgm(duration, args.out, chime_times=chimes)


if __name__ == "__main__":
    main()
