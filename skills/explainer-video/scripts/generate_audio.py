#!/usr/bin/env python3
"""Generate per-cue voiceover narration, external chant integration, exact timing manifest, and UTF-8 SRT subtitles."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg
from dotenv import load_dotenv

VOCAL_MASTER_AF = (
    "highpass=f=75,"
    "equalizer=f=220:width_type=o:width=1.2:g=2.0,"
    "equalizer=f=4200:width_type=o:width=1.0:g=-1.8,"
    "acompressor=threshold=-20dB:ratio=2.5:attack=10:release=120,"
    "loudnorm=I=-16:TP=-1.5:LRA=11"
)

EXTERNAL_NORM_AF = "loudnorm=I=-16:TP=-1.5:LRA=11"
EXTERNAL_REVERB_NORM_AF = "aecho=0.8:0.88:42|84:0.16|0.09,loudnorm=I=-16:TP=-1.5:LRA=11"

AUDITION_VOICES = [
    ("yunjian", "zh-CN-YunjianNeural", "-6%", "-2Hz", "沉稳浑厚纪录片男声"),
    ("yunxi", "zh-CN-YunxiNeural", "-6%", "-2Hz", "温和叙事男声"),
    ("yunjhe", "zh-TW-YunJheNeural", "-5%", "-2Hz", "温润书卷台湾男声"),
    ("xiaoxiao", "zh-CN-XiaoxiaoNeural", "-6%", "-1Hz", "知性温润女声"),
]

AUDITION_SAMPLE_TEXT = (
    "眼前这四十三字古本，是汉传唐密流传千年的秽迹金刚咒。"
    "古人借由汉字谐音，把梵语咒音完整保留下来。"
    "而在咒文深处，正藏着唯识学转识成智的修心密码。"
)


def get_ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def run_ffmpeg(args: list[str]) -> None:
    ffmpeg = get_ffmpeg()
    proc = subprocess.run(
        [ffmpeg, "-y", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}):\n{proc.stderr}")


def probe_duration(media_path: Path) -> float:
    """Return exact duration in seconds using ffmpeg -i."""
    ffmpeg = get_ffmpeg()
    proc = subprocess.run(
        [ffmpeg, "-i", str(media_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if not m:
        return 0.0
    h, mn, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return h * 3600.0 + mn * 60.0 + s


def make_silence_wav(out_path: Path, duration_sec: float, sample_rate: int = 48000) -> None:
    """Write a silent 48kHz stereo 16-bit PCM WAV file."""
    n_frames = max(1, int(round(duration_sec * sample_rate)))
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00\x00\x00" * n_frames)


def _format_srt_ts(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs = ms_total // 3_600_000
    rem = ms_total % 3_600_000
    mins = rem // 60_000
    rem %= 60_000
    secs = rem // 1000
    ms = rem % 1000
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


async def _edge_tts_save(text: str, out_path: Path, voice: str, rate: str, pitch: str) -> None:
    import edge_tts

    proxy = (
        os.getenv("HTTPS_PROXY")
        or os.getenv("https_proxy")
        or os.getenv("HTTP_PROXY")
        or os.getenv("http_proxy")
    )
    communicate = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate,
        pitch=pitch,
        proxy=proxy,
    )
    await communicate.save(str(out_path))


def _gemini_tts_save(text: str, out_path: Path, voice_name: str = "Charon") -> None:
    from google import genai
    from google.genai import types

    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY for Gemini TTS")

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-2.5-flash-preview-tts",
        contents=f"Read this narration calmly, clearly, and authoritatively:\n{text}",
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                )
            ),
        ),
    )
    pcm_bytes = response.candidates[0].content.parts[0].inline_data.data
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(pcm_bytes)


async def _synthesize_cue_with_retry(
    text: str,
    raw_path: Path,
    engine: str,
    voice: str,
    rate: str,
    pitch: str,
    retries: int = 3,
) -> None:
    if engine == "gemini":
        _gemini_tts_save(text, raw_path)
        return

    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            await _edge_tts_save(text, raw_path, voice=voice, rate=rate, pitch=pitch)
            if raw_path.exists() and raw_path.stat().st_size > 0:
                return
        except Exception as exc:
            last_err = exc
            await asyncio.sleep(1.2 * attempt)
    raise RuntimeError(f"edge-tts failed after {retries} attempts: {last_err}")


def _concat_wavs(wav_paths: list[Path], out_wav: Path, work_dir: Path, tag: str) -> None:
    list_file = work_dir / f"concat_{tag}.txt"
    lines = [f"file '{p.resolve().as_posix()}'" for p in wav_paths]
    list_file.write_text("\n".join(lines), encoding="utf-8")
    run_ffmpeg(
        [
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-c:a",
            "pcm_s16le",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(out_wav),
        ]
    )


def _resolve_audio_file(audio_spec: str, out_dir: Path, storyboard_path: Path) -> Path:
    p = Path(audio_spec)
    if p.is_absolute() and p.exists():
        return p
    for base in (out_dir / "assets", out_dir, storyboard_path.parent):
        candidate = base / audio_spec
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"Referenced cue audio_file not found: {audio_spec}")


def _find_tts_python() -> Path:
    env_py = os.getenv("EXPLAINER_TTS_PYTHON")
    if env_py:
        p = Path(env_py).expanduser()
        if p.exists():
            return p
    rel_candidates = (".venv_tts/Scripts/python.exe", ".venv_tts/bin/python")
    search_roots = [Path.cwd(), *Path(__file__).resolve().parents]
    for root in search_roots:
        for rel in rel_candidates:
            candidate = root / rel
            if candidate.exists():
                return candidate
    raise FileNotFoundError(
        "Could not locate .venv_tts Python interpreter for --engine f5. "
        "Create .venv_tts with PyTorch CUDA + f5-tts or set EXPLAINER_TTS_PYTHON."
    )


def _run_f5_batch(
    storyboard: dict,
    storyboard_path: Path,
    out_dir: Path,
    audio_dir: Path,
    jobs: list[dict],
) -> None:
    ref_spec = storyboard.get("f5_ref_audio")
    if not ref_spec:
        raise ValueError("storyboard.json must define 'f5_ref_audio' when using --engine f5")
    ref_audio = _resolve_audio_file(str(ref_spec), out_dir, storyboard_path)
    ref_text = str(storyboard.get("f5_ref_text", "")).strip()
    payload = {
        "ref_audio": str(ref_audio.resolve()),
        "ref_text": ref_text,
        "speed": float(storyboard.get("f5_speed", 0.93)),
        "nfe_step": int(storyboard.get("f5_nfe_step", 32)),
        "cfg_strength": float(storyboard.get("f5_cfg_strength", 2.0)),
        "seed": int(storyboard.get("f5_seed", 42)),
        "jobs": jobs,
    }
    jobs_path = audio_dir / "f5_jobs.json"
    jobs_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tts_py = _find_tts_python()
    worker_py = Path(__file__).with_name("f5_tts_worker.py")
    print(f"[audio] Running F5-TTS batch on GPU ({len(jobs)} cues) via {tts_py}...", flush=True)
    env = os.environ.copy()
    env.setdefault("HF_HUB_DISABLE_XET", "1")
    subprocess.run(
        [str(tts_py), str(worker_py), "--jobs", str(jobs_path), "--ffmpeg", get_ffmpeg()],
        env=env,
        check=True,
    )


async def _generate_all_cues_async(
    storyboard: dict,
    storyboard_path: Path,
    out_dir: Path,
    audio_dir: Path,
    engine: str,
    voice: str,
    rate: str,
    pitch: str,
    force: bool = False,
) -> dict:
    scenes = storyboard.get("scenes", [])
    f5_jobs: list[dict] = []
    for s_idx, scene in enumerate(scenes):
        scene_id = scene.get("id", f"scene_{s_idx + 1:02d}")
        for c_idx, cue in enumerate(scene.get("cues", [])):
            audio_spec = cue.get("audio_file")
            tts_text = (cue.get("tts_text") or cue.get("subtitle_text") or "").strip()
            cue_engine = cue.get("engine") or engine
            norm_cue = audio_dir / f"{scene_id}_cue_{c_idx + 1:02d}_norm.wav"
            if not audio_spec and tts_text and cue_engine == "f5":
                if force or not norm_cue.exists() or norm_cue.stat().st_size == 0:
                    raw_f5 = audio_dir / f"{scene_id}_cue_{c_idx + 1:02d}_f5.wav"
                    job: dict = {"text": tts_text, "out_wav": str(raw_f5.resolve())}
                    if "speed" in cue:
                        job["speed"] = float(cue["speed"])
                    if "seed" in cue:
                        job["seed"] = int(cue["seed"])
                    f5_jobs.append(job)

    if f5_jobs:
        _run_f5_batch(storyboard, storyboard_path, out_dir, audio_dir, f5_jobs)

    manifest_scenes: list[dict] = []
    srt_entries: list[str] = []
    srt_idx = 1
    global_cursor = 0.0

    for s_idx, scene in enumerate(scenes):
        scene_id = scene.get("id", f"scene_{s_idx + 1:02d}")
        cues = scene.get("cues", [])
        lead_in = float(scene.get("lead_in", 0.65))
        inter_gap = float(scene.get("inter_cue_gap", 0.42))
        tail_pad = float(scene.get("tail_pad", 1.1))

        wav_segments: list[Path] = []
        lead_wav = audio_dir / f"{scene_id}_lead.wav"
        make_silence_wav(lead_wav, lead_in)
        wav_segments.append(lead_wav)

        local_cursor = lead_in
        cue_records: list[dict] = []

        for c_idx, cue in enumerate(cues):
            audio_spec = cue.get("audio_file")
            tts_text = (cue.get("tts_text") or cue.get("subtitle_text") or "").strip()
            subtitle_text = (cue.get("subtitle_text") or tts_text).strip()

            norm_cue = audio_dir / f"{scene_id}_cue_{c_idx + 1:02d}_norm.wav"

            if audio_spec:
                src_audio = _resolve_audio_file(str(audio_spec), out_dir, storyboard_path)
                ext_af = EXTERNAL_REVERB_NORM_AF if cue.get("reverb") else EXTERNAL_NORM_AF
                if force or not norm_cue.exists() or norm_cue.stat().st_size == 0:
                    run_ffmpeg(
                        [
                            "-i",
                            str(src_audio),
                            "-af",
                            ext_af,
                            "-ar",
                            "48000",
                            "-ac",
                            "2",
                            "-c:a",
                            "pcm_s16le",
                            str(norm_cue),
                        ]
                    )
                cue_dur = probe_duration(norm_cue)
                wav_segments.append(norm_cue)
            elif tts_text:
                cue_engine = cue.get("engine") or engine
                cue_voice = cue.get("voice") or voice
                cue_rate = cue.get("rate") or rate
                cue_pitch = cue.get("pitch") or pitch
                if cue_engine == "f5":
                    raw_cue = audio_dir / f"{scene_id}_cue_{c_idx + 1:02d}_f5.wav"
                else:
                    ext = ".wav" if cue_engine == "gemini" else ".mp3"
                    raw_cue = audio_dir / f"{scene_id}_cue_{c_idx + 1:02d}{ext}"

                if force or not norm_cue.exists() or norm_cue.stat().st_size == 0:
                    if cue_engine == "f5":
                        if not raw_cue.exists() or raw_cue.stat().st_size == 0:
                            raise RuntimeError(f"Expected F5-TTS batch output missing or empty: {raw_cue}")
                    else:
                        await _synthesize_cue_with_retry(
                            tts_text,
                            raw_cue,
                            engine=cue_engine,
                            voice=cue_voice,
                            rate=cue_rate,
                            pitch=cue_pitch,
                        )
                    run_ffmpeg(
                        [
                            "-i",
                            str(raw_cue),
                            "-af",
                            VOCAL_MASTER_AF,
                            "-ar",
                            "48000",
                            "-ac",
                            "2",
                            "-c:a",
                            "pcm_s16le",
                            str(norm_cue),
                        ]
                    )
                cue_dur = probe_duration(norm_cue)
                wav_segments.append(norm_cue)
            else:
                hold_sec = float(cue.get("duration", 2.0))
                norm_cue = audio_dir / f"{scene_id}_cue_{c_idx + 1:02d}_sil.wav"
                make_silence_wav(norm_cue, hold_sec)
                cue_dur = hold_sec
                wav_segments.append(norm_cue)

            c_start = local_cursor
            c_end = local_cursor + cue_dur

            cue_rec = {
                "index": c_idx,
                "start_sec": round(c_start, 4),
                "end_sec": round(c_end, 4),
                "duration_sec": round(cue_dur, 4),
                "global_start_sec": round(global_cursor + c_start, 4),
                "global_end_sec": round(global_cursor + c_end, 4),
                "subtitle_text": subtitle_text,
                "highlight_id": cue.get("highlight_id"),
                "stage_step": cue.get("stage_step"),
                "is_chant": bool(cue.get("is_chant", False)),
                "mute_bgm": bool(cue.get("mute_bgm", False)),
                "reveal_step": cue.get("reveal_step"),
            }
            cue_records.append(cue_rec)

            if subtitle_text:
                srt_entries.append(
                    f"{srt_idx}\n"
                    f"{_format_srt_ts(global_cursor + c_start)} --> {_format_srt_ts(global_cursor + c_end)}\n"
                    f"{subtitle_text}\n"
                )
                srt_idx += 1

            local_cursor = c_end
            if c_idx < len(cues) - 1:
                gap_sec = float(cue.get("pause_after", inter_gap))
                if gap_sec > 0:
                    gap_wav = audio_dir / f"{scene_id}_gap_{c_idx + 1:02d}.wav"
                    make_silence_wav(gap_wav, gap_sec)
                    wav_segments.append(gap_wav)
                    local_cursor += gap_sec

        min_dur = float(scene.get("min_duration", 0.0))
        actual_tail = max(tail_pad, min_dur - local_cursor) if min_dur > local_cursor else tail_pad
        if actual_tail > 0:
            tail_wav = audio_dir / f"{scene_id}_tail.wav"
            make_silence_wav(tail_wav, actual_tail)
            wav_segments.append(tail_wav)
            local_cursor += actual_tail

        scene_wav = audio_dir / f"{scene_id}_voice.wav"
        _concat_wavs(wav_segments, scene_wav, audio_dir, tag=scene_id)
        exact_scene_dur = probe_duration(scene_wav) or local_cursor

        manifest_scenes.append(
            {
                "index": s_idx,
                "id": scene_id,
                "type": scene.get("type"),
                "title": scene.get("title", ""),
                "voice_wav": str(scene_wav),
                "start_sec": round(global_cursor, 4),
                "end_sec": round(global_cursor + exact_scene_dur, 4),
                "duration_sec": round(exact_scene_dur, 4),
                "cues": cue_records,
            }
        )
        global_cursor += exact_scene_dur
        print(
            f"[audio] Scene {s_idx + 1}/{len(scenes)} ({scene_id}): "
            f"{exact_scene_dur:.2f}s, {len(cue_records)} cues"
        )

    return {
        "slug": storyboard["slug"],
        "total_duration_sec": round(global_cursor, 4),
        "scenes": manifest_scenes,
        "srt_text": "\n".join(srt_entries),
    }


def generate_audio(
    storyboard_path: Path,
    engine: str = "edge",
    voice: str = "zh-CN-YunjianNeural",
    rate: str = "-6%",
    pitch: str = "-2Hz",
    force: bool = False,
) -> Path:
    """Generate per-cue narration, scene voice WAVs, audio_manifest.json, and subtitles.srt."""
    load_dotenv()
    storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
    slug = storyboard["slug"]
    out_dir = Path("output") / slug
    work_dir = out_dir / "_work"
    audio_dir = work_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    resolved_engine = engine
    if engine == "auto":
        has_key = bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
        resolved_engine = "gemini" if has_key else "edge"

    result = asyncio.run(
        _generate_all_cues_async(
            storyboard=storyboard,
            storyboard_path=storyboard_path,
            out_dir=out_dir,
            audio_dir=audio_dir,
            engine=resolved_engine,
            voice=voice,
            rate=rate,
            pitch=pitch,
            force=force,
        )
    )

    srt_path = out_dir / "subtitles.srt"
    srt_path.write_text(result.pop("srt_text"), encoding="utf-8")
    print(f"[saved] {srt_path}")

    full_voice = work_dir / "full_voice.wav"
    scene_wavs = [Path(s["voice_wav"]) for s in result["scenes"]]
    _concat_wavs(scene_wavs, full_voice, audio_dir, tag="full_voice")
    result["full_voice_wav"] = str(full_voice)
    print(f"[saved] {full_voice} (total {result['total_duration_sec']:.2f}s)")

    manifest_path = work_dir / "audio_manifest.json"
    manifest_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[saved] {manifest_path}")
    return manifest_path


async def _generate_auditions_async(aud_dir: Path, sample_text: str) -> list[Path]:
    saved: list[Path] = []
    for key, v_name, v_rate, v_pitch, desc in AUDITION_VOICES:
        raw_mp3 = aud_dir / f"_raw_{key}.mp3"
        out_mp3 = aud_dir / f"audition_{key}.mp3"
        await _synthesize_cue_with_retry(
            sample_text, raw_mp3, engine="edge", voice=v_name, rate=v_rate, pitch=v_pitch
        )
        run_ffmpeg(
            [
                "-i",
                str(raw_mp3),
                "-af",
                VOCAL_MASTER_AF,
                "-b:a",
                "192k",
                str(out_mp3),
            ]
        )
        raw_mp3.unlink(missing_ok=True)
        saved.append(out_mp3)
        print(f"[audition] {out_mp3.name} ({v_name} | {desc})")
    return saved


def generate_auditions(storyboard_path: Path) -> list[Path]:
    """Generate mastered audition samples for candidate Chinese voices."""
    load_dotenv()
    storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
    slug = storyboard["slug"]
    out_dir = Path("output") / slug
    aud_dir = out_dir / "audition"
    aud_dir.mkdir(parents=True, exist_ok=True)

    sample_text = storyboard.get("audition_sample_text") or AUDITION_SAMPLE_TEXT
    saved = asyncio.run(_generate_auditions_async(aud_dir, sample_text))

    # Also ensure any external audio_file assets referenced in storyboard are copied as audition MP3 if not present
    for scene in storyboard.get("scenes", []):
        for cue in scene.get("cues", []):
            if cue.get("audio_file"):
                try:
                    src = _resolve_audio_file(str(cue["audio_file"]), out_dir, storyboard_path)
                    mp3_name = f"audition_{src.stem}.mp3"
                    dst = aud_dir / mp3_name
                    if not dst.exists():
                        run_ffmpeg(["-i", str(src), "-af", EXTERNAL_NORM_AF, "-b:a", "192k", str(dst)])
                        print(f"[audition] {dst.name} (from {src.name})")
                except FileNotFoundError:
                    pass
    return saved


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate per-cue explainer narration & SRT")
    parser.add_argument("--storyboard", type=Path, required=True)
    parser.add_argument("--engine", choices=["edge", "gemini", "f5", "auto"], default="edge")
    parser.add_argument("--voice", default="zh-CN-YunjianNeural")
    parser.add_argument("--rate", default="-6%")
    parser.add_argument("--pitch", default="-2Hz")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--audition", action="store_true")
    args = parser.parse_args()

    if args.audition:
        generate_auditions(args.storyboard)
        return

    generate_audio(
        args.storyboard,
        engine=args.engine,
        voice=args.voice,
        rate=args.rate,
        pitch=args.pitch,
        force=args.force,
    )


if __name__ == "__main__":
    main()
