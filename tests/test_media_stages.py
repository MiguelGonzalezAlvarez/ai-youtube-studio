"""Integration tests for media stages: voiceover, music, animation, editing, clipper, publish."""

from __future__ import annotations

import json
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image

from ai_youtube_studio.integrations import probe_adapters
from ai_youtube_studio.schemas import ProjectSpec, SubtitleCue, VoiceoverTrack
from ai_youtube_studio.stages.animation import run_animation_stage
from ai_youtube_studio.stages.clipper import run_shorts_stage
from ai_youtube_studio.stages.editing import run_editing_stage
from ai_youtube_studio.stages.idea import run_idea_stage
from ai_youtube_studio.stages.music import run_music_stage
from ai_youtube_studio.stages.publish import run_publish_stage
from ai_youtube_studio.stages.script import run_script_stage
from ai_youtube_studio.stages.voiceover import run_voiceover_stage
from conftest import ffprobe_json, mean_volume_db


def _write_wav_with_silence(path: Path, sample_rate: int = 24000) -> float:
    """Create a 6-second WAV containing a clear 1.5s silence gap between tones."""
    t_tone = np.linspace(0, 2.25, int(sample_rate * 2.25), endpoint=False)
    tone = 0.35 * np.sin(2 * np.pi * 440.0 * t_tone)
    silence = np.zeros(int(sample_rate * 1.5), dtype=np.float64)
    signal = np.concatenate([tone, silence, tone])
    pcm = np.clip(signal * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return len(pcm) / sample_rate


def test_probe_adapters_reports_truthful_status() -> None:
    records = probe_adapters()
    assert len(records) >= 5
    by_id = {r.tool_id: r for r in records}
    assert "ffmpeg" in by_id
    assert by_id["ffmpeg"].available is True
    assert by_id["ffmpeg"].mode == "core"


def test_media_stages_end_to_end(fast_project: ProjectSpec) -> None:
    work_dir = Path(fast_project.output_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    idea = run_idea_stage(fast_project)
    script = run_script_stage(fast_project, idea)

    # Voiceover
    voiceover = run_voiceover_stage(fast_project, script, work_dir)
    vo_path = Path(voiceover.audio_path)
    srt_path = Path(voiceover.srt_path)
    assert vo_path.exists() and vo_path.stat().st_size > 0
    assert srt_path.exists() and "-->" in srt_path.read_text(encoding="utf-8")
    assert voiceover.duration_s > 0.0
    assert len(voiceover.cues) >= len(script.scenes)
    vo_vol = mean_volume_db(vo_path)
    assert vo_vol is not None and vo_vol > -50.0, f"Voiceover appears silent: {vo_vol} dB"

    # Animation
    animation = run_animation_stage(fast_project, script, work_dir, voiceover=voiceover)
    assert len(animation.scene_assets) == len(script.scenes)
    for asset in animation.scene_assets:
        clip_path = Path(asset.clip_path)
        assert clip_path.exists() and clip_path.stat().st_size > 0
        meta = ffprobe_json(clip_path)
        vstreams = [s for s in meta["streams"] if s["codec_type"] == "video"]
        assert vstreams
        assert int(vstreams[0]["width"]) == fast_project.width
        assert int(vstreams[0]["height"]) == fast_project.height
    assert any(a.has_chart for a in animation.scene_assets)
    assert any(a.has_kinetic_text for a in animation.scene_assets)
    assert animation.external_scaffolds, "Expected external scaffolds when enabled"

    # Music
    music = run_music_stage(fast_project, script, max(animation.total_duration_s, voiceover.duration_s), work_dir)
    music_path = Path(music.audio_path)
    assert music_path.exists() and music_path.stat().st_size > 0
    music_vol = mean_volume_db(music_path)
    assert music_vol is not None and music_vol > -55.0, f"Music appears silent: {music_vol} dB"

    # Editing
    edit = run_editing_stage(fast_project, script, animation, voiceover, music, work_dir)
    final_path = Path(edit.video_path)
    assert final_path.exists() and final_path.stat().st_size > 0
    info = ffprobe_json(final_path)
    vstreams = [s for s in info["streams"] if s["codec_type"] == "video"]
    astreams = [s for s in info["streams"] if s["codec_type"] == "audio"]
    assert vstreams and astreams
    assert vstreams[0]["codec_name"] == "h264"
    assert astreams[0]["codec_name"] == "aac"
    assert int(vstreams[0]["width"]) == fast_project.width
    assert int(vstreams[0]["height"]) == fast_project.height
    assert float(info["format"]["duration"]) > 5.0
    final_vol = mean_volume_db(final_path)
    assert final_vol is not None and final_vol > -45.0, f"Final audio too quiet: {final_vol} dB"
    assert edit.ducking_applied is True
    assert edit.loudnorm_applied is True
    assert edit.subtitles_burned is True

    # Clipper (9:16 Shorts)
    shorts = run_shorts_stage(fast_project, script, edit, voiceover, work_dir)
    assert len(shorts) >= 1
    short = shorts[0]
    short_path = Path(short.video_path)
    assert short_path.exists() and short_path.stat().st_size > 0
    s_info = ffprobe_json(short_path)
    sv = [s for s in s_info["streams"] if s["codec_type"] == "video"]
    sa = [s for s in s_info["streams"] if s["codec_type"] == "audio"]
    assert sv and sa
    assert int(sv[0]["height"]) > int(sv[0]["width"]), "Short must be vertical 9:16"
    assert int(sv[0]["width"]) == 1080 and int(sv[0]["height"]) == 1920
    assert float(s_info["format"]["duration"]) > 1.0

    # Publish package
    publish = run_publish_stage(fast_project, idea, script, voiceover, edit, work_dir, shorts=shorts)
    thumb_path = Path(publish.thumbnail_path)
    assert thumb_path.exists()
    with Image.open(thumb_path) as img:
        assert img.size == (1280, 720)
    assert Path(publish.metadata_path).exists()
    meta_json = json.loads(Path(publish.metadata_path).read_text(encoding="utf-8"))
    assert len(meta_json.get("title_variants", [])) >= 2
    assert Path(publish.srt_path).exists()
    vtt_text = Path(publish.vtt_path).read_text(encoding="utf-8")
    assert vtt_text.startswith("WEBVTT")
    assert Path(publish.checklist_path).exists()
    assert len(publish.chapters) >= 2


def test_editing_silence_trimmer_removes_long_pause(tmp_path: Path) -> None:
    """Verify Scarlet-inspired FFmpeg silencedetect jump-cut removes an explicit 1.5s silence."""
    project = ProjectSpec(
        project_id="silence_qa",
        topic="Test de recorte de silencios",
        target_duration_s=15,
        width=640,
        height=360,
        fps=12,
        output_dir=str(tmp_path),
    )
    project = project.model_copy(
        update={
            "strategy": project.strategy.model_copy(
                update={
                    "target_scenes": 3,
                    "enable_silence_trim": True,
                    "silence_threshold_db": -35.0,
                    "min_silence_duration_s": 0.4,
                    "enable_music_ducking": False,
                    "burn_subtitles": False,
                }
            )
        }
    )
    idea = run_idea_stage(project)
    script = run_script_stage(project, idea)

    vo_wav = tmp_path / "vo_with_pause.wav"
    total_dur = _write_wav_with_silence(vo_wav)
    srt_path = tmp_path / "vo.srt"
    srt_path.write_text("1\n00:00:00,000 --> 00:00:02,000\nHola\n\n2\n00:00:04,000 --> 00:00:06,000\nFin\n", encoding="utf-8")

    # Evenly split timings for the 3 scenes across total_dur
    step = total_dur / len(script.scenes)
    scene_timings = {s.scene_id: (round(i * step, 2), round((i + 1) * step, 2)) for i, s in enumerate(script.scenes)}
    vo = VoiceoverTrack(
        audio_path=str(vo_wav),
        srt_path=str(srt_path),
        duration_s=total_dur,
        sample_rate_hz=24000,
        channels=1,
        engine_used="synthetic-test",
        language="es",
        scene_timings=scene_timings,
        cues=[
            SubtitleCue(index=1, scene_id=script.scenes[0].scene_id, start_s=0.0, end_s=2.0, text="Hola"),
            SubtitleCue(index=2, scene_id=script.scenes[-1].scene_id, start_s=4.0, end_s=5.9, text="Fin"),
        ],
    )

    # Render fast animation and silent-friendly music matching total_dur
    animation = run_animation_stage(project, script, tmp_path, voiceover=vo)
    music = run_music_stage(project, script, total_dur, tmp_path)
    edit = run_editing_stage(project, script, animation, vo, music, tmp_path)

    assert edit.silence_trim_applied is True
    assert edit.trimmed_seconds_total >= 0.8, (
        f"Expected >= 0.8s trimmed from 1.5s silence gap, got {edit.trimmed_seconds_total}s"
    )
    assert len(edit.trimmed_silences) >= 1
    assert edit.duration_s < total_dur - 0.5
    # Verify output plays cleanly with ffmpeg null sink
    check = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", edit.video_path, "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert check.returncode == 0, check.stderr
