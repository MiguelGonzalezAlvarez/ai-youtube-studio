# Evaluación Técnica de Herramientas — AI YouTube Studio

Este documento consolida la verificación real vía **GitHub API** y análisis técnico de las herramientas visibles en las 4 capturas del hilo fuente (`joyus22` — *"20 free GitHub repos that can help you build your own AI-powered YouTube studio"*), evaluadas para construir un pipeline **público, reproducible en GitHub, automatizado y compatible con Linux headless sin APIs de pago obligatorias**.

> **Nota sobre completitud de las capturas:**  
> En las 4 imágenes analizadas se identifican exactamente **18 herramientas únicas** (el Post **3/6** del hilo **no fue incluido** en las capturas subidas, salvo el recorte final de la tarjeta de `NeonClipping` al inicio de la imagen 3). No se inventa ni se rellena ninguna herramienta faltante: las 18 entradas aquí documentadas corresponden íntegramente a lo visible y verificado en GitHub el `2026-12-31`.
>
> **Imágenes inspeccionadas:**
> - `media_1798734111409_fbcb770c.jpg` — Post 1/6 (tarjeta *20 free GitHub repos* + 8 miniaturas)
> - `media_1798734111321_fefb11a5.jpg` — Post 2/6 (*IDEAS & VIDEO CREATION*, peek de HyperFrames y Remotion)
> - `media_1798734111257_dc7a210c.jpg` — Post 4/6 (*VOICE & MUSIC*, peek de NeonClipping, tarjeta de Scarlet)
> - `media_1798734111204_6d029900.jpg` — Post 5/6 y 6/6 (*VIDEO EDITING & AUTOMATION* + diagrama de 7 fases)

---

## Criterios de Decisión

- **`ADOPT_CORE`** — Integrada de forma nativa y obligatoria en el pipeline por defecto (Linux headless, CPU, licencia compatible, sin API keys).
- **`ADOPT_ADAPTER`** — Adaptador/exportador opcional desacoplado (`src/ai_youtube_studio/integrations/`). Se activa si el usuario dispone de la dependencia (Node/Chromium, GPU, LaTeX, etc.) o bajo su propia licencia; en caso contrario degrada limpiamente al motor nativo.
- **`DEFER`** — Valiosa a futuro (v2), pero prescindible, especializada o demasiado pesada/compleja para el MVP reproducible v1.
- **`REJECT`** — Incompatible con automatización headless Linux/CI o fuera del alcance del pipeline (conservando sus mejores ideas como implementación nativa).

---

## Resumen Ejecutivo (18 Herramientas Verificadas)

