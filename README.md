# Explainer Video (`explainer-video`)

> 将复杂概念、经典义理、技术架构或历史脉络一键转化为 **1920×1080 动态图解讲解视频** 的 Antigravity Skill & Plugin：支持 **逐句零漂移配音（Edge-TTS / Gemini TTS / 本地 GPU F5-TTS）**、**真实原声音频接入（支持自动静音避让与混响）**、**Karplus-Strong 古琴颂钵声场 + 侧链闪避混音**、**UTF-8 同步字幕（`.srt`）**，以及基于 **HTML5 / SVG / Canvas + Headless Chrome CDP** 的 **12 套讲解场景模板**，直接输出成片 `final.mp4` 与高清封面 `cover.png`。

An Antigravity Skill & Plugin that turns structured JSON storyboards into **1920×1080 animated, narrated explainer videos** with zero-drift per-cue voiceover sync (`edge-tts`, `gemini-tts`, or local GPU `f5-tts`), authentic external audio clip integration, Karplus-Strong pentatonic guqin + singing-bowl soundscapes with FFmpeg sidechain vocal ducking, automatic `.srt` subtitles, and 12 deterministic HTML5/SVG/Canvas motion-graphics templates rendered via Headless Chromium CDP.

---

## 效果预览 / Showcase（v3 · 《穢跡金剛咒：唐密古音 × 唯識源流 × 八識轉四智》）

| 极简繁体封面 (`cover.png`) | 第一章 · 唐密四十三字古音（大华严寺版） |
| :---: | :---: |
| ![Cover](assets/showcase_cover.png) | ![Tang Mantra](assets/showcase_scene_01_tang.png) |

| 第四章 · 唯识源流与《解深密经》 | 第五章 · 唯识「八识」与 `Manase` |
| :---: | :---: |
| ![Yogacara History](assets/showcase_scene_08_history.png) | ![Eight Consciousnesses](assets/showcase_scene_04_eight_consciousnesses.png) |

| 第五章 · 转识成智（八识化四智） | 第六章 · 梵语罗马音全咒（体佛法师版） |
| :---: | :---: |
| ![Four Wisdoms](assets/showcase_scene_06_four_wisdoms.png) | ![Sanskrit Romanization](assets/showcase_scene_07_sanskrit.png) |

---

## 核心特性 / Features

- **多引擎本地 / 云端配音（支持本地 GPU `F5-TTS`）**：除免费的 `edge-tts` 与云端 `gemini-tts` 外，现原生支持 `--engine f5` 调用本地 CUDA 显卡运行 `F5TTS_v1_Base` 批量推理（经 `.venv_tts` 隔离环境 + `f5_tts_worker.py`），大幅改善古典诗词、佛学名相与长短句断句节奏；另提供 `--mode audition` 一键导出试听样本。
- **真实原声无缝嵌入 + 响度母带**：支持在任意 `cue` 中通过 `audio_file` 接入实录诵咒或历史原声，配合 `mute_bgm: true` 自动在原声前 `0.6s` 平滑静默 BGM、结束后 `0.8s` 回升，亦支持 `reverb: true` 空间混响与 `-16 LUFS` 统一母带响度。
- **逐句零漂移音画同步 + 12 套专业场景模板**：内置 `cover_intro`、`chapter_card`、`title_mantra`、`narrative_split`、`phrase_breakdown`、`history_timeline`、`layered_diagram`、`focus_contrast`、`transform_flow`、`romanization_finale`、`endcard`、`credits_black` 共 12 套动画模板与 3 套配色主题，严格按 `audio_manifest.json` 逐帧驱动高亮与逐步显现（`reveal_step` / `is_chant` 进度扫色）。
- **古琴＋颂钵合成声场与人声侧链闪避**：`synthesize_bgm.py` 纯 Python 实时合成 Karplus-Strong 五声音阶古琴泛音 + 柔和嗡音基底，仅在片头与 `chapter_card` 章节卡切换时敲响藏式颂钵；最终混音使用 `sidechaincompress` 让人声开口时自动压低背景乐，并通过 `alimiter` 确保峰值永不破音。
- **双开源字体完美排印**：`setup_fonts.py` 自动拉取 SIL OFL 开源字体 `NotoSerifSC-Regular.ttf`（覆盖唐密生僻汉字及梵文 IAST 音标）与 `YujiSyuku-Regular.ttf`（毛笔书法繁体标题、封面与章节卡）。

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

