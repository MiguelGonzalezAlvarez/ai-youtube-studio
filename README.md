# AI YouTube Studio

Pipeline **open-source, modular y reproducible en Linux headless** para producir vídeos de YouTube de extremo a extremo en **7 fases**, con un **bucle agéntico de mejora continua** (>= 3 iteraciones), recorte automático de Shorts **9:16**, análisis plano a plano de vídeos virales y reutilización de posts/hilos.

> **Estado:** En desarrollo activo (Iteración 1 -> 2 -> 3). Cero APIs de pago obligatorias: todo el flujo por defecto funciona localmente con Python, Pillow, NumPy y FFmpeg, con adaptadores opcionales para herramientas externas verificadas.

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

1. **Idea** (`stages/idea.py` + `stages/repurpose.py`): genera el `IdeaBrief` (ángulo, gancho, propuesta de valor, tags) o reutiliza un post/hilo viral (inspirado en Popost).
2. **Script** (`stages/script.py`): crea un guion multi-escena estilo Vox/Explainer con roles narrativos, indicaciones visuales, bullets, datos para gráficos y puntuación de highlight.
3. **Animation** (`stages/animation.py`): renderiza escenas 16:9 con tipografía cinética, gráficos animados y movimiento de cámara (más exportación opcional a Manim / HyperFrames / Remotion).
4. **Voiceover** (`stages/voiceover.py`): sintetiza narración WAV y subtítulos SRT sincronizados por escena (detecta motores TTS locales y degrada limpiamente a síntesis determinista en entornos offline/CI).
5. **Music** (`stages/music.py`): genera música ambiental procedural WAV ajustada al mood y BPM (con adaptador opcional para ACE Music / ACE-Step).
6. **Editing** (`stages/editing.py`): compone el MP4 H.264/AAC final con FFmpeg, transiciones, recorte de silencios (inspirado en Scarlet), auto-ducking, subtítulos quemados y normalización `-16 LUFS`.
7. **Publish** (`stages/publish.py`): empaqueta miniatura `1280x720`, `metadata.json` (títulos, descripción, tags SEO, capítulos), `subtitles.srt`, `subtitles.vtt` y `publish_checklist.md`.

Además:
- **Shorts 9:16** (`stages/clipper.py`, inspirado en NeonClipping): extrae los segmentos de mayor `highlight_score` y genera clips verticales `1080x1920` con subtítulos quemados.
- **Breakdown viral** (`stages/repurpose.py`, inspirado en Rea Video): analiza un vídeo existente plano por plano con `ffprobe` + deltas visuales.
- **Bucle agéntico** (`agentic_loop.py`): evalúa cada render real con una rúbrica explícita de 6 dimensiones, detecta debilidades y aplica mejoras de estrategia en cada iteración.

## Requisitos

- Python **3.11+**
- **FFmpeg** y **ffprobe** en `PATH`
- Dependencias Python principales: `pydantic>=2.6`, `Pillow>=10.0`, `numpy>=1.24`

## Instalación

```bash
git clone https://github.com/MiguelGonzalezAlvarez/ai-youtube-studio.git
cd ai-youtube-studio
python -m pip install -e ".[dev]"
```

## Uso por CLI (`ai-studio`)

```bash
# 1. Crear una configuración inicial
ai-studio init --config project.json --topic "Automatizar vídeos de YouTube con IA"

# 2. Ejecutar el pipeline completo (preset 1=MVP, 2=Calidad, 3=Ecosistema)
ai-studio generate --topic "Automatizar vídeos de YouTube con IA" --preset 3 --shorts --output-dir output/demo

# 3. Ejecutar el bucle agéntico de 3 iteraciones
ai-studio loop --topic "Automatizar vídeos de YouTube con IA" --iterations 3 --output-dir output/loop

# 4. Consultar la matriz verificada de herramientas y binarios locales
ai-studio analyze-tools

# 5. Analizar un vídeo de referencia plano por plano (Rea Video-inspired)
ai-studio breakdown --video output/loop/iter_03/final_video.mp4 --output-dir output/breakdown

# 6. Convertir un post/hilo viral en IdeaBrief (Popost-inspired)
ai-studio repurpose --input "3 razones por las que..." --output output/repurpose.json

# 7. Generar Shorts 9:16 desde un manifest existente
ai-studio shorts --manifest output/demo/manifest.json --max-shorts 2
```

## Evaluación de herramientas

El análisis técnico verificado (repositorios reales, licencias, soporte Linux headless y veredicto `ADOPT_CORE` / `ADOPT_ADAPTER` / `DEFER` / `REJECT`) se publica en [`docs/TOOLS_EVALUATION.md`](docs/TOOLS_EVALUATION.md) y [`data/tools_catalog.json`](data/tools_catalog.json).

## Verificación e iteraciones

Los resultados comparativos de las 3 iteraciones y los informes de QA visual/multimedia se actualizarán automáticamente en esta sección tras completar la verificación de la Iteración 3.

## Licencia

Distribuido bajo licencia [MIT](LICENSE).
