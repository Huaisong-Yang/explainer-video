# Storyboard JSON Schema Reference (`explainer-video`)

## Top-Level Fields

```json
{
  "slug": "ucchusma-mantra",
  "title": "秽迹金刚咒",
  "series_label": "密藏唯识讲记",
  "theme": "tang-gold",
  "background_image": "backdrop_tang_gold.png",
  "cover": {
    "badge": "MANASE · 第七末那识",
    "title": "秽迹金刚咒",
    "subtitle": "唐密谐音 × 唯识八识转四智",
    "footer": "Oṃ bhihau guru ... manase ... ucchuṣma ... svāhā"
  },
  "scenes": [ ... ]
}
```

- `theme`: `"tang-gold"` (default), `"midnight-cosmos"`, or `"ink-slate"`.
- `background_image`: Filename located under `output/<slug>/assets/`.

## Cue Format (Inside Every Scene)

```json
{
  "tts_text": "Spoken script optimized for natural TTS pronunciation",
  "subtitle_text": "Clean scholarly subtitle shown on screen and exported to .srt",
  "highlight_id": "optional_card_id",
  "stage_step": 2,
  "duration": 2.5
}
```

- `duration` is only used when `tts_text` is empty (silent hold).
- Separate `tts_text` from `subtitle_text` whenever rare characters (e.g. `咈咶啒聿`) or Sanskrit IAST terms (`ucchuṣma`, `manase`) appear so TTS speaks natural phonetics while the screen displays canonical script.

## Built-In Scene Types (`scene.type`)

1. `title_mantra`:
   - `kicker`, `title`, `subtitle`, `footnote`
   - `phrases`: `[{"tang": "...", "gloss": "...", "highlight": false}]`
2. `narrative_split`:
   - `kicker`, `title`, `emblem` (`"vajra_flame"` | `"dharma_wheel"`), `emblem_caption`, `quote`
   - `points`: `[{"heading": "...", "body": "..."}]`
3. `phrase_breakdown`:
   - `kicker`, `title`, `subtitle`
   - `items`: `[{"id": "...", "tag": "...", "roman": "...", "tang": "...", "desc": "...", "highlight": false}]`
4. `layered_diagram`:
   - `kicker`, `title`
   - `layers`: `[{"name": "...", "sanskrit": "...", "desc": "...", "pills": ["..."], "highlight": false}]`
   - Use `cue.stage_step` (`0..3`) to highlight concentric rings and cards in sync with speech.
5. `focus_contrast`:
   - `kicker`, `title`, `subtitle`
   - `columns`: 3 items (`[{"badge": "...", "title": "...", "body": "...", "footer": "..."}]`)
6. `transform_flow`:
   - `kicker`, `title`, `axiom`
   - `mappings`: 4 items (`[{"from_title": "...", "from_sub": "...", "to_title": "...", "to_sub": "...", "highlight": false}]`)
7. `romanization_finale`:
   - `kicker`, `title`, `lineage_note`
   - `rows`: array of lines, each line an array of `[{"iast": "...", "tang": "...", "highlight": false}]`
8. `endcard`:
   - `kicker`, `epigram`, `sources`
