"""Strict Pydantic v2 data contracts shared across all pipeline stages."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


class StrictModel(BaseModel):
    """Base contract rejecting unknown fields to prevent boundary drift."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class PipelineStageName(str, Enum):
    IDEA = "idea"
    SCRIPT = "script"
    ANIMATION = "animation"
    VOICEOVER = "voiceover"
    MUSIC = "music"
    EDITING = "editing"
    PUBLISH = "publish"
    SHORTS = "shorts"
    BREAKDOWN = "breakdown"


class VisualStyle(str, Enum):
    VOX_EXPLAINER = "vox_explainer"
    DARK_MINIMAL = "dark_minimal"
    DATA_STORY = "data_story"
    KINETIC_EDITORIAL = "kinetic_editorial"


class SceneVisualType(str, Enum):
    TITLE_CARD = "title_card"
    KINETIC_BULLETS = "kinetic_bullets"
    BAR_CHART = "bar_chart"
    LINE_CHART = "line_chart"
    COMPARISON = "comparison"
    QUOTE = "quote"
    TIMELINE = "timeline"
    OUTRO_CTA = "outro_cta"


class TransitionType(str, Enum):
    CUT = "cut"
    CROSSFADE = "crossfade"
    SLIDE_LEFT = "slide_left"
    ZOOM_FADE = "zoom_fade"


class DataPoint(StrictModel):
    """Single data point used in animated bar/line/comparison charts."""

    label: str = Field(..., min_length=1, max_length=48)
    value: float
    highlight: bool = False


class ToolAdapterRecord(StrictModel):
    """Runtime status for an adopted core or optional external tool adapter."""

    tool_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    stage: PipelineStageName
    mode: Literal["core", "adapter", "fallback"]
    available: bool
    used: bool
    notes: str = ""


class StrategyProfile(StrictModel):
    """Tunable production quality parameters upgraded across agentic iterations."""

    iteration_label: str = "iter-1-mvp"
    target_scenes: int = Field(default=5, ge=3, le=12)
    include_charts: bool = False
    include_kinetic_typography: bool = False
    transition_type: TransitionType = TransitionType.CUT
    transition_duration_s: float = Field(default=0.0, ge=0.0, le=1.5)
    camera_motion: bool = False
    enable_silence_trim: bool = False
    silence_threshold_db: float = Field(default=-35.0, le=-10.0, ge=-70.0)
    min_silence_duration_s: float = Field(default=0.45, ge=0.1, le=3.0)
    enable_music_ducking: bool = False
    music_volume_db: float = Field(default=-16.0, le=0.0, ge=-40.0)
    ducking_ratio: float = Field(default=6.0, ge=1.0, le=20.0)
    burn_subtitles: bool = False
    target_lufs: float = Field(default=-16.0, le=-8.0, ge=-24.0)
    enable_shorts: bool = False
    max_shorts: int = Field(default=1, ge=1, le=5)
    export_external_scaffolds: bool = False
    hook_style: Literal["statement", "question_stat", "contrarian_data"] = "statement"
    music_mood: Literal["ambient_calm", "lofi_pulse", "cinematic_drive"] = "ambient_calm"
    visual_style: VisualStyle = VisualStyle.VOX_EXPLAINER


class ProjectSpec(StrictModel):
    """Top-level configuration describing a single video production run."""

    project_id: str = Field(..., min_length=1, pattern=r"^[a-zA-Z0-9_-]+$")
    topic: str = Field(..., min_length=3, max_length=240)
    language: str = Field(default="es", min_length=2, max_length=8)
    audience: str = Field(default="creadores y desarrolladores tech", min_length=2)
    target_duration_s: int = Field(default=40, ge=15, le=900)
    width: int = Field(default=1280, ge=640, le=3840)
    height: int = Field(default=720, ge=360, le=2160)
    fps: int = Field(default=24, ge=12, le=60)
    output_dir: str = Field(..., min_length=1)
    source_post: str | None = None
    brand_name: str = Field(default="AI YouTube Studio", min_length=1, max_length=80)
    strategy: StrategyProfile = Field(default_factory=StrategyProfile)


