"""Stage 6 (Editing): FFmpeg compositor with xfade, silence trim, ducking, ASS subtitles, loudnorm."""

from __future__ import annotations

from pathlib import Path

from ai_youtube_studio.integrations.ffmpeg_utils import (
    detect_silences,
    escape_filter_path,
    measure_integrated_lufs,
    probe_media,
    run_ffmpeg,
    write_ass_subtitles,
)
from ai_youtube_studio.integrations.registry import make_adapter
from ai_youtube_studio.schemas import (
    AnimationPlan,
    EditResult,
    MusicTrack,
    PipelineStageName,
    ProjectSpec,
    SilenceSegment,
    SubtitleCue,
    ToolAdapterRecord,
    TransitionType,
    VideoScript,
    VoiceoverTrack,
)

XFADE_MAP: dict[TransitionType, str] = {
    TransitionType.CROSSFADE: "fade",
    TransitionType.SLIDE_LEFT: "slideleft",
    TransitionType.ZOOM_FADE: "fadeblack",
}


def _compute_keep_ranges(
    silences: list[SilenceSegment],
    total_duration_s: float,
    *,
    cushion_s: float = 0.14,
) -> tuple[list[tuple[float, float]], list[SilenceSegment], float]:
    """Turn detected silences into kept A/V intervals leaving a tiny breath cushion."""
    if not silences or total_duration_s <= 4.0:
        return [(0.0, total_duration_s)], [], 0.0

    trim_cuts: list[SilenceSegment] = []
    for seg in silences:
        # Never cut very start/end edge aggressively; trim only excess interior silence.
        cut_start = max(0.05, seg.start_s + cushion_s)
        cut_end = min(total_duration_s - 0.1, seg.end_s - cushion_s)
        if cut_end - cut_start >= 0.16:
            trim_cuts.append(
                SilenceSegment(
                    start_s=round(cut_start, 3),
                    end_s=round(cut_end, 3),
                    duration_s=round(cut_end - cut_start, 3),
                )
            )

    if not trim_cuts:
        return [(0.0, total_duration_s)], [], 0.0

    keeps: list[tuple[float, float]] = []
    cursor = 0.0
    for cut in trim_cuts:
        if cut.start_s > cursor + 0.05:
            keeps.append((round(cursor, 3), round(cut.start_s, 3)))
        cursor = cut.end_s
    if cursor < total_duration_s - 0.05:
        keeps.append((round(cursor, 3), round(total_duration_s, 3)))

    trimmed_total = round(sum(c.duration_s for c in trim_cuts), 3)
    kept_total = sum(e - s for s, e in keeps)
    if kept_total < max(4.0, total_duration_s * 0.45):
        # Safeguard against over-trimming quiet signals.
        return [(0.0, total_duration_s)], [], 0.0
    return keeps, trim_cuts, trimmed_total


def _remap_time(t: float, keeps: list[tuple[float, float]]) -> float:
    acc = 0.0
    for start, end in keeps:
        if t <= start:
            return acc
        if t <= end:
            return acc + (t - start)
        acc += end - start
    return acc


def _remap_cues(cues: list[SubtitleCue], keeps: list[tuple[float, float]]) -> list[SubtitleCue]:
    remapped: list[SubtitleCue] = []
    for cue in cues:
        ns = _remap_time(cue.start_s, keeps)
        ne = _remap_time(cue.end_s, keeps)
        if ne <= ns + 0.2:
            ne = ns + 0.4
        remapped.append(
            SubtitleCue(
                index=cue.index,
                scene_id=cue.scene_id,
                start_s=round(ns, 3),
                end_s=round(ne, 3),
                text=cue.text,
            )
        )
    return remapped


def _concat_scenes(
    animation: AnimationPlan,
    transition_type: TransitionType,
    transition_dur_s: float,
    out_video: Path,
) -> Path:
    clips = [Path(a.clip_path) for a in animation.scene_assets]
    if len(clips) == 1:
        run_ffmpeg(["-i", str(clips[0]), "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(out_video)])
        return out_video

    use_xfade = transition_type in XFADE_MAP and transition_dur_s > 0.05
    if not use_xfade:
        list_file = out_video.with_suffix(".concat.txt")
        list_file.write_text(
            "".join(f"file '{str(c.resolve())}'\n" for c in clips),
            encoding="utf-8",
        )
        run_ffmpeg(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_file),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(out_video),
            ]
        )
        list_file.unlink(missing_ok=True)
        return out_video

    xfade_name = XFADE_MAP[transition_type]
    inputs: list[str] = []
    for clip in clips:
        inputs.extend(["-i", str(clip)])

    # Compute exact cumulative xfade offsets matching each clip's actual probed duration.
    durations = [max(0.5, probe_media(c).duration_s) for c in clips]
    filters: list[str] = []
    prev_label = "0:v"
    running_dur = durations[0]
    for i in range(1, len(clips)):
        td = min(transition_dur_s, durations[i - 1] * 0.35, durations[i] * 0.35)
        offset = max(0.1, running_dur - td)
        out_label = f"v{i}"
        filters.append(f"[{prev_label}][{i}:v]xfade=transition={xfade_name}:duration={td:.3f}:offset={offset:.3f}[{out_label}]")
        prev_label = out_label
        running_dur = offset + durations[i]

    run_ffmpeg(
        [
            *inputs,
            "-filter_complex",
            ";".join(filters),
            "-map",
            f"[{prev_label}]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(out_video),
        ]
    )
    return out_video


