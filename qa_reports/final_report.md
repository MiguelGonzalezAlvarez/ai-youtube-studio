# QA Verification Report — Round 2 Final (`4485599` + `7070d15`)

**Status: PASS** (all 7 Round 1 visual/content/audio findings resolved and verified via `read_file` + `ffprobe`).

## Static Checks & Automated Tests
- `ruff check src tests`: **PASS** (0 errors)
- `mypy --python-executable /usr/bin/python3 src/ai_youtube_studio`: **PASS** (0 issues in 19 source files)
- `PYTHONPATH=src:/usr/lib/python3.14/site-packages pytest -v`: **PASS** (**24/24 passed** in 115.1s)
  - `tests/test_idea_script_repurpose.py`: 10/10
  - `tests/test_media_stages.py`: 3/3 (incl. Scarlet-inspired silence trimming, ducking, loudnorm, burned subtitles, 9:16 Shorts, thumbnail, SRT/VTT, truthful adapter probe)
  - `tests/test_pipeline_and_loop.py`: 3/3 (end-to-end 7-stage manifest, 3-iteration loop monotonic score progression, CLI subcommands)
  - `tests/test_schemas.py`: 5/5 (strict Pydantic v2 `extra="forbid"`, bounds, JSON round-trip)
  - `tests/test_tools_catalog.py`: 3/3 (18 unique verified tools match `docs/TOOLS_EVALUATION.md`, Post 3/6 disclosure present, license flags accurate)

## 3-Iteration Agentic Loop Score Progression (1280×720 @ 24fps)
| Iteration | Strategy | Score | Delta | Hook | Visual | Pacing | Audio | Subtitles | Ecosystem | Duration | Size | Sample Rate | Weaknesses |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | `iter-1-mvp` | **65.9** | — | 62.0 | 53.0 | 45.0 | 84.0 | 82.0 | 75.0 | 35.07s | 1.30 MB | 48000 Hz | 12 |
| 2 | `iter-2-quality` | **92.5** | +26.6 | 100.0 | 100.0 | 75.0 | 100.0 | 100.0 | 75.0 | 50.36s | 5.04 MB | 48000 Hz | 3 |
| 3 | `iter-3-ecosystem` | **96.0** | +3.5 | 100.0 | 100.0 | 75.0 | 100.0 | 100.0 | 100.0 | 58.49s | 5.45 MB | 48000 Hz | 1 |

- **Iter 3 16:9 audio**: `aac` stereo `48000 Hz`, `mean_volume=-18.0 dB`, `max_volume=-6.4 dB` (non-silent, YouTube loudness target met).
- **Iter 3 9:16 Shorts** (sliced from clean un-subtitled `final_video_clean.mp4`):
  - `short_01_scene_01_hook.mp4`: `1080×1920`, `24fps`, `h264/aac 48000 Hz`, `12.08s`, `1.02 MB`
  - `short_02_scene_03_data.mp4`: `1080×1920`, `24fps`, `h264/aac 48000 Hz`, `8.79s`, `0.86 MB`
- **External scaffolds**: `blender_scene.py`, `explainer_spec.json`, `hyperframes_composition/`, `manim_scene.py`, `remotion_project/`, `threejs_preview/`.

## Round 1 Findings — Verification Results
1. **Mid-word headline truncation (`script.py`)**: **FIXED** — `iter_1/frame_01.png` renders `"Guía práctica: construir un estudio de YouTube con IA open-source"` intact.
2. **Duplicate `"Cómo"` phrasing (`idea.py`, `script.py`)**: **FIXED** — `iter_2/frame_01.png` renders `"¿Cómo construir un estudio de YouTube con IA open-source?"` and `iter_3/frame_01.png` renders `"El flujo real para construir un estudio de YouTube con IA"`.
3. **`COMPARISON` column split (`animation.py`)**: **FIXED** — `iter_2/frame_07.png` & `iter_3/frame_06.png` render symmetric `ANTES` (`Cortes simples`, `Audio plano`, `Solo 16:9`) vs `AHORA` (`Crossfades y zoom`, `Ducking y loudnorm`, `Shorts 9:16 + SEO`).
4. **Timeline card edge clipping (`animation.py`)**: **FIXED** — `iter_2/frame_06.png` keeps all 3 cards fully inside margins with centered node numbers.
5. **Internal `visual_cue` leak (`animation.py`)**: **FIXED** — `iter_3/frame_01.png` shows `"7 fases"` and `iter_3/frame_08.png` shows `"ai-studio loop --iterations 3"` (zero stage directions leaked).
6. **Double subtitles on 9:16 Shorts (`clipper.py`, `editing.py`)**: **FIXED** — both `short_01_scene_01_hook.png` and `short_02_scene_03_data.png` show clean un-subtitled 16:9 footage inside the viewport and a single yellow vertical caption below.
7. **96 kHz AAC sample rate (`editing.py`, `clipper.py`)**: **FIXED** — all 16:9 and 9:16 outputs are now `48000 Hz`.

## Minor Non-Blocking Cosmetic Nits (Backlog)
- `script.py:50` (Iter 1 MVP only): `idea.angle[:42]` truncates `"herramientas"` to `"herra"` on the Iter 1 title subtitle.
- `publish.py` thumbnail word-slice: `"EL FLUJO REAL / PARA CONSTRUIR / UN"` ends on trailing article `"UN"` for long Spanish titles; strip trailing stopwords when building the 4–5 word thumbnail headline.
