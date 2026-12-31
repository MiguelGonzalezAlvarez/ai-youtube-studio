# QA Verification Report — Round 1 (baseline commit `099ac7e`)

## Static Checks & Unit/Integration Tests
- `ruff check src tests`: **PASS** (0 errors)
- `mypy --python-executable /usr/bin/python3 src/ai_youtube_studio`: **PASS** (0 issues in 19 files)
- `PYTHONPATH=src:/usr/lib/python3.14/site-packages pytest -v`: **PASS** (**24/24 passed** in 165.9s)
- `data/tools_catalog.json` vs `docs/TOOLS_EVALUATION.md`: **PASS** (18 unique verified tools: `1 ADOPT_CORE`, `10 ADOPT_ADAPTER`, `6 DEFER`, `1 REJECT`; Post 3/6 disclosure present)
- CLI smoke (`analyze-tools`, `init`, `repurpose`, `breakdown`, `loop --iterations 3`): **PASS**

## 3-Iteration Loop Score Progression (1280×720 @ 24fps)
| Iteration | Strategy | Score | Delta | Duration | Size | Resolution | Weaknesses |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | `iter-1-mvp` | **65.9** | — | 36.78s | 1.36 MB | 1280×720 | 12 |
| 2 | `iter-2-quality` | **92.5** | +26.6 | 52.03s | 5.22 MB | 1280×720 | 3 |
| 3 | `iter-3-ecosystem` | **96.0** | +3.5 | 59.35s | 5.75 MB | 1280×720 | 1 |

- **Iter 3 16:9 audio**: `aac` stereo, `mean_volume=-18.0 dB`, `max_volume=-6.4 dB` (non-silent, clean loudness). Sample rate is `96000 Hz` (minor polish: prefer `-ar 48000`).
- **Iter 3 9:16 Shorts**:
  - `short_01_scene_01_hook.mp4`: `1080×1920`, `24fps`, `h264/aac`, `12.08s`, `1.10 MB`
  - `short_02_scene_03_data.mp4`: `1080×1920`, `24fps`, `h264/aac`, `8.83s`, `0.89 MB`
- **External scaffolds**: `blender_scene.py`, `explainer_spec.json`, `hyperframes_composition/`, `manim_scene.py`, `remotion_project/`, `threejs_preview/` all generated.

## Visual & Content Bugs Found (Action Required)
1. **BUG (`script.py:57,218`) — Mid-word headline truncation**: `idea.working_title[:68]` clipped `"open-source"` to `"open-sour"` in `qa_reports/iter_1/frame_01.png`. Fix with word-boundary truncation.
2. **BUG (`idea.py:94,96`, `script.py:157`) — Awkward topic repetition**: Topic `"Cómo construir..."` produced `"¿Cómo automatizar Cómo construir..."`, `"La verdad sobre Cómo construir..."`, and `"Cuando intentas escalar Cómo construir..."` (`qa_reports/iter_2/frame_01.png`, `frame_03.png`; `qa_reports/iter_3/frame_01.png`). Normalize leading `"Cómo "` / lowercase first word when interpolating.
3. **BUG (`animation.py:594`) — `COMPARISON` slide column mismatch**: Bullets formatted as `"Cortes simples vs crossfades y zoom"` are split by index into `ANTES` (1 item) vs `AHORA` (2 items) instead of splitting each `"X vs Y"` onto left vs right (`qa_reports/iter_2/frame_07.png`, `qa_reports/iter_3/frame_06.png`).
4. **BUG (`animation.py:657`, `_render_timeline`) — Edge clipping on Timeline cards**: First and last timeline node boxes clip off the left (`x=0`) and right (`x=1280`) edges (`qa_reports/iter_2/frame_06.png`). Clamp box X within canvas margins.
5. **BUG (`animation.py:322,654,750`) — Internal `visual_cue` shown on-screen**: Developer stage directions (`"Entrada con titular de alto contraste y subtítulo animado."`, `"Pantalla final limpia con comando CLI y enlace al repositorio."`) appear verbatim to viewers (`qa_reports/iter_1/frame_01.png`, `qa_reports/iter_2/frame_08.png`, `qa_reports/iter_3/frame_08.png`). Render viewer-facing copy (e.g., bullets / concise narration excerpt / CTA line) instead.
6. **BUG (`clipper.py`) — Double subtitles in 9:16 Shorts**: Both `short_01_scene_01_hook.png` and `short_02_scene_03_data.png` show the tiny white burned-in 16:9 subtitle inside the viewport **plus** the large yellow vertical subtitle below. Slice Shorts from a clean un-subtitled pre-burn master (or pass clean master path from `editing.py`) so only the vertical Short captions appear.
7. **POLISH (`editing.py:303,310`) — AAC sample rate 96 kHz**: `loudnorm` upsamples internally to `96000 Hz`; add `-ar 48000` for YouTube-standard 48 kHz AAC.