| # | Herramienta | Repositorio Verificado | ★ (API) | Licencia | Stack | Linux Headless | GPU | Fase Principal | Fit | Effort | Veredicto |
|---|---|---|---:|---|---|:---:|:---:|---|---:|---:|---|
| 1 | **FFmpeg** | [`FFmpeg/FFmpeg`](https://github.com/FFmpeg/FFmpeg) | 71,343 | LGPL-2.1+ / GPL-2.0+ | C (CLI) | ✅ | No | Editing | 10 | 2 | **`ADOPT_CORE`** |
| 2 | **Explainer Video** | [`doorlessai/explainer-video`](https://github.com/doorlessai/explainer-video) | 8,200 | MIT | HTML/Canvas/Three.js | ✅ | No | Animation | 9 | 4 | **`ADOPT_ADAPTER`** |
| 3 | **HyperFrames** | [`heygen-com/hyperframes`](https://github.com/heygen-com/hyperframes) | 117,512 | Apache-2.0 | TS / Node ≥22.19 | ✅ | No | Editing | 9 | 4 | **`ADOPT_ADAPTER`** |
| 4 | **Remotion** | [`remotion-dev/remotion`](https://github.com/remotion-dev/remotion) | 82,727 | Dual (Free / Company)* | TS / React / Chromium | ✅ | No | Editing | 8 | 5 | **`ADOPT_ADAPTER`** |
| 5 | **Manim** | [`3b1b/manim`](https://github.com/3b1b/manim) _(fork rec.: [`ManimCommunity/manim`](https://github.com/ManimCommunity/manim))_ | 98,412 _(45,261)_ | MIT | Python / Cairo / Pango | ✅ | No | Animation | 9 | 4 | **`ADOPT_ADAPTER`** |
| 6 | **Rea Video** | [`JuneYaooo/rea-video`](https://github.com/JuneYaooo/rea-video) | 23,243 | Apache-2.0 | Python ≥3.10 / FFmpeg | ✅ | No | Idea | 9 | 4 | **`ADOPT_ADAPTER`** |
| 7 | **Popost** | [`PopostAI/popost`](https://github.com/PopostAI/popost) | 13,985 | Popost (Apache-2.0 + restr.)* | TS / Node / Chromium | ✅ | No | Idea | 7 | 5 | **`ADOPT_ADAPTER`** |
| 8 | **Cinecode** | [`sarpstar/cinecode`](https://github.com/sarpstar/cinecode) | 3,746 | MIT | Python / Node 22 / Three.js | ✅ | No | Script | 8 | 5 | **`ADOPT_ADAPTER`** |
| 9 | **Voicebox** | [`jamiepine/voicebox`](https://github.com/jamiepine/voicebox) | 64,198 | MIT | Python / TTS / HTTP+MCP | ✅ | Opcional | Voiceover | 9 | 4 | **`ADOPT_ADAPTER`** |
| 10 | **ACE Music** | [`ACE-Music/ACE-Step-1.5`](https://github.com/ACE-Music/ACE-Step-1.5) _(alt.: [`ACE-Music-V1-Flash`](https://github.com/ACE-Music/ACE-Music-V1-Flash))_ | 17,091 _(8,930)_ | MIT _(Apache-2.0)_ | Python / PyTorch / DiT | ✅ | Sí (≥4 GB) | Music | 8 | 5 | **`ADOPT_ADAPTER`** |
| 11 | **NeonClipping** | [`iamajmeena/neonclipping`](https://github.com/iamajmeena/neonclipping) | 3,939 | **AGPL-3.0*** | Python 3.10–3.13 / FFmpeg | ✅ (beta) | Opcional | Publish (Shorts) | 8 | 4 | **`ADOPT_ADAPTER`** |
| 12 | **Three.js** | [`mrdoob/three.js`](https://github.com/mrdoob/three.js) | 123,646 | MIT | JS / WebGL / WebGPU | ✅ (via Chromium) | Opcional | Animation | 7 | 7 | **`DEFER`** |
| 13 | **Papercraft** | [`xikhar/papercraft`](https://github.com/xikhar/papercraft) | 5,640 | MIT | JS / Three.js / Py capture | ✅ | No | Animation | 6 | 5 | **`DEFER`** |
| 14 | **Animation Skills** | [`iart-ai/motion-skills`](https://github.com/iart-ai/motion-skills) _(alt.: [`claude-animation-skills`](https://github.com/artemnovitckii/claude-animation-skills))_ | 3,983 _(4,726)_ | MIT | JS / Skills de agente | ✅ | No | Animation | 7 | 4 | **`DEFER`** |
| 15 | **Shorts Studio** | [`fahniazz/shorts-studio-skills`](https://github.com/fahniazz/shorts-studio-skills) | 1,365 | MIT | TS / Remotion / Three.js | ✅ | No | Publish (Shorts) | 6 | 6 | **`DEFER`** |
| 16 | **Blender MCP** | [`ahujasid/mcp-for-blender`](https://github.com/ahujasid/mcp-for-blender) _(antes `blender-mcp`)_ | 42,853 | **GPL-3.0*** | Python / MCP / Blender | ⚠️ (Xvfb/EGL) | Sí (rec.) | Animation | 6 | 8 | **`DEFER`** |
| 17 | **C++ 3D Styles** | [`petergpt/cpp-3d-styles`](https://github.com/petergpt/cpp-3d-styles) | 3,413 | MIT | C++20 (`clang++`) / FFmpeg | ✅ | No | Animation | 5 | 7 | **`DEFER`** |
| 18 | **Scarlet** | [`Forward-Future/scarlet`](https://github.com/Forward-Future/scarlet) | 2,275 | MIT | TS / Rust / Tauri (GUI) | ❌ (GUI preview) | No | Editing | 3 | 8 | **`REJECT`** |

*\*Alertas de licencia:* Remotion (gratuita solo para individuos/empresas pequeñas), Popost (Apache-2.0 con restricción comercial SaaS a terceros), NeonClipping (AGPL-3.0 copyleft fuerte — no embeber código en un repo MIT), Blender MCP (GPL-3.0).

**Distribución de veredictos:** `1 ADOPT_CORE` · `10 ADOPT_ADAPTER` · `6 DEFER` · `1 REJECT` = **18 herramientas verificadas**.

---

## Mapa de Arquitectura en el Pipeline de 7 Fases

```mermaid
flowchart LR
    subgraph S1["1. Idea"]
        I_CORE["Core: stages/idea.py"]
        I_REA["Adapter: Rea Video (VIDEO.md)"]
        I_POP["Adapter: Popost (repurpose)"]
    end

    subgraph S2["2. Script"]
        SC_CORE["Core: stages/script.py"]
        SC_CINE["Adapter: Cinecode (story/QC)"]
    end

    subgraph S3["3. Animation"]
        A_CORE["Core: Pillow + NumPy + FFmpeg"]
        A_EXP["Adapter: Explainer Video"]
        A_MAN["Adapter: Manim CE"]
        A_DEF["Defer (v2): Three.js, Papercraft, Animation Skills, Blender MCP, C++ 3D Styles"]
    end

    subgraph S4["4. Voiceover"]
        V_CORE["Core: Local TTS / fallback determinista + SRT"]
        V_VB["Adapter: Voicebox (HTTP/MCP)"]
    end

    subgraph S5["5. Music"]
        M_CORE["Core: Sintetizador ambient NumPy"]
        M_ACE["Adapter: ACE Music (ACE-Step 1.5)"]
    end

    subgraph S6["6. Editing"]
        E_CORE["Core: FFmpeg (ducking, loudnorm, silencedetect*, subtitles)"]
        E_HYP["Adapter: HyperFrames"]
        E_REM["Adapter: Remotion"]
    end

    subgraph S7["7. Publish + Shorts"]
        P_CORE["Core: Thumbnail + SEO + SRT/VTT + Clipper 9:16"]
        P_NEO["Adapter: NeonClipping (proceso externo AGPL)"]
    end

    S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> S7
```

*\*Nota: La funcionalidad de eliminación de pausas y malas tomas de **Scarlet** (`REJECT`) se implementa nativamente en `stages/editing.py` usando `FFmpeg silencedetect`.*

---

## Análisis Detallado por Herramienta

### 1. FFmpeg — `ADOPT_CORE`
- **Repo:** [`FFmpeg/FFmpeg`](https://github.com/FFmpeg/FFmpeg) · **71,343★** · LGPL-2.1+ / GPL-2.0+ · C · Push `2026-12-31`
- **Qué hace:** Suite CLI líder para codificación, filtrado, muxing, detección de silencios, normalización de loudness y renderizado multimedia.
- **Pros:** 100% Linux headless, sin GPU, determinista, ya instalado en `/usr/bin/ffmpeg`, cubre muxing, `loudnorm` (-16 LUFS), ducking, subtítulos quemados, recorte 9:16 y extracción de keyframes para QA.
- **Contras:** Sintaxis de filtros compleja si no se encapsula bien; requiere cuidado al pasar argumentos (`subprocess` sin `shell=True`).
- **Veredicto:** **`ADOPT_CORE`**. Es la columna vertebral obligatoria de `editing.py`, `clipper.py`, `animation.py` y verificación con `ffprobe`.

### 2. Explainer Video — `ADOPT_ADAPTER`
- **Repo:** [`doorlessai/explainer-video`](https://github.com/doorlessai/explainer-video) · **8,200★** · MIT · HTML / Canvas / Three.js · Push `2026-12-31`
- **Qué hace:** Skill open-source (`npx skills add doorlessai/explainer-video`) con más de 100 estilos de canales educativos de YouTube (Vox, Kurzgesagt, Fern, 3Blue1Brown) codificados en Three.js y Canvas puro ($0 coste en APIs de vídeo).
- **Pros:** Licencia MIT, mantenimiento activo, estilos visuales espectaculares sin depender de modelos generativos de vídeo.
- **Contras:** Orientado a agentes interactivos y captura en navegador headless (Chromium/Playwright), más lento y pesado para el core en CI.
- **Veredicto:** **`ADOPT_ADAPTER`**. Exportamos un proyecto/plantilla compatible desde `integrations/` para renderizado opcional con Chromium headless.

### 3. HyperFrames — `ADOPT_ADAPTER`
- **Repo:** [`heygen-com/hyperframes`](https://github.com/heygen-com/hyperframes) · **117,512★** · Apache-2.0 · TypeScript / Node ≥22.19 · Push `2026-12-31`
- **Qué hace:** Editor y framework de vídeo abierto de HeyGen que transforma HTML, CSS, JS y JSON seekables en MP4 deterministas, utilizable vía CLI (`npx hyperframes render`), agentes de IA o la app de escritorio (Mac/Windows/Linux).
- **Pros:** Apache-2.0, sin requisito de React, diseño nativo para agentes, soporta Linux headless.
- **Contras:** Añade stack Node ≥22.19 y Chromium al pipeline.
- **Veredicto:** **`ADOPT_ADAPTER`**. Ideal como motor de renderizado web opcional a partir de composiciones exportadas en `integrations/`.

### 4. Remotion — `ADOPT_ADAPTER`
- **Repo:** [`remotion-dev/remotion`](https://github.com/remotion-dev/remotion) · **82,727★** · Dual (Free / Company License) · TypeScript / React · Push `2026-12-31`
- **Qué hace:** Framework líder para generar vídeos programáticamente con React, escalable en servidor/Docker con Chromium headless y FFmpeg.
- **Pros:** Ecosistema enorme, render determinista muy maduro en Linux headless, ideal para vídeos basados en datos y plantillas React.
- **Contras:** Licencia dual (gratis para individuos/empresas pequeñas, exige **Company License** comercial para organizaciones más grandes) y dependencia pesada de Node/React/Chromium.
- **Veredicto:** **`ADOPT_ADAPTER`**. Se exporta un proyecto TSX + `props.json` opcional para que cada usuario decida ejecutarlo bajo su licencia.

### 5. Manim — `ADOPT_ADAPTER`
- **Repo:** [`3b1b/manim`](https://github.com/3b1b/manim) · **98,412★** · MIT · Python · Push `2026-09-09`  
  *(Fork recomendado para headless Linux: [`ManimCommunity/manim`](https://github.com/ManimCommunity/manim) · **45,261★** · MIT · Push `2026-12-30`)*
- **Qué hace:** Motor Python de animación matemática y explicativa (estilo 3Blue1Brown). La captura muestra el logo y ~98.2K★ de `3b1b/manim`.
- **Pros:** Python puro, licencia MIT, calidad insuperable para gráficos matemáticos, ecuaciones y diagramas vectoriales.
- **Contras:** `3b1b/manim` es menos estable para CLI headless que `ManimCommunity/manim`; ambos requieren dependencias nativas (Cairo, Pango, FFmpeg y opcionalmente LaTeX).
- **Veredicto:** **`ADOPT_ADAPTER`**. Exporta escenas `Scene` compatibles con Manim CE y ejecuta `manim -qm` cuando esté instalado.

### 6. Rea Video — `ADOPT_ADAPTER`
- **Repo:** [`JuneYaooo/rea-video`](https://github.com/JuneYaooo/rea-video) · **23,243★** · Apache-2.0 · Python ≥3.10 · Push `2026-12-30`
- **Qué hace:** CLI Python + FFmpeg para hacer ingeniería inversa de vídeos virales plano a plano (grabado, IA, 3D o código/plantilla) y producir un plan de remake estructurado en `VIDEO.md` + `report.html`.
- **Pros:** Apache-2.0, alineado en Python ≥3.10 + FFmpeg, formato abierto `VIDEO.md` muy útil para agentes de guion.
- **Contras:** Opcional para la generación desde tema; añade análisis de OCR/audio/BPM más allá del núcleo mínimo.
- **Veredicto:** **`ADOPT_ADAPTER`**. Inspiración directa de `stages/repurpose.py` (comando `breakdown`) y puente CLI opcional.

### 7. Popost — `ADOPT_ADAPTER`
- **Repo:** [`PopostAI/popost`](https://github.com/PopostAI/popost) · **13,985★** · Popost License (Apache-2.0 con términos adicionales) · TypeScript / Node · Push `2026-12-31`
- **Qué hace:** Convierte enlaces de posts virales de 10+ plataformas (TikTok, Instagram, YouTube, X) en proyectos editables locales con 200+ plantillas y flujo *Post to Code*.
- **Pros:** Enfoque práctico de *repurposing* viral con editor HTML y soporte para 20+ agentes de código.
- **Contras:** Licencia personalizada que restringe su uso como servicio SaaS para terceros sin acuerdo comercial; requiere Node (`^20.19 || >=22.12`) + Chromium + FFmpeg.
- **Veredicto:** **`ADOPT_ADAPTER`**. Se implementa `repurpose.py` propio en MIT; Popost queda solo como adaptador CLI opcional externo.

### 8. Cinecode — `ADOPT_ADAPTER`
- **Repo:** [`sarpstar/cinecode`](https://github.com/sarpstar/cinecode) · **3,746★** · MIT · Python / Three.js / Node 22 / FFmpeg · Push `2026-12-08`
- **Qué hace:** Convierte prompts cortos en cortometrajes, explainers y anuncios construidos enteramente en código, con diseño sonoro, mastering -14 LUFS, QC automático (`QC.py`) y auditoría `licenses.csv`.
- **Pros:** Licencia MIT, filosofía idéntica de determinismo y control de calidad verificable, tests en Linux y Windows.
- **Contras:** Documentación principal mayoritariamente en turco, requiere Node 22+ y Chrome headless.
- **Veredicto:** **`ADOPT_ADAPTER`**. Exportador opcional de proyectos de cortometraje y referencia de diseño para el loop de QC.

### 9. Voicebox — `ADOPT_ADAPTER`
- **Repo:** [`jamiepine/voicebox`](https://github.com/jamiepine/voicebox) · **64,198★** · MIT · Python · Push `2026-12-16`
- **Qué hace:** Estudio de voz open-source local (alternativa a ElevenLabs): clonación zero-shot, múltiples motores TTS (Qwen3-TTS, Kokoro, Chatterbox), auto-chunking con crossfade para guiones largos, API HTTP compatible con OpenAI (`POST /v1/audio/speech`) y servidor MCP.
- **Pros:** MIT, API HTTP estándar muy fácil de acoplar, backends Linux GPU nativos (CUDA/ROCm).
- **Contras:** Descarga pesada de pesos de modelos; poco práctico para CI sin GPU.
- **Veredicto:** **`ADOPT_ADAPTER`**. `stages/voiceover.py` soporta puente HTTP hacia Voicebox (`VOICEBOX_URL`) con degradación elegante a TTS ligero/síntesis determinista.

### 10. ACE Music — `ADOPT_ADAPTER`
- **Repo:** [`ACE-Music/ACE-Step-1.5`](https://github.com/ACE-Music/ACE-Step-1.5) · **17,091★** · MIT · Python / PyTorch · Push `2026-12-14`  
  *(Variantes de la misma org: [`ACE-Music/ACE-Music-V1-Flash`](https://github.com/ACE-Music/ACE-Music-V1-Flash) · **8,930★** · Apache-2.0 · Push `2026-12-31`; [`acestep.cpp`](https://github.com/ACE-Music/acestep.cpp) · C++17/GGML)*
- **Qué hace:** Modelo fundacional local de generación de música y canciones con voces (multi-idioma), LoRA y soporte CUDA/AMD/Intel/MLX/CPU.
- **Pros:** Calidad cercana a alternativas comerciales, licencia permisiva (MIT/Apache-2.0), v1.5 base corre con <4 GB VRAM (modelo XL 4B requiere ≥12 GB VRAM).
- **Contras:** Checkpoints pesados y dependencia de GPU para generación rápida; inviable por defecto en GitHub Actions.
- **Veredicto:** **`ADOPT_ADAPTER`**. Adaptador opcional en `integrations/` cuando existe `ACE_STEP_URL` o binario local; por defecto `stages/music.py` usa síntesis procedural en NumPy.

### 11. NeonClipping — `ADOPT_ADAPTER`
- **Repo:** [`iamajmeena/neonclipping`](https://github.com/iamajmeena/neonclipping) · **3,939★** · **AGPL-3.0** · Python 3.10–3.13 / FFmpeg · Push `2026-12-06`
- **Qué hace:** Motor local *audio-first* que transforma vídeos largos (YouTube/Twitch/local) en clips 9:16 subtitulados en ~2 min usando subtítulos/Whisper y puntuación con Ollama opcional.
- **Pros:** Excelente arquitectura de detección de momentos virales y estilos de subtítulos verticales (Hormozi, Neon, Clean).
- **Contras:** **AGPL-3.0** (no se debe embeber código en nuestro repositorio MIT); soporte Linux/macOS (`install.sh`) aún reciente y no tan maduro como el instalador Windows.
- **Veredicto:** **`ADOPT_ADAPTER`**. Invocable únicamente como subproceso externo desacoplado; el repo incluye `stages/clipper.py` propio bajo licencia MIT.

### 12. Three.js — `DEFER`
- **Repo:** [`mrdoob/three.js`](https://github.com/mrdoob/three.js) · **123,646★** · MIT · JS / WebGL · Push `2026-12-31`
- **Qué hace:** Librería JavaScript 3D estándar para WebGL/WebGPU.
- **Pros:** Ecosistema masivo, licencia MIT, ya alimenta a `explainer-video`, `papercraft`, `cinecode` y `shorts-studio-skills`.
- **Contras:** Demasiado bajo nivel para integrarse directamente en un pipeline CLI Python v1 sin un arnés de escenas + Chromium headless/SwiftShader.
- **Veredicto:** **`DEFER`**. Aprovechado indirectamente vía `explainer-video` e `hyperframes`; evaluar arnés WebGL propio en v2.

### 13. Papercraft — `DEFER`
- **Repo:** [`xikhar/papercraft`](https://github.com/xikhar/papercraft) · **5,640★** · MIT · JS / Python (`capture.py`) · Push `2026-12-20`
- **Qué hace:** Skill de agente para animaciones, webs y juegos en estilo diorama/libro pop-up en papel con sombras teñidas, lente macro tilt-shift y captura MP4 headless.
- **Pros:** Estética diferenciada, MIT, incluye pruebas y `capture.py` headless.
- **Contras:** Estilo de nicho redundante frente a `explainer-video` para un generador generalista v1.
- **Veredicto:** **`DEFER`**. Excelente candidato a preset visual temático `papercraft_diorama` en v2.

### 14. Animation Skills — `DEFER`
- **Repo:** [`iart-ai/motion-skills`](https://github.com/iart-ai/motion-skills) · **3,983★** · MIT · JS · Push `2026-12-09`  
  *(Alternativa cercana: [`artemnovitckii/claude-animation-skills`](https://github.com/artemnovitckii/claude-animation-skills) · **4,726★** · MIT · HTML/HyperFrames/GSAP)*
- **Qué hace:** 56 *skills* abiertas (19 packs) para enseñar a agentes de código a crear motion graphics, tipografía cinética, data-viz y explainers con WebGL, Manim y Remotion.
- **Pros:** Licencia MIT, coincidencia exacta de estrellas (~3.9K★) con la captura, gran catálogo de patrones de diseño.
- **Contras:** Formato orientado a agentes interactivos (prompts/packs), no una librería headless importable desde Python.
- **Veredicto:** **`DEFER`**. Referencia de plantillas y presets de motion design para v2.

### 15. Shorts Studio — `DEFER`
- **Repo:** [`fahniazz/shorts-studio-skills`](https://github.com/fahniazz/shorts-studio-skills) · **1,365★** · MIT · TS / Remotion / Three.js · Push `2026-12-22`  
  *(Nota: `canardu1/shorts-studio`, `guillempuche/shorts-studio` y `deltanode/shorts-studio` tienen solo 3–4★ y no corresponden al card de 1.1K★).*
- **Qué hace:** 4 *skills* para crear Shorts 3D e historias estilo Minecraft con subtítulos sincronizados por palabra sobre Remotion y Three.js.
- **Pros:** MIT, CI activo, render local con código.
- **Contras:** Enfoque muy de nicho (Minecraft), parte de docs en indonesio, requiere texturas propias de Minecraft Java Edition y añade sobrecarga de Remotion + Three.js.
- **Veredicto:** **`DEFER`**. Nuestro `clipper.py` cubre Shorts genéricos 9:16; evaluar como extensión temática opcional en v2.

### 16. Blender MCP — `DEFER`
- **Repo:** [`ahujasid/mcp-for-blender`](https://github.com/ahujasid/mcp-for-blender) *(antes `ahujasid/blender-mcp`, redirect automático)* · **42,853★** · **GPL-3.0** · Python / MCP · Push `2026-12-29`
- **Qué hace:** Conector MCP comunitario para controlar Blender 3D mediante LLMs (modelado, texturizado, iluminación, cámara y render).
- **Pros:** Enorme adopción comunitaria, abre la puerta a escenas 3D profesionales.
- **Contras:** Exige Blender instalado, GPU recomendable, arquitectura TCP pensada para sesión interactiva (compleja en headless Linux/CI sin Xvfb/EGL) y licencia **GPL-3.0**.
- **Veredicto:** **`DEFER`**. Posponer hasta v2 como puente MCP externo opcional vía `blender --background`.

### 17. C++ 3D Styles — `DEFER`
- **Repo:** [`petergpt/cpp-3d-styles`](https://github.com/petergpt/cpp-3d-styles) · **3,413★** · MIT · C++20 / Python / FFmpeg · Push `2026-12-20`
- **Qué hace:** 630 recetas de estilos de animación 3D procedurales y 15 cortometrajes en C++20 puro que renderizan en CPU directo a FFmpeg en macOS/Linux.
- **Pros:** MIT, determinista, cero dependencia de GPU o navegador headless.
- **Contras:** Requiere compilar C++20 (`clang++`) por escena y alto esfuerzo de adaptación para integrarlo en un pipeline Python ágil en v1.
- **Veredicto:** **`DEFER`**. Catálogo interesante para explorar presets 3D CPU en v2.

### 18. Scarlet — `REJECT`
- **Repo:** [`Forward-Future/scarlet`](https://github.com/Forward-Future/scarlet) · **2,275★** · MIT · TypeScript / Rust / Tauri · Push `2026-12-31`
- **Qué hace:** Editor de vídeo IA de escritorio para limpiar grabaciones talking-head/entrevistas (quita pausas largas, muletillas y malas tomas usando lenguaje natural + Whisper local).
- **Pros:** Licencia MIT, UX muy buena para edición manual interactiva.
- **Contras:** Aunque sus releases recientes añaden un preview GUI para Ubuntu 24.04 (la tarjeta del hilo indica *"macOS and Windows"*), es una **aplicación de escritorio interactiva Tauri/Rust** no diseñada para automatización headless ni CI reproducible en GitHub Actions.
- **Veredicto:** **`REJECT`** (como dependencia). **Su funcionalidad clave (eliminación de pausas/silencios)** se implementa de forma nativa, determinista y headless en `stages/editing.py` usando `FFmpeg silencedetect` + jump cuts.

---

## Hoja de Ruta por Iteraciones

| Iteración | Objetivo | Herramientas Aplicadas |
|---|---|---|
| **Iteración 1 (MVP e2e)** | Pipeline completo de 7 fases en Linux headless produciendo MP4 16:9 real reproducible en CI. | `FFmpeg` (`ADOPT_CORE`), renderizador nativo Pillow/NumPy, TTS local/fallback, sintetizador musical NumPy. |
| **Iteración 2 (Calidad y ritmo)** | Multi-escena dinámico, gráficos animados, tipografía cinética tipo Vox, corte automático de silencios (inspirado en *Scarlet*), ducking de audio, `-16 LUFS` y subtítulos legibles. | `FFmpeg silencedetect` + `loudnorm`, mejoras de guion/hooks inspiradas en *Rea Video* y *Cinecode*. |
| **Iteración 3 (Ecosistema completo)** | Shorts verticales 9:16 (inspirado en *NeonClipping*), `breakdown` (`VIDEO.md`), `repurpose` (inspirado en *Popost*), bundle de publicación (thumbnail, SEO, chapters, SRT/VTT) y adaptadores opcionales probados. | Adaptadores desacoplados para `Explainer Video`, `HyperFrames`, `Remotion`, `Manim CE`, `Rea Video`, `Popost`, `Cinecode`, `Voicebox`, `ACE Music` y `NeonClipping`. |
| **Post-v1 (Backlog v2)** | Presets avanzados 3D/WebGL y estilos especializados opcionales. | `Three.js`, `Papercraft`, `Animation Skills`, `Shorts Studio`, `Blender MCP`, `C++ 3D Styles`. |
