#!/usr/bin/env python3
"""Generate per-cue voiceover narration, exact timing manifest, and UTF-8 SRT subtitles."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg
from dotenv import load_dotenv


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


async def _generate_all_cues_async(
    storyboard: dict,
    audio_dir: Path,
    engine: str,
    voice: str,
    rate: str,
    pitch: str,
    force: bool = False,
) -> dict:
    scenes = storyboard.get("scenes", [])
    manifest_scenes: list[dict] = []
    srt_entries: list[str] = []
    srt_idx = 1
    global_cursor = 0.0

    for s_idx, scene in enumerate(scenes):
        scene_id = scene.get("id", f"scene_{s_idx + 1:02d}")
        cues = scene.get("cues", [])
        lead_in = float(scene.get("lead_in", 0.65))
        inter_gap = float(scene.get("inter_cue_gap", 0.28))
        tail_pad = float(scene.get("tail_pad", 1.0))

        wav_segments: list[Path] = []
        lead_wav = audio_dir / f"{scene_id}_lead.wav"
        make_silence_wav(lead_wav, lead_in)
        wav_segments.append(lead_wav)

        local_cursor = lead_in
        cue_records: list[dict] = []

        for c_idx, cue in enumerate(cues):
            tts_text = (cue.get("tts_text") or cue.get("subtitle_text") or "").strip()
            subtitle_text = (cue.get("subtitle_text") or tts_text).strip()

            if tts_text:
                ext = ".wav" if engine == "gemini" else ".mp3"
                raw_cue = audio_dir / f"{scene_id}_cue_{c_idx + 1:02d}{ext}"
                norm_cue = audio_dir / f"{scene_id}_cue_{c_idx + 1:02d}_norm.wav"

                if force or not norm_cue.exists() or norm_cue.stat().st_size == 0:
                    await _synthesize_cue_with_retry(
                        tts_text, raw_cue, engine=engine, voice=voice, rate=rate, pitch=pitch
                    )
                    # Trim trailing/leading silence slightly? Keep natural decay, normalize to 48k stereo
                    run_ffmpeg(
                        [
                            "-i",
                            str(raw_cue),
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
            if c_idx < len(cues) - 1 and inter_gap > 0:
                gap_wav = audio_dir / f"{scene_id}_gap_{c_idx + 1:02d}.wav"
                make_silence_wav(gap_wav, inter_gap)
                wav_segments.append(gap_wav)
                local_cursor += inter_gap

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
    voice: str = "zh-CN-YunyangNeural",
    rate: str = "-5%",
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate per-cue explainer narration & SRT")
    parser.add_argument("--storyboard", type=Path, required=True)
    parser.add_argument("--engine", choices=["edge", "gemini", "auto"], default="edge")
    parser.add_argument("--voice", default="zh-CN-YunyangNeural")
    parser.add_argument("--rate", default="-5%")
    parser.add_argument("--pitch", default="-2Hz")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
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
