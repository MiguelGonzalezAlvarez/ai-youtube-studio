"""End-to-end 7-stage pipeline runner matching the Idea -> Publish workflow."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path

from ai_youtube_studio.schemas import (
    EvaluationScore,
    PipelineManifest,
    PipelineStageName,
    ProjectSpec,
    SceneVisualType,
    ShortClip,
    ToolAdapterRecord,
    TransitionType,
)
from ai_youtube_studio.stages.animation import run_animation_stage
from ai_youtube_studio.stages.clipper import run_shorts_stage
from ai_youtube_studio.stages.editing import run_editing_stage
from ai_youtube_studio.stages.idea import run_idea_stage
from ai_youtube_studio.stages.music import run_music_stage
from ai_youtube_studio.stages.publish import run_publish_stage
from ai_youtube_studio.stages.script import run_script_stage
from ai_youtube_studio.stages.voiceover import run_voiceover_stage


class PipelineStageError(RuntimeError):
    """Raised when a specific pipeline stage fails during execution."""

    def __init__(self, stage: PipelineStageName, message: str, cause: Exception | None = None) -> None:
        super().__init__(f"[{stage.value}] {message}")
        self.stage = stage
        self.cause = cause


def evaluate_manifest(manifest: PipelineManifest) -> EvaluationScore:
    """Explicit critic rubric scoring actual rendered outputs and telemetry."""
    strengths: list[str] = []
    weaknesses: list[str] = []

    # 1. Hook & Script (0-100)
    script = manifest.script
    hook_score = 52.0
    if len(script.scenes) >= 5:
        hook_score += 14.0
        strengths.append(f"Guion multi-escena sólido ({len(script.scenes)} escenas).")
    else:
        weaknesses.append(
            f"Pocos bloques narrativos ({len(script.scenes)}); aumentar a >= 5-7 escenas."
        )
    if len(script.scenes) >= 6:
        hook_score += 8.0
    if "?" in script.hook or any(ch.isdigit() for ch in script.hook):
        hook_score += 16.0
        strengths.append("Hook con pregunta o dato cuantitativo de alta retención.")
    else:
        weaknesses.append("Hook demasiado plano; usar pregunta o dato/estadística.")
    if script.total_word_count >= 70:
        hook_score += 10.0
    hook_score = min(100.0, round(hook_score, 1))

    # 2. Visual Richness (0-100)
    assets = manifest.animation.scene_assets
    visual_types = {a.visual_type for a in assets}
    chart_count = sum(1 for a in assets if a.has_chart or a.visual_type in {
        SceneVisualType.BAR_CHART,
        SceneVisualType.LINE_CHART,
        SceneVisualType.COMPARISON,
    })
    kinetic_count = sum(1 for a in assets if a.has_kinetic_text)
    motion_count = sum(1 for a in assets if a.camera_motion_applied)
    vis_score = 38.0
    vis_score += min(22.0, len(visual_types) * 5.0)
    if chart_count >= 1:
        vis_score += 16.0
        strengths.append(f"Visualización de datos animada ({chart_count} escenas).")
    else:
        weaknesses.append("Faltan gráficos de datos animados (barras/línea/comparativa).")
    if kinetic_count >= 1:
        vis_score += 12.0
        strengths.append("Tipografía cinética estilo Vox activa.")
    else:
        weaknesses.append("Sin tipografía cinética destacada en escenas clave.")
    if motion_count >= max(1, len(assets) // 2):
        vis_score += 12.0
        strengths.append("Movimiento de cámara (Ken Burns/zoom) en escenas.")
    else:
        weaknesses.append("Escenas estáticas; activar movimiento de cámara.")
    vis_score = min(100.0, round(vis_score, 1))

    # 3. Pacing & Transitions (0-100)
    avg_scene_s = manifest.animation.total_duration_s / max(1, len(assets))
    pacing_score = 45.0
    if 4.0 <= avg_scene_s <= 8.5:
        pacing_score += 25.0
        strengths.append(f"Ritmo óptimo por escena ({avg_scene_s:.1f}s de media).")
    else:
        weaknesses.append(f"Ritmo mejorable ({avg_scene_s:.1f}s/escena; objetivo 4.5-8.5s).")
    if manifest.edit.transition_type != TransitionType.CUT:
        pacing_score += 20.0
        strengths.append(f"Transiciones fluidas ({manifest.edit.transition_type.value}).")
    else:
        weaknesses.append("Solo cortes duros; habilitar crossfade o zoom_fade.")
    if manifest.edit.silence_trim_applied:
        pacing_score += 10.0
        strengths.append("Recorte de silencios/pausas estilo Scarlet activo.")
    else:
        weaknesses.append("Sin recorte automático de silencios.")
    pacing_score = min(100.0, round(pacing_score, 1))

    # 4. Audio Mix Quality (0-100)
    audio_score = 45.0
    if manifest.voiceover.duration_s > 0:
        audio_score += 15.0
    if manifest.music.duration_s > 0:
        audio_score += 10.0
    if manifest.edit.ducking_applied:
        audio_score += 16.0
        strengths.append("Auto-ducking de música bajo la voz activo.")
    else:
        weaknesses.append("Música sin auto-ducking bajo la narración.")
    if manifest.edit.loudnorm_applied:
        audio_score += 14.0
        strengths.append("Normalización LUFS (-16 LUFS YouTube) aplicada.")
    else:
        weaknesses.append("Falta normalización loudnorm para volumen YouTube.")
    audio_score = min(100.0, round(audio_score, 1))

    # 5. Subtitles & Accessibility (0-100)
    sub_score = 35.0
    if len(manifest.voiceover.cues) >= len(script.scenes):
        sub_score += 25.0
    if Path(manifest.publish.srt_path).exists():
        sub_score += 12.0
    if Path(manifest.publish.vtt_path).exists():
        sub_score += 10.0
    if manifest.edit.subtitles_burned:
        sub_score += 18.0
        strengths.append("Subtítulos quemados de alto contraste en el vídeo final.")
    else:
        weaknesses.append("Subtítulos no quemados en vídeo (menor retención sin audio).")
    sub_score = min(100.0, round(sub_score, 1))

    # 6. Ecosystem & Publish Bundle (0-100)
    eco_score = 40.0
    if Path(manifest.publish.thumbnail_path).exists():
        eco_score += 15.0
    if len(manifest.publish.chapters) >= 3:
        eco_score += 12.0
    if len(manifest.publish.title_variants) >= 3:
        eco_score += 8.0
    if manifest.shorts:
        eco_score += 15.0
        strengths.append(f"{len(manifest.shorts)} Short(s) vertical 9:16 generado(s).")
    else:
        weaknesses.append("Sin recorte automático de Shorts 9:16.")
    if manifest.animation.external_scaffolds:
        eco_score += 10.0
        strengths.append(
            f"Scaffolds externos exportados: {', '.join(sorted(manifest.animation.external_scaffolds))}."
        )
    else:
        weaknesses.append("Faltan scaffolds de exportación para herramientas externas (Manim/HyperFrames/Remotion).")
    eco_score = min(100.0, round(eco_score, 1))

    overall = round(
        hook_score * 0.16
        + vis_score * 0.22
        + pacing_score * 0.16
        + audio_score * 0.18
        + sub_score * 0.14
        + eco_score * 0.14,
        1,
    )

    return EvaluationScore(
        overall=overall,
        hook_and_script=hook_score,
        visual_richness=vis_score,
        pacing_and_transitions=pacing_score,
        audio_mix_quality=audio_score,
        subtitles_and_accessibility=sub_score,
        ecosystem_and_publish=eco_score,
        weaknesses=weaknesses,
        strengths=strengths,
    )


def _write_summary_markdown(manifest: PipelineManifest, summary_path: Path) -> None:
    lines = [
        f"# Resumen de ejecución: `{manifest.run_id}`",
        "",
        f"- **Proyecto**: {manifest.project.project_id}",
        f"- **Tema**: {manifest.project.topic}",
        f"- **Estrategia**: `{manifest.project.strategy.iteration_label}`",
        f"- **Vídeo final**: `{manifest.edit.video_path}` ({manifest.edit.width}x{manifest.edit.height}, {manifest.edit.duration_s:.2f}s, {manifest.edit.video_codec}/{manifest.edit.audio_codec})",
        f"- **Ducking**: {'Sí' if manifest.edit.ducking_applied else 'No'} | **Silence trim**: {'Sí' if manifest.edit.silence_trim_applied else 'No'} | **Subtítulos quemados**: {'Sí' if manifest.edit.subtitles_burned else 'No'}",
        f"- **Shorts 9:16**: {len(manifest.shorts)}",
        f"- **Tiempo de ejecución**: {manifest.elapsed_seconds:.2f}s",
    ]
    if manifest.evaluation:
        ev = manifest.evaluation
        lines.extend(
            [
                "",
                f"## Puntuación del crítico: **{ev.overall:.1f} / 100**",
                "",
                "| Dimensión | Puntuación |",
                "| :--- | :---: |",
                f"| Hook y guion | {ev.hook_and_script:.1f} |",
                f"| Riqueza visual | {ev.visual_richness:.1f} |",
                f"| Ritmo y transiciones | {ev.pacing_and_transitions:.1f} |",
                f"| Mezcla de audio | {ev.audio_mix_quality:.1f} |",
                f"| Subtítulos y accesibilidad | {ev.subtitles_and_accessibility:.1f} |",
                f"| Ecosistema y publicación | {ev.ecosystem_and_publish:.1f} |",
            ]
        )
        if ev.weaknesses:
            lines.extend(["", "### Debilidades detectadas"])
            lines.extend([f"- {w}" for w in ev.weaknesses])
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _dedupe_adapters(records: list[ToolAdapterRecord]) -> list[ToolAdapterRecord]:
    seen: dict[tuple[str, str], ToolAdapterRecord] = {}
    for rec in records:
        seen[(rec.tool_id, rec.stage.value)] = rec
    return list(seen.values())


def run_pipeline(project: ProjectSpec, *, run_id: str | None = None) -> PipelineManifest:
    """Execute the full 7-stage pipeline plus optional Shorts clipping and evaluation."""
    started = time.perf_counter()
    resolved_run_id = run_id or datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    work_dir = Path(project.output_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    completed: list[PipelineStageName] = []

    try:
        idea = run_idea_stage(project)
        completed.append(PipelineStageName.IDEA)
    except Exception as exc:
        raise PipelineStageError(PipelineStageName.IDEA, str(exc), exc) from exc

    try:
        script = run_script_stage(project, idea)
        completed.append(PipelineStageName.SCRIPT)
    except Exception as exc:
        raise PipelineStageError(PipelineStageName.SCRIPT, str(exc), exc) from exc

    # Synthesize voiceover before animation so clip durations match exact narration timing.
    try:
        voiceover = run_voiceover_stage(project, script, work_dir)
    except Exception as exc:
        raise PipelineStageError(PipelineStageName.VOICEOVER, str(exc), exc) from exc

    try:
        animation = run_animation_stage(project, script, work_dir, voiceover=voiceover)
        completed.append(PipelineStageName.ANIMATION)
        completed.append(PipelineStageName.VOICEOVER)
    except Exception as exc:
        raise PipelineStageError(PipelineStageName.ANIMATION, str(exc), exc) from exc

    try:
        total_duration = max(animation.total_duration_s, voiceover.duration_s)
        music = run_music_stage(project, script, total_duration, work_dir)
        completed.append(PipelineStageName.MUSIC)
    except Exception as exc:
        raise PipelineStageError(PipelineStageName.MUSIC, str(exc), exc) from exc

    try:
        edit_result = run_editing_stage(project, script, animation, voiceover, music, work_dir)
        completed.append(PipelineStageName.EDITING)
    except Exception as exc:
        raise PipelineStageError(PipelineStageName.EDITING, str(exc), exc) from exc

    shorts: list[ShortClip] = []
    if project.strategy.enable_shorts:
        try:
            shorts = run_shorts_stage(project, script, edit_result, voiceover, work_dir)
            completed.append(PipelineStageName.SHORTS)
        except Exception as exc:
            raise PipelineStageError(PipelineStageName.SHORTS, str(exc), exc) from exc

    try:
        publish = run_publish_stage(
            project,
            idea,
            script,
            voiceover,
            edit_result,
            work_dir,
            shorts=shorts,
        )
        completed.append(PipelineStageName.PUBLISH)
    except Exception as exc:
        raise PipelineStageError(PipelineStageName.PUBLISH, str(exc), exc) from exc

    adapters = _dedupe_adapters(
        [*animation.adapters, *voiceover.adapters, *music.adapters, *edit_result.adapters]
    )
    elapsed = round(time.perf_counter() - started, 3)

    manifest = PipelineManifest(
        project=project,
        run_id=resolved_run_id,
        stages_completed=completed,
        idea=idea,
        script=script,
        animation=animation,
        voiceover=voiceover,
        music=music,
        edit=edit_result,
        publish=publish,
        shorts=shorts,
        adapters=adapters,
        elapsed_seconds=elapsed,
    )
    manifest.evaluation = evaluate_manifest(manifest)

    manifest_path = work_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest.model_dump(mode="json"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    _write_summary_markdown(manifest, work_dir / "summary.md")
    return manifest
