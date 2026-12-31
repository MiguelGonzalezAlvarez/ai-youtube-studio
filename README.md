# AI YouTube Studio

Pipeline **open-source, modular y reproducible en Linux headless** para producir vídeos de YouTube de extremo a extremo en **7 fases**, con un **bucle agéntico de mejora continua** (`>= 3` iteraciones), recorte automático de **Shorts 9:16**, análisis plano a plano de vídeos virales y reutilización de posts/hilos.

> **Cero APIs de pago obligatorias:** el flujo completo funciona localmente en CPU con Python, Pydantic v2, Pillow, NumPy y FFmpeg, manteniendo el núcleo bajo licencia **MIT** y ofreciendo adaptadores/exportadores opcionales para herramientas externas verificadas.

## Arquitectura del pipeline (7 fases)

```mermaid
flowchart LR
    A[1. Idea] --> B[2. Script]
    B --> C[3. Animation]
    C --> D[4. Voiceover]
    D --> E[5. Music]
    E --> F[6. Editing]
    F --> G[7. Publish]
    F -.-> S[Shorts 9:16]
    R[Post viral / Vídeo ref.] -.-> A
```

| Fase | Módulo | Función principal |
| :--- | :--- | :--- |
| 1. Idea | `stages/idea.py`, `stages/repurpose.py` | Genera `IdeaBrief` (ángulo, hook, propuesta de valor, tags) o reutiliza un post/hilo viral (inspirado en Popost). |
| 2. Script | `stages/script.py` | Construye guiones multi-escena estilo Vox/Explainer con roles narrativos, bullets, datos para gráficos y `highlight_score`. |
| 3. Animation | `stages/animation.py` | Renderiza escenas 16:9 (`TITLE_CARD`, `KINETIC_BULLETS`, `BAR_CHART`, `LINE_CHART`, `COMPARISON`, `TIMELINE`, `QUOTE`, `OUTRO_CTA`) con movimiento de cámara y 6 scaffolds externos. |
| 4. Voiceover | `stages/voiceover.py` | Detecta motores TTS locales (`voicebox` → `piper` → `edge-tts` → `espeak-ng`) y degrada limpiamente a síntesis determinista WAV + SRT sincronizado por escena. |
| 5. Music | `stages/music.py` | Genera música ambiental estéreo procedural WAV (`ambient_calm`, `lofi_pulse`, `cinematic_drive`) ajustada al BPM, con puente opcional para `ACE-Step`. |
| 6. Editing | `stages/editing.py` | Compositor FFmpeg: transiciones `xfade`, recorte de silencios `silencedetect` (caso de uso de Scarlet sin GUI), `sidechaincompress` auto-ducking, subtítulos ASS quemados, `loudnorm` (-16 LUFS) y AAC **48 kHz**. |
| 7. Publish | `stages/publish.py` | Miniatura `1280x720`, `metadata.json` (títulos, descripción, tags SEO, capítulos), `subtitles.srt`, `subtitles.vtt` y `publish_checklist.md`. |
| Extra: Shorts 9:16 | `stages/clipper.py` | Selecciona los segmentos de mayor `highlight_score`, recorta desde el master limpio sin subtítulos (`final_video_clean.mp4`) y renderiza clips verticales `1080x1920` con un único subtítulo quemado. |
| Extra: Breakdown | `stages/repurpose.py` | Análisis plano a plano con `ffprobe` + deltas visuales NumPy (inspirado en Rea Video). |

En ejecución (`pipeline.py`), `voiceover` se sintetiza justo antes de `animation` para que cada escena dure exactamente lo mismo que su narración, preservando el orden lógico `Idea → Script → Animation → Voiceover → Music → Editing → Publish` en el manifest.

## Requisitos e instalación

- **Python 3.11+** (probado en 3.12 en CI y 3.14 local)
- **FFmpeg** y **ffprobe** en `PATH`
- Dependencias principales: `pydantic>=2.6`, `Pillow>=10.0`, `numpy>=1.24`

```bash
git clone https://github.com/MiguelGonzalezAlvarez/ai-youtube-studio.git
cd ai-youtube-studio
python -m pip install -e ".[dev]"
```

## Uso por CLI (`ai-studio`)

```bash
# 1. Crear una configuración inicial project.json
ai-studio init --config project.json --topic "Construir un estudio de YouTube con IA open-source"

# 2. Ejecutar el pipeline completo (preset 1=MVP, 2=Calidad, 3=Ecosistema)
ai-studio generate --topic "Construir un estudio de YouTube con IA open-source" --preset 3 --shorts --output-dir output/demo

# 3. Ejecutar el bucle agéntico de 3 iteraciones con evaluación crítica y delta de puntuación
ai-studio loop --topic "Construir un estudio de YouTube con IA open-source" --iterations 3 --output-dir output/loop

# 4. Consultar la matriz verificada de 18 herramientas y binarios locales
ai-studio analyze-tools

# 5. Analizar un vídeo de referencia plano por plano (Rea Video-inspired)
ai-studio breakdown --video output/loop/iter_03/final_video.mp4 --output-dir output/breakdown

# 6. Convertir un post/hilo viral en IdeaBrief (Popost-inspired)
ai-studio repurpose --input "3 razones por las que..." --output output/repurpose.json

# 7. Generar Shorts 9:16 desde un manifest existente
ai-studio shorts --manifest output/demo/manifest.json --max-shorts 2
```

