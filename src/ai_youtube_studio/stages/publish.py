"""Stage 7 (Publish): YouTube thumbnail, SEO metadata, chapters, SRT/VTT, checklist."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ai_youtube_studio.integrations.ffmpeg_utils import resolve_font_path, srt_to_vtt
from ai_youtube_studio.schemas import (
    ChapterMarker,
    EditResult,
    IdeaBrief,
    ProjectSpec,
    PublishPackage,
    ShortClip,
    VideoScript,
    VoiceoverTrack,
)


def _load_font(weight: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = resolve_font_path(weight)
    if path:
        return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _format_chapter_ts(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _wrap_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
    max_lines: int = 3,
) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        cand = " ".join([*current, word])
        bbox = draw.textbbox((0, 0), cand, font=font)
        if current and (bbox[2] - bbox[0]) > max_width:
            lines.append(" ".join(current))
            current = [word]
            if len(lines) == max_lines - 1:
                break
        else:
            current.append(word)
    if current and len(lines) < max_lines:
        lines.append(" ".join(current))
    return lines


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    clean = value.lstrip("#")
    return (int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16))


def _render_thumbnail(
    project: ProjectSpec,
    idea: IdeaBrief,
    script: VideoScript,
    out_path: Path,
) -> Path:
    """Create a bold, high-contrast 1280x720 YouTube thumbnail."""
    w, h = 1280, 720
    img = Image.new("RGBA", (w, h), (11, 17, 32, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    accent_hex = script.scenes[0].accent_color if script.scenes else "#FACC15"
    accent = _hex_to_rgb(accent_hex)
    highlight = (250, 204, 21)

    # Diagonal gradient backdrop.
    for y in range(0, h, 2):
        ratio = y / float(h)
        r = int(9 + 18 * ratio)
        g = int(15 + 22 * ratio)
        b = int(32 + 34 * ratio)
        draw.line([(0, y), (w, y)], fill=(r, g, b, 255), width=2)

    # Translucent overlay composited cleanly via alpha_composite (avoids flat RGB overwrite).
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay, "RGBA")

    # Ambient editorial grid lines.
    for x in range(0, w, 80):
        odraw.line([(x, 0), (x, h)], fill=(255, 255, 255, 16), width=1)
    for y in range(0, h, 80):
        odraw.line([(0, y), (w, y)], fill=(255, 255, 255, 16), width=1)

    # Soft radial glow strictly framing the right-hand data badge.
    cx, cy = 1030, 360
    for radius, alpha in ((295, 26), (225, 40), (155, 58)):
        odraw.ellipse(
            [cx - radius, cy - radius, cx + radius, cy + radius],
            fill=(accent[0], accent[1], accent[2], alpha),
        )
    odraw.ellipse([cx - 245, cy - 245, cx + 245, cy + 245], outline=(*accent, 95), width=2)

    # Stylized rising data graphic badge on the right side.
    card_box = [855, 185, 1205, 545]
    odraw.rounded_rectangle(card_box, radius=28, fill=(15, 23, 42, 235), outline=(*accent, 230), width=4)
    bars = [0.28, 0.44, 0.62, 0.92]
    bar_labels = ["v0", "v1", "v2", "v3"]
    label_font = _load_font("mono", 22)
    for i, frac in enumerate(bars):
        bx = 895 + i * 72
        bh = int(215 * frac)
        by_top = 465 - bh
        color = (*highlight, 255) if i == len(bars) - 1 else (*accent, 235)
        odraw.rounded_rectangle([bx, by_top, bx + 48, 465], radius=10, fill=color)
        odraw.text((bx + 8, 478), bar_labels[i], font=label_font, fill=(203, 213, 225, 255))

    badge_font = _load_font("black", 24)
    odraw.text((895, 210), "PIPELINE IA", font=badge_font, fill=(*highlight, 255))

    # Left-side punchy headline.
    kicker_font = _load_font("black", 26)
    kicker_text = project.brand_name.upper()[:28]
    kb = odraw.textbbox((0, 0), kicker_text, font=kicker_font)
    kw = kb[2] - kb[0]
    odraw.rounded_rectangle([72, 72, 72 + kw + 44, 124], radius=999, fill=(*highlight, 255))
    odraw.text((94, 83), kicker_text, font=kicker_font, fill=(15, 23, 42, 255))

    title_source = idea.working_title if len(idea.working_title) <= 46 else " ".join(idea.working_title.split()[:6])
    title_font = _load_font("black", 78)
    lines = _wrap_lines(odraw, title_source.upper(), title_font, max_width=700, max_lines=3)
    y_cursor = 178
    for idx, line in enumerate(lines):
        color = (250, 204, 21, 255) if idx == len(lines) - 1 and len(lines) > 1 else (248, 250, 252, 255)
        odraw.text((76, y_cursor + 5), line, font=title_font, fill=(2, 6, 23, 220))
        odraw.text((72, y_cursor), line, font=title_font, fill=color)
        y_cursor += 92

    # Bottom contrast bar with concise takeaway.
    sub_font = _load_font("bold", 28)
    odraw.rounded_rectangle([72, 578, 760, 646], radius=16, fill=(30, 41, 59, 235), outline=(*accent, 190), width=2)
    sub_text = f"{len(script.scenes)} escenas · {project.strategy.iteration_label.upper()}"
    odraw.text((98, 596), sub_text, font=sub_font, fill=(226, 232, 240, 255))

    # Crisp accent strip along bottom edge.
    odraw.rectangle([0, h - 10, w, h], fill=(*highlight, 255))

    img = Image.alpha_composite(img, overlay)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, format="PNG", optimize=True)
    return out_path


def _build_chapters(script: VideoScript, voiceover: VoiceoverTrack, edit_result: EditResult) -> list[ChapterMarker]:
    chapters: list[ChapterMarker] = []
    scale = 1.0
    if voiceover.duration_s > 0 and edit_result.duration_s > 0:
        scale = min(1.0, edit_result.duration_s / voiceover.duration_s)

    for idx, scene in enumerate(script.scenes):
        start_s = 0.0 if idx == 0 else voiceover.scene_timings.get(scene.scene_id, (0.0, 0.0))[0] * scale
        chapters.append(
            ChapterMarker(
                start_s=round(start_s, 2),
                timestamp=_format_chapter_ts(start_s),
                title=scene.headline[:64],
            )
        )
    return chapters


def run_publish_stage(
    project: ProjectSpec,
    idea: IdeaBrief,
    script: VideoScript,
    voiceover: VoiceoverTrack,
    edit_result: EditResult,
    work_dir: Path,
    shorts: list[ShortClip] | None = None,
) -> PublishPackage:
    """Assemble YouTube-ready thumbnail, metadata JSON, chapters, SRT, VTT, and checklist."""
    bundle_dir = work_dir / "publish"
    bundle_dir.mkdir(parents=True, exist_ok=True)

    thumbnail_path = _render_thumbnail(project, idea, script, bundle_dir / "thumbnail.png")

    srt_out = bundle_dir / "subtitles.srt"
    src_srt = Path(voiceover.srt_path)
    if src_srt.is_file():
        shutil.copyfile(src_srt, srt_out)
        srt_text = src_srt.read_text(encoding="utf-8")
    else:
        srt_text = ""
        srt_out.write_text("", encoding="utf-8")

    vtt_out = bundle_dir / "subtitles.vtt"
    vtt_out.write_text(srt_to_vtt(srt_text), encoding="utf-8")

    chapters = _build_chapters(script, voiceover, edit_result)
    chapter_lines = "\n".join(f"{ch.timestamp} {ch.title}" for ch in chapters)

    title_variants = [
        idea.working_title,
        f"{project.topic}: cómo funciona paso a paso",
        f"Guía práctica: {project.topic} en {max(1, round(edit_result.duration_s))}s",
    ]
    # Keep distinct order.
    dedup_titles: list[str] = []
    for title in title_variants:
        t = title.strip()[:100]
        if t and t not in dedup_titles:
            dedup_titles.append(t)
    if len(dedup_titles) < 2:
        dedup_titles.append(f"{script.title} | Explicado")

    tags = list(dict.fromkeys([*idea.tags, "IA", "YouTube", "automatización", "FFmpeg", "open source"]))
    description = (
        f"{idea.value_proposition}\n\n"
        f"{script.summary}\n\n"
        f"Capítulos:\n{chapter_lines}\n\n"
        f"Puntos clave:\n"
        + "\n".join(f"- {pt}" for pt in idea.key_takeaways)
        + f"\n\n{script.cta_line}\n"
        + f"\nGenerado localmente con {project.brand_name} ({project.strategy.iteration_label})."
    )

    metadata_payload = {
        "project_id": project.project_id,
        "primary_title": dedup_titles[0],
        "title_variants": dedup_titles,
        "description": description,
        "tags": tags,
        "language": project.language,
        "chapters": [ch.model_dump() for ch in chapters],
        "video": {
            "path": edit_result.video_path,
            "duration_s": edit_result.duration_s,
            "resolution": f"{edit_result.width}x{edit_result.height}",
            "fps": edit_result.fps,
            "video_codec": edit_result.video_codec,
            "audio_codec": edit_result.audio_codec,
            "measured_lufs": edit_result.measured_lufs,
            "silence_trim_applied": edit_result.silence_trim_applied,
            "trimmed_seconds_total": edit_result.trimmed_seconds_total,
            "ducking_applied": edit_result.ducking_applied,
            "subtitles_burned": edit_result.subtitles_burned,
        },
        "shorts": [s.model_dump() for s in (shorts or [])],
    }
    metadata_path = bundle_dir / "metadata.json"
    metadata_path.write_text(json.dumps(metadata_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    shorts_count = len(shorts or [])
    lufs_note = f"{edit_result.measured_lufs:.2f} LUFS" if edit_result.measured_lufs is not None else "N/D"
    checklist_md = f"""# Checklist de Publicación — {dedup_titles[0]}

