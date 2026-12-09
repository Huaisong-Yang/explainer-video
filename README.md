# Explainer Video (`explainer-video`)

> 将复杂概念、经典义理、技术架构或文化脉络一键转化为 **1920×1080 动态图解讲解视频** 的 Antigravity Skill & Plugin：支持 **逐句精确同步配音（Edge-TTS / Gemini TTS）**、**自动 UTF-8 字幕（`.srt`）**、**冥想氛围环境音合成**，以及基于 **HTML5 / SVG / Canvas + Headless Chrome CDP** 的零漂移并行动画渲染，直接输出成片 `final.mp4` 与高清封面 `cover.png`。

An Antigravity Skill & Plugin that turns structured JSON storyboards into **1920×1080 animated, narrated explainer videos** with zero-drift per-cue voiceover sync, automatic `.srt` subtitles, synthesized ambient soundscapes, deterministic HTML5/SVG/Canvas motion-graphics diagrams rendered via Headless Chromium CDP, and ready-to-publish covers.

---

## 效果预览 / Showcase（《秽迹金刚咒 · 唐密谐音与唯识八识转四智》）

| 高清封面 (`cover.png`) | 第一幕 · 唐密四十三字汉字谐音 |
| :---: | :---: |
| ![Cover](assets/showcase_cover.png) | ![Tang Mantra](assets/showcase_scene_01_tang.png) |

| 第四幕 · 唯识「八识」与 `Manase` | 第六幕 · 转识成智（八识转四智） |
| :---: | :---: |
| ![Eight Consciousnesses](assets/showcase_scene_04_eight_consciousnesses.png) | ![Four Wisdoms](assets/showcase_scene_06_four_wisdoms.png) |

| 第七幕 · 梵语罗马音全咒与校勘注 |
| :---: |
| ![Sanskrit Romanization](assets/showcase_scene_07_sanskrit.png) |

---

## 核心特性 / Features

- **逐句零漂移音画同步（Per-Cue Exact Sync）**：按分镜 `cue` 独立合成配音并通过 FFmpeg 精确测量每句时长，生成 `audio_manifest.json` 驱动动画高亮与同步字幕，彻底告别时间轴漂移。
- **确定性 HTML5 / SVG / Canvas 动效引擎**：内置 8 套讲解模板（`title_mantra`、`narrative_split`、`phrase_breakdown`、`layered_diagram`、`focus_contrast`、`transform_flow`、`romanization_finale`、`endcard`）与 3 套主题色板（`tang-gold`、`midnight-cosmos`、`ink-slate`），支持多进程无头浏览器并行渲染并通过管道直出 H.264。
- **稀有古汉字与梵文罗马音完整支持**：自动加载 `Noto Serif SC` 开源字体，完整支持唐密古咒生僻汉字（如 `咈咶啒聿`、`摩訶般囉`）及梵文 IAST 音标（`Oṃ ā ī ū ṛ ṣ ś ṭ ḍ ṇ ñ ḥ`）。
- **纯净环境声场 + 字幕导出**：内置纯 Python 48kHz 立体声嗡音基底 + 幕间钵声提示音（亦可通过 `--bgm` 传入自定义配乐），同时导出标准 UTF-8 `subtitles.srt`。

---

## 快速开始 / Quick Start

### 1. 作为 Antigravity Plugin / Skill 安装

- **方式一（Plugin 安装）**：
  ```bash
  agy plugin install https://github.com/Huaisong-Yang/explainer-video
  ```
- **方式二（Workspace Skill 直接复用）**：将 `skills/explainer-video/` 复制到任意项目的 `.agents/skills/explainer-video/` 目录下，Antigravity 会自动发现并调用。

### 2. 安装 Python 依赖与开源字体

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe skills/explainer-video/scripts/setup_fonts.py
```

### 3. 预览与渲染示例（《秽迹金刚咒》讲解视频）

1. **先渲染 8 幕关键帧与封面进行视觉检查**：
   ```powershell
   .\.venv\Scripts\python.exe skills/explainer-video/scripts/pipeline.py `
     --storyboard examples/ucchusma-mantra/storyboard.json --mode preview
   ```
2. **一键合成配音、环境音、字幕与 1080p 成片**：
   ```powershell
   .\.venv\Scripts\python.exe skills/explainer-video/scripts/pipeline.py `
     --storyboard examples/ucchusma-mantra/storyboard.json --mode render --fps 24 --workers 3
   ```
   输出位于 `output/ucchusma-mantra/`：`final.mp4`、`cover.png`、`subtitles.srt`。

---

## 目录结构 / Repository Structure

```text
explainer-video/
├── plugin.json                              # Antigravity plugin manifest
├── README.md
├── LICENSE                                  # MIT License
├── requirements.txt
├── assets/                                  # Showcase cover & scene preview screenshots
├── examples/
│   └── ucchusma-mantra/
│       └── storyboard.json                  # 《秽迹金刚咒》八幕完整讲解分镜示例
└── skills/
    └── explainer-video/
        ├── SKILL.md                         # Antigravity Skill 主指令
        ├── references/
        │   ├── storyboard_schema.md         # 分镜 JSON 规范与 8 类场景模板说明
        │   └── visual_and_tool_guide.md     # 视觉排版规范与主流讲解视频工具链对比
        ├── templates/
        │   ├── stage.html                   # 1920x1080 HTML5/SVG/Canvas 动态渲染舞台
        │   └── cover.html                   # 1920x1080 封面渲染模板
        └── scripts/
            ├── setup_fonts.py               # 自动下载 SIL OFL NotoSerifSC 字体
            ├── pipeline.py                  # 主流水线（preview / audio / render）
            ├── generate_audio.py            # 逐句 TTS 合成与精确 SRT 字幕生成
            ├── synthesize_bgm.py            # 纯 Python 冥想环境音与钵声合成器
            └── render_video.py              # 无头 Chrome/Edge CDP 并行渲染与 FFmpeg 混流
```

---

## 字体与许可 / License & Credits

- 本项目代码基于 **MIT License** 开源。
- 字体 **Noto Serif SC**（Google）采用 **SIL Open Font License 1.1 (OFL)**，由 `setup_fonts.py` 按需从 Google Fonts 官方仓库下载，不随仓库打包二进制字体文件。
