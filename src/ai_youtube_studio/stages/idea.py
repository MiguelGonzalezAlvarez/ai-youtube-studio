"""Stage 1 (Idea): concept ideation and optional viral post repurposing."""

from __future__ import annotations

import re

from ai_youtube_studio.schemas import IdeaBrief, ProjectSpec
from ai_youtube_studio.stages.repurpose import repurpose_post_to_idea

_STOPWORDS = {
    "como",
    "para",
    "con",
    "sobre",
    "una",
    "uno",
    "unos",
    "unas",
    "que",
    "del",
    "los",
    "las",
    "por",
    "sin",
    "your",
    "with",
    "from",
    "that",
    "this",
    "into",
    "about",
    "the",
    "and",
    "for",
}


def _extract_tags(topic: str, language: str) -> list[str]:
    tokens = re.findall(r"[a-zA-ZáéíóúÁÉÍÓÚñÑ0-9]{3,}", topic.lower())
    seen: set[str] = set()
    tags: list[str] = []
    for tok in tokens:
        if tok in _STOPWORDS or tok in seen:
            continue
        seen.add(tok)
        tags.append(tok)
        if len(tags) >= 6:
            break
    defaults = (
        ["ia", "youtube", "automatizacion", "productividad", "open-source"]
        if language.startswith("es")
        else ["ai", "youtube", "automation", "workflow", "open-source"]
    )
    for tag in defaults:
        if tag not in seen:
            tags.append(tag)
        if len(tags) >= 8:
            break
    return tags


def _normalize_topic_phrase(topic: str, language: str) -> str:
    """Normalize a topic phrase for natural interpolation into titles and hooks."""
    cleaned = topic.strip().rstrip(".!?")
    if language.startswith("es"):
        cleaned = re.sub(r"^(?:¿\s*)?(?:c[oó]mo|gu[ií]a(?:\s+para)?)\s+", "", cleaned, flags=re.IGNORECASE)
    else:
        cleaned = re.sub(r"^(?:how\s+to|guide\s+to)\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.strip()
    if len(cleaned) >= 2 and cleaned[0].isupper() and cleaned[1].islower():
        # Preserve well-known brand/tool names only if needed; lowercase ordinary verbs/nouns.
        cleaned = cleaned[0].lower() + cleaned[1:]
    return cleaned or topic.strip().rstrip(".!?")


def _truncate_words(text: str, max_len: int) -> str:
    """Truncate text cleanly on a word boundary."""
    stripped = text.strip()
    if len(stripped) <= max_len:
        return stripped
    cut = stripped[:max_len].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut if len(cut) >= max_len // 2 else stripped[:max_len].rstrip()) + "..."


def _build_hook(topic: str, hook_style: str, language: str) -> str:
    phrase = _normalize_topic_phrase(topic, language)
    if language.startswith("es"):
        if hook_style == "contrarian_data":
            return (
                f"El 80% sigue editando manualmente, pero este enfoque para {phrase} "
                "te permite pasar de una idea a un vídeo publicado en minutos."
            )
        if hook_style == "question_stat":
            return (
                f"¿Y si pudieras ahorrar el 75% del tiempo al {phrase} "
                "sin pagar suscripciones ni editar frame a frame?"
            )
        return f"Hoy vemos paso a paso cómo {phrase} con un flujo real y reproducible."
    if hook_style == "contrarian_data":
        return (
            f"80% of creators still assemble every frame by hand, while this approach to {phrase} "
            "turns a raw thesis into a finished video pipeline."
        )
    if hook_style == "question_stat":
        return (
            f"What if you could cut 75% of the manual effort to {phrase} "
            "with zero paid APIs?"
        )
    return f"Here is a practical, reproducible breakdown to {phrase}."


def _build_title(topic: str, hook_style: str, language: str) -> str:
    phrase = _truncate_words(_normalize_topic_phrase(topic, language), 60)
    if language.startswith("es"):
        if hook_style == "contrarian_data":
            return f"El flujo real para {phrase}"
        if hook_style == "question_stat":
            return f"¿Cómo {phrase}?"
        return f"Guía práctica: {phrase}"
    if hook_style == "contrarian_data":
        return f"The Real Workflow to {phrase}"
    if hook_style == "question_stat":
        return f"How to {phrase}?"
    return f"Practical Guide: {phrase}"


def run_idea_stage(project: ProjectSpec) -> IdeaBrief:
    """Generate a structured IdeaBrief from a ProjectSpec (or repurposed source post)."""
    if project.source_post and project.source_post.strip():
        draft = repurpose_post_to_idea(
            post_text=project.source_post,
            topic=project.topic,
            audience=project.audience,
            language=project.language,
            hook_style=project.strategy.hook_style,
        )
        return draft.idea_brief

    hook_style = project.strategy.hook_style
    lang = project.language
    hook_line = _build_hook(project.topic, hook_style, lang)
    working_title = _build_title(project.topic, hook_style, lang)
    tags = _extract_tags(project.topic, lang)

    if lang.startswith("es"):
        angle = "Pipeline reproducible en 7 fases con herramientas open-source verificadas"
        value_prop = (
            f"Aprenderás a estructurar {project.topic} desde el concepto hasta la publicación "
            "con métricas medibles y mejora iterativa."
        )
        takeaways = [
            "Descomponer el vídeo en 7 fases auditables reduce errores y acelera la producción.",
            "Separar guion, animación, voz, música y montaje permite cambiar motores sin rehacer todo.",
            "Un bucle de evaluación automático detecta debilidades reales y mejora cada versión.",
            "Los Shorts 9:16 y metadatos SEO multiplican el alcance de cada vídeo largo.",
        ]
    else:
        angle = "Reproducible 7-stage open-source pipeline with measurable quality loops"
        value_prop = (
            f"Learn how to execute {project.topic} from concept to publish bundle "
            "with auditable quality gates."
        )
        takeaways = [
            "A 7-stage modular pipeline isolates failures and simplifies upgrades.",
            "Typed contracts allow swapping TTS, motion, and editing engines safely.",
            "Automated critic scoring drives concrete improvements across iterations.",
            "Derived 9:16 Shorts and SEO metadata compound every long-form upload.",
        ]

    base_score = 72.0
    if hook_style == "question_stat":
        base_score = 81.0
    elif hook_style == "contrarian_data":
        base_score = 88.0

    return IdeaBrief(
        topic=project.topic,
        working_title=working_title,
        angle=angle,
        hook_line=hook_line,
        target_audience=project.audience,
        value_proposition=value_prop,
        key_takeaways=takeaways,
        repurposed_from_post=False,
        estimated_viral_score=base_score,
        tags=tags,
    )