## Verificación Técnica
- [x] Vídeo principal 16:9: `{edit_result.width}x{edit_result.height}` @ `{edit_result.fps}` fps (`{edit_result.video_codec}` / `{edit_result.audio_codec}`)
- [x] Duración: `{edit_result.duration_s:.2f}s`
- [x] Normalización loudness: `{lufs_note}` (objetivo `{project.strategy.target_lufs:.1f} LUFS`)
- [x] Subtítulos generados: `subtitles.srt` y `subtitles.vtt` ({len(voiceover.cues)} bloques)
- [x] Subtítulos incrustados en vídeo: `{"Sí" if edit_result.subtitles_burned else "No"}`
- [x] Auto-ducking música: `{"Sí" if edit_result.ducking_applied else "No"}`
- [x] Recorte de silencios/pausas: `{"Sí" if edit_result.silence_trim_applied else "No"}` (`{edit_result.trimmed_seconds_total:.2f}s` recortados)
- [x] Miniatura 1280x720 lista: `thumbnail.png`
- [x] Capítulos YouTube generados: `{len(chapters)}`
- [x] Shorts verticales 9:16: `{shorts_count}`

## Pasos Finales Antes de Subir
- [ ] Revisar visualmente los primeros 5 segundos (retención de hook)
- [ ] Elegir el mejor título A/B de `title_variants` en `metadata.json`
- [ ] Subir `subtitles.srt` o `subtitles.vtt` en YouTube Studio para SEO adicional
- [ ] Confirmar categoría, idioma (`{project.language}`) y pantalla final
- [ ] Programar publicación de Shorts derivados ({shorts_count} disponibles)
"""
    checklist_path = bundle_dir / "publish_checklist.md"
    checklist_path.write_text(checklist_md, encoding="utf-8")

    return PublishPackage(
        bundle_dir=str(bundle_dir),
        thumbnail_path=str(thumbnail_path),
        metadata_path=str(metadata_path),
        srt_path=str(srt_out),
        vtt_path=str(vtt_out),
        checklist_path=str(checklist_path),
        title_variants=dedup_titles,
        description=description,
        tags=tags,
        chapters=chapters,
    )
