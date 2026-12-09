# Visual Craft & Explainer Video Toolchain Guide

## Why This Pipeline Uses HTML5/SVG/Canvas + Headless Chrome CDP + Per-Cue TTS

1. **Zero-Drift Audio-Visual Sync**: Instead of guessing timestamps or relying on brittle word-boundary events, each narration cue is synthesized individually, probed via FFmpeg, and assembled into an exact `audio_manifest.json` timeline driving every animation frame.
2. **Deterministic Rendering**: `stage.html` disables `requestAnimationFrame` and `Math.random()`, exposing `renderSceneAt(sceneIndex, sceneTimeSec, cueIndex, subtitleText)` as a pure function of time. Multiple headless Chromium workers can render different scenes in parallel at exact 24/30/60 FPS.
3. **Typography Fidelity**: `@font-face` loads `NotoSerifSC-Regular.ttf`, guaranteeing full glyph coverage for rare Tang Esoteric kanji (`咈咶啒聿`) alongside Sanskrit IAST diacritics (`Oṃ ā ī ū ṛ ṣ ś ṭ ḍ ṇ ñ ḥ`).

## Alternative & Complementary Explainer Video Tools

| Layer | Built-In (`explainer-video`) | Popular Alternatives | Best For |
| :--- | :--- | :--- | :--- |
| **Motion Graphics Engine** | HTML5 / SVG / Canvas via Chrome CDP | **Remotion** (React), **Manim** (Python math/diagrams), **MoviePy** | Remotion for React teams; Manim for math/geometry; HTML5/CDP for zero-build SVG/typography |
| **Voiceover (TTS)** | **Edge-TTS** (`zh-CN-YunyangNeural`), **Gemini TTS** | **ElevenLabs**, **Fish Audio**, **CosyVoice** | Edge-TTS for free high-clarity Chinese; ElevenLabs/Fish Audio for voice cloning & emotion |
| **AI Video & Art** | **Gemini Image** (`backdrop`) | **Google Flow (Veo)**, **Midjourney**, **Runway / Kling** | Atmospheric B-roll clips or bespoke chapter illustrations |
| **Music & SFX** | Pure-Python Om drone + bowl chime | **Suno**, **Udio**, **Lyria (`gemini-api music`)** | Custom instrumental beds or traditional guqin/bell ambience |
| **Post-Editing & Packaging** | **FFmpeg** + auto `.srt` | **DaVinci Resolve**, **剪映 / CapCut**, **Whisper** | Manual timeline polish, keyframing, or Bilibili/YouTube export presets |
