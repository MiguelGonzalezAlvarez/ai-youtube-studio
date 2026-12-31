"""Stage 2 (Script): structured Vox/Explainer multi-scene script generator."""

from __future__ import annotations

import re
from typing import Literal

from ai_youtube_studio.schemas import (
    DataPoint,
    IdeaBrief,
    ProjectSpec,
    SceneSpec,
    SceneVisualType,
    VideoScript,
    VisualStyle,
)

SceneRole = Literal["hook", "context", "insight", "data", "comparison", "proof", "cta"]

_PALETTES: dict[VisualStyle, list[str]] = {
    VisualStyle.VOX_EXPLAINER: ["#F59E0B", "#38BDF8", "#10B981", "#F43F5E", "#A78BFA", "#22D3EE"],
    VisualStyle.DARK_MINIMAL: ["#60A5FA", "#34D399", "#FBBF24", "#C084FC", "#F87171", "#38BDF8"],
    VisualStyle.DATA_STORY: ["#06B6D4", "#F59E0B", "#22C55E", "#EF4444", "#818CF8", "#14B8A6"],
    VisualStyle.KINETIC_EDITORIAL: ["#FB7185", "#FACC15", "#38BDF8", "#4ADE80", "#E879F9", "#FB923C"],
}


def _estimate_duration(narration: str, min_s: float = 4.5, max_s: float = 12.0) -> float:
    words = len(narration.split())
    # Explainer narration ~2.45 words/sec plus breathing room.
    return round(max(min_s, min(max_s, words / 2.45 + 0.8)), 2)


_DANGLING_WORDS = {
    "a",
    "al",
    "con",
    "de",
    "del",
    "el",
    "en",
    "la",
    "o",
    "para",
    "por",
    "un",
    "una",
    "y",
    "and",
    "for",
    "in",
    "of",
    "or",
    "the",
    "to",
    "with",
}


def _truncate_words(text: str, max_len: int) -> str:
    """Truncate text cleanly on a word boundary without dangling prepositions."""
    stripped = text.strip()
    if len(stripped) <= max_len:
        return stripped
    is_question = stripped.endswith("?")
    budget = max_len - 1 if is_question else max_len
    cut = stripped[:budget].rsplit(" ", 1)[0].rstrip(" ,;:-")
    words = cut.split()
    while len(words) > 2 and words[-1].lower() in _DANGLING_WORDS:
        words.pop()
    result = " ".join(words) if words else stripped[:budget].rstrip()
    return f"{result}?" if is_question and not result.endswith("?") else result