def _apply_silence_trim(
    video_in: Path,
    audio_in: Path,
    keeps: list[tuple[float, float]],
    video_out: Path,
    audio_out: Path,
) -> None:
    """Apply synchronized jump-cut trimming to both video and audio streams."""
    v_parts: list[str] = []
    a_parts: list[str] = []
    concat_inputs: list[str] = []
    for idx, (s, e) in enumerate(keeps):
        v_parts.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v{idx}]")
        a_parts.append(f"[1:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS[a{idx}]")
        concat_inputs.append(f"[v{idx}][a{idx}]")

    n = len(keeps)
    fc = ";".join([*v_parts, *a_parts, f"{''.join(concat_inputs)}concat=n={n}:v=1:a=1[vout][aout]"])
    tmp_av = video_out.with_suffix(".trimmed.mp4")
    run_ffmpeg(
        [
            "-i",
            str(video_in),
            "-i",
            str(audio_in),
            "-filter_complex",
            fc,
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "pcm_s16le",
            str(tmp_av),
        ]
    )
    # Extract trimmed video-only and audio-only streams cleanly.
    run_ffmpeg(["-i", str(tmp_av), "-c:v", "copy", "-an", str(video_out)])
    run_ffmpeg(["-i", str(tmp_av), "-vn", "-c:a", "pcm_s16le", str(audio_out)])
    tmp_av.unlink(missing_ok=True)


