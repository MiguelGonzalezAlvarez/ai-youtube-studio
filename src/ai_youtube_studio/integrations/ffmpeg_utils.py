"""Shared FFmpeg, FFprobe, font discovery, and subtitle formatting helpers."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai_youtube_studio.schemas import SilenceSegment, SubtitleCue

FONT_CANDIDATES_BLACK = [
    "/usr/share/fonts/noto/NotoSans-Black.ttf",
    "/usr/share/fonts/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
]

FONT_CANDIDATES_BOLD = [
    "/usr/share/fonts/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]

FONT_CANDIDATES_REGULAR = [
    "/usr/share/fonts/noto/NotoSans-Medium.ttf",
    "/usr/share/fonts/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

FONT_CANDIDATES_MONO = [
    "/usr/share/fonts/TTF/JetBrainsMono-Bold.ttf",
    "/usr/share/fonts/TTF/JetBrainsMonoNL-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationMono-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSansMono-Bold.ttf",
]


class MediaToolError(RuntimeError):
    """Raised when an external media binary such as ffmpeg or ffprobe fails."""


@dataclass(frozen=True)
class MediaProbeResult:
    """Structured ffprobe metadata for a rendered video/audio asset."""

    duration_s: float
    width: int
    height: int
    fps: int
    video_codec: str
    audio_codec: str
    file_size_bytes: int


def find_binary(name: str) -> str | None:
    """Return the resolved path for an executable or None if missing."""
    return shutil.which(name)


def require_binary(name: str) -> str:
    """Return executable path or raise MediaToolError."""
    resolved = find_binary(name)
    if not resolved:
        raise MediaToolError(f"Required binary '{name}' is not installed on PATH.")
    return resolved


def resolve_font_path(weight: str = "bold") -> str | None:
    """Find the best available local TTF/OTF font matching the requested weight."""
    mapping = {
        "black": FONT_CANDIDATES_BLACK,
        "bold": FONT_CANDIDATES_BOLD,
        "regular": FONT_CANDIDATES_REGULAR,
        "mono": FONT_CANDIDATES_MONO,
    }
    candidates = mapping.get(weight, FONT_CANDIDATES_BOLD)
    for path in candidates:
        if Path(path).is_file():
            return path
    # Fallback scan via fc-match if available.
    fc_match = find_binary("fc-match")
    if fc_match:
        style = {"black": "Black", "bold": "Bold", "regular": "Regular", "mono": "Bold"}.get(
            weight, "Bold"
        )
        family = "DejaVu Sans Mono" if weight == "mono" else "sans-serif"
        proc = subprocess.run(
            [fc_match, "-f", "%{file}", f"{family}:style={style}"],
            capture_output=True,
            text=True,
            check=False,
        )
        candidate = proc.stdout.strip()
        if proc.returncode == 0 and candidate and Path(candidate).is_file():
            return candidate
    return None


def resolve_font_family_name() -> str:
    """Return a font family name available to libass/fontconfig."""
    if Path("/usr/share/fonts/noto/NotoSans-Bold.ttf").is_file():
        return "Noto Sans"
    if Path("/usr/share/fonts/liberation/LiberationSans-Bold.ttf").is_file():
        return "Liberation Sans"
    return "DejaVu Sans"


def run_ffmpeg(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Execute ffmpeg with standard non-interactive flags."""
    ffmpeg = require_binary("ffmpeg")
    cmd = [ffmpeg, "-y", "-hide_banner", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if check and proc.returncode != 0:
        tail = proc.stderr[-1800:] if proc.stderr else "(no stderr)"
        raise MediaToolError(f"ffmpeg failed ({proc.returncode}): {' '.join(cmd[:12])}...\n{tail}")
    return proc


def _parse_fps(rate_str: str | None) -> int:
    if not rate_str or rate_str == "0/0":
        return 24
    if "/" in rate_str:
        num_s, den_s = rate_str.split("/", 1)
        try:
            num = float(num_s)
            den = float(den_s)
            if den > 0:
                return max(1, round(num / den))
        except ValueError:
            return 24
    try:
        return max(1, round(float(rate_str)))
    except ValueError:
        return 24


def probe_media(path: Path) -> MediaProbeResult:
    """Inspect a media file via ffprobe and return typed stream metadata."""
    ffprobe = require_binary("ffprobe")
    if not path.is_file():
        raise MediaToolError(f"Media file does not exist: {path}")
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise MediaToolError(f"ffprobe failed on {path}: {proc.stderr[-600:]}")
    payload: dict[str, Any] = json.loads(proc.stdout or "{}")
    streams: list[dict[str, Any]] = payload.get("streams", [])
    fmt: dict[str, Any] = payload.get("format", {})

    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    duration_raw = fmt.get("duration") or (video_stream or {}).get("duration") or "0"
    duration_s = max(0.0, float(duration_raw))
    width = int((video_stream or {}).get("width") or 0)
    height = int((video_stream or {}).get("height") or 0)
    fps = _parse_fps((video_stream or {}).get("avg_frame_rate") or (video_stream or {}).get("r_frame_rate"))
    video_codec = str((video_stream or {}).get("codec_name") or "none")
    audio_codec = str((audio_stream or {}).get("codec_name") or "none")
    file_size = path.stat().st_size

    return MediaProbeResult(
        duration_s=duration_s,
        width=width,
        height=height,
        fps=fps,
        video_codec=video_codec,
        audio_codec=audio_codec,
        file_size_bytes=file_size,
    )


def detect_silences(
    audio_path: Path,
    *,
    noise_db: float = -35.0,
    min_duration_s: float = 0.45,
) -> list[SilenceSegment]:
    """Run FFmpeg silencedetect and return parsed SilenceSegment intervals."""
    proc = run_ffmpeg(
        [
            "-i",
            str(audio_path),
            "-af",
            f"silencedetect=noise={noise_db:.1f}dB:d={min_duration_s:.2f}",
            "-f",
            "null",
            "-",
        ],
        check=False,
    )
    output = proc.stderr or ""
    starts = [float(m.group(1)) for m in re.finditer(r"silence_start:\s*([0-9.]+)", output)]
    ends_durs = [
        (float(m.group(1)), float(m.group(2)))
        for m in re.finditer(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)", output)
    ]
    segments: list[SilenceSegment] = []
    for idx, (end_s, dur_s) in enumerate(ends_durs):
        start_s = starts[idx] if idx < len(starts) else max(0.0, end_s - dur_s)
        if end_s > start_s and dur_s > 0.0:
            segments.append(
                SilenceSegment(
                    start_s=round(start_s, 3),
                    end_s=round(end_s, 3),
                    duration_s=round(dur_s, 3),
                )
            )
    return segments


def measure_integrated_lufs(media_path: Path, target_lufs: float = -16.0) -> float | None:
    """Measure integrated loudness (LUFS) using FFmpeg loudnorm JSON output."""
    proc = run_ffmpeg(
        [
            "-i",
            str(media_path),
            "-vn",
            "-af",
            f"loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11:print_format=json",
            "-f",
            "null",
            "-",
        ],
        check=False,
    )
    stderr = proc.stderr or ""
    match = re.search(r"\{\s*\"input_i\".*?\}", stderr, flags=re.DOTALL)
    if not match:
        return None
    try:
        data: dict[str, Any] = json.loads(match.group(0))
        raw = str(data.get("input_i", ""))
        val = float(raw)
        if val != val or val in (float("inf"), float("-inf")):
            return None
        return round(val, 2)
    except (ValueError, json.JSONDecodeError):
        return None


def escape_filter_path(path: Path) -> str:
    """Escape a filesystem path safely for FFmpeg filter arguments (ass/subtitles)."""
    resolved = str(path.resolve())
    return (
        resolved.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace(",", "\\,")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def format_srt_timestamp(seconds: float) -> str:
    """Format seconds as HH:MM:SS,mmm for SRT files."""
    ms_total = max(0, round(seconds * 1000.0))
    hours, rem = divmod(ms_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def format_vtt_timestamp(seconds: float) -> str:
    """Format seconds as HH:MM:SS.mmm for WebVTT files."""
    return format_srt_timestamp(seconds).replace(",", ".")


def format_ass_timestamp(seconds: float) -> str:
    """Format seconds as H:MM:SS.cc for ASS subtitle files."""
    cs_total = max(0, round(seconds * 100.0))
    hours, rem = divmod(cs_total, 360_000)
    minutes, rem = divmod(rem, 6000)
    secs, centis = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"


def write_srt(cues: list[SubtitleCue], path: Path) -> Path:
    """Write SubtitleCue items to a UTF-8 SRT file."""
    blocks: list[str] = []
    for cue in cues:
        start = format_srt_timestamp(cue.start_s)
        end = format_srt_timestamp(max(cue.end_s, cue.start_s + 0.25))
        blocks.append(f"{cue.index}\n{start} --> {end}\n{cue.text.strip()}\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(blocks), encoding="utf-8")
    return path


def srt_to_vtt(srt_text: str) -> str:
    """Convert valid SRT subtitle text to WebVTT format."""
    lines = ["WEBVTT", ""]
    for raw_line in srt_text.splitlines():
        if "-->" in raw_line:
            lines.append(raw_line.replace(",", "."))
        else:
            lines.append(raw_line)
    return "\n".join(lines).rstrip() + "\n"


def _ass_escape(text: str) -> str:
    cleaned = text.replace("{", "(").replace("}", ")").replace("\r", "")
    return cleaned.replace("\n", "\\N")


def write_ass_subtitles(
    cues: list[SubtitleCue],
    path: Path,
    *,
    play_res_x: int = 1280,
    play_res_y: int = 720,
    font_size: int | None = None,
    margin_v: int | None = None,
    alignment: int = 2,
    highlight_color_bgr: str = "&H00FFFFFF",
    box_alpha_hex: str = "64",
) -> Path:
    """Write high-contrast readable ASS subtitles styled for libass burn-in."""
    family = resolve_font_family_name()
    vertical = play_res_y > play_res_x
    if font_size is None:
        font_size = max(34, int(play_res_y * 0.031)) if vertical else max(24, int(play_res_y * 0.044))
    if margin_v is None:
        margin_v = int(play_res_y * 0.16) if vertical else int(play_res_y * 0.055)
    margin_h = int(play_res_x * 0.075)
    outline = 6 if not vertical else 8
    back_color = f"&H{box_alpha_hex}10172A"

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{family},{font_size},{highlight_color_bgr},&H0000D4FF,&H00090D16,{back_color},-1,0,0,0,100,100,0,0,3,{outline},0,{alignment},{margin_h},{margin_h},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []
    for cue in cues:
        start = format_ass_timestamp(cue.start_s)
        end = format_ass_timestamp(max(cue.end_s, cue.start_s + 0.25))
        events.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{_ass_escape(cue.text)}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return path
