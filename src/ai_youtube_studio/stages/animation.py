"""Stage 3 (Animation): Vox/Kurzgesagt-inspired 16:9 motion graphics renderer."""

from __future__ import annotations

import math
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ai_youtube_studio.integrations.ffmpeg_utils import (
    MediaToolError,
    find_binary,
    probe_media,
    require_binary,
    resolve_font_path,
)
from ai_youtube_studio.integrations.registry import make_adapter
from ai_youtube_studio.integrations.scaffolds import export_external_scaffolds
from ai_youtube_studio.schemas import (
    AnimationPlan,
    DataPoint,
    PipelineStageName,
    ProjectSpec,
    SceneAsset,
    SceneSpec,
    SceneVisualType,
    ToolAdapterRecord,
    VideoScript,
    VisualStyle,
    VoiceoverTrack,
)


@dataclass(frozen=True)
class ThemePalette:
    bg_a: tuple[int, int, int]
    bg_b: tuple[int, int, int]
    card: tuple[int, int, int, int]
    card_border: tuple[int, int, int, int]
    text_primary: tuple[int, int, int, int]
    text_muted: tuple[int, int, int, int]
    highlight: tuple[int, int, int, int]
    grid: tuple[int, int, int, int]
    chip_text: tuple[int, int, int, int]


THEMES: dict[VisualStyle, ThemePalette] = {
    VisualStyle.VOX_EXPLAINER: ThemePalette(
        bg_a=(13, 21, 38),
        bg_b=(25, 39, 64),
        card=(15, 23, 42, 218),
        card_border=(148, 163, 184, 72),
        text_primary=(248, 250, 252, 255),
        text_muted=(203, 213, 225, 255),
        highlight=(250, 204, 21, 255),
        grid=(255, 255, 255, 14),
        chip_text=(15, 23, 42, 255),
    ),
    VisualStyle.DARK_MINIMAL: ThemePalette(
        bg_a=(9, 10, 14),
        bg_b=(24, 24, 30),
        card=(20, 22, 28, 225),
        card_border=(113, 113, 122, 80),
        text_primary=(250, 250, 250, 255),
        text_muted=(161, 161, 170, 255),
        highlight=(52, 211, 153, 255),
        grid=(255, 255, 255, 10),
        chip_text=(9, 9, 11, 255),
    ),
    VisualStyle.DATA_STORY: ThemePalette(
        bg_a=(8, 16, 36),
        bg_b=(22, 42, 88),
        card=(12, 22, 48, 226),
        card_border=(96, 165, 250, 82),
        text_primary=(241, 245, 249, 255),
        text_muted=(191, 219, 254, 255),
        highlight=(56, 189, 248, 255),
        grid=(147, 197, 253, 18),
        chip_text=(8, 16, 36, 255),
    ),
    VisualStyle.KINETIC_EDITORIAL: ThemePalette(
        bg_a=(18, 24, 36),
        bg_b=(42, 30, 44),
        card=(24, 28, 40, 228),
        card_border=(251, 191, 36, 86),
        text_primary=(255, 251, 235, 255),
        text_muted=(226, 232, 240, 255),
        highlight=(251, 146, 60, 255),
        grid=(254, 243, 199, 14),
        chip_text=(18, 24, 36, 255),
    ),
}

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def _get_font(weight: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    key = (weight, max(10, size))
    if key not in _FONT_CACHE:
        path = resolve_font_path(weight)
        _FONT_CACHE[key] = ImageFont.truetype(path, size=key[1]) if path else ImageFont.load_default()
    return _FONT_CACHE[key]


def _hex_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def _ease_out_cubic(x: float) -> float:
    clamped = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - clamped) ** 3


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
    max_lines: int = 3,
) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        cand = " ".join([*current, word])
        bbox = draw.textbbox((0, 0), cand, font=font)
        if current and (bbox[2] - bbox[0]) > max_width:
            lines.append(" ".join(current))
            current = [word]
            if len(lines) >= max_lines - 1:
                break
        else:
            current.append(word)
    if current and len(lines) < max_lines:
        remainder = " ".join(current)
        if len(lines) == max_lines - 1 and len(words) > sum(len(ln.split()) for ln in lines) + len(current):
            remainder = remainder.rstrip(".,;:") + "…"
        lines.append(remainder)
    return lines


def _build_base_gradient(width: int, height: int, theme: ThemePalette, accent: tuple[int, int, int]) -> np.ndarray:
    """Precompute a rich editorial diagonal gradient base image with NumPy."""
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    xn = xx / max(1.0, float(width - 1))
    yn = yy / max(1.0, float(height - 1))
    diag = np.clip(0.58 * xn + 0.42 * yn, 0.0, 1.0)
    a = np.array(theme.bg_a, dtype=np.float32)
    b = np.array(theme.bg_b, dtype=np.float32)
    arr = a[None, None, :] * (1.0 - diag[:, :, None]) + b[None, None, :] * diag[:, :, None]

    # Soft radial accent glow anchored in the upper-right quadrant.
    dist = np.sqrt((xn - 0.84) ** 2 * 1.15 + (yn - 0.22) ** 2)
    glow = np.exp(-dist * dist * 5.2)[:, :, None] * 0.24
    arr += np.array(accent, dtype=np.float32)[None, None, :] * glow

    # Subtle bottom vignette for crisp foreground contrast.
    vig = np.clip((yn - 0.65) / 0.35, 0.0, 1.0)[:, :, None] * 0.18
    arr *= 1.0 - vig
    return np.clip(arr, 0, 255).astype(np.uint8)


