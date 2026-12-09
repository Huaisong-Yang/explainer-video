#!/usr/bin/env python3
"""End-to-end orchestrator for the explainer-video skill."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from generate_audio import generate_auditions, generate_audio
from render_video import render_all_scenes, render_cover, render_previews
from synthesize_bgm import synthesize_audition_bgm, synthesize_bgm


def main() -> None:
    parser = argparse.ArgumentParser(description="Animated Narrated Explainer Video Pipeline")
    parser.add_argument("--storyboard", type=Path, required=True, help="Path to storyboard.json")
    parser.add_argument(
        "--mode",
        choices=["preview", "audition", "audio", "render"],
        default="preview",
        help="preview: keyframe PNGs + cover; audition: voice & BGM samples; audio: TTS + SRT + BGM; render: full 1080p MP4",
    )
    parser.add_argument("--engine", choices=["edge", "gemini", "f5", "auto"], default="edge")
    parser.add_argument("--voice", default="zh-CN-YunjianNeural")
    parser.add_argument("--rate", default="-6%")
    parser.add_argument("--pitch", default="-2Hz")
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--bgm", type=Path, default=None, help="Optional custom BGM audio file")
    parser.add_argument("--no-burn-subtitles", action="store_true")
    parser.add_argument("--force-audio", action="store_true")
    parser.add_argument("--browser", type=str, default=None)
    args = parser.parse_args()

    storyboard = json.loads(args.storyboard.read_text(encoding="utf-8"))
    slug = storyboard["slug"]
    out_dir = Path("output") / slug
    work_dir = out_dir / "_work"

    if args.mode == "preview":
        render_previews(args.storyboard, browser_path=args.browser)
        return

    if args.mode == "audition":
        generate_auditions(args.storyboard)
        synthesize_audition_bgm(out_dir / "audition" / "audition_bgm_guqin.mp3", duration_sec=24.0)
        return

    manifest_path = generate_audio(
        args.storyboard,
        engine=args.engine,
        voice=args.voice,
        rate=args.rate,
        pitch=args.pitch,
        force=args.force_audio,
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    if args.bgm and args.bgm.exists():
        bgm_path = args.bgm
    else:
        bgm_path = work_dir / "bgm.wav"
        scenes = manifest.get("scenes", [])
        divider_chimes = [
            float(s["start_sec"]) + 0.15
            for s in scenes
            if s.get("type") in ("cover_intro", "chapter_card")
        ]
        chimes = divider_chimes if divider_chimes else [float(s["start_sec"]) + 0.15 for s in scenes]
        mute_windows = [
            (float(c["global_start_sec"]), float(c["global_end_sec"]))
            for s in manifest.get("scenes", [])
            for c in s.get("cues", [])
            if c.get("mute_bgm")
        ]
        synthesize_bgm(
            float(manifest["total_duration_sec"]),
            bgm_path,
            chime_times=chimes,
            mute_windows=mute_windows,
        )

    if args.mode == "audio":
        return

    render_cover(args.storyboard, browser_path=args.browser)
    render_all_scenes(
        args.storyboard,
        manifest_path,
        bgm_path,
        fps=args.fps,
        workers=args.workers,
        burn_subtitles=not args.no_burn_subtitles,
        browser_path=args.browser,
    )


if __name__ == "__main__":
    main()
