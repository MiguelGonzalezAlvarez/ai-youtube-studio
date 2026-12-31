"""NeonClipping-inspired 9:16 vertical Shorts generator with blurred backdrop & ASS captions."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ai_youtube_studio.integrations.ffmpeg_utils import (
    escape_filter_path,
    probe_media,
    resolve_font_path,
    run_ffmpeg,
    write_ass_subtitles,
)
from ai_youtube_studio.schemas import (
    EditResult,
    ProjectSpec,
    SceneSpec,
    ShortClip,
    SubtitleCue,
    VideoScript,
    VoiceoverTrack,
)

SHORT_W = 1080
SHORT_H = 1920


def _font(weight: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = resolve_font_path(weight)
    return ImageFont.truetype(path, size=size) if path else ImageFont.load_default()


def _wrap(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_w: int,
    max_lines: int = 2,
) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur: list[str] = []
    for w in words:
        cand = " ".join([*cur, w])
        bbox = draw.textbbox((0, 0), cand, font=font)
        if cur and (bbox[2] - bbox[0]) > max_w:
            lines.append(" ".join(cur))
            cur = [w]
            if len(lines) >= max_lines - 1:
                break
        else:
            cur.append(w)
    if cur and len(lines) < max_lines:
        lines.append(" ".join(cur))
    return lines


def _render_short_overlay(
    project: ProjectSpec,
    scene: SceneSpec,
    out_png: Path,
) -> Path:
    """Create transparent 1080x1920 PNG chrome framing the centered 16:9 clip."""
    img = Image.new("RGBA", (SHORT_W, SHORT_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")

    # Top & bottom subtle gradient scrims for crisp legibility.
    for y in range(0, 560, 4):
        alpha = int(175 * (1.0 - y / 560.0))
        draw.line([(0, y), (SHORT_W, y)], fill=(8, 12, 24, alpha), width=4)
    for y in range(1300, SHORT_H, 4):
        alpha = int(195 * ((y - 1300) / float(SHORT_H - 1300)))
        draw.line([(0, y), (SHORT_W, y)], fill=(8, 12, 24, alpha), width=4)

    # Hook kicker pill at top.
    pill_font = _font("black", 32)
    pill_text = f"SHORT · {scene.role.upper()}"
    pb = draw.textbbox((0, 0), pill_text, font=pill_font)
    pw = pb[2] - pb[0]
    px = (SHORT_W - pw - 64) // 2
    draw.rounded_rectangle([px, 168, px + pw + 64, 238], radius=999, fill=(250, 204, 21, 255))
    draw.text((px + 32, 184), pill_text, font=pill_font, fill=(15, 23, 42, 255))

    # Headline title card above the centered video.
    title_font = _font("black", 58)
    lines = _wrap(draw, scene.headline, title_font, max_w=920, max_lines=2)
    ty = 278
    for line in lines:
        lb = draw.textbbox((0, 0), line, font=title_font)
        lx = (SHORT_W - (lb[2] - lb[0])) // 2
        draw.text((lx + 3, ty + 4), line, font=title_font, fill=(0, 0, 0, 190))
        draw.text((lx, ty), line, font=title_font, fill=(248, 250, 252, 255))
        ty += 70

    # Crisp frame outline hugging the centered 1036x584 16:9 viewport (y = 668..1252).
    draw.rounded_rectangle([18, 664, SHORT_W - 18, 1256], radius=20, outline=(250, 204, 21, 225), width=5)

    # Bottom brand strip well above YouTube Shorts UI chrome.
    brand_font = _font("bold", 28)
    brand_txt = f"{project.brand_name}  ·  Vídeo completo en el canal"
    bb = draw.textbbox((0, 0), brand_txt, font=brand_font)
    bx = (SHORT_W - (bb[2] - bb[0])) // 2
    draw.rounded_rectangle([bx - 28, 1738, bx + (bb[2] - bb[0]) + 28, 1796], radius=999, fill=(15, 23, 42, 220))
    draw.text((bx, 1751), brand_txt, font=brand_font, fill=(226, 232, 240, 255))

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png, format="PNG")
    return out_png


def _select_candidate_scenes(
    script: VideoScript,
    voiceover: VoiceoverTrack,
    video_duration_s: float,
    max_shorts: int,
) -> list[tuple[SceneSpec, float, float]]:
    """Select highest highlight-scoring non-overlapping segments."""
    role_bonus = {"hook": 18.0, "data": 15.0, "comparison": 12.0, "insight": 10.0, "proof": 8.0}
    candidates: list[tuple[float, SceneSpec, float, float]] = []

    scale = 1.0
    if voiceover.duration_s > 0 and video_duration_s > 0:
        scale = min(1.0, video_duration_s / voiceover.duration_s)

    for scene in script.scenes:
        raw_start, raw_end = voiceover.scene_timings.get(scene.scene_id, (0.0, min(video_duration_s, 8.0)))
        start_s = max(0.0, raw_start * scale)
        end_s = min(video_duration_s, raw_end * scale)
        # Keep crisp Shorts window (~5.5s to 28s).
        if end_s - start_s < 4.5:
            end_s = min(video_duration_s, start_s + min(8.0, video_duration_s - start_s))
        if end_s - start_s > 28.0:
            end_s = start_s + 28.0
        if end_s - start_s < 2.5:
            continue
        score = scene.highlight_score + role_bonus.get(scene.role, 0.0)
        candidates.append((score, scene, round(start_s, 3), round(end_s, 3)))

    candidates.sort(key=lambda item: item[0], reverse=True)
    chosen: list[tuple[SceneSpec, float, float]] = []
    for _, scene, start_s, end_s in candidates:
        if any(not (end_s <= cs + 0.5 or start_s >= ce - 0.5) for _, cs, ce in chosen):
            continue
        chosen.append((scene, start_s, end_s))
        if len(chosen) >= max_shorts:
            break

    if not chosen and script.scenes and video_duration_s > 1.5:
        chosen.append((script.scenes[0], 0.0, round(min(video_duration_s, 10.0), 3)))
    return chosen


def run_shorts_stage(
    project: ProjectSpec,
    script: VideoScript,
    edit_result: EditResult,
    voiceover: VoiceoverTrack,
    work_dir: Path,
) -> list[ShortClip]:
    """Generate vertical 9:16 (1080x1920) captioned Shorts from top-scoring scenes."""
    shorts_dir = work_dir / "shorts"
    shorts_dir.mkdir(parents=True, exist_ok=True)
    raw_video = Path(edit_result.video_path)
    clean_candidate = raw_video.with_name("final_video_clean.mp4")
    source_video = clean_candidate if clean_candidate.is_file() else raw_video
    selected = _select_candidate_scenes(
        script,
        voiceover,
        edit_result.duration_s,
        max_shorts=project.strategy.max_shorts,
    )
    scale = min(1.0, edit_result.duration_s / voiceover.duration_s) if voiceover.duration_s > 0 else 1.0

    results: list[ShortClip] = []
    for idx, (scene, start_s, end_s) in enumerate(selected, start=1):
        dur = max(1.5, round(end_s - start_s, 3))
        clip_id = f"short_{idx:02d}_{scene.scene_id}"
        out_mp4 = shorts_dir / f"{clip_id}.mp4"
        overlay_png = _render_short_overlay(project, scene, shorts_dir / f"{clip_id}_overlay.png")

        # Slice and rebase subtitle cues for this Short.
        local_cues: list[SubtitleCue] = []
        cue_n = 1
        for cue in voiceover.cues:
            cs = cue.start_s * scale
            ce = cue.end_s * scale
            if ce <= start_s or cs >= end_s:
                continue
            local_cues.append(
                SubtitleCue(
                    index=cue_n,
                    scene_id=scene.scene_id,
                    start_s=round(max(0.0, cs - start_s), 3),
                    end_s=round(min(dur, max(0.25, ce - start_s)), 3),
                    text=cue.text,
                )
            )
            cue_n += 1
        if not local_cues:
            local_cues.append(
                SubtitleCue(
                    index=1,
                    scene_id=scene.scene_id,
                    start_s=0.1,
                    end_s=round(dur - 0.1, 3),
                    text=scene.headline,
                )
            )

        ass_path = shorts_dir / f"{clip_id}.ass"
        write_ass_subtitles(
            local_cues,
            ass_path,
            play_res_x=SHORT_W,
            play_res_y=SHORT_H,
            font_size=50,
            margin_v=360,
            highlight_color_bgr="&H0015CCFA",
        )

        # Build dynamic blurred 9:16 background + sharp centered 16:9 card + PNG overlay + ASS captions.
        fg_w = SHORT_W - 44
        fg_h = int(round(fg_w * 9.0 / 16.0))  # 583 -> keep even.
        fg_h = fg_h if fg_h % 2 == 0 else fg_h + 1
        fg_y = (SHORT_H - fg_h) // 2

        filter_complex = (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={SHORT_W}:{SHORT_H}:force_original_aspect_ratio=increase,"
            f"crop={SHORT_W}:{SHORT_H},gblur=sigma=28,eq=brightness=-0.16:saturation=1.18[bg_blur];"
            f"[fg]scale={fg_w}:{fg_h}:force_original_aspect_ratio=decrease,"
            f"pad={fg_w}:{fg_h}:(ow-iw)/2:(oh-ih)/2:color=#0F172A[fg_scaled];"
            f"[bg_blur][fg_scaled]overlay=22:{fg_y}[comp];"
            f"[comp][1:v]overlay=0:0[framed];"
            f"[framed]ass={escape_filter_path(ass_path)}[vout]"
        )
        run_ffmpeg(
            [
                "-ss",
                f"{start_s:.3f}",
                "-t",
                f"{dur:.3f}",
                "-i",
                str(source_video),
                "-i",
                str(overlay_png),
                "-filter_complex",
                filter_complex,
                "-map",
                "[vout]",
                "-map",
                "0:a:0?",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "21",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-ar",
                "48000",
                "-b:a",
                "160k",
                "-movflags",
                "+faststart",
                str(out_mp4),
            ]
        )

        probe = probe_media(out_mp4)
        results.append(
            ShortClip(
                clip_id=clip_id,
                source_scene_id=scene.scene_id,
                video_path=str(out_mp4),
                start_s=start_s,
                end_s=end_s,
                duration_s=round(probe.duration_s, 3),
                width=probe.width or SHORT_W,
                height=probe.height or SHORT_H,
                title=scene.headline[:100],
                hook_caption=scene.narration[:140],
                highlight_score=scene.highlight_score,
                subtitles_burned=True,
                file_size_bytes=probe.file_size_bytes,
            )
        )

    return results
