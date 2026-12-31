"""End-to-end tests for the 7-stage pipeline, 3-iteration agentic loop, and CLI."""

from __future__ import annotations

import json
from pathlib import Path

from ai_youtube_studio.agentic_loop import run_improvement_loop
from ai_youtube_studio.cli import main as cli_main
from ai_youtube_studio.pipeline import evaluate_manifest, run_pipeline
from ai_youtube_studio.schemas import PipelineManifest, ProjectSpec, TransitionType
from conftest import ffprobe_json


def test_full_pipeline_generates_valid_manifest_and_media(fast_project: ProjectSpec) -> None:
    run_pipeline(fast_project, run_id="qa_e2e_01")
    out_dir = Path(fast_project.output_dir)
    manifest_file = out_dir / "manifest.json"
    summary_file = out_dir / "summary.md"
    assert manifest_file.exists()
    assert summary_file.exists()

    loaded = PipelineManifest.model_validate_json(manifest_file.read_text(encoding="utf-8"))
    assert loaded.run_id == "qa_e2e_01"
    assert loaded.evaluation is not None
    assert loaded.evaluation.overall == evaluate_manifest(loaded).overall
    assert loaded.evaluation.overall >= 80.0
    assert Path(loaded.edit.video_path).exists()
    assert len(loaded.shorts) == 1
    for expected_stage in ("idea", "script", "animation", "voiceover", "music", "editing", "shorts", "publish"):
        assert expected_stage in [s.value for s in loaded.stages_completed]


def test_agentic_loop_three_iterations_improves_score(tmp_path: Path) -> None:
    base = ProjectSpec(
        project_id="qa_loop",
        topic="Automatizar vídeos con IA open-source",
        language="es",
        target_duration_s=24,
        width=640,
        height=360,
        fps=12,
        output_dir=str(tmp_path / "loop"),
    )
    records = run_improvement_loop(base, iterations=3, record_git=True)
    assert len(records) == 3

    s1, s2, s3 = (r.score.overall for r in records)
    assert s2 > s1, f"Iteration 2 ({s2}) must improve over Iteration 1 ({s1})"
    assert s3 > s2, f"Iteration 3 ({s3}) must improve over Iteration 2 ({s2})"
    assert records[0].strategy.transition_type == TransitionType.CUT
    assert records[1].strategy.enable_music_ducking is True
    assert records[1].strategy.burn_subtitles is True
    assert records[2].strategy.enable_shorts is True
    assert records[2].strategy.export_external_scaffolds is True
    assert records[2].git_commit is not None

    report_json = tmp_path / "loop" / "loop_report.json"
    report_md = tmp_path / "loop" / "loop_report.md"
    assert report_json.exists() and report_md.exists()
    parsed = json.loads(report_json.read_text(encoding="utf-8"))
    assert len(parsed) == 3

    # Verify the rendered final MP4 for Iteration 3
    iter3_video = Path(records[2].video_path)
    meta = ffprobe_json(iter3_video)
    streams = {s["codec_type"] for s in meta["streams"]}
    assert {"video", "audio"} <= streams


def test_cli_subcommands(tmp_path: Path, capsys: object) -> None:
    cfg_path = tmp_path / "project.json"
    assert cli_main(["init", "--config", str(cfg_path), "--project-id", "cli_qa"]) == 0
    assert cfg_path.exists()

    assert cli_main(["analyze-tools"]) == 0

    rep_out = tmp_path / "repurpose.json"
    assert cli_main(
        [
            "repurpose",
            "--input",
            "3 herramientas gratis para automatizar YouTube:\n- FFmpeg para editar.\n- Manim para animar.",
            "--output",
            str(rep_out),
        ]
    ) == 0
    assert rep_out.exists()
    rep_data = json.loads(rep_out.read_text(encoding="utf-8"))
    assert rep_data["idea_brief"]["repurposed_from_post"] is True