class IdeaBrief(StrictModel):
    """Output of Stage 1 (Idea): concept, hook angle, and viral thesis."""

    topic: str = Field(..., min_length=3)
    working_title: str = Field(..., min_length=3, max_length=120)
    angle: str = Field(..., min_length=3)
    hook_line: str = Field(..., min_length=5)
    target_audience: str = Field(..., min_length=2)
    value_proposition: str = Field(..., min_length=5)
    key_takeaways: list[str] = Field(..., min_length=2)
    repurposed_from_post: bool = False
    estimated_viral_score: float = Field(..., ge=0.0, le=100.0)
    tags: list[str] = Field(default_factory=list)


class SceneSpec(StrictModel):
    """Structured beat/scene definition feeding animation, voiceover, and editing."""

    scene_id: str = Field(..., min_length=1, pattern=r"^[a-zA-Z0-9_-]+$")
    order: int = Field(..., ge=1)
    role: Literal["hook", "context", "insight", "data", "comparison", "proof", "cta"]
    headline: str = Field(..., min_length=2, max_length=120)
    narration: str = Field(..., min_length=5)
    visual_type: SceneVisualType
    visual_cue: str = Field(..., min_length=3)
    bullet_points: list[str] = Field(default_factory=list)
    data_points: list[DataPoint] = Field(default_factory=list)
    accent_color: str = Field(default="#38BDF8", pattern=r"^#[0-9A-Fa-f]{6}$")
    estimated_duration_s: float = Field(..., ge=2.0, le=120.0)
    highlight_score: float = Field(default=50.0, ge=0.0, le=100.0)


class VideoScript(StrictModel):
    """Output of Stage 2 (Script): ordered multi-scene script and metadata."""

    title: str = Field(..., min_length=3, max_length=120)
    hook: str = Field(..., min_length=5)
    summary: str = Field(..., min_length=10)
    language: str = Field(default="es")
    style: VisualStyle = VisualStyle.VOX_EXPLAINER
    scenes: list[SceneSpec] = Field(..., min_length=1)
    total_estimated_duration_s: float = Field(..., ge=2.0)
    total_word_count: int = Field(..., ge=1)
    cta_line: str = Field(..., min_length=3)


class SceneAsset(StrictModel):
    """Rendered visual asset for a single scene."""

    scene_id: str = Field(..., min_length=1)
    clip_path: str = Field(..., min_length=1)
    duration_s: float = Field(..., gt=0.0)
    width: int = Field(..., gt=0)
    height: int = Field(..., gt=0)
    fps: int = Field(..., gt=0)
    visual_type: SceneVisualType
    engine_used: str = Field(..., min_length=1)
    camera_motion_applied: bool = False
    has_chart: bool = False
    has_kinetic_text: bool = False


class AnimationPlan(StrictModel):
    """Output of Stage 3 (Animation): rendered scene clips and optional external scaffolds."""

    scene_assets: list[SceneAsset] = Field(..., min_length=1)
    total_duration_s: float = Field(..., gt=0.0)
    width: int = Field(..., gt=0)
    height: int = Field(..., gt=0)
    fps: int = Field(..., gt=0)
    style: VisualStyle
    engine_used: str = Field(..., min_length=1)
    external_scaffolds: dict[str, str] = Field(default_factory=dict)
    adapters: list[ToolAdapterRecord] = Field(default_factory=list)


class SubtitleCue(StrictModel):
    """Timed caption segment aligned to voiceover narration."""

    index: int = Field(..., ge=1)
    scene_id: str = Field(..., min_length=1)
    start_s: float = Field(..., ge=0.0)
    end_s: float = Field(..., gt=0.0)
    text: str = Field(..., min_length=1)


