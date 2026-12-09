---
name: explainer-video
description: >-
  Use this skill when the user wants to create an animated, narrated 16:9 HD
  explainer video (讲解视频 / 科普动画 / 佛学或哲理图解) from a structured JSON
  storyboard. Generates per-cue TTS voiceover (Edge-TTS or Gemini TTS) with
  exact frame-level synchronization, UTF-8 SRT subtitles, meditative ambient
  BGM, custom HTML5/SVG/Canvas motion-graphics diagrams rendered deterministically
  via Headless Chrome/Edge CDP, and a final 1920x1080 H.264/AAC MP4 plus cover.
---

# Animated Narrated Explainer Video Workflow

This skill turns a concept, scripture, technical architecture, or philosophical topic into a **1920×1080 animated explainer video (`final.mp4`)**, **cover image (`cover.png`)**, and **timed subtitles (`subtitles.srt`)** with zero audio/visual drift.

## Directory Structure

- `scripts/pipeline.py` — Unified CLI (`preview`, `audio`, `render`)
- `scripts/generate_audio.py` — Per-cue TTS generator (`edge-tts` / `gemini-tts`), exact duration manifest, and `.srt` subtitle exporter
- `scripts/synthesize_bgm.py` — Pure-Python meditative Om-drone & singing-bowl ambient BGM generator (or pass `--bgm`)
- `scripts/render_video.py` — Deterministic Headless Chrome/Edge CDP frame renderer + parallel workers + FFmpeg H.264/AAC muxer
- `scripts/setup_fonts.py` — Downloads SIL OFL `NotoSerifSC-Regular.ttf` covering rare CJK characters and Sanskrit IAST diacritics
- `templates/stage.html` — 1920×1080 motion-graphics stage with 8 built-in animated scene templates and 3 themes
- `templates/cover.html` — 1920×1080 cover renderer
- `references/storyboard_schema.md` — Complete JSON schema for scenes, cues, highlights, and themes
- `references/visual_and_tool_guide.md` — Design rules and explainer toolchain guide (Remotion, Manim, HTML5/CDP, FFmpeg, TTS, AI visuals)

## Standard Procedure

### 1. Optional Atmospheric Backdrop Art
If the topic benefits from an atmospheric backdrop, generate a dark, low-clutter 16:9 background image (no embedded text!) and save it to:
`output/<slug>/assets/<filename>.png`
Reference its filename via `"background_image"` in `storyboard.json`.

### 2. Author `output/<slug>/storyboard.json`
Follow [storyboard_schema.md](./references/storyboard_schema.md):
- Keep `tts_text` natural and phonetic for spoken Chinese (never pass rare archaic kanji directly to TTS if mispronunciation is likely; keep canonical glyphs in `subtitle_text` and visual fields).
- Split narration into crisp 1-sentence `cues` so subtitles stay concise (`<= 28` Chinese characters per cue) and visual highlights/diagrams animate in tight lockstep with the voice.

### 3. Preview Keyframes & Cover First
Always inspect rendered keyframe PNGs before committing to a full video render:
```powershell
.\.venv\Scripts\python.exe .\.agents\skills\explainer-video\scripts\pipeline.py `
  --storyboard output/<slug>/storyboard.json --mode preview
```
Inspect `output/<slug>/cover.png` and `output/<slug>/previews/scene_01.png` ... to verify zero missing glyphs, zero overlapping text/subtitles, and balanced composition.

### 4. Render Full 1080p Explainer Video
```powershell
.\.venv\Scripts\python.exe .\.agents\skills\explainer-video\scripts\pipeline.py `
  --storyboard output/<slug>/storyboard.json --mode render --fps 24 --workers 3
```
Outputs in `output/<slug>/`:
- `final.mp4` — 1920×1080 H.264 + AAC 48kHz stereo final explainer video
- `cover.png` — 1920×1080 cover image
- `subtitles.srt` — Exact UTF-8 SRT subtitle track

### 5. Verify Final Deliverables
1. Probe `output/<slug>/final.mp4` with FFmpeg to confirm `1920x1080`, `24 fps`, `h264`, `aac 48000 Hz stereo`.
2. Extract key frames across different chapters from `final.mp4` and inspect them visually.
3. Verify `subtitles.srt` timestamps align with total video duration.