def _normalize_topic_phrase(topic: str, language: str) -> str:
    """Strip leading question/verb prefixes so interpolated narration reads naturally."""
    cleaned = topic.strip().rstrip(".!?")
    if language.startswith("es"):
        cleaned = re.sub(r"^(?:¿\s*)?(?:c[oó]mo|gu[ií]a(?:\s+para)?)\s+", "", cleaned, flags=re.IGNORECASE)
    else:
        cleaned = re.sub(r"^(?:how\s+to|guide\s+to)\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.strip()
    if len(cleaned) >= 2 and cleaned[0].isupper() and cleaned[1].islower():
        cleaned = cleaned[0].lower() + cleaned[1:]
    return cleaned or topic.strip().rstrip(".!?")


def run_script_stage(project: ProjectSpec, idea: IdeaBrief) -> VideoScript:
    """Build a multi-scene VideoScript tailored to ProjectSpec.strategy."""
    strategy = project.strategy
    palette = _PALETTES[strategy.visual_style]
    lang = project.language
    target_scenes = strategy.target_scenes
    per_scene_target = max(4.5, min(11.0, project.target_duration_s / target_scenes))

    scenes: list[SceneSpec] = []

    def next_color(idx: int) -> str:
        return palette[idx % len(palette)]

    if lang.startswith("es"):
        hook_bullets = (
            ["7 fases", "Open-source", "0 APIs obligatorias"]
            if strategy.include_kinetic_typography
            else [_truncate_words(idea.angle, 48)]
        )
        topic_phrase = _normalize_topic_phrase(project.topic, lang)
        scenes.append(
            SceneSpec(
                scene_id="scene_01_hook",
                order=1,
                role="hook",
                headline=_truncate_words(idea.working_title, 68),
                narration=idea.hook_line,
                visual_type=SceneVisualType.TITLE_CARD,
                visual_cue="Entrada con titular de alto contraste y subtítulo animado.",
                bullet_points=hook_bullets,
                accent_color=next_color(0),
                estimated_duration_s=round(max(per_scene_target * 0.9, _estimate_duration(idea.hook_line)), 2),
                highlight_score=95.0,
            )
        )

        blueprint_es: list[tuple[SceneRole, str, SceneVisualType, str, list[str], list[DataPoint], float]] = [
            (
                "context",
                "Por qué falla el enfoque manual",
                SceneVisualType.KINETIC_BULLETS,
                "Tarjetas secuenciales mostrando cuellos de botella de edición.",
                [
                    "Guiones dispersos sin estructura",
                    "Horas ajustando audio y subtítulos",
                    "Sin métricas de calidad por versión",
                ],
                [],
                72.0,
            ),
            (
                "data",
                "Impacto de automatizar las 7 fases",
                SceneVisualType.BAR_CHART if strategy.include_charts else SceneVisualType.KINETIC_BULLETS,
                "Gráfico de barras animado comparando tiempo de producción en minutos.",
                ["Reducción drástica de tiempo", "Pipeline repetible", "Audio normalizado"],
                [
                    DataPoint(label="Manual", value=180.0, highlight=False),
                    DataPoint(label="Semi-auto", value=75.0, highlight=False),
                    DataPoint(label="Iter 1 MVP", value=24.0, highlight=False),
                    DataPoint(label="Iter 3 Loop", value=8.0, highlight=True),
                ]
                if strategy.include_charts
                else [],
                91.0,
            ),
            (
                "insight",
                "Arquitectura modular del estudio",
                SceneVisualType.TIMELINE if strategy.include_kinetic_typography else SceneVisualType.KINETIC_BULLETS,
                "Línea temporal horizontal de Idea a Publish con adaptadores enchufables.",
                [
                    "Idea + Guion estructurado",
                    "Animación + Voz + Música",
                    "Edición FFmpeg + Publish SEO",
                ],
                [],
                84.0,
            ),
            (
                "comparison",
                "Qué cambia del MVP a la Iteración 3",
                SceneVisualType.COMPARISON if strategy.include_charts else SceneVisualType.KINETIC_BULLETS,
                "Comparativa en dos columnas: calidad base vs mezcla profesional.",
                [
                    "Cortes simples vs crossfades y zoom",
                    "Audio plano vs ducking y loudnorm",
                    "Solo 16:9 vs Shorts 9:16 + SEO",
                ],
                [
                    DataPoint(label="Iter 1", value=52.0, highlight=False),
                    DataPoint(label="Iter 2", value=78.0, highlight=False),
                    DataPoint(label="Iter 3", value=94.0, highlight=True),
                ]
                if strategy.include_charts
                else [],
                89.0,
            ),
            (
                "proof",
                "Evolución del bucle agéntico",
                SceneVisualType.LINE_CHART if strategy.include_charts else SceneVisualType.QUOTE,
                "Curva de puntuación creciente evaluada por un crítico objetivo.",
                ["Rúbrica explícita", "Detección de debilidades", "Commit por iteración"],
                [
                    DataPoint(label="MVP", value=54.0, highlight=False),
                    DataPoint(label="Calidad", value=79.0, highlight=False),
                    DataPoint(label="Ecosistema", value=93.0, highlight=True),
                ]
                if strategy.include_charts
                else [],
                86.0,
            ),
            (
                "insight",
                "Listo para Shorts y distribución",
                SceneVisualType.QUOTE,
                "Cita editorial destacada con badges de 16:9, 9:16 y SRT/VTT.",
                ["Clip 9:16 automático", "Miniatura 1280x720", "Capítulos y etiquetas SEO"],
                [],
                82.0,
            ),
        ]

        narration_templates_es = [
            f"Cuando intentas {topic_phrase} a mano, cada vídeo consume horas en tareas repetitivas.",
            "Al dividir el flujo en fases medibles, el tiempo baja de tres horas a solo unos minutos por vídeo.",
            "Cada fase habla con contratos estrictos en Pydantic, así puedes cambiar motores sin romper el pipeline.",
            "Entre la primera y la tercera iteración añadimos gráficos, recorte de silencios, ducking y subtítulos.",
            "El bucle agéntico evalúa cada render real, detecta sus puntos débiles y aplica mejoras verificables.",
            "Además, el mismo vídeo largo genera automáticamente Shorts verticales, miniatura y paquete de publicación.",
        ]

        middle_count = max(1, target_scenes - 2)
        for i in range(middle_count):
            role, headline, vtype, cue, bullets, data_pts, h_score = blueprint_es[i % len(blueprint_es)]
            narration = narration_templates_es[i % len(narration_templates_es)]
            if i == 0 and idea.key_takeaways:
                bullets = idea.key_takeaways[:3]
            scenes.append(
                SceneSpec(
                    scene_id=f"scene_{i + 2:02d}_{role}",
                    order=i + 2,
                    role=role,
                    headline=headline,
                    narration=narration,
                    visual_type=vtype,
                    visual_cue=cue,
                    bullet_points=bullets,
                    data_points=data_pts,
                    accent_color=next_color(i + 1),
                    estimated_duration_s=round(
                        max(per_scene_target * 0.9, _estimate_duration(narration)), 2
                    ),
                    highlight_score=h_score,
                )
            )

        cta_line = (
            "El repositorio está en GitHub: clónalo, ejecuta el bucle de tres iteraciones y comparte tu vídeo."
        )
        scenes.append(
            SceneSpec(
                scene_id=f"scene_{len(scenes) + 1:02d}_cta",
                order=len(scenes) + 1,
                role="cta",
                headline="Pruébalo en tu canal hoy",
                narration=cta_line,
                visual_type=SceneVisualType.OUTRO_CTA,
                visual_cue="Pantalla final limpia con comando CLI y enlace al repositorio.",
                bullet_points=[
                    "ai-studio loop --iterations 3",
                    "Código MIT en GitHub",
                    "Compatible con Linux headless",
                ],
                accent_color=next_color(len(scenes)),
                estimated_duration_s=round(max(4.5, _estimate_duration(cta_line)), 2),
                highlight_score=65.0,
            )
        )
    else:
        topic_phrase = _normalize_topic_phrase(project.topic, lang)
        scenes.append(
            SceneSpec(
                scene_id="scene_01_hook",
                order=1,
                role="hook",
                headline=_truncate_words(idea.working_title, 68),
                narration=idea.hook_line,
                visual_type=SceneVisualType.TITLE_CARD,
                visual_cue="Bold high-contrast title reveal with animated subtitle.",
                bullet_points=["7 Stages", "Open-source", "Zero mandatory paid APIs"],
                accent_color=next_color(0),
                estimated_duration_s=round(max(per_scene_target * 0.9, _estimate_duration(idea.hook_line)), 2),
                highlight_score=95.0,
            )
        )
        blueprint_en: list[tuple[SceneRole, str, SceneVisualType, str, str, list[str], list[DataPoint], float]] = [
            (
                "context",
                "Why Manual Workflows Stall",
                SceneVisualType.KINETIC_BULLETS,
                "Sequential pain-point cards with motion accents.",
                f"Trying to {topic_phrase} manually burns hours on repetitive editing and audio leveling.",
                ["Fragmented scripts", "Manual subtitle timing", "No quality telemetry"],
                [],
                72.0,
            ),
            (
                "data",
                "Time Saved Across 7 Stages",
                SceneVisualType.BAR_CHART if strategy.include_charts else SceneVisualType.KINETIC_BULLETS,
                "Animated bar chart comparing production time in minutes.",
                "Breaking the workflow into automated stages drops turnaround from hours to minutes.",
                ["Repeatable pipeline", "Normalized audio", "Deterministic outputs"],
                [
                    DataPoint(label="Manual", value=180.0, highlight=False),
                    DataPoint(label="Semi-auto", value=75.0, highlight=False),
                    DataPoint(label="Iter 1 MVP", value=24.0, highlight=False),
                    DataPoint(label="Iter 3 Loop", value=8.0, highlight=True),
                ]
                if strategy.include_charts
                else [],
                91.0,
            ),
            (
                "insight",
                "Modular Typed Architecture",
                SceneVisualType.TIMELINE if strategy.include_kinetic_typography else SceneVisualType.KINETIC_BULLETS,
                "Horizontal timeline connecting all seven stages with adapters.",
                "Every stage communicates via strict Pydantic contracts so engines remain swappable.",
                ["Idea + Script", "Animation + Voice + Music", "FFmpeg Edit + Publish"],
                [],
                84.0,
            ),
            (
                "comparison",
                "MVP vs Iteration 3",
                SceneVisualType.COMPARISON if strategy.include_charts else SceneVisualType.KINETIC_BULLETS,
                "Two-column quality upgrade comparison.",
                "Iterations add animated charts, silence trimming, music ducking, and burned captions.",
                ["Hard cuts vs smooth transitions", "Flat audio vs ducked mix", "16:9 + 9:16 Shorts"],
                [
                    DataPoint(label="Iter 1", value=52.0, highlight=False),
                    DataPoint(label="Iter 2", value=78.0, highlight=False),
                    DataPoint(label="Iter 3", value=94.0, highlight=True),
                ]
                if strategy.include_charts
                else [],
                89.0,
            ),
            (
                "proof",
                "Autonomous Critic Score Curve",
                SceneVisualType.LINE_CHART if strategy.include_charts else SceneVisualType.QUOTE,
                "Rising score curve across improvement iterations.",
                "The critic evaluates each real render and targets concrete weaknesses every cycle.",
                ["Explicit rubric", "Weakness targeting", "Git-tracked commits"],
                [
                    DataPoint(label="MVP", value=54.0, highlight=False),
                    DataPoint(label="Quality", value=79.0, highlight=False),
                    DataPoint(label="Ecosystem", value=93.0, highlight=True),
                ]
                if strategy.include_charts
                else [],
                86.0,
            ),
        ]
        middle_count = max(1, target_scenes - 2)
        for i in range(middle_count):
            role, headline, vtype, cue, narration, bullets, data_pts, h_score = blueprint_en[
                i % len(blueprint_en)
            ]
            scenes.append(
                SceneSpec(
                    scene_id=f"scene_{i + 2:02d}_{role}",
                    order=i + 2,
                    role=role,
                    headline=headline,
                    narration=narration,
                    visual_type=vtype,
                    visual_cue=cue,
                    bullet_points=bullets,
                    data_points=data_pts,
                    accent_color=next_color(i + 1),
                    estimated_duration_s=round(
                        max(per_scene_target * 0.9, _estimate_duration(narration)), 2
                    ),
                    highlight_score=h_score,
                )
            )
        cta_line = "Clone the open-source repo, run the 3-iteration loop, and customize your pipeline."
        scenes.append(
            SceneSpec(
                scene_id=f"scene_{len(scenes) + 1:02d}_cta",
                order=len(scenes) + 1,
                role="cta",
                headline="Try It Today",
                narration=cta_line,
                visual_type=SceneVisualType.OUTRO_CTA,
                visual_cue="Clean outro card showing CLI command and repo link.",
                bullet_points=["ai-studio loop --iterations 3", "MIT License", "Headless Linux ready"],
                accent_color=next_color(len(scenes)),
                estimated_duration_s=round(max(4.5, _estimate_duration(cta_line)), 2),
                highlight_score=65.0,
            )
        )

    total_duration_s = round(sum(s.estimated_duration_s for s in scenes), 2)
    total_words = sum(len(s.narration.split()) for s in scenes)

    return VideoScript(
        title=idea.working_title,
        hook=idea.hook_line,
        summary=idea.value_proposition,
        language=lang,
        style=strategy.visual_style,
        scenes=scenes,
        total_estimated_duration_s=total_duration_s,
        total_word_count=total_words,
        cta_line=cta_line,
    )