class VoiceoverTrack(StrictModel):
    """Output of Stage 4 (Voiceover): synthesized narration WAV and timed captions."""

    audio_path: str = Field(..., min_length=1)
    srt_path: str = Field(..., min_length=1)
    duration_s: float = Field(..., gt=0.0)
    sample_rate_hz: int = Field(..., ge=8000, le=96000)
    channels: int = Field(default=1, ge=1, le=2)
    engine_used: str = Field(..., min_length=1)
    language: str = Field(default="es")
    scene_timings: dict[str, tuple[float, float]] = Field(default_factory=dict)
    cues: list[SubtitleCue] = Field(default_factory=list)
    adapters: list[ToolAdapterRecord] = Field(default_factory=list)


class MusicTrack(StrictModel):
    """Output of Stage 5 (Music): background music WAV matched to mood and duration."""

    audio_path: str = Field(..., min_length=1)
    duration_s: float = Field(..., gt=0.0)
    sample_rate_hz: int = Field(..., ge=8000, le=96000)
    bpm: int = Field(..., ge=40, le=220)
    mood: str = Field(..., min_length=1)
    engine_used: str = Field(..., min_length=1)
    adapters: list[ToolAdapterRecord] = Field(default_factory=list)


class SilenceSegment(StrictModel):
    """Detected silence/pause interval eligible for jump-cut trimming."""

    start_s: float = Field(..., ge=0.0)
    end_s: float = Field(..., gt=0.0)
    duration_s: float = Field(..., gt=0.0)


class EditResult(StrictModel):
    """Output of Stage 6 (Editing): final mastered 16:9 MP4 and audio/edit telemetry."""

    video_path: str = Field(..., min_length=1)
    duration_s: float = Field(..., gt=0.0)
    width: int = Field(..., gt=0)
    height: int = Field(..., gt=0)
    fps: int = Field(..., gt=0)
    video_codec: str = Field(..., min_length=1)
    audio_codec: str = Field(..., min_length=1)
    file_size_bytes: int = Field(..., gt=0)
    transition_type: TransitionType = TransitionType.CUT
    silence_trim_applied: bool = False
    trimmed_silences: list[SilenceSegment] = Field(default_factory=list)
    trimmed_seconds_total: float = Field(default=0.0, ge=0.0)
    ducking_applied: bool = False
    subtitles_burned: bool = False
    loudnorm_applied: bool = False
    measured_lufs: float | None = None
    engine_used: str = Field(default="ffmpeg")
    adapters: list[ToolAdapterRecord] = Field(default_factory=list)


class ShortClip(StrictModel):
    """Vertical 9:16 Short extracted and captioned from the main 16:9 video."""

    clip_id: str = Field(..., min_length=1)
    source_scene_id: str = Field(..., min_length=1)
    video_path: str = Field(..., min_length=1)
    start_s: float = Field(..., ge=0.0)
    end_s: float = Field(..., gt=0.0)
    duration_s: float = Field(..., gt=0.0)
    width: int = Field(default=1080, gt=0)
    height: int = Field(default=1920, gt=0)
    title: str = Field(..., min_length=2)
    hook_caption: str = Field(..., min_length=2)
    highlight_score: float = Field(..., ge=0.0, le=100.0)
    subtitles_burned: bool = True
    file_size_bytes: int = Field(..., gt=0)


class ChapterMarker(StrictModel):
    """YouTube chapter timestamp entry."""

    start_s: float = Field(..., ge=0.0)
    timestamp: str = Field(..., min_length=4)
    title: str = Field(..., min_length=2)


class PublishPackage(StrictModel):
    """Output of Stage 7 (Publish): YouTube-ready thumbnail, metadata, captions, checklist."""

    bundle_dir: str = Field(..., min_length=1)
    thumbnail_path: str = Field(..., min_length=1)
    metadata_path: str = Field(..., min_length=1)
    srt_path: str = Field(..., min_length=1)
    vtt_path: str = Field(..., min_length=1)
    checklist_path: str = Field(..., min_length=1)
    title_variants: list[str] = Field(..., min_length=2)
    description: str = Field(..., min_length=10)
    tags: list[str] = Field(default_factory=list)
    chapters: list[ChapterMarker] = Field(default_factory=list)


