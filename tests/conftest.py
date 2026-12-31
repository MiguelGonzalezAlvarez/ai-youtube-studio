"""Shared pytest fixtures and media inspection helpers."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ai_youtube_studio.schemas import (  # noqa: E402
    ProjectSpec,
    StrategyProfile,
    TransitionType,
    VisualStyle,
)


def ffprobe_json(media_path: Path) -> dict[str, Any]:
    """Return parsed ffprobe JSON metadata for streams and container format."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(media_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"ffprobe failed on {media_path}: {proc.stderr}"
    data = json.loads(proc.stdout)
    assert isinstance(data, dict)
    return data


def mean_volume_db(media_path: Path) -> float | None:
    """Measure mean audio volume in dB via FFmpeg volumedetect filter."""
    cmd = [
        "ffmpeg",
        "-nostats",
        "-hide_banner",
        "-i",
        str(media_path),
        "-af",
        "volumedetect",
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    for line in proc.stderr.splitlines():
        if "mean_volume:" in line:
            val_str = line.split("mean_volume:", 1)[1].strip().split()[0]
            if val_str == "-inf":
                return -120.0
            return float(val_str)
    return None


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture
def fast_project(tmp_path: Path) -> ProjectSpec:
    """Fast, low-res 16:9 project suitable for quick unit/integration tests."""
    return ProjectSpec(
        project_id="qa_fast",
        topic="Automatizar YouTube con Python y FFmpeg",
        language="es",
        target_duration_s=20,
        width=640,
        height=360,
        fps=12,
        output_dir=str(tmp_path / "run_fast"),
        strategy=StrategyProfile(
            iteration_label="qa-fast",
            target_scenes=4,
            include_charts=True,
            include_kinetic_typography=True,
            transition_type=TransitionType.CROSSFADE,
            transition_duration_s=0.3,
            camera_motion=True,
            enable_silence_trim=True,
            silence_threshold_db=-35.0,
            min_silence_duration_s=0.35,
            enable_music_ducking=True,
            music_volume_db=-18.0,
            ducking_ratio=6.0,
            burn_subtitles=True,
            target_lufs=-16.0,
            enable_shorts=True,
            max_shorts=1,
            export_external_scaffolds=True,
            hook_style="question_stat",
            music_mood="lofi_pulse",
            visual_style=VisualStyle.VOX_EXPLAINER,
        ),
    )
