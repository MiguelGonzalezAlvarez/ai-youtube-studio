"""Viral post repurposing (Popost-inspired) and shot-by-shot video breakdown (Rea Video-inspired)."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

import numpy as np
from PIL import Image

from ai_youtube_studio.schemas import (
    IdeaBrief,
    RepurposeDraft,
    ShotAnalysis,
    ViralShotBreakdown,
)


def _clean_lines(text: str) -> list[str]:
    raw_lines = [line.strip() for line in text.splitlines() if line.strip()]
    cleaned: list[str] = []
    for line in raw_lines:
        stripped = re.sub(r"^[-*•\d.)]+\s*", "", line).strip()
        if len(stripped) >= 6:
            cleaned.append(stripped)
    return cleaned


def repurpose_post_to_idea(
    post_text: str,
    topic: str | None = None,
    audience: str = "creadores y desarrolladores tech",
    language: str = "es",
    hook_style: Literal["statement", "question_stat", "contrarian_data"] = "question_stat",
) -> RepurposeDraft:
    """Transform a viral post/thread into a structured YouTube IdeaBrief."""
    normalized = post_text.strip()
    if len(normalized) < 10:
        raise ValueError("El texto del post debe tener al menos 10 caracteres para repurposing.")

    lines = _clean_lines(normalized)
    if not lines:
        lines = [normalized]

    detected_hook = lines[0][:180]
    extracted_points = lines[1:6] if len(lines) > 1 else [
        "Estructura el post en una tesis clara y un ejemplo verificable.",
        "Convierte cada hilo o viñeta en una escena visual de 6 a 10 segundos.",
        "Cierra con un resumen accionable y una llamada a probar el repositorio.",
    ]
    if len(extracted_points) < 2:
        extracted_points.append(
            "Añade una comparativa de métricas reales antes y después de automatizar."
        )

    derived_topic = (topic or detected_hook).strip()[:120]
    excerpt = normalized[:220] + ("..." if len(normalized) > 220 else "")
    has_numbers = bool(re.search(r"\d+", normalized))

    if language.startswith("es"):
        suggested_angles = [
            f"Tutorial paso a paso basado en: {derived_topic[:60]}",
            "Análisis crítico: qué herramientas funcionan en Linux headless y cuáles no",
            "Caso práctico reproducible: antes vs después en 3 iteraciones",
        ]
        working_title = (
            f"Convertí este hilo viral en un sistema real: {derived_topic[:55]}"
            if hook_style != "contrarian_data"
            else f"Lo que nadie te cuenta sobre {derived_topic[:60]}"
        )
        angle = "Repurposing de post viral a vídeo explainer ejecutable y verificable"
        value_prop = (
            "Pasamos de la teoría del hilo viral a una implementación real con código, "
            "métricas verificadas y resultados reproducibles."
        )
    else:
        suggested_angles = [
            f"Step-by-step build inspired by: {derived_topic[:60]}",
            "Honest benchmark: which tools actually run headless on Linux",
            "Before vs after across 3 automated improvement iterations",
        ]
        working_title = f"Turning a Viral Thread Into a Real Pipeline: {derived_topic[:50]}"
        angle = "Repurposed viral post turned into a reproducible explainer video"
        value_prop = "Move from viral thread claims to verified engineering execution."

    viral_score = 78.0 + (6.0 if has_numbers else 0.0) + min(10.0, len(extracted_points) * 2.0)
    viral_score = min(96.0, viral_score)

    tokens = re.findall(r"[a-zA-ZáéíóúÁÉÍÓÚñÑ0-9]{4,}", normalized.lower())
    tags: list[str] = []
    for tok in tokens:
        if tok not in tags:
            tags.append(tok)
        if len(tags) >= 8:
            break
    if not tags:
        tags = ["ai", "youtube", "automation"]

    brief = IdeaBrief(
        topic=derived_topic,
        working_title=working_title[:120],
        angle=angle,
        hook_line=detected_hook if len(detected_hook) >= 5 else f"Analizamos {derived_topic}",
        target_audience=audience,
        value_proposition=value_prop,
        key_takeaways=extracted_points,
        repurposed_from_post=True,
        estimated_viral_score=round(viral_score, 1),
        tags=tags,
    )

    return RepurposeDraft(
        source_excerpt=excerpt,
        detected_hook=detected_hook,
        extracted_points=extracted_points,
        suggested_angles=suggested_angles,
        idea_brief=brief,
    )


def _probe_video_metadata(video_path: Path) -> tuple[float, int, int, float]:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate:format=duration",
        "-of",
        "json",
        str(video_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {video_path}: {proc.stderr.strip()}")
    payload = json.loads(proc.stdout)
    streams = payload.get("streams", [])
    if not streams:
        raise ValueError(f"No video stream found in {video_path}")
    stream = streams[0]
    width = int(stream.get("width", 1280))
    height = int(stream.get("height", 720))
    fps_raw = str(stream.get("r_frame_rate", "24/1"))
    if "/" in fps_raw:
        num_s, den_s = fps_raw.split("/", 1)
        den = float(den_s) if float(den_s) != 0 else 1.0
        fps = float(num_s) / den
    else:
        fps = float(fps_raw)
    duration_s = float(payload.get("format", {}).get("duration", 0.0))
    if duration_s <= 0.0:
        raise ValueError(f"Invalid video duration ({duration_s}) for {video_path}")
    return duration_s, width, height, max(1.0, fps)


def breakdown_video(
    video_path: Path,
    sample_fps: float = 1.0,
    cut_threshold: float = 24.0,
) -> ViralShotBreakdown:
    """Analyze a video shot-by-shot using ffprobe + frame delta heuristics (Rea Video-inspired)."""
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    duration_s, width, height, fps = _probe_video_metadata(video_path)
    safe_fps = max(0.5, min(sample_fps, 4.0))

    with tempfile.TemporaryDirectory(prefix="ai_studio_breakdown_") as tmp:
        frame_pattern = str(Path(tmp) / "frame_%04d.jpg")
        extract_cmd = [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(video_path),
            "-vf",
            f"fps={safe_fps:.2f},scale=160:-1",
            "-q:v",
            "5",
            frame_pattern,
        ]
        proc = subprocess.run(extract_cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg frame extraction failed: {proc.stderr.strip()}")
        frame_files = sorted(Path(tmp).glob("frame_*.jpg"))
        if not frame_files:
            raise RuntimeError(f"No frames extracted from {video_path}")

        arrays: list[np.ndarray] = []
        for fpath in frame_files:
            with Image.open(fpath) as img:
                arrays.append(np.asarray(img.convert("L"), dtype=np.float32))

    diffs: list[float] = [0.0]
    brightness_vals: list[float] = [float(arrays[0].mean())]
    for idx in range(1, len(arrays)):
        diff = float(np.abs(arrays[idx] - arrays[idx - 1]).mean())
        diffs.append(diff)
        brightness_vals.append(float(arrays[idx].mean()))

    cut_indices: list[int] = [0]
    for idx in range(1, len(diffs)):
        if diffs[idx] >= cut_threshold and (idx - cut_indices[-1]) >= max(1, int(safe_fps)):
            cut_indices.append(idx)

    # Guarantee at least a few logical segments even for smooth transitions.
    if len(cut_indices) == 1 and len(arrays) >= 6:
        step = max(2, len(arrays) // 4)
        cut_indices = list(range(0, len(arrays), step))

    shots: list[ShotAnalysis] = []
    for shot_i, start_idx in enumerate(cut_indices):
        end_idx = cut_indices[shot_i + 1] if shot_i + 1 < len(cut_indices) else len(arrays)
        start_s = round(start_idx / safe_fps, 2)
        end_s = round(min(duration_s, end_idx / safe_fps), 2)
        if end_s <= start_s:
            end_s = round(min(duration_s, start_s + 0.5), 2)
        shot_dur = round(max(0.1, end_s - start_s), 2)
        seg_bright = float(np.mean(brightness_vals[start_idx:end_idx]))
        seg_motion_raw = float(np.mean(diffs[start_idx:end_idx]))
        motion_score = round(min(100.0, seg_motion_raw * 3.0), 1)

        if shot_i == 0:
            role: Literal["hook", "pattern_interrupt", "explanation", "proof", "cta"] = "hook"
            note = "Apertura inicial; priorizar gancho visual en los primeros 3 segundos."
        elif shot_i == len(cut_indices) - 1:
            role = "cta"
            note = "Cierre; mantener alto contraste para CTA y transición limpia."
        elif motion_score >= 45.0:
            role = "pattern_interrupt"
            note = "Cambio visual marcado; actúa como interrupción de patrón para retención."
        elif shot_i % 2 == 1:
            role = "explanation"
            note = "Bloque narrativo estable; ideal para gráficos o bullets cinéticos."
        else:
            role = "proof"
            note = "Plano de evidencia/datos; reforzar con números o comparativa."

        shots.append(
            ShotAnalysis(
                shot_index=shot_i + 1,
                start_s=start_s,
                end_s=end_s,
                duration_s=shot_dur,
                avg_brightness=round(seg_bright, 1),
                motion_score=motion_score,
                shot_role=role,
                framing_note=note,
            )
        )

    avg_shot_s = round(duration_s / len(shots), 2)
    if avg_shot_s <= 4.5:
        pacing_label: Literal["rapido", "medio", "pausado"] = "rapido"
    elif avg_shot_s <= 9.0:
        pacing_label = "medio"
    else:
        pacing_label = "pausado"

    recommendations: list[str] = []
    if shots[0].duration_s > 6.0:
        recommendations.append(
            "Acorta el plano inicial (hook) a <= 5 segundos o añade movimiento de cámara."
        )
    if avg_shot_s > 8.0:
        recommendations.append(
            "El ritmo es pausado: introduce cambios visuales o gráficos animados cada 5-7 segundos."
        )
    if max(s.motion_score for s in shots) < 20.0:
        recommendations.append(
            "Bajo dinamismo visual: habilita zoom/pan suave y transiciones crossfade/zoom_fade."
        )
    if not recommendations:
        recommendations.append(
            "Buen equilibrio de ritmo visual y cambios de plano; candidato sólido para extraer Shorts 9:16."
        )

    return ViralShotBreakdown(
        source_path=str(video_path),
        total_duration_s=round(duration_s, 2),
        width=width,
        height=height,
        fps=round(fps, 2),
        shot_count=len(shots),
        avg_shot_duration_s=avg_shot_s,
        pacing_label=pacing_label,
        shots=shots,
        recommendations=recommendations,
    )
