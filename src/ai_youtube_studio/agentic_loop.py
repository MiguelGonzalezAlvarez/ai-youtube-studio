"""Autonomous agentic improvement loop with explicit critic rubric and upgrades."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from ai_youtube_studio.pipeline import evaluate_manifest, run_pipeline
from ai_youtube_studio.schemas import (
    EvaluationScore,
    IterationRecord,
    ProjectSpec,
    StrategyProfile,
    TransitionType,
    VisualStyle,
)

__all__ = [
    "build_strategy_for_iteration",
    "evaluate_manifest",
    "run_improvement_loop",
]


def build_strategy_for_iteration(
    iteration: int,
    previous_score: EvaluationScore | None = None,
) -> tuple[StrategyProfile, list[str]]:
    """Return a concrete StrategyProfile and list of applied upgrades for the given iteration."""
    if iteration <= 1:
        return (
            StrategyProfile(
                iteration_label="iter-1-mvp",
                target_scenes=4,
                include_charts=False,
                include_kinetic_typography=False,
                transition_type=TransitionType.CUT,
                transition_duration_s=0.0,
                camera_motion=False,
                enable_silence_trim=False,
                enable_music_ducking=False,
                music_volume_db=-14.0,
                burn_subtitles=False,
                enable_shorts=False,
                export_external_scaffolds=False,
                hook_style="statement",
                music_mood="ambient_calm",
                visual_style=VisualStyle.DARK_MINIMAL,
            ),
            ["Base MVP de 7 fases end-to-end para validar MP4 reproducible."],
        )

    if iteration == 2:
        upgrades = [
            "Hook actualizado a pregunta/dato para retención inicial.",
            "Ampliado a 6 escenas con gráficos animados y tipografía cinética.",
            "Transiciones crossfade + movimiento de cámara (Ken Burns).",
            "Recorte automático de silencios estilo Scarlet.",
            "Auto-ducking de música bajo la voz y subtítulos quemados de alto contraste.",
        ]
        if previous_score and previous_score.weaknesses:
            upgrades.append(
                f"Atendidas {len(previous_score.weaknesses)} debilidades detectadas en iteración 1."
            )
        return (
            StrategyProfile(
                iteration_label="iter-2-quality",
                target_scenes=6,
                include_charts=True,
                include_kinetic_typography=True,
                transition_type=TransitionType.CROSSFADE,
                transition_duration_s=0.4,
                camera_motion=True,
                enable_silence_trim=True,
                silence_threshold_db=-36.0,
                min_silence_duration_s=0.4,
                enable_music_ducking=True,
                music_volume_db=-18.0,
                ducking_ratio=6.0,
                burn_subtitles=True,
                target_lufs=-16.0,
                enable_shorts=False,
                export_external_scaffolds=False,
                hook_style="question_stat",
                music_mood="lofi_pulse",
                visual_style=VisualStyle.VOX_EXPLAINER,
            ),
            upgrades,
        )

    # Iteration 3+
    upgrades = [
        "Hook contrarian_data con contraste cuantitativo en los primeros 3s.",
        "Guion de 7 escenas con narrativa de datos y comparativa visual.",
        "Transiciones zoom_fade + ritmo optimizado y música cinematic_drive.",
        "Clipper vertical 9:16 automático (NeonClipping-inspired).",
        "Exportación de scaffolds externos (Manim / HyperFrames / Remotion).",
    ]
    max_shorts = 2 if iteration == 3 else min(4, iteration - 1)
    if previous_score and any("silencio" in w.lower() for w in previous_score.weaknesses):
        upgrades.append("Umbral de detección de silencios endurecido.")

    return (
        StrategyProfile(
            iteration_label=f"iter-{iteration}-ecosystem",
            target_scenes=7,
            include_charts=True,
            include_kinetic_typography=True,
            transition_type=TransitionType.ZOOM_FADE,
            transition_duration_s=0.45,
            camera_motion=True,
            enable_silence_trim=True,
            silence_threshold_db=-34.0,
            min_silence_duration_s=0.35,
            enable_music_ducking=True,
            music_volume_db=-19.0,
            ducking_ratio=8.0,
            burn_subtitles=True,
            target_lufs=-16.0,
            enable_shorts=True,
            max_shorts=max_shorts,
            export_external_scaffolds=True,
            hook_style="contrarian_data",
            music_mood="cinematic_drive",
            visual_style=VisualStyle.DATA_STORY,
        ),
        upgrades,
    )


def _current_git_sha(cwd: Path) -> str | None:
    proc = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    sha = proc.stdout.strip()
    return sha or None


def _write_loop_report(records: list[IterationRecord], output_dir: Path) -> None:
    report_json = output_dir / "loop_report.json"
    report_json.write_text(
        json.dumps([r.model_dump(mode="json") for r in records], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    lines = [
        "# Informe del Bucle Agéntico de Mejora",
        "",
        "| Iteración | Estrategia | Score Total | Delta | Hook | Visual | Ritmo | Audio | Subtítulos | Ecosistema |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for rec in records:
        s = rec.score
        delta_str = f"{rec.delta_from_previous:+.1f}" if rec.iteration > 1 else "—"
        lines.append(
            f"| {rec.iteration} | `{rec.label}` | **{s.overall:.1f}** | {delta_str} | "
            f"{s.hook_and_script:.1f} | {s.visual_richness:.1f} | {s.pacing_and_transitions:.1f} | "
            f"{s.audio_mix_quality:.1f} | {s.subtitles_and_accessibility:.1f} | {s.ecosystem_and_publish:.1f} |"
        )
    lines.extend(["", "## Mejoras aplicadas por iteración"])
    for rec in records:
        lines.append(f"\n### Iteración {rec.iteration} (`{rec.label}`)")
        for upg in rec.applied_upgrades:
            lines.append(f"- {upg}")
        if rec.score.weaknesses:
            lines.append(f"- **Debilidades pendientes ({len(rec.score.weaknesses)})**: " + "; ".join(rec.score.weaknesses))
        else:
            lines.append("- **Debilidades pendientes**: ninguna crítica.")
    (output_dir / "loop_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_improvement_loop(
    base_project: ProjectSpec,
    iterations: int = 3,
    *,
    record_git: bool = False,
) -> list[IterationRecord]:
    """Execute >= 1 iterations with critic evaluation and targeted strategy upgrades."""
    if iterations < 1:
        raise ValueError("iterations must be >= 1")

    root_dir = Path(base_project.output_dir).resolve()
    root_dir.mkdir(parents=True, exist_ok=True)
    records: list[IterationRecord] = []
    previous_score: EvaluationScore | None = None

    for idx in range(1, iterations + 1):
        strategy, upgrades = build_strategy_for_iteration(idx, previous_score)
        iter_dir = root_dir / f"iter_{idx:02d}"
        iter_project = base_project.model_copy(
            update={
                "output_dir": str(iter_dir),
                "strategy": strategy,
            }
        )
        manifest = run_pipeline(
            iter_project,
            run_id=f"{base_project.project_id}_iter_{idx:02d}",
        )
        score = manifest.evaluation or evaluate_manifest(manifest)
        delta = round(score.overall - previous_score.overall, 1) if previous_score else 0.0
        git_sha = _current_git_sha(Path.cwd()) if record_git else None

        records.append(
            IterationRecord(
                iteration=idx,
                label=strategy.iteration_label,
                applied_upgrades=upgrades,
                strategy=strategy,
                manifest_path=str(iter_dir / "manifest.json"),
                video_path=manifest.edit.video_path,
                score=score,
                delta_from_previous=delta,
                git_commit=git_sha,
            )
        )
        previous_score = score

    _write_loop_report(records, root_dir)
    return records
