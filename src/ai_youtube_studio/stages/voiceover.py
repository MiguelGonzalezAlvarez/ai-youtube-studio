"""Stage 4 (Voiceover): multi-backend narration WAV and timed SRT generator."""

from __future__ import annotations

import asyncio
import math
import os
import re
import subprocess
import urllib.request
import wave
from pathlib import Path

import numpy as np

from ai_youtube_studio.integrations.ffmpeg_utils import (
    find_binary,
    probe_media,
    run_ffmpeg,
    write_srt,
)
from ai_youtube_studio.integrations.registry import is_http_endpoint_reachable, make_adapter
from ai_youtube_studio.schemas import (
    PipelineStageName,
    ProjectSpec,
    SceneSpec,
    SubtitleCue,
    ToolAdapterRecord,
    VideoScript,
    VoiceoverTrack,
)

SAMPLE_RATE_HZ = 24000
WORDS_PER_SECOND = 2.55


def _chunk_caption_text(text: str, max_words: int = 8, max_chars: int = 58) -> list[str]:
    """Split narration text into readable subtitle chunks of 1-2 short lines."""
    words = text.split()
    if not words:
        return []
    chunks: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join([*current, word])
        if current and (len(current) >= max_words or len(candidate) > max_chars):
            chunks.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        chunks.append(" ".join(current))

    formatted: list[str] = []
    for chunk in chunks:
        if len(chunk) <= 34:
            formatted.append(chunk)
        else:
            parts = chunk.split()
            mid = max(1, len(parts) // 2)
            formatted.append(f"{' '.join(parts[:mid])}\n{' '.join(parts[mid:])}")
    return formatted


def _estimate_scene_speech_duration(scene: SceneSpec) -> float:
    words = max(1, len(scene.narration.split()))
    by_words = max(2.8, words / WORDS_PER_SECOND)
    # Keep close to script's estimated duration so visuals and voice stay balanced.
    return round(max(by_words, min(scene.estimated_duration_s, by_words * 1.35 + 1.2)), 3)


def _synthesize_cadence_segment(
    text: str,
    target_duration_s: float,
    seed: int,
    sample_rate: int = SAMPLE_RATE_HZ,
) -> np.ndarray:
    """Synthesize warm speech-cadence audio offline with natural word pauses.

    Generates gentle formant-filtered harmonic syllables matching clause rhythm so
    FFmpeg silencedetect, sidechaincompress, and loudnorm operate on real dynamics.
    """
    rng = np.random.default_rng(seed)
    n_samples = max(1, int(round(target_duration_s * sample_rate)))
    signal = np.zeros(n_samples, dtype=np.float32)

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    if not sentences:
        sentences = [text.strip() or "audio"]

    # Reserve intentional sentence gaps & a short breathing tail so pause trimming works realistically.
    tail_pause_s = 0.55 if target_duration_s >= 4.0 else 0.25
    sentence_gap_s = 0.38 if len(sentences) > 1 else 0.0
    usable_s = max(1.0, target_duration_s - tail_pause_s - sentence_gap_s * (len(sentences) - 1))

    total_words = max(1, sum(max(1, len(s.split())) for s in sentences))
    cursor = int(0.12 * sample_rate)

    base_f0 = 152.0 + float(rng.uniform(-12.0, 18.0))
    for s_idx, sentence in enumerate(sentences):
        words = sentence.split()
        s_dur = usable_s * (max(1, len(words)) / total_words)
        w_dur = s_dur / max(1, len(words))

        for w_idx, word in enumerate(words):
            clean = re.sub(r"[^a-zA-ZáéíóúÁÉÍÓÚñÑ0-9]", "", word)
            syllables = max(1, min(4, math.ceil(len(clean) / 2.8)))
            word_len_s = max(0.08, w_dur * 0.84)
            syl_len_s = word_len_s / syllables
            # Slight downward cadence toward sentence ends.
            progress = w_idx / max(1, len(words) - 1)
            pitch = base_f0 * (1.08 - 0.14 * progress + float(rng.uniform(-0.04, 0.04)))

            for syl in range(syllables):
                syl_samples = max(64, int(syl_len_s * sample_rate))
                end = min(n_samples, cursor + syl_samples)
                actual = end - cursor
                if actual <= 0:
                    break
                t = np.arange(actual, dtype=np.float32) / float(sample_rate)
                # Subtle pitch glide inside syllable.
                f_inst = pitch * (1.0 + 0.06 * np.sin(2.0 * np.pi * 2.5 * t) + 0.02 * (syl % 2))
                phase = 2.0 * np.pi * np.cumsum(f_inst) / float(sample_rate)
                # Warm vowel-like formant blend (low fundamental + softened upper harmonics).
                tone = (
                    0.50 * np.sin(phase)
                    + 0.28 * np.sin(2.0 * phase + 0.3)
                    + 0.14 * np.sin(3.0 * phase + 0.8)
                    + 0.06 * np.sin(4.0 * phase + 1.1)
                )
                # Soft attack/release window to prevent clicks (clamp float32 sin(pi) >= 0).
                env = np.maximum(0.0, np.sin(np.linspace(0.0, np.pi, actual, dtype=np.float32))) ** 0.7
                stress = 1.0 if (syl == 0 and len(clean) >= 4) else 0.78
                signal[cursor:end] += (tone * env * 0.42 * stress).astype(np.float32)
                cursor += syl_samples + int(0.018 * sample_rate)

            cursor += max(0, int(w_dur * 0.16 * sample_rate))

        if s_idx < len(sentences) - 1:
            cursor += int(sentence_gap_s * sample_rate)

    # Gentle low-amplitude fade-in/out & peak limit.
    fade = min(int(0.03 * sample_rate), n_samples // 8)
    if fade > 0:
        signal[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
        signal[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    peak = float(np.max(np.abs(signal)))
    if peak > 0.88:
        signal *= 0.88 / peak
    return signal


def _write_wav_mono(samples: np.ndarray, path: Path, sample_rate: int = SAMPLE_RATE_HZ) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(samples * 32767.0, -32768.0, 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())


def _read_wav_as_mono_float(path: Path, target_sr: int = SAMPLE_RATE_HZ) -> np.ndarray:
    """Convert any audio file via ffmpeg into normalized mono PCM float32 array."""
    tmp_wav = path.with_suffix(".norm.wav")
    run_ffmpeg(
        [
            "-i",
            str(path),
            "-ac",
            "1",
            "-ar",
            str(target_sr),
            "-c:a",
            "pcm_s16le",
            str(tmp_wav),
        ]
    )
    with wave.open(str(tmp_wav), "rb") as wf:
        frames = wf.readframes(wf.getnframes())
    tmp_wav.unlink(missing_ok=True)
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0


def _try_espeak(text: str, language: str, out_wav: Path) -> bool:
    binary = find_binary("espeak-ng") or find_binary("espeak")
    if not binary:
        return False
    voice = "es" if language.startswith("es") else "en"
    proc = subprocess.run(
        [binary, "-v", voice, "-s", "158", "-w", str(out_wav), text],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0 and out_wav.is_file() and out_wav.stat().st_size > 100


def _try_piper(text: str, out_wav: Path) -> bool:
    binary = find_binary("piper")
    model = os.environ.get("PIPER_MODEL_PATH", "")
    if not binary or not model or not Path(model).is_file():
        return False
    proc = subprocess.run(
        [binary, "--model", model, "--output_file", str(out_wav)],
        input=text,
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0 and out_wav.is_file() and out_wav.stat().st_size > 100


def _try_voicebox(text: str, language: str, out_wav: Path) -> bool:
    url = os.environ.get("VOICEBOX_URL", "").rstrip("/")
    if not url or not is_http_endpoint_reachable(url):
        return False
    import json

    endpoint = f"{url}/synthesize"
    payload = json.dumps({"text": text, "language": language}).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read()
        if len(data) > 200:
            out_wav.write_bytes(data)
            return True
    except OSError:
        return False
    return False


def _try_edge_tts(text: str, language: str, out_mp3: Path) -> bool:
    if os.environ.get("AI_STUDIO_ALLOW_NETWORK_TTS") != "1":
        return False
    try:
        import edge_tts  # type: ignore[import-not-found]
    except ImportError:
        return False
    voice = "es-ES-AlvaroNeural" if language.startswith("es") else "en-US-AndrewNeural"

    async def _run() -> None:
        comm = edge_tts.Communicate(text, voice)
        await comm.save(str(out_mp3))

    try:
        asyncio.run(_run())
        return out_mp3.is_file() and out_mp3.stat().st_size > 200
    except Exception:
        return False


def run_voiceover_stage(
    project: ProjectSpec,
    script: VideoScript,
    work_dir: Path,
) -> VoiceoverTrack:
    """Synthesize scene-aligned narration audio and timed SRT subtitle cues."""
    vo_dir = work_dir / "voiceover"
    vo_dir.mkdir(parents=True, exist_ok=True)

    voicebox_avail = bool(os.environ.get("VOICEBOX_URL")) and is_http_endpoint_reachable(
        os.environ.get("VOICEBOX_URL", "")
    )
    piper_avail = bool(find_binary("piper") and os.environ.get("PIPER_MODEL_PATH"))
    espeak_avail = bool(find_binary("espeak-ng") or find_binary("espeak"))
    allow_net = os.environ.get("AI_STUDIO_ALLOW_NETWORK_TTS") == "1"

    scene_arrays: list[np.ndarray] = []
    scene_timings: dict[str, tuple[float, float]] = {}
    cues: list[SubtitleCue] = []
    engines_used: list[str] = []
    cursor_s = 0.0
    cue_idx = 1
    inter_scene_gap_s = 0.58  # Deliberate pause cushion (trimmed cleanly in Iter 2/3).
    gap_samples = np.zeros(int(inter_scene_gap_s * SAMPLE_RATE_HZ), dtype=np.float32)

    for idx, scene in enumerate(script.scenes):
        seg_wav = vo_dir / f"{scene.scene_id}.wav"
        seg_mp3 = vo_dir / f"{scene.scene_id}.mp3"
        audio: np.ndarray | None = None
        engine = "procedural-cadence-synth"

        if voicebox_avail and _try_voicebox(scene.narration, project.language, seg_wav):
            audio = _read_wav_as_mono_float(seg_wav)
            engine = "voicebox"
        elif piper_avail and _try_piper(scene.narration, seg_wav):
            audio = _read_wav_as_mono_float(seg_wav)
            engine = "piper"
        elif allow_net and _try_edge_tts(scene.narration, project.language, seg_mp3):
            audio = _read_wav_as_mono_float(seg_mp3)
            engine = "edge-tts"
        elif espeak_avail and _try_espeak(scene.narration, project.language, seg_wav):
            audio = _read_wav_as_mono_float(seg_wav)
            engine = "espeak-ng"

        if audio is None or audio.size < SAMPLE_RATE_HZ // 4:
            target_dur = _estimate_scene_speech_duration(scene)
            audio = _synthesize_cadence_segment(
                scene.narration,
                target_duration_s=target_dur,
                seed=abs(hash(f"{project.project_id}:{scene.scene_id}")) % (2**31),
            )
            engine = "procedural-cadence-synth"

        engines_used.append(engine)
        speech_dur_s = round(audio.size / float(SAMPLE_RATE_HZ), 3)
        include_gap = idx < len(script.scenes) - 1
        total_seg_dur_s = round(speech_dur_s + (inter_scene_gap_s if include_gap else 0.0), 3)

        scene_start = round(cursor_s, 3)
        scene_end = round(cursor_s + total_seg_dur_s, 3)
        scene_timings[scene.scene_id] = (scene_start, scene_end)

        # Build word-proportioned subtitle cues within the spoken region of the scene.
        chunks = _chunk_caption_text(scene.narration)
        if chunks:
            usable_cue_dur = max(1.2, speech_dur_s - 0.15)
            weights = [max(1, len(c.split())) for c in chunks]
            weight_sum = float(sum(weights))
            local_t = 0.08
            for c_text, weight in zip(chunks, weights, strict=True):
                c_dur = usable_cue_dur * (weight / weight_sum)
                cues.append(
                    SubtitleCue(
                        index=cue_idx,
                        scene_id=scene.scene_id,
                        start_s=round(scene_start + local_t, 3),
                        end_s=round(min(scene_end - 0.05, scene_start + local_t + c_dur), 3),
                        text=c_text,
                    )
                )
                cue_idx += 1
                local_t += c_dur

        scene_arrays.append(audio)
        if include_gap:
            scene_arrays.append(gap_samples)
        cursor_s += total_seg_dur_s

    combined = np.concatenate(scene_arrays) if scene_arrays else np.zeros(SAMPLE_RATE_HZ, dtype=np.float32)
    out_wav = vo_dir / "voiceover.wav"
    _write_wav_mono(combined, out_wav, SAMPLE_RATE_HZ)

    srt_path = vo_dir / "subtitles.srt"
    write_srt(cues, srt_path)

    primary_engine = engines_used[0] if len(set(engines_used)) == 1 else "hybrid-tts"
    probe = probe_media(out_wav)
    duration_s = round(max(probe.duration_s, combined.size / float(SAMPLE_RATE_HZ)), 3)

    adapters: list[ToolAdapterRecord] = [
        make_adapter(
            "voicebox",
            "Voicebox Local TTS Bridge",
            PipelineStageName.VOICEOVER,
            mode="adapter",
            available=voicebox_avail,
            used=(primary_engine == "voicebox"),
            notes="Optional local HTTP bridge via VOICEBOX_URL",
        ),
        make_adapter(
            "piper",
            "Piper Neural TTS",
            PipelineStageName.VOICEOVER,
            mode="adapter",
            available=piper_avail,
            used=(primary_engine == "piper"),
            notes="Requires piper binary and PIPER_MODEL_PATH",
        ),
        make_adapter(
            "espeak_ng",
            "eSpeak NG Offline TTS",
            PipelineStageName.VOICEOVER,
            mode="adapter",
            available=espeak_avail,
            used=(primary_engine == "espeak-ng"),
            notes="Offline formant speech fallback",
        ),
        make_adapter(
            "procedural_cadence_synth",
            "Procedural Cadence Voiceover Synth",
            PipelineStageName.VOICEOVER,
            mode="fallback",
            available=True,
            used=("procedural-cadence-synth" in engines_used),
            notes="Deterministic offline harmonic speech-cadence synthesis for zero-API Linux CI",
        ),
    ]

    return VoiceoverTrack(
        audio_path=str(out_wav),
        srt_path=str(srt_path),
        duration_s=duration_s,
        sample_rate_hz=SAMPLE_RATE_HZ,
        channels=1,
        engine_used=primary_engine,
        language=project.language,
        scene_timings=scene_timings,
        cues=cues,
        adapters=adapters,
    )