class EvaluationScore(StrictModel):
    """Explicit critic rubric score evaluating one pipeline run."""

    overall: float = Field(..., ge=0.0, le=100.0)
    hook_and_script: float = Field(..., ge=0.0, le=100.0)
    visual_richness: float = Field(..., ge=0.0, le=100.0)
    pacing_and_transitions: float = Field(..., ge=0.0, le=100.0)
    audio_mix_quality: float = Field(..., ge=0.0, le=100.0)
    subtitles_and_accessibility: float = Field(..., ge=0.0, le=100.0)
    ecosystem_and_publish: float = Field(..., ge=0.0, le=100.0)
    weaknesses: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)


class IterationRecord(StrictModel):
    """Record of one autonomous improvement loop iteration."""

    iteration: int = Field(..., ge=1)
    label: str = Field(..., min_length=1)
    applied_upgrades: list[str] = Field(default_factory=list)
    strategy: StrategyProfile
    manifest_path: str = Field(..., min_length=1)
    video_path: str = Field(..., min_length=1)
    score: EvaluationScore
    delta_from_previous: float = 0.0
    git_commit: str | None = None
    timestamp: str = Field(default_factory=utc_now_iso)


class ShotAnalysis(StrictModel):
    """Single shot breakdown inspired by Rea Video viral analysis."""

    shot_index: int = Field(..., ge=1)
    start_s: float = Field(..., ge=0.0)
    end_s: float = Field(..., gt=0.0)
    duration_s: float = Field(..., gt=0.0)
    avg_brightness: float = Field(..., ge=0.0, le=255.0)
    motion_score: float = Field(..., ge=0.0, le=100.0)
    shot_role: Literal["hook", "pattern_interrupt", "explanation", "proof", "cta"]
    framing_note: str = Field(..., min_length=3)


class ViralShotBreakdown(StrictModel):
    """Shot-by-shot analysis report for a reference video."""

    source_path: str = Field(..., min_length=1)
    total_duration_s: float = Field(..., gt=0.0)
    width: int = Field(..., gt=0)
    height: int = Field(..., gt=0)
    fps: float = Field(..., gt=0.0)
    shot_count: int = Field(..., ge=1)
    avg_shot_duration_s: float = Field(..., gt=0.0)
    pacing_label: Literal["rapido", "medio", "pausado"]
    shots: list[ShotAnalysis] = Field(..., min_length=1)
    recommendations: list[str] = Field(default_factory=list)


class RepurposeDraft(StrictModel):
    """Viral social post repurposed into a YouTube idea brief (Popost-inspired)."""

    source_excerpt: str = Field(..., min_length=3)
    detected_hook: str = Field(..., min_length=3)
    extracted_points: list[str] = Field(..., min_length=1)
    suggested_angles: list[str] = Field(..., min_length=1)
    idea_brief: IdeaBrief


class PipelineManifest(StrictModel):
    """Complete auditable manifest for a single end-to-end 7-stage run."""

    project: ProjectSpec
    run_id: str = Field(..., min_length=1)
    created_at: str = Field(default_factory=utc_now_iso)
    stages_completed: list[PipelineStageName] = Field(default_factory=list)
    idea: IdeaBrief
    script: VideoScript
    animation: AnimationPlan
    voiceover: VoiceoverTrack
    music: MusicTrack
    edit: EditResult
    publish: PublishPackage
    shorts: list[ShortClip] = Field(default_factory=list)
    evaluation: EvaluationScore | None = None
    adapters: list[ToolAdapterRecord] = Field(default_factory=list)
    elapsed_seconds: float = Field(default=0.0, ge=0.0)