## Bucle agéntico de 3 iteraciones (evidencia real verificada)

Evaluación real de `ai-studio loop --iterations 3` en `1280x720 @ 24fps` (detalles completos en [`qa_reports/final_report.md`](qa_reports/final_report.md)):

| Iteración | Estrategia | Score | Delta | Hook | Visual | Ritmo | Audio | Subtítulos | Ecosistema | Duración | Tamaño | Audio AAC |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | `iter-1-mvp` | **65.9** | — | 62.0 | 53.0 | 45.0 | 84.0 | 82.0 | 75.0 | 35.07s | 1.30 MB | 48000 Hz |
| 2 | `iter-2-quality` | **92.5** | +26.6 | 100.0 | 100.0 | 75.0 | 100.0 | 100.0 | 75.0 | 50.36s | 5.04 MB | 48000 Hz |
| 3 | `iter-3-ecosystem` | **96.0** | +3.5 | 100.0 | 100.0 | 75.0 | 100.0 | 100.0 | 100.0 | 58.49s | 5.45 MB | 48000 Hz |

- **Audio Iteración 3 (16:9):** `aac` estéreo `48000 Hz`, `mean_volume=-18.0 dB`, `max_volume=-6.4 dB` (cumple objetivo YouTube `-16 LUFS`).
- **Shorts 9:16 generados:** `short_01_scene_01_hook.mp4` (`1080x1920`, `12.08s`, `1.02 MB`) y `short_02_scene_03_data.mp4` (`1080x1920`, `8.79s`, `0.86 MB`), con subtítulos simples (sin doble subtítulo).
- **Scaffolds externos exportados (6):** `blender_scene.py`, `explainer_spec.json`, `hyperframes_composition/`, `manim_scene.py`, `remotion_project/`, `threejs_preview/`.

### Muestras visuales (QA Ronda 2)

| Iter 3 — Gráfico animado (16:9) | Iter 3 — Comparativa `ANTES` vs `AHORA` | Iter 3 — Short 9:16 |
| :---: | :---: | :---: |
| ![Gráfico de datos](qa_reports/iter_3/frame_04.png) | ![Comparativa](qa_reports/iter_3/frame_06.png) | ![Short vertical 9:16](qa_reports/iter_3/short_01_scene_01_hook.png) |

## Matriz verificada de herramientas (18 repositorios reales)

Se auditaron las 4 capturas del hilo original mediante `gh api` e inspección de README (nota: el **Post 3/6** del hilo no estaba incluido en las capturas subidas, lo que explica la diferencia respecto al titular de "20 repos"). Informe completo en [`docs/TOOLS_EVALUATION.md`](docs/TOOLS_EVALUATION.md) y catálogo estructurado en [`data/tools_catalog.json`](data/tools_catalog.json).

| Veredicto | Cantidad | Herramientas |
| :--- | :---: | :--- |
| **`ADOPT_CORE`** | 1 | `FFmpeg` (`FFmpeg/FFmpeg`, 71.3K★) |
| **`ADOPT_ADAPTER`** | 10 | `Explainer Video` (`MIT`), `HyperFrames` (`Apache-2.0`), `Remotion` (dual free/company), `Manim` (recom. `ManimCommunity/manim`), `Rea Video` (`Apache-2.0`), `Popost` (`Apache-2.0` + restricción SaaS), `Cinecode` (`MIT`), `Voicebox` (`MIT`), `ACE Music` (`MIT`), `NeonClipping` (**AGPL-3.0**, solo adaptador externo sin código incrustado) |
| **`DEFER`** | 6 | `Three.js`, `Papercraft`, `Animation Skills`, `Shorts Studio`, `Blender MCP` (`GPL-3.0`), `C++ 3D Styles` |
| **`REJECT`** | 1 | `Scarlet` (`Forward-Future/scarlet` — app de escritorio Tauri/Rust con GUI, no headless/CLI; su recorte de pausas se implementa nativamente con `FFmpeg silencedetect`) |

### Variables opcionales para adaptadores externos

- `VOICEBOX_URL`: puente HTTP opcional al servidor local de Voicebox.
- `ACE_STEP_URL`: puente HTTP opcional al servidor local de ACE-Step.
- Herramientas detectadas automáticamente si están en `PATH`: `manim`, `espeak-ng`, `piper`, `edge-tts`, `node`/`npm`.

## Calidad y CI

El workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) ejecuta `ruff`, `mypy`, `pytest` y validación del catálogo en cada `push`/`pull_request` sobre `main`.

Última verificación local (Ronda 2):
- `ruff check src tests`: **0 errores**
- `mypy src/ai_youtube_studio`: **0 issues en 19 archivos fuente**
- `pytest -v`: **24/24 tests en verde** (`115.1s`)

## Licencia

Distribuido bajo licencia [MIT](LICENSE).
