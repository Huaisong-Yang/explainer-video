---
name: explainer-video
description: >-
  Use this skill when the user wants to create an animated, narrated 16:9 HD
  explainer video (讲解视频 / 科普动画 / 佛学或哲理图解) from a structured JSON
  storyboard. Generates per-cue TTS voiceover (Edge-TTS, Gemini TTS, or local
  GPU F5-TTS via .venv_tts) with exact frame-level synchronization, external
  authentic audio integration with BGM mute windows, UTF-8 SRT subtitles,
  Karplus-Strong guqin + Om-pad + singing-bowl ambient BGM with sidechain vocal
  ducking, 12 HTML5/SVG/Canvas motion-graphics templates rendered
  deterministically via Headless Chrome/Edge CDP, and a final 1920x1080
  H.264/AAC MP4 plus cover.
---

# Animated Narrated Explainer Video Workflow

This skill turns a concept, scripture, technical architecture, or philosophical topic into a **1920×1080 animated explainer video (`final.mp4`)**, **cover image (`cover.png`)**, and **timed subtitles (`subtitles.srt`)** with zero audio/visual drift.

## Directory Structure

- `scripts/pipeline.py` — Unified CLI (`preview`, `audition`, `audio`, `render`) supporting `--engine edge|gemini|f5|auto`
- `scripts/generate_audio.py` — Per-cue TTS generator (`edge-tts` / `gemini-tts` / local GPU `f5-tts`), external audio clip integration (`audio_file`, `reverb`), FFmpeg vocal mastering (`VOCAL_MASTER_AF`), exact duration manifest (`audio_manifest.json`), and `.srt` subtitle exporter
- `scripts/f5_tts_worker.py` — Batch GPU `F5TTS_v1_Base` worker invoked inside `.venv_tts`
- `scripts/synthesize_bgm.py` — Pure-Python Karplus-Strong pentatonic guqin + Om-frequency pad + Tibetan singing-bowl chimes triggered on `cover_intro` / `chapter_card` dividers, with smooth `mute_windows` fade-out/in
- `scripts/render_video.py` — Deterministic Headless Chrome/Edge CDP frame renderer, parallel workers, FFmpeg `sidechaincompress` vocal ducking + `alimiter`, and H.264/AAC muxer
- `scripts/setup_fonts.py` — Downloads SIL OFL `NotoSerifSC-Regular.ttf` (rare CJK characters + Sanskrit IAST diacritics) and `YujiSyuku-Regular.ttf` (traditional brush calligraphy for covers & chapter cards)
- `templates/stage.html` — 1920×1080 motion-graphics stage with **12** built-in animated scene templates and 3 themes
- `templates/cover.html` — 1920×1080 minimalist cover renderer (`title`, vertical calligraphy, crimson `seal`, optional transparent/feathered `image`)
- `references/storyboard_schema.md` — Complete JSON schema for all 12 scene templates, cues, highlights, external audio options, and F5-TTS configuration
- `references/visual_and_tool_guide.md` — Design rules and explainer toolchain guide (Remotion, Manim, HTML5/CDP, FFmpeg, TTS, AI visuals)

## Standard Procedure

### 1. Optional Atmospheric Backdrop & Artwork
If the topic benefits from an atmospheric backdrop or centerpiece artwork, generate a clean image (no embedded text!) and save it under `output/<slug>/assets/`:
- Background image: `16:9` low-clutter dark scene referenced via `"background_image"`.
- Cover/scene artwork: RGBA PNG with smooth radial/alpha feathering so it blends seamlessly without rectangular seams, referenced via `"cover.image"` or `"emblem_image"`.

### 2. Author `output/<slug>/storyboard.json`
Follow [storyboard_schema.md](./references/storyboard_schema.md):
- Keep spoken `tts_text` natural for Chinese TTS and match `subtitle_text` cleanly per cue (`<= 28` Chinese characters per cue) so burned-in pill subtitles and `.srt` never drift.
- Place `cover_intro` at the opening (`3.6s`) and insert `chapter_card` dividers (`2.4s`) before major sections so singing-bowl chimes mark structural transitions.
- When embedding external authentic audio clips (e.g., traditional chanting), set `audio_file`, `is_chant: true`, and optionally `mute_bgm: true` or `reverb: true`.

### 3. Preview Keyframes & Audition Voices First
Inspect rendered keyframes and audition voice/BGM tracks before rendering the full video:
```powershell
.\.venv\Scripts\python.exe .\.agents\skills\explainer-video\scripts\pipeline.py `
  --storyboard output/<slug>/storyboard.json --mode preview

.\.venv\Scripts\python.exe .\.agents\skills\explainer-video\scripts\pipeline.py `
  --storyboard output/<slug>/storyboard.json --mode audition
```
Inspect `output/<slug>/cover.png`, `output/<slug>/previews/scene_01.png` ..., and `output/<slug>/audition/*.mp3` to confirm zero missing glyphs, seamless image edges, balanced layout, and clean audio timbre.

### 4. Render Full 1080p Explainer Video
Run with Edge-TTS (`--engine edge`), Gemini TTS (`--engine gemini`), or local CUDA F5-TTS (`--engine f5` using `.venv_tts`):
```powershell
.\.venv\Scripts\python.exe .\.agents\skills\explainer-video\scripts\pipeline.py `
  --storyboard output/<slug>/storyboard.json --mode render --engine f5 --fps 24 --workers 3
```
Outputs in `output/<slug>/`:
- `final.mp4` — 1920×1080 H.264 + AAC 48kHz stereo final explainer video
- `cover.png` — 1920×1080 cover image
- `subtitles.srt` — Exact UTF-8 SRT subtitle track

### 5. Verify Final Deliverables
1. Probe `output/<slug>/final.mp4` with FFmpeg (`-i` and `-af volumedetect`) to confirm `1920x1080`, `24 fps`, `h264`, `aac 48000 Hz stereo`, and `max_volume < 0 dB`.
2. Extract key frames and mixed audio slices from `final.mp4` across transitions (`cover_intro`, `chapter_card`, `audio_file` chant handoffs, `credits_black`) and inspect/listen directly.
3. Verify `subtitles.srt` timestamps align with `output/<slug>/_work/audio_manifest.json`.
