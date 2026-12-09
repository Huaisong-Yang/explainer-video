# Storyboard JSON Schema Reference (`explainer-video`)

## Top-Level Fields

```json
{
  "slug": "ucchusma-mantra",
  "title": "穢跡金剛咒",
  "series_label": "密藏唯識講記",
  "theme": "tang-gold",
  "background_image": "backdrop_tang_gold.png",
  "f5_ref_audio": "ref_yunjian.wav",
  "f5_ref_text": "眼前这四十三字古本，是汉传唐密流传千年的秽迹金刚咒。",
  "f5_speed": 0.93,
  "cover": {
    "title": "穢跡金剛咒",
    "seal": "密",
    "image": "ucchusma_deity.png",
    "badge": "optional top badge",
    "subtitle": "optional cover subtitle",
    "footer": "optional footer caption"
  },
  "scenes": [ ... ]
}
```

- `theme`: `"tang-gold"` (default), `"midnight-cosmos"`, or `"ink-slate"`.
- `background_image`: Filename located under `output/<slug>/assets/`.
- `f5_ref_audio`, `f5_ref_text`, `f5_speed` (`0.93`), `f5_nfe_step` (`32`), `f5_cfg_strength` (`2.0`), `f5_seed` (`42`): Optional configuration used when `--engine f5` runs batch GPU synthesis via `.venv_tts`.
- `cover`: Supports minimalist calligraphy mode (`title` + crimson `seal` + feathered RGBA `image`), or classic editorial mode with `badge`, `subtitle`, and `footer`.

## Cue Format (Inside Every Scene)

```json
{
  "tts_text": "Spoken script optimized for natural TTS pronunciation",
  "subtitle_text": "Exact subtitle shown on screen and exported to .srt",
  "audio_file": "optional_external_clip.wav",
  "is_chant": false,
  "mute_bgm": false,
  "reverb": false,
  "engine": "optional per-cue override: edge | gemini | f5",
  "highlight_id": "optional_card_id",
  "stage_step": 2,
  "reveal_step": 1,
  "pause_after": 0.65,
  "duration": 2.5
}
```

- `audio_file`: Filename under `output/<slug>/assets/` (or absolute path) to insert an external recording (e.g., temple chant) instead of TTS.
- `is_chant`: Enables proportional karaoke-style sweep highlights across mantra rows/phrases during `title_mantra` or `romanization_finale`.
- `mute_bgm`: Smoothly ramps ambient BGM down to silence `0.60s` before the cue and back up `0.80s` after, preventing clashes with unaccompanied or accompanied recordings.
- `reverb`: Applies gentle temple echo + loudnorm (`EXTERNAL_REVERB_NORM_AF`) to dry external audio recordings.
- `reveal_step`: Integer index progressively revealing bullets, breakdown cards, timeline milestones, or mapping arrows in sync with speech.
- `pause_after`: Overrides scene `inter_cue_gap` after this cue (seconds).
- `duration`: Only used when both `audio_file` and `tts_text` are empty (silent visual hold).

## Scene Timing Controls

- `lead_in` (default `0.65`s): Leading pause before the first cue.
- `inter_cue_gap` (default `0.42`s): Default silence gap between consecutive cues.
- `tail_pad` (default `1.1`s): Trailing pause after the last cue.
- `min_duration`: Minimum scene duration; silent padding extends if speech finishes earlier.

## Built-In Scene Types (`scene.type` — 12 Templates)

1. `cover_intro`:
   - `title`, `seal`, `image` (PNG under `assets/`), `cues: []`
   - Renders the minimalist calligraphy cover as a calm opening title card (`min_duration`, e.g. `3.6s`).
2. `chapter_card`:
   - `title` (e.g. `"壹 · 唐密古音"`), `subtitle`
   - Minimalist chapter divider (`min_duration`, e.g. `2.4s`) that automatically triggers a singing-bowl chime in `pipeline.py`.
3. `title_mantra`:
   - `kicker`, `title`, `subtitle`, `audio_source` (e.g. `"读音来源：大华严寺版"`), `footnote`
   - `phrases`: `[{"tang": "...", "gloss": "...", "highlight": false}]`
4. `narrative_split`:
   - `kicker`, `title`, `emblem` (`"vajra_flame"` | `"dharma_wheel"`), `emblem_image` (optional RGBA PNG replacing SVG emblem), `emblem_caption`, `quote`
   - `points`: `[{"heading": "...", "body": "..."}]`
5. `phrase_breakdown`:
   - `kicker`, `title`, `subtitle`
   - `items`: `[{"id": "...", "tag": "...", "roman": "...", "tang": "...", "desc": "...", "highlight": false}]`
6. `history_timeline`:
   - `kicker`, `title`, `subtitle`
   - `steps`: `[{"era": "...", "title": "...", "body": "...", "highlight": false}]` (4-column horizontal progression synchronized with `reveal_step`)
   - `scripture_verse`, `scripture_ref` (highlighted primary scripture quote panel at bottom)
7. `layered_diagram`:
   - `kicker`, `title`
   - `layers`: `[{"name": "...", "sanskrit": "...", "desc": "...", "pills": ["..."], "highlight": false}]`
   - Use `cue.stage_step` (`0..3`) to highlight concentric rings and layer cards in sync with speech.
8. `focus_contrast`:
   - `kicker`, `title`, `subtitle`
   - `columns`: 3 items (`[{"badge": "...", "title": "...", "body": "...", "footer": "..."}]`)
9. `transform_flow`:
   - `kicker`, `title`, `axiom`
   - `mappings`: 4 items (`[{"from_title": "...", "from_sub": "...", "to_title": "...", "to_sub": "...", "highlight": false}]`)
10. `romanization_finale`:
    - `kicker`, `title`, `audio_source` (e.g. `"读音来源：体佛法师"`), `lineage_note`
    - `rows`: array of lines, each line an array of `[{"iast": "...", "tang": "...", "highlight": false}]`
11. `endcard`:
    - `kicker`, `epigram`, `sources` (omit `sources` for a pure centered 2-line closing epigram before `credits_black`).
12. `credits_black`:
    - `title`, `sources`
    - Pure `#000000` closing screen displaying scripture citations and audio source attributions.
