"""Tests for Idea, Script, Repurpose (Popost-inspired), and Breakdown (Rea Video-inspired)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from ai_youtube_studio.schemas import (
    ProjectSpec,
    SceneVisualType,
    StrategyProfile,
    VisualStyle,
)
from ai_youtube_studio.stages.idea import run_idea_stage
from ai_youtube_studio.stages.repurpose import breakdown_video, repurpose_post_to_idea
from ai_youtube_studio.stages.script import run_script_stage


@pytest.mark.parametrize("hook_style", ["statement", "question_stat", "contrarian_data"])
@pytest.mark.parametrize("language", ["es", "en"])
def test_idea_stage_generates_valid_brief(
    tmp_path: Path, hook_style: str, language: str
) -> None:
    project = ProjectSpec(
        project_id="idea_test",
        topic="Open-source YouTube automation",
        language=language,
        output_dir=str(tmp_path),
        strategy=StrategyProfile(hook_style=hook_style),  # type: ignore[arg-type]
    )
    brief = run_idea_stage(project)
    assert brief.repurposed_from_post is False
    assert len(brief.key_takeaways) >= 2
    assert len(brief.tags) >= 3
    if hook_style == "question_stat":
        assert "?" in brief.hook_line or any(ch.isdigit() for ch in brief.hook_line)
    if hook_style == "contrarian_data":
        assert any(ch.isdigit() for ch in brief.hook_line)


def test_idea_stage_uses_source_post_when_provided(tmp_path: Path) -> None:
    post = (
        "5 repos open-source para crear un estudio de YouTube con IA:\n"
        "- FFmpeg para montaje, ducking y subtítulos.\n"
        "- Manim para gráficos matemáticos.\n"
        "- Voicebox para narración local."
    )
    project = ProjectSpec(
        project_id="idea_repurpose",
        topic="Estudio de YouTube IA",
        language="es",
        output_dir=str(tmp_path),
        source_post=post,
    )
    brief = run_idea_stage(project)
    assert brief.repurposed_from_post is True
    assert brief.estimated_viral_score >= 80.0
    assert len(brief.key_takeaways) >= 2


def test_script_stage_respects_strategy_upgrades(tmp_path: Path) -> None:
    mvp_project = ProjectSpec(
        project_id="script_mvp",
        topic="Automatizar vídeos",
        output_dir=str(tmp_path),
        strategy=StrategyProfile(
            target_scenes=4,
            include_charts=False,
            include_kinetic_typography=False,
            visual_style=VisualStyle.DARK_MINIMAL,
        ),
    )
    mvp_idea = run_idea_stage(mvp_project)
    mvp_script = run_script_stage(mvp_project, mvp_idea)
    assert len(mvp_script.scenes) == 4
    assert all(
        s.visual_type not in {SceneVisualType.BAR_CHART, SceneVisualType.LINE_CHART, SceneVisualType.COMPARISON}
        for s in mvp_script.scenes
    )

    rich_project = ProjectSpec(
        project_id="script_rich",
        topic="Automatizar vídeos",
        output_dir=str(tmp_path),
        strategy=StrategyProfile(
            target_scenes=7,
            include_charts=True,
            include_kinetic_typography=True,
            hook_style="contrarian_data",
            visual_style=VisualStyle.DATA_STORY,
        ),
    )
    rich_idea = run_idea_stage(rich_project)
    rich_script = run_script_stage(rich_project, rich_idea)
    assert len(rich_script.scenes) == 7
    assert any(s.data_points for s in rich_script.scenes)
    assert any(s.visual_type == SceneVisualType.BAR_CHART for s in rich_script.scenes)
    assert any(s.visual_type == SceneVisualType.TIMELINE for s in rich_script.scenes)
    assert rich_script.total_word_count > mvp_script.total_word_count
    assert [s.order for s in rich_script.scenes] == list(range(1, 8))


def test_repurpose_post_rejects_short_input() -> None:
    with pytest.raises(ValueError):
        repurpose_post_to_idea("corto")


def test_breakdown_video_detects_shots_and_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        breakdown_video(tmp_path / "does_not_exist.mp4")

    # Build a synthetic 6-second video with 3 distinct color blocks to trigger scene cuts.
    sample_mp4 = tmp_path / "sample_cuts.mp4"
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=c=0x101820:s=320x180:d=2",
        "-f",
        "lavfi",
        "-i",
        "color=c=0xF59E0B:s=320x180:d=2",
        "-f",
        "lavfi",
        "-i",
        "color=c=0x10B981:s=320x180:d=2",
        "-filter_complex",
        "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
        "-map",
        "[v]",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(sample_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr

    report = breakdown_video(sample_mp4, sample_fps=1.0)
    assert report.width == 320
    assert report.height == 180
    assert report.shot_count >= 3
    assert report.shots[0].shot_role == "hook"
    assert report.shots[-1].shot_role == "cta"
    assert report.pacing_label in {"rapido", "medio", "pausado"}
    assert report.recommendations
