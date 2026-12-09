#!/usr/bin/env python3
"""GPU batch TTS worker using F5-TTS inside the dedicated .venv_tts environment."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _configure_ffmpeg(ffmpeg_path: str | None) -> None:
    if not ffmpeg_path:
        return
    ffmpeg_exe = Path(ffmpeg_path).resolve()
    ffmpeg_dir = str(ffmpeg_exe.parent)
    current_path = os.environ.get("PATH", "")
    if ffmpeg_dir not in current_path.split(os.pathsep):
        os.environ["PATH"] = ffmpeg_dir + os.pathsep + current_path

    # pydub reads AudioSegment.converter and searches PATH for ffmpeg/ffprobe
    from pydub import AudioSegment

    AudioSegment.converter = str(ffmpeg_exe)


def main() -> None:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="Batch synthesize cues with F5-TTS on GPU")
    parser.add_argument("--jobs", type=Path, required=True, help="Path to JSON job manifest")
    parser.add_argument("--ffmpeg", type=str, default=None, help="Optional path to ffmpeg executable")
    parser.add_argument("--device", type=str, default="cuda:0", help="PyTorch device string")
    args = parser.parse_args()

    _configure_ffmpeg(args.ffmpeg)

    payload = json.loads(args.jobs.read_text(encoding="utf-8"))
    ref_audio = str(payload["ref_audio"])
    ref_text = str(payload["ref_text"])
    speed = float(payload.get("speed", 0.93))
    nfe_step = int(payload.get("nfe_step", 32))
    cfg_strength = float(payload.get("cfg_strength", 2.0))
    seed = payload.get("seed", 42)
    jobs = list(payload.get("jobs", []))

    if not jobs:
        print("[f5] No jobs to synthesize.")
        return

    from f5_tts.api import F5TTS

    print(f"[f5] Loading F5TTS_v1_Base on {args.device}...", flush=True)
    f5 = F5TTS(model="F5TTS_v1_Base", device=args.device)

    total = len(jobs)
    for idx, job in enumerate(jobs, start=1):
        out_wav = Path(job["out_wav"])
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        gen_text = str(job["text"]).strip()
        job_seed = job.get("seed", seed)
        job_speed = float(job.get("speed", speed))
        f5.infer(
            ref_file=ref_audio,
            ref_text=ref_text,
            gen_text=gen_text,
            speed=job_speed,
            nfe_step=nfe_step,
            cfg_strength=cfg_strength,
            remove_silence=False,
            file_wave=str(out_wav),
            seed=job_seed,
        )
        print(f"[f5] {idx}/{total} -> {out_wav.name}", flush=True)


if __name__ == "__main__":
    main()