#### （可选）配置本地 GPU `F5-TTS` 环境（用于 `--engine f5`）

```powershell
# 建议使用 Python 3.11 独立创建 .venv_tts（支持 NVIDIA CUDA 显卡）
python -m venv .venv_tts
.\.venv_tts\Scripts\python.exe -m pip install f5-tts soundfile
.\.venv_tts\Scripts\python.exe -m pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cu121 --force-reinstall --no-deps
```
在 `storyboard.json` 顶层配置 `"f5_ref_audio"` 与 `"f5_ref_text"`（建议使用清晰干净的合成语音作为中性参考音色），随后即可通过 `--engine f5` 运行离线 GPU 批量配音。

### 3. 预览、试听与渲染示例（v3 · 《穢跡金剛咒》）

1. **先渲染全片关键帧预览与封面，并生成配音/古琴试听样本**：
   ```powershell
   .\.venv\Scripts\python.exe skills/explainer-video/scripts/pipeline.py `
     --storyboard examples/ucchusma-mantra/storyboard.json --mode preview

   .\.venv\Scripts\python.exe skills/explainer-video/scripts/pipeline.py `
     --storyboard examples/ucchusma-mantra/storyboard.json --mode audition
   ```
2. **一键合成配音、古琴声场、字幕与 1080p 成片**：
   ```powershell
   # 使用 Edge-TTS（零显卡开箱即用）：
   .\.venv\Scripts\python.exe skills/explainer-video/scripts/pipeline.py `
     --storyboard examples/ucchusma-mantra/storyboard.json --mode render --engine edge --fps 24 --workers 3

   # 或使用本地 GPU F5-TTS（推荐，古典断句更自然）：
   .\.venv\Scripts\python.exe skills/explainer-video/scripts/pipeline.py `
     --storyboard examples/ucchusma-mantra/storyboard.json --mode render --engine f5 --fps 24 --workers 3
   ```
   > **注**：示例分镜中引用了 `chant_dahuayan.wav`、`chant_tifo.wav`、`ref_yunjian.wav` 与 `ucchusma_deity.png` 等外部素材；复现完整示例时请将对应音画素材置于 `output/ucchusma-mantra/assets/`，或替换为纯 TTS / 自备音频文件。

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
│       └── storyboard.json                  # 《穢跡金剛咒》17幕 v3 完整讲解分镜示例
└── skills/
    └── explainer-video/
        ├── SKILL.md                         # Antigravity Skill 主指令
        ├── references/
        │   ├── storyboard_schema.md         # 分镜 JSON 规范与 12 类场景模板说明
        │   └── visual_and_tool_guide.md     # 视觉排版规范与主流讲解视频工具链对比
        ├── templates/
        │   ├── stage.html                   # 1920x1080 HTML5/SVG/Canvas 动态渲染舞台（12 模板）
        │   └── cover.html                   # 1920x1080 极简书法封面渲染模板
        └── scripts/
            ├── setup_fonts.py               # 自动下载 SIL OFL NotoSerifSC 与 YujiSyuku 字体
            ├── pipeline.py                  # 主流水线（preview / audition / audio / render）
            ├── generate_audio.py            # 逐句 TTS / 外部音频整合与精确 SRT 字幕生成
            ├── f5_tts_worker.py             # .venv_tts 本地 GPU F5-TTS 批量推理工作脚本
            ├── synthesize_bgm.py            # 纯 Python 古琴泛音、嗡音与章节颂钵声场合成器
            └── render_video.py              # 无头 Chrome/Edge CDP 并行渲染与侧链混音输出
```

---

## 字体与许可 / License & Credits

- 本项目代码基于 **MIT License** 开源。
- 字体 **Noto Serif SC**（Google）与 **Yuji Syuku**（Kinuta Font Factory）均采用 **SIL Open Font License 1.1 (OFL)**，由 `setup_fonts.py` 按需从 Google Fonts 官方仓库下载，不随仓库打包二进制字体文件。