def run_editing_stage(
    project: ProjectSpec,
    script: VideoScript,
    animation: AnimationPlan,
    voiceover: VoiceoverTrack,
    music: MusicTrack,
    work_dir: Path,
) -> EditResult:
    """Compose scenes, trim pauses, duck music, burn ASS subtitles, and normalize loudness."""
    edit_dir = work_dir / "edit"
    edit_dir.mkdir(parents=True, exist_ok=True)
    strategy = project.strategy

    # 1. Concatenate scenes (with xfade transitions when configured).
    stitched_video = edit_dir / "stitched_video.mp4"
    _concat_scenes(
        animation,
        strategy.transition_type,
        strategy.transition_duration_s,
        stitched_video,
    )

    active_video = stitched_video
    active_vo = Path(voiceover.audio_path)
    active_cues = list(voiceover.cues)
    trimmed_silences: list[SilenceSegment] = []
    trimmed_seconds_total = 0.0
    silence_trim_applied = False

    # 2. Scarlet-inspired silence/pause jump-cut trimming.
    if strategy.enable_silence_trim:
        vo_dur = probe_media(active_vo).duration_s
        detected = detect_silences(
            active_vo,
            noise_db=strategy.silence_threshold_db,
            min_duration_s=strategy.min_silence_duration_s,
        )
        keeps, trim_cuts, trimmed_total = _compute_keep_ranges(detected, vo_dur)
        if trim_cuts and len(keeps) >= 1 and trimmed_total > 0.0:
            trimmed_video = edit_dir / "trimmed_video.mp4"
            trimmed_vo = edit_dir / "trimmed_vo.wav"
            _apply_silence_trim(active_video, active_vo, keeps, trimmed_video, trimmed_vo)
            active_video = trimmed_video
            active_vo = trimmed_vo
            active_cues = _remap_cues(active_cues, keeps)
            trimmed_silences = trim_cuts
            trimmed_seconds_total = trimmed_total
            silence_trim_applied = True

    final_video_dur = max(1.0, probe_media(active_video).duration_s)

    # 3. Mix voiceover + background music (with real sidechaincompress ducking when enabled).
    mixed_audio = edit_dir / "mixed_audio.wav"
    music_gain_db = strategy.music_volume_db
    if strategy.enable_music_ducking:
        ratio = max(1.5, min(20.0, strategy.ducking_ratio))
        audio_fc = (
            f"[0:a]aformat=sample_rates=44100:channel_layouts=stereo,apad=whole_dur={final_video_dur:.3f},asplit=2[vo_main][vo_sc];"
            f"[1:a]aformat=sample_rates=44100:channel_layouts=stereo,volume={music_gain_db:.1f}dB,aloop=loop=-1:size=2e+09,atrim=0:{final_video_dur:.3f},asetpts=PTS-STARTPTS[mus];"
            f"[mus][vo_sc]sidechaincompress=threshold=0.03:ratio={ratio:.1f}:attack=25:release=260:makeup=1[mus_duck];"
            f"[vo_main][mus_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            f"loudnorm=I={strategy.target_lufs:.1f}:TP=-1.5:LRA=11[aout]"
        )
    else:
        audio_fc = (
            f"[0:a]aformat=sample_rates=44100:channel_layouts=stereo,apad=whole_dur={final_video_dur:.3f}[vo_main];"
            f"[1:a]aformat=sample_rates=44100:channel_layouts=stereo,volume={music_gain_db:.1f}dB,aloop=loop=-1:size=2e+09,atrim=0:{final_video_dur:.3f},asetpts=PTS-STARTPTS[mus];"
            f"[vo_main][mus]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            f"loudnorm=I={strategy.target_lufs:.1f}:TP=-1.5:LRA=11[aout]"
        )

    run_ffmpeg(
        [
            "-i",
            str(active_vo),
            "-i",
            str(music.audio_path),
            "-filter_complex",
            audio_fc,
            "-map",
            "[aout]",
            "-t",
            f"{final_video_dur:.3f}",
            "-ar",
            "48000",
            "-c:a",
            "pcm_s16le",
            str(mixed_audio),
        ]
    )

    # 4. Save clean un-subtitled master (used by 9:16 Shorts clipper to prevent double captions).
    clean_mp4 = edit_dir / "final_video_clean.mp4"
    run_ffmpeg(
        [
            "-i",
            str(active_video),
            "-i",
            str(mixed_audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(clean_mp4),
        ]
    )

    # 5. Burn high-contrast ASS subtitles when enabled and mux final H.264/AAC MP4.
    final_mp4 = edit_dir / "final_video.mp4"
    subtitles_burned = False
    if strategy.burn_subtitles and active_cues:
        ass_path = edit_dir / "subtitles.ass"
        write_ass_subtitles(
            active_cues,
            ass_path,
            play_res_x=project.width,
            play_res_y=project.height,
        )
        run_ffmpeg(
            [
                "-i",
                str(clean_mp4),
                "-vf",
                f"ass={escape_filter_path(ass_path)}",
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "copy",
                "-movflags",
                "+faststart",
                str(final_mp4),
            ]
        )
        subtitles_burned = True
    else:
        run_ffmpeg(["-i", str(clean_mp4), "-c", "copy", "-movflags", "+faststart", str(final_mp4)])

    probe = probe_media(final_mp4)
    measured_lufs = measure_integrated_lufs(final_mp4, target_lufs=strategy.target_lufs)

    adapters: list[ToolAdapterRecord] = [
        make_adapter(
            "ffmpeg",
            "FFmpeg Core Compositor",
            PipelineStageName.EDITING,
            mode="core",
            available=True,
            used=True,
            notes=f"transition={strategy.transition_type.value}, loudnorm={strategy.target_lufs}LUFS, ducking={strategy.enable_music_ducking}",
        ),
        make_adapter(
            "scarlet_silence_trim",
            "Scarlet-Inspired Silence/Pause Trimmer",
            PipelineStageName.EDITING,
            mode="core",
            available=True,
            used=silence_trim_applied,
            notes=f"Trimmed {len(trimmed_silences)} pauses ({trimmed_seconds_total:.2f}s)"
            if silence_trim_applied
            else "Disabled or no excess pauses detected",
        ),
    ]

    return EditResult(
        video_path=str(final_mp4),
        duration_s=round(probe.duration_s, 3),
        width=probe.width or project.width,
        height=probe.height or project.height,
        fps=probe.fps or project.fps,
        video_codec=probe.video_codec,
        audio_codec=probe.audio_codec,
        file_size_bytes=probe.file_size_bytes,
        transition_type=strategy.transition_type,
        silence_trim_applied=silence_trim_applied,
        trimmed_silences=trimmed_silences,
        trimmed_seconds_total=trimmed_seconds_total,
        ducking_applied=strategy.enable_music_ducking,
        subtitles_burned=subtitles_burned,
        loudnorm_applied=True,
        measured_lufs=measured_lufs,
        engine_used="ffmpeg",
        adapters=adapters,
    )
