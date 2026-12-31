"""Schema contract validation tests (strict Pydantic v2 models)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from ai_youtube_studio.schemas import (
    ChapterMarker,
    DataPoint,
    EditResult,
    EvaluationScore,
    IdeaBrief,
    IterationRecord,
    PipelineStageName,
    ProjectSpec,
    SceneSpec,
    SceneVisualType,
    ShortClip,
    StrategyProfile,
    SubtitleCue,
    ToolAdapterRecord,
    TransitionType,
    VideoScript,
    VisualStyle,
)


def test_project_spec_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        ProjectSpec(
            project_id="valid_id",
            topic="Tema valido de prueba",
            output_dir="output/test",
            unexpected_field="nope",  # type: ignore[call-arg]
        )


def test_project_spec_validates_id_and_bounds() -> None:
    with pytest.raises(ValidationError):
        ProjectSpec(project_id="invalid id!", topic="Tema valido", output_dir="output/test")
    with pytest.raises(ValidationError):
        ProjectSpec(project_id="ok", topic="ab", output_dir="output/test")
    with pytest.raises(ValidationError):
        ProjectSpec(project_id="ok", topic="Tema valido", output_dir="output/test", target_duration_s=5)


def test_strategy_profile_defaults_and_bounds() -> None:
    profile = StrategyProfile()
    assert profile.target_scenes == 5
    assert profile.transition_type == TransitionType.CUT
    assert profile.visual_style == VisualStyle.VOX_EXPLAINER
    with pytest.raises(ValidationError):
        StrategyProfile(target_scenes=2)
    with pytest.raises(ValidationError):
        StrategyProfile(silence_threshold_db=-5.0)


def test_scene_spec_color_and_duration_validation() -> None:
    scene = SceneSpec(
        scene_id="scene_01",
        order=1,
        role="hook",
        headline="Titular de prueba",
        narration="Narracion de prueba suficientemente larga.",
        visual_type=SceneVisualType.BAR_CHART,
        visual_cue="Barras animadas",
        data_points=[DataPoint(label="Antes", value=120.0), DataPoint(label="Ahora", value=10.0, highlight=True)],
        accent_color="#38BDF8",
        estimated_duration_s=6.0,
        highlight_score=90.0,
    )
    assert scene.model_dump()["visual_type"] == "bar_chart"
    with pytest.raises(ValidationError):
        SceneSpec(
            scene_id="bad_color",
            order=1,
            role="hook",
            headline="Titular",
            narration="Narracion valida",
            visual_type=SceneVisualType.TITLE_CARD,
            visual_cue="Cue valido",
            accent_color="blue",
            estimated_duration_s=5.0,
        )


def test_all_core_models_round_trip_json() -> None:
    idea = IdeaBrief(
        topic="AI Studio",
        working_title="Como construir un estudio de IA",
        angle="7 fases reproducibles",
        hook_line="Sabias que puedes automatizar el 75%?",
        target_audience="developers",
        value_proposition="Flujo real en Linux headless",
        key_takeaways=["Punto 1", "Punto 2"],
        estimated_viral_score=84.5,
        tags=["ai", "youtube"],
    )
    script = VideoScript(
        title=idea.working_title,
        hook=idea.hook_line,
        summary=idea.value_proposition,
        scenes=[
            SceneSpec(
                scene_id="s1",
                order=1,
                role="hook",
                headline="Hook",
                narration="Una narracion de ejemplo para validar el contrato.",
                visual_type=SceneVisualType.TITLE_CARD,
                visual_cue="Title reveal",
                estimated_duration_s=5.0,
            )
        ],
        total_estimated_duration_s=5.0,
        total_word_count=8,
        cta_line="Clona el repo.",
    )
    score = EvaluationScore(
        overall=85.0,
        hook_and_script=88.0,
        visual_richness=84.0,
        pacing_and_transitions=82.0,
        audio_mix_quality=86.0,
        subtitles_and_accessibility=90.0,
        ecosystem_and_publish=80.0,
        weaknesses=["Ninguna grave"],
        strengths=["Buen ritmo"],
    )
    rec = IterationRecord(
        iteration=1,
        label="iter-1",
        strategy=StrategyProfile(),
        manifest_path="out/manifest.json",
        video_path="out/final.mp4",
        score=score,
    )
    restored = IterationRecord.model_validate_json(rec.model_dump_json())
    assert restored.score.overall == 85.0

    # Verify other auxiliary models serialize cleanly
    cue = SubtitleCue(index=1, scene_id="s1", start_s=0.0, end_s=2.5, text="Hola mundo")
    adapter = ToolAdapterRecord(
        tool_id="ffmpeg",
        name="FFmpeg",
        stage=PipelineStageName.EDITING,
        mode="core",
        available=True,
        used=True,
    )
    edit = EditResult(
        video_path="final.mp4",
        duration_s=10.0,
        width=1280,
        height=720,
        fps=24,
        video_codec="h264",
        audio_codec="aac",
        file_size_bytes=12345,
        adapters=[adapter],
    )
    short = ShortClip(
        clip_id="short_1",
        source_scene_id="s1",
        video_path="short_1.mp4",
        start_s=0.0,
        end_s=8.0,
        duration_s=8.0,
        title="Short viral",
        hook_caption="Mira esto",
        highlight_score=91.0,
        file_size_bytes=9999,
    )
    chapter = ChapterMarker(start_s=0.0, timestamp="00:00", title="Intro")
    assert VideoScript.model_validate_json(script.model_dump_json()).total_word_count == 8
    assert cue.end_s > cue.start_s
    assert edit.adapters[0].mode == "core"
    assert short.height == 1920
    assert chapter.timestamp == "00:00"