def _draw_ambient_layer(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    theme: ThemePalette,
    accent: tuple[int, int, int],
    t_norm: float,
    scene_index: int,
) -> None:
    """Draw subtle editorial grid and drifting geometric orbs."""
    grid_step = max(56, w // 18)
    for x in range(0, w, grid_step):
        draw.line([(x, 0), (x, h)], fill=theme.grid, width=1)
    for y in range(0, h, grid_step):
        draw.line([(0, y), (w, y)], fill=theme.grid, width=1)

    phase = t_norm * 2.0 * math.pi + scene_index * 1.1
    orb1_x = int(w * (0.86 + 0.025 * math.sin(phase)))
    orb1_y = int(h * (0.24 + 0.03 * math.cos(phase)))
    r1 = int(h * 0.24)
    draw.ellipse([orb1_x - r1, orb1_y - r1, orb1_x + r1, orb1_y + r1], fill=(*accent, 22))
    draw.ellipse(
        [orb1_x - r1, orb1_y - r1, orb1_x + r1, orb1_y + r1],
        outline=(*accent, 52),
        width=2,
    )

    orb2_x = int(w * (0.12 + 0.02 * math.cos(phase * 0.7)))
    orb2_y = int(h * (0.78 + 0.025 * math.sin(phase * 0.8)))
    r2 = int(h * 0.13)
    draw.ellipse([orb2_x - r2, orb2_y - r2, orb2_x + r2, orb2_y + r2], fill=(*accent, 16))
    draw.ellipse(
        [orb2_x - r2, orb2_y - r2, orb2_x + r2, orb2_y + r2],
        outline=(*accent, 38),
        width=2,
    )


def _draw_chrome(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    project: ProjectSpec,
    scene: SceneSpec,
    scene_idx: int,
    total_scenes: int,
    theme: ThemePalette,
    accent: tuple[int, int, int],
    global_progress: float,
) -> None:
    """Draw top progress rail, brand chip, and scene counter badge."""
    pad_x = int(w * 0.055)
    top_y = int(h * 0.055)

    # Top progress rail spanning full width.
    rail_h = max(5, h // 128)
    draw.rectangle([0, 0, w, rail_h], fill=(255, 255, 255, 26))
    draw.rectangle([0, 0, max(12, int(w * global_progress)), rail_h], fill=theme.highlight)

    # Scene role pill.
    badge_font = _get_font("mono", max(14, int(h * 0.022)))
    role_label = f"{scene_idx + 1:02d}/{total_scenes:02d} · {scene.role.upper()}"
    bb = draw.textbbox((0, 0), role_label, font=badge_font)
    bw = bb[2] - bb[0]
    bh = bb[3] - bb[1]
    draw.rounded_rectangle(
        [pad_x, top_y, pad_x + bw + 30, top_y + bh + 18],
        radius=999,
        fill=(*accent, 238),
    )
    draw.text((pad_x + 15, top_y + 8), role_label, font=badge_font, fill=theme.chip_text)

    # Right brand pill.
    brand_font = _get_font("bold", max(14, int(h * 0.021)))
    brand_label = project.brand_name[:28]
    brb = draw.textbbox((0, 0), brand_label, font=brand_font)
    brw = brb[2] - brb[0]
    draw.rounded_rectangle(
        [w - pad_x - brw - 30, top_y, w - pad_x, top_y + bh + 18],
        radius=999,
        fill=(15, 23, 42, 195),
        outline=theme.card_border,
        width=2,
    )
    draw.text((w - pad_x - brw - 15, top_y + 8), brand_label, font=brand_font, fill=theme.text_muted)


def _draw_headline(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    headline: str,
    theme: ThemePalette,
    accent: tuple[int, int, int],
    anim_t: float,
    kinetic: bool,
    *,
    y_ratio: float = 0.165,
    font_scale: float = 0.068,
    max_width_ratio: float = 0.86,
    max_lines: int = 2,
) -> int:
    pad_x = int(w * 0.055)
    ease = _ease_out_cubic(anim_t / 0.24) if kinetic else 1.0
    slide_y = int((1.0 - ease) * h * 0.04)
    y = int(h * y_ratio) + slide_y

    # Animated accent wipe bar above headline.
    bar_w = int(w * 0.075 * ease)
    bar_h = max(6, int(h * 0.01))
    draw.rounded_rectangle([pad_x, y - bar_h - 14, pad_x + max(12, bar_w), y - 14], radius=4, fill=theme.highlight)

    font = _get_font("black", max(28, int(h * font_scale)))
    lines = _wrap_text(draw, headline, font, max_width=int(w * max_width_ratio), max_lines=max_lines)
    alpha = int(255 * (0.25 + 0.75 * ease)) if kinetic else 255
    text_col = (*theme.text_primary[:3], alpha)
    shadow_col = (2, 6, 23, int(alpha * 0.65))
    line_step = int(h * font_scale * 1.18)

    for line in lines:
        draw.text((pad_x + 3, y + 3), line, font=font, fill=shadow_col)
        draw.text((pad_x, y), line, font=font, fill=text_col)
        y += line_step
    return y


def _render_title_card(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    scene: SceneSpec,
    theme: ThemePalette,
    accent: tuple[int, int, int],
    t_norm: float,
    kinetic: bool,
) -> None:
    y = _draw_headline(
        draw,
        w,
        h,
        scene.headline,
        theme,
        accent,
        t_norm,
        kinetic,
        y_ratio=0.25,
        font_scale=0.088,
        max_width_ratio=0.80,
        max_lines=3,
    )
    pad_x = int(w * 0.055)
    sub_ease = _ease_out_cubic((t_norm - 0.10) / 0.22) if kinetic else 1.0
    sub_font = _get_font("regular", max(18, int(h * 0.033)))
    sub_copy = scene.bullet_points[0] if scene.bullet_points else "Guía práctica paso a paso · Open Source"
    sub_lines = _wrap_text(draw, sub_copy, sub_font, max_width=int(w * 0.72), max_lines=2)
    alpha = int(255 * (0.25 + 0.75 * sub_ease))
    y += int(h * 0.025)
    for line in sub_lines:
        draw.text((pad_x, y), line, font=sub_font, fill=(*theme.text_muted[:3], alpha))
        y += int(h * 0.048)

    # Animated geometric emblem on the right edge.
    if w >= 900:
        cx, cy = int(w * 0.86), int(h * 0.56)
        outer = int(h * 0.115)
        draw.ellipse([cx - outer, cy - outer, cx + outer, cy + outer], outline=(*accent, 190), width=4)
        inner = int(outer * (0.58 + 0.08 * math.sin(t_norm * 2.0 * math.pi)))
        draw.ellipse([cx - inner, cy - inner, cx + inner, cy + inner], fill=(*theme.highlight[:3], 220))


def _render_bullets(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    scene: SceneSpec,
    theme: ThemePalette,
    accent: tuple[int, int, int],
    t_norm: float,
    kinetic: bool,
    bottom_limit_y: int,
) -> None:
    y = _draw_headline(draw, w, h, scene.headline, theme, accent, t_norm, kinetic, y_ratio=0.17, font_scale=0.062)
    pad_x = int(w * 0.055)
    items = scene.bullet_points[:4] if scene.bullet_points else [scene.narration[:110]]
    available_h = max(120, bottom_limit_y - (y + int(h * 0.035)))
    slot_h = min(int(h * 0.125), available_h // max(1, len(items)))
    card_h = max(48, slot_h - int(h * 0.018))
    bullet_font = _get_font("bold", max(17, int(h * 0.031)))
    idx_font = _get_font("mono", max(16, int(h * 0.028)))

    card_w = w - 2 * pad_x
    start_y = y + int(h * 0.03)
    for i, item in enumerate(items):
        if kinetic:
            reveal_start = 0.04 + i * 0.09
            ease = _ease_out_cubic((t_norm - reveal_start) / 0.16)
        else:
            ease = 1.0
        if ease <= 0.02:
            continue
        x_shift = int((1.0 - ease) * w * 0.045)
        cy = start_y + i * slot_h
        is_active = kinetic and (i == min(len(items) - 1, int(t_norm * len(items) * 1.15)))
        border = (*theme.highlight[:3], int(230 * ease)) if is_active else (*theme.card_border[:3], int(95 * ease))
        bg_alpha = int(224 * ease)

        draw.rounded_rectangle(
            [pad_x + x_shift, cy, pad_x + card_w + x_shift, cy + card_h],
            radius=16,
            fill=(*theme.card[:3], bg_alpha),
            outline=border,
            width=3 if is_active else 2,
        )
        # Index chip.
        chip_w = max(44, int(card_h * 0.76))
        chip_pad = max(8, (card_h - chip_w) // 2)
        chip_col = theme.highlight if is_active else (*accent, int(235 * ease))
        draw.rounded_rectangle(
            [pad_x + x_shift + chip_pad, cy + chip_pad, pad_x + x_shift + chip_pad + chip_w, cy + card_h - chip_pad],
            radius=10,
            fill=chip_col,
        )
        draw.text(
            (pad_x + x_shift + chip_pad + chip_w // 4, cy + card_h // 2 - int(h * 0.017)),
            f"{i + 1}",
            font=idx_font,
            fill=(*theme.chip_text[:3], int(255 * ease)),
        )
        text_x = pad_x + x_shift + chip_pad * 2 + chip_w + 8
        lines = _wrap_text(draw, item, bullet_font, max_width=card_w - (text_x - pad_x) - 24, max_lines=2)
        ty = cy + max(10, (card_h - len(lines) * int(h * 0.036)) // 2)
        for line in lines:
            draw.text((text_x, ty), line, font=bullet_font, fill=(*theme.text_primary[:3], int(255 * ease)))
            ty += int(h * 0.036)


DEFAULT_DATA_POINTS = [
    DataPoint(label="Base", value=32, highlight=False),
    DataPoint(label="Iter 1", value=54, highlight=False),
    DataPoint(label="Iter 2", value=76, highlight=False),
    DataPoint(label="Iter 3", value=93, highlight=True),
]


def _fallback_datapoints(scene: SceneSpec) -> list[DataPoint]:
    if scene.data_points:
        return scene.data_points[:6]
    return list(DEFAULT_DATA_POINTS)


def _render_bar_chart(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    scene: SceneSpec,
    theme: ThemePalette,
    accent: tuple[int, int, int],
    t_norm: float,
    kinetic: bool,
    bottom_limit_y: int,
) -> None:
    y = _draw_headline(draw, w, h, scene.headline, theme, accent, t_norm, kinetic, y_ratio=0.16, font_scale=0.058)
    pad_x = int(w * 0.055)
    chart_top = y + int(h * 0.03)
    chart_bottom = bottom_limit_y
    chart_left = pad_x
    chart_right = w - pad_x
    draw.rounded_rectangle(
        [chart_left, chart_top, chart_right, chart_bottom],
        radius=20,
        fill=theme.card,
        outline=theme.card_border,
        width=2,
    )

    points = _fallback_datapoints(scene)
    max_val = max(1.0, max(abs(p.value) for p in points))
    inner_l = chart_left + int(w * 0.045)
    inner_r = chart_right - int(w * 0.045)
    inner_t = chart_top + int(h * 0.075)
    inner_b = chart_bottom - int(h * 0.09)
    chart_h = max(80, inner_b - inner_t)

    # Grid lines.
    grid_font = _get_font("mono", max(12, int(h * 0.018)))
    for step in range(4):
        gy = inner_b - int(chart_h * step / 3.0)
        draw.line([(inner_l, gy), (inner_r, gy)], fill=(255, 255, 255, 26), width=1)
        val_txt = f"{int(round(max_val * step / 3.0))}"
        draw.text((chart_left + 12, gy - 10), val_txt, font=grid_font, fill=theme.text_muted)

    count = len(points)
    slot_w = (inner_r - inner_l) / max(1, count)
    bar_w = int(slot_w * 0.58)
    label_font = _get_font("bold", max(14, int(h * 0.023)))
    val_font = _get_font("black", max(16, int(h * 0.028)))

    for i, dp in enumerate(points):
        grow = _ease_out_cubic((t_norm - i * 0.04) / 0.26)
        frac = max(0.04, (abs(dp.value) / max_val) * grow)
        bh = int(chart_h * frac)
        bx = int(inner_l + i * slot_w + (slot_w - bar_w) / 2.0)
        by_top = inner_b - bh
        fill = theme.highlight if dp.highlight else (*accent, 235)
        draw.rounded_rectangle([bx, by_top, bx + bar_w, inner_b], radius=10, fill=fill)

        shown_val = dp.value * grow
        v_text = f"{shown_val:.0f}" if abs(dp.value) >= 10 else f"{shown_val:.1f}"
        vb = draw.textbbox((0, 0), v_text, font=val_font)
        vx = bx + (bar_w - (vb[2] - vb[0])) // 2
        draw.text((vx, max(chart_top + 8, by_top - int(h * 0.042))), v_text, font=val_font, fill=theme.text_primary)

        lbl = dp.label[:12]
        lb = draw.textbbox((0, 0), lbl, font=label_font)
        lx = bx + (bar_w - (lb[2] - lb[0])) // 2
        draw.text((lx, inner_b + 12), lbl, font=label_font, fill=theme.text_muted)


def _render_line_chart(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    scene: SceneSpec,
    theme: ThemePalette,
    accent: tuple[int, int, int],
    t_norm: float,
    kinetic: bool,
    bottom_limit_y: int,
) -> None:
    y = _draw_headline(draw, w, h, scene.headline, theme, accent, t_norm, kinetic, y_ratio=0.16, font_scale=0.058)
    pad_x = int(w * 0.055)
    chart_top = y + int(h * 0.03)
    chart_bottom = bottom_limit_y
    draw.rounded_rectangle(
        [pad_x, chart_top, w - pad_x, chart_bottom],
        radius=20,
        fill=theme.card,
        outline=theme.card_border,
        width=2,
    )
    points = _fallback_datapoints(scene)
    if len(points) < 2:
        points = list(DEFAULT_DATA_POINTS)

    vals = [p.value for p in points]
    min_v = min(0.0, min(vals))
    max_v = max(min_v + 1.0, max(vals))

    inner_l = pad_x + int(w * 0.06)
    inner_r = w - pad_x - int(w * 0.06)
    inner_t = chart_top + int(h * 0.085)
    inner_b = chart_bottom - int(h * 0.09)
    ch = max(80, inner_b - inner_t)
    cw = max(120, inner_r - inner_l)

    for step in range(4):
        gy = inner_b - int(ch * step / 3.0)
        draw.line([(inner_l, gy), (inner_r, gy)], fill=(255, 255, 255, 26), width=1)

    coords: list[tuple[float, float]] = []
    for i, dp in enumerate(points):
        px = inner_l + cw * (i / max(1, len(points) - 1))
        py = inner_b - ch * ((dp.value - min_v) / (max_v - min_v))
        coords.append((px, py))

    progress = _ease_out_cubic(t_norm / 0.65)
    seg_float = progress * (len(coords) - 1)
    visible: list[tuple[float, float]] = [coords[0]]
    for i in range(len(coords) - 1):
        if seg_float >= i + 1:
            visible.append(coords[i + 1])
        elif seg_float > i:
            frac = seg_float - i
            vx = coords[i][0] + (coords[i + 1][0] - coords[i][0]) * frac
            vy = coords[i][1] + (coords[i + 1][1] - coords[i][1]) * frac
            visible.append((vx, vy))
            break

    if len(visible) >= 2:
        poly = [*visible, (visible[-1][0], float(inner_b)), (visible[0][0], float(inner_b))]
        draw.polygon(poly, fill=(*accent, 48))
        draw.line(visible, fill=(*accent, 255), width=max(4, h // 130))

    label_font = _get_font("bold", max(14, int(h * 0.022)))
    val_font = _get_font("black", max(15, int(h * 0.025)))
    for i, ((px, py), dp) in enumerate(zip(coords, points, strict=True)):
        if i <= seg_float + 0.05:
            r = 10 if dp.highlight else 7
            color = theme.highlight if dp.highlight else (*accent, 255)
            draw.ellipse([px - r - 4, py - r - 4, px + r + 4, py + r + 4], fill=(*color[:3], 64))
            draw.ellipse([px - r, py - r, px + r, py + r], fill=color, outline=(15, 23, 42, 255), width=2)
            draw.text((px - 18, py - int(h * 0.045)), f"{dp.value:.0f}", font=val_font, fill=theme.text_primary)
        lbl = dp.label[:12]
        lb = draw.textbbox((0, 0), lbl, font=label_font)
        draw.text((px - (lb[2] - lb[0]) // 2, inner_b + 12), lbl, font=label_font, fill=theme.text_muted)


def _split_vs_pair(text: str) -> tuple[str, str] | None:
    """Split an 'X vs Y' bullet in O(n) without regex backtracking."""
    tokens = text.split()
    for idx in range(1, len(tokens) - 1):
        if tokens[idx].lower() in {"vs", "vs."}:
            lhs = " ".join(tokens[:idx]).strip()
            rhs = " ".join(tokens[idx + 1 :]).strip()
            if lhs and rhs:
                return (lhs, rhs)
    return None


def _render_comparison(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    scene: SceneSpec,
    theme: ThemePalette,
    accent: tuple[int, int, int],
    t_norm: float,
    kinetic: bool,
    bottom_limit_y: int,
) -> None:
    y = _draw_headline(draw, w, h, scene.headline, theme, accent, t_norm, kinetic, y_ratio=0.16, font_scale=0.058)
    pad_x = int(w * 0.055)
    gap = int(w * 0.03)
    card_w = (w - 2 * pad_x - gap) // 2
    card_top = y + int(h * 0.035)
    card_bottom = bottom_limit_y
    bullets = scene.bullet_points if scene.bullet_points else [
        "Proceso manual lento vs Pipeline automatizado y medible",
    ]
    left_items: list[str] = []
    right_items: list[str] = []
    parsed_pairs = [_split_vs_pair(b) for b in bullets]
    if any(pair is not None for pair in parsed_pairs):
        for bullet, pair in zip(bullets, parsed_pairs, strict=True):
            if pair is not None:
                lhs, rhs = pair
                left_items.append(lhs[0].upper() + lhs[1:])
                right_items.append(rhs[0].upper() + rhs[1:])
            else:
                right_items.append(bullet.strip())
    else:
        mid = max(1, len(bullets) // 2)
        left_items = bullets[:mid]
        right_items = bullets[mid:]

    header_font = _get_font("black", max(18, int(h * 0.032)))
    body_font = _get_font("regular", max(16, int(h * 0.029)))

    for side_idx, (title, items, col) in enumerate(
        [("ANTES", left_items, (248, 113, 113, 255)), ("AHORA", right_items, theme.highlight)]
    ):
        ease = _ease_out_cubic((t_norm - side_idx * 0.08) / 0.20) if kinetic else 1.0
        alpha = int(255 * max(0.0, ease))
        x0 = pad_x + side_idx * (card_w + gap)
        y_off = int((1.0 - ease) * h * 0.03)
        draw.rounded_rectangle(
            [x0, card_top + y_off, x0 + card_w, card_bottom + y_off],
            radius=20,
            fill=(*theme.card[:3], int(228 * ease)),
            outline=(*col[:3], int(185 * ease)),
            width=3,
        )
        draw.rounded_rectangle(
            [x0 + 24, card_top + y_off + 24, x0 + 180, card_top + y_off + 64],
            radius=999,
            fill=(*col[:3], int(235 * ease)),
        )
        draw.text((x0 + 46, card_top + y_off + 31), title, font=header_font, fill=(15, 23, 42, alpha))

        ty = card_top + y_off + 96
        for item in items[:4]:
            for line in _wrap_text(draw, f"• {item}", body_font, max_width=card_w - 54, max_lines=2):
                draw.text((x0 + 26, ty), line, font=body_font, fill=(*theme.text_primary[:3], alpha))
                ty += int(h * 0.043)
            ty += int(h * 0.022)


def _render_quote(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    scene: SceneSpec,
    theme: ThemePalette,
    accent: tuple[int, int, int],
    t_norm: float,
    kinetic: bool,
    bottom_limit_y: int,
) -> None:
    pad_x = int(w * 0.075)
    box_top = int(h * 0.22)
    draw.rounded_rectangle(
        [pad_x, box_top, w - pad_x, bottom_limit_y],
        radius=24,
        fill=theme.card,
        outline=(*theme.highlight[:3], 170),
        width=3,
    )
    q_mark_font = _get_font("black", max(64, int(h * 0.16)))
    draw.text((pad_x + 36, box_top + 6), "“", font=q_mark_font, fill=theme.highlight)

    quote_font = _get_font("bold", max(24, int(h * 0.052)))
    text = scene.bullet_points[0] if scene.bullet_points else scene.headline
    lines = _wrap_text(draw, text, quote_font, max_width=w - 2 * pad_x - 110, max_lines=4)
    y = box_top + int(h * 0.13)
    ease = _ease_out_cubic(t_norm / 0.35) if kinetic else 1.0
    for line in lines:
        draw.text((pad_x + 56, y), line, font=quote_font, fill=(*theme.text_primary[:3], int(255 * max(0.3, ease))))
        y += int(h * 0.068)

    attr_font = _get_font("mono", max(14, int(h * 0.022)))
    attr_copy = scene.bullet_points[1][:58] if len(scene.bullet_points) > 1 else scene.headline[:58]
    draw.text((pad_x + 56, bottom_limit_y - 46), f"— {attr_copy}", font=attr_font, fill=accent)


def _render_timeline(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    scene: SceneSpec,
    theme: ThemePalette,
    accent: tuple[int, int, int],
    t_norm: float,
    kinetic: bool,
    bottom_limit_y: int,
) -> None:
    y = _draw_headline(draw, w, h, scene.headline, theme, accent, t_norm, kinetic, y_ratio=0.17, font_scale=0.058)
    edge_margin = max(36, int(w * 0.04))
    steps = scene.bullet_points[:4] if scene.bullet_points else ["Idea", "Guion", "Render", "Publicar"]
    count = max(2, len(steps))
    card_w = min(290, max(190, int((w - 2 * edge_margin - 28 * (count - 1)) / count)))
    card_h = 92
    pad_x = max(int(w * 0.12), edge_margin + card_w // 2)
    rail_y = int((y + bottom_limit_y) * 0.48)

    draw.line([(pad_x, rail_y), (w - pad_x, rail_y)], fill=(255, 255, 255, 48), width=6)
    prog_x = int(pad_x + (w - 2 * pad_x) * _ease_out_cubic(t_norm / 0.60))
    draw.line([(pad_x, rail_y), (prog_x, rail_y)], fill=theme.highlight, width=6)

    label_font = _get_font("bold", max(15, int(h * 0.025)))
    idx_font = _get_font("black", max(16, int(h * 0.026)))

    for i, step in enumerate(steps):
        sx = int(pad_x + (w - 2 * pad_x) * (i / (count - 1)))
        active = sx <= prog_x + 4
        r = 22
        draw.ellipse(
            [sx - r, rail_y - r, sx + r, rail_y + r],
            fill=theme.highlight if active else theme.card,
            outline=(*accent, 255) if not active else theme.highlight,
            width=3,
        )
        nb = draw.textbbox((0, 0), f"{i + 1}", font=idx_font)
        draw.text(
            (sx - (nb[2] - nb[0]) // 2, rail_y - (nb[3] - nb[1]) // 2 - 2),
            f"{i + 1}",
            font=idx_font,
            fill=theme.chip_text if active else theme.text_primary,
        )
        top_y = rail_y + 42 if i % 2 == 0 else rail_y - (card_h + 42)
        card_left = max(edge_margin, min(w - edge_margin - card_w, sx - card_w // 2))
        card_right = card_left + card_w
        card_cx = (card_left + card_right) // 2
        draw.rounded_rectangle(
            [card_left, top_y, card_right, top_y + card_h],
            radius=12,
            fill=theme.card,
            outline=theme.highlight if active else theme.card_border,
            width=2,
        )
        lines = _wrap_text(draw, step, label_font, max_width=card_w - 28, max_lines=2)
        line_h = int(h * 0.032)
        ty = top_y + max(12, (card_h - len(lines) * line_h) // 2)
        for ln in lines:
            lb = draw.textbbox((0, 0), ln, font=label_font)
            draw.text((card_cx - (lb[2] - lb[0]) // 2, ty), ln, font=label_font, fill=theme.text_primary)
            ty += line_h


def _render_outro_cta(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    scene: SceneSpec,
    theme: ThemePalette,
    accent: tuple[int, int, int],
    t_norm: float,
    kinetic: bool,
) -> None:
    y = _draw_headline(
        draw,
        w,
        h,
        scene.headline,
        theme,
        accent,
        t_norm,
        kinetic,
        y_ratio=0.25,
        font_scale=0.072,
        max_width_ratio=0.84,
    )
    pad_x = int(w * 0.055)
    pulse = 1.0 + 0.022 * math.sin(t_norm * 4.0 * math.pi)
    btn_font = _get_font("black", max(18, int(h * 0.029)))
    cta_label = "SUSCRÍBETE · PRÓXIMO VÍDEO" if w >= 1000 else "SUSCRÍBETE"
    tb = draw.textbbox((0, 0), cta_label, font=btn_font)
    btn_w = int(((tb[2] - tb[0]) + 72) * pulse)
    btn_h = max(56, int(h * 0.095))
    by = y + int(h * 0.06)
    draw.rounded_rectangle([pad_x, by, pad_x + btn_w, by + btn_h], radius=999, fill=theme.highlight)
    draw.text(
        (pad_x + (btn_w - (tb[2] - tb[0])) // 2, by + (btn_h - (tb[3] - tb[1])) // 2 - 2),
        cta_label,
        font=btn_font,
        fill=theme.chip_text,
    )

    info_font = _get_font("regular", max(18, int(h * 0.03)))
    sub_y = by + btn_h + int(h * 0.04)
    cta_sub = scene.bullet_points[0] if scene.bullet_points else "Código abierto · Linux headless · 0 APIs obligatorias"
    for line in _wrap_text(draw, cta_sub, info_font, max_width=int(w * 0.78), max_lines=2):
        draw.text((pad_x, sub_y), line, font=info_font, fill=theme.text_muted)
        sub_y += int(h * 0.045)


def _apply_camera_motion(frame: Image.Image, t_norm: float, scene_index: int) -> Image.Image:
    """Apply subtle Ken Burns zoom/pan without softening typography."""
    w, h = frame.size
    zoom = 1.0 + 0.045 * t_norm if scene_index % 2 == 0 else 1.045 - 0.045 * t_norm
    crop_w = int(round(w / zoom))
    crop_h = int(round(h / zoom))
    max_dx = max(0, w - crop_w)
    max_dy = max(0, h - crop_h)
    dx = int(round(max_dx * (0.2 + 0.6 * t_norm))) if scene_index % 2 == 0 else int(round(max_dx * (0.8 - 0.6 * t_norm)))
    dy = int(round(max_dy * 0.45))
    cropped = frame.crop((dx, dy, dx + crop_w, dy + crop_h))
    return cropped.resize((w, h), resample=Image.Resampling.BILINEAR)


def _render_scene_clip(
    project: ProjectSpec,
    scene: SceneSpec,
    scene_idx: int,
    total_scenes: int,
    duration_s: float,
    out_mp4: Path,
    theme: ThemePalette,
) -> SceneAsset:
    w, h, fps = project.width, project.height, project.fps
    strategy = project.strategy
    n_frames = max(fps, int(round(duration_s * fps)))
    accent = _hex_rgb(scene.accent_color)
    base_rgb = _build_base_gradient(w, h, theme, accent)

    # Reserve bottom subtitle safe area when subtitles will be burned in.
    bottom_limit_y = int(h * (0.79 if strategy.burn_subtitles else 0.89))

    ffmpeg = require_binary("ffmpeg")
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{w}x{h}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    is_chart = scene.visual_type in (SceneVisualType.BAR_CHART, SceneVisualType.LINE_CHART)
    rendered_chart = False

    try:
        for f_idx in range(n_frames):
            t_norm = f_idx / max(1, n_frames - 1)
            global_progress = (scene_idx + t_norm) / max(1, total_scenes)

            canvas = Image.fromarray(base_rgb, mode="RGB").convert("RGBA")
            overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay, "RGBA")

            _draw_ambient_layer(draw, w, h, theme, accent, t_norm, scene_idx)
            _draw_chrome(draw, w, h, project, scene, scene_idx, total_scenes, theme, accent, global_progress)

            if scene.visual_type == SceneVisualType.TITLE_CARD:
                _render_title_card(draw, w, h, scene, theme, accent, t_norm, strategy.include_kinetic_typography)
            elif scene.visual_type == SceneVisualType.BAR_CHART and strategy.include_charts:
                _render_bar_chart(draw, w, h, scene, theme, accent, t_norm, strategy.include_kinetic_typography, bottom_limit_y)
                rendered_chart = True
            elif scene.visual_type == SceneVisualType.LINE_CHART and strategy.include_charts:
                _render_line_chart(draw, w, h, scene, theme, accent, t_norm, strategy.include_kinetic_typography, bottom_limit_y)
                rendered_chart = True
            elif scene.visual_type == SceneVisualType.COMPARISON:
                _render_comparison(draw, w, h, scene, theme, accent, t_norm, strategy.include_kinetic_typography, bottom_limit_y)
            elif scene.visual_type == SceneVisualType.QUOTE:
                _render_quote(draw, w, h, scene, theme, accent, t_norm, strategy.include_kinetic_typography, bottom_limit_y)
            elif scene.visual_type == SceneVisualType.TIMELINE:
                _render_timeline(draw, w, h, scene, theme, accent, t_norm, strategy.include_kinetic_typography, bottom_limit_y)
            elif scene.visual_type == SceneVisualType.OUTRO_CTA:
                _render_outro_cta(draw, w, h, scene, theme, accent, t_norm, strategy.include_kinetic_typography)
            else:
                _render_bullets(draw, w, h, scene, theme, accent, t_norm, strategy.include_kinetic_typography, bottom_limit_y)

            composed = Image.alpha_composite(canvas, overlay).convert("RGB")
            if strategy.camera_motion:
                composed = _apply_camera_motion(composed, t_norm, scene_idx)

            proc.stdin.write(composed.tobytes())
    finally:
        proc.stdin.close()

    stderr_bytes = b""
    if proc.stderr is not None:
        stderr_bytes = proc.stderr.read()
        proc.stderr.close()
    ret = proc.wait()
    if ret != 0:
        raise MediaToolError(f"Failed rendering scene {scene.scene_id}: {stderr_bytes.decode('utf-8', 'replace')[-800:]}")

    probe = probe_media(out_mp4)
    return SceneAsset(
        scene_id=scene.scene_id,
        clip_path=str(out_mp4),
        duration_s=round(max(probe.duration_s, duration_s), 3),
        width=probe.width or w,
        height=probe.height or h,
        fps=probe.fps or fps,
        visual_type=scene.visual_type,
        engine_used="pillow-numpy-ffmpeg",
        camera_motion_applied=strategy.camera_motion,
        has_chart=rendered_chart or (is_chart and strategy.include_charts),
        has_kinetic_text=strategy.include_kinetic_typography,
    )


def run_animation_stage(
    project: ProjectSpec,
    script: VideoScript,
    work_dir: Path,
    voiceover: VoiceoverTrack | None = None,
) -> AnimationPlan:
    """Render all script scenes into H.264 16:9 clips and optional external scaffolds."""
    anim_dir = work_dir / "animation"
    anim_dir.mkdir(parents=True, exist_ok=True)
    theme = THEMES.get(project.strategy.visual_style, THEMES[VisualStyle.VOX_EXPLAINER])

    assets: list[SceneAsset] = []
    total_scenes = len(script.scenes)
    for idx, scene in enumerate(script.scenes):
        if voiceover and scene.scene_id in voiceover.scene_timings:
            t_start, t_end = voiceover.scene_timings[scene.scene_id]
            dur = max(2.0, round(t_end - t_start, 3))
        else:
            dur = max(2.0, float(scene.estimated_duration_s))

        # Pad slightly for overlapping xfade transitions so total final duration matches voiceover cleanly.
        if (
            idx < total_scenes - 1
            and project.strategy.transition_type.value != "cut"
            and project.strategy.transition_duration_s > 0.0
        ):
            dur = round(dur + project.strategy.transition_duration_s, 3)

        out_mp4 = anim_dir / f"{idx + 1:02d}_{scene.scene_id}.mp4"
        asset = _render_scene_clip(project, scene, idx, total_scenes, dur, out_mp4, theme)
        assets.append(asset)

    scaffolds: dict[str, str] = {}
    if project.strategy.export_external_scaffolds:
        scaffolds = export_external_scaffolds(project, script, work_dir)

    adapters: list[ToolAdapterRecord] = [
        make_adapter(
            "pillow_numpy",
            "Pillow + NumPy Motion Graphics",
            PipelineStageName.ANIMATION,
            mode="core",
            available=True,
            used=True,
            notes=f"Rendered {len(assets)} animated scenes ({project.strategy.visual_style.value})",
        ),
        make_adapter(
            "manim",
            "Manim Community",
            PipelineStageName.ANIMATION,
            mode="adapter",
            available=bool(find_binary("manim")),
            used="manim" in scaffolds,
            notes="Exported runnable manim_scene.py scaffold" if "manim" in scaffolds else "Not installed",
        ),
        make_adapter(
            "remotion",
            "Remotion (React Video)",
            PipelineStageName.ANIMATION,
            mode="adapter",
            available=bool(find_binary("remotion")),
            used="remotion" in scaffolds,
            notes="Exported Remotion React scaffold" if "remotion" in scaffolds else "Optional adapter",
        ),
        make_adapter(
            "hyperframes",
            "HyperFrames",
            PipelineStageName.ANIMATION,
            mode="adapter",
            available=bool(find_binary("hyperframes")),
            used="hyperframes" in scaffolds,
            notes="Exported HyperFrames scaffold" if "hyperframes" in scaffolds else "Optional adapter",
        ),
        make_adapter(
            "explainer_video",
            "Explainer Video Blueprint Exporter",
            PipelineStageName.ANIMATION,
            mode="adapter",
            available=True,
            used="explainer_video" in scaffolds,
            notes="Declarative scene JSON exported" if "explainer_video" in scaffolds else "Disabled in strategy",
        ),
    ]

    total_dur = round(sum(a.duration_s for a in assets), 3)
    return AnimationPlan(
        scene_assets=assets,
        total_duration_s=total_dur,
        width=project.width,
        height=project.height,
        fps=project.fps,
        style=project.strategy.visual_style,
        engine_used="pillow-numpy-ffmpeg",
        external_scaffolds=scaffolds,
        adapters=adapters,
    )
