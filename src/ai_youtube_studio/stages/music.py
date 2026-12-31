"""Stage 5 (Music): procedural mood-matched ambient/lo-fi soundtrack + ACE-Step adapter."""

from __future__ import annotations

import json
import os
import urllib.request
import wave
from pathlib import Path

import numpy as np

from ai_youtube_studio.integrations.ffmpeg_utils import find_binary, probe_media
from ai_youtube_studio.integrations.registry import is_http_endpoint_reachable, make_adapter
from ai_youtube_studio.schemas import (
    MusicTrack,
    PipelineStageName,
    ProjectSpec,
    ToolAdapterRecord,
    VideoScript,
)

SAMPLE_RATE_HZ = 44100

MOOD_CONFIG: dict[str, tuple[int, list[list[float]]]] = {
    # (bpm, 4-chord progression frequencies in Hz)
    "ambient_calm": (
        82,
        [
            [220.00, 261.63, 329.63, 392.00],  # Am7
            [174.61, 220.00, 261.63, 329.63],  # Fmaj7
            [130.81, 196.00, 246.94, 329.63],  # Cmaj7
            [196.00, 246.94, 293.66, 392.00],  # G
        ],
    ),
    "lofi_pulse": (
        92,
        [
            [196.00, 233.08, 293.66, 349.23],  # Gm7
            [174.61, 220.00, 261.63, 329.63],  # Fmaj7
            [155.56, 196.00, 233.08, 293.66],  # Ebmaj7
            [146.83, 220.00, 261.63, 329.63],  # Dm7
        ],
    ),
    "cinematic_drive": (
        112,
        [
            [146.83, 220.00, 293.66, 349.23],  # Dm
            [116.54, 174.61, 233.08, 293.66],  # Bb
            [130.81, 196.00, 261.63, 329.63],  # C
            [110.00, 164.81, 220.00, 261.63],  # Am
        ],
    ),
}


def _try_ace_step(prompt: str, duration_s: float, out_wav: Path) -> bool:
    url = os.environ.get("ACE_STEP_URL", "").rstrip("/")
    if not url or not is_http_endpoint_reachable(url):
        return False
    payload = json.dumps({"prompt": prompt, "duration": duration_s}).encode("utf-8")
    req = urllib.request.Request(
        f"{url}/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = resp.read()
        if len(data) > 1000:
            out_wav.write_bytes(data)
            return True
    except OSError:
        return False
    return False


def _generate_procedural_music(
    duration_s: float,
    mood: str,
    bpm: int,
    chords: list[list[float]],
    seed: int,
) -> np.ndarray:
    """Generate stereo ambient/lo-fi/cinematic music bed using pure NumPy."""
    rng = np.random.default_rng(seed)
    n_samples = max(SAMPLE_RATE_HZ, int(round(duration_s * SAMPLE_RATE_HZ)))
    t = np.arange(n_samples, dtype=np.float32) / float(SAMPLE_RATE_HZ)

    beat_s = 60.0 / float(bpm)
    bar_s = beat_s * 4.0

    left = np.zeros(n_samples, dtype=np.float32)
    right = np.zeros(n_samples, dtype=np.float32)

    # Render smooth overlapping chord pads bar by bar.
    bar_samples = max(1, int(round(bar_s * SAMPLE_RATE_HZ)))
    total_bars = max(1, int(np.ceil(n_samples / bar_samples)))
    for bar_idx in range(total_bars):
        start = bar_idx * bar_samples
        end = min(n_samples, start + bar_samples)
        length = end - start
        if length <= 0:
            break
        local_t = np.arange(length, dtype=np.float32) / float(SAMPLE_RATE_HZ)
        chord = chords[bar_idx % len(chords)]

        # Soft swelling envelope per bar.
        attack = min(int(0.45 * SAMPLE_RATE_HZ), length // 3)
        release = min(int(0.55 * SAMPLE_RATE_HZ), length // 3)
        env = np.ones(length, dtype=np.float32)
        if attack > 0:
            env[:attack] = np.linspace(0.0, 1.0, attack, dtype=np.float32) ** 0.8
        if release > 0:
            env[-release:] = np.linspace(1.0, 0.08, release, dtype=np.float32)

        pad_l = np.zeros(length, dtype=np.float32)
        pad_r = np.zeros(length, dtype=np.float32)
        for note_i, freq in enumerate(chord):
            detune = 1.003 if note_i % 2 == 0 else 0.997
            osc_l = np.sin(2.0 * np.pi * freq * local_t) + 0.25 * np.sin(2.0 * np.pi * freq * 2.0 * local_t)
            osc_r = np.sin(2.0 * np.pi * freq * detune * local_t) + 0.22 * np.sin(
                2.0 * np.pi * freq * detune * 2.0 * local_t
            )
            weight = 0.24 / len(chord) if note_i > 0 else 0.14
            pad_l += (osc_l * weight).astype(np.float32)
            pad_r += (osc_r * weight).astype(np.float32)

        # Warm sub bass anchoring the root note.
        root = chord[0] * 0.5
        bass_pulse = 0.65 + 0.35 * np.cos(2.0 * np.pi * (1.0 / beat_s) * local_t)
        bass = 0.18 * np.sin(2.0 * np.pi * root * local_t) * bass_pulse
        left[start:end] += (pad_l + bass) * env
        right[start:end] += (pad_r + bass) * env

        # Gentle melodic arpeggio / bell motif scaled by mood.
        step_s = beat_s * (0.5 if mood == "cinematic_drive" else 1.0)
        step_samples = max(64, int(step_s * SAMPLE_RATE_HZ))
        for step_idx in range(int(bar_s / step_s)):
            pos = start + step_idx * step_samples
            if pos >= n_samples:
                break
            freq = chord[(step_idx + bar_idx) % len(chord)] * (2.0 if mood != "ambient_calm" else 1.0)
            note_len = min(int(0.42 * SAMPLE_RATE_HZ), n_samples - pos)
            nt = np.arange(note_len, dtype=np.float32) / float(SAMPLE_RATE_HZ)
            bell = np.sin(2.0 * np.pi * freq * nt) * np.exp(-nt * 6.0)
            gain = 0.08 if mood == "cinematic_drive" else 0.055
            pan = 0.35 + 0.3 * (step_idx % 2)
            left[pos : pos + note_len] += (bell * gain * (1.0 - pan * 0.5)).astype(np.float32)
            right[pos : pos + note_len] += (bell * gain * (0.5 + pan * 0.5)).astype(np.float32)

    # Subtle rhythmic kick/shaker pulse for lofi_pulse and cinematic_drive.
    if mood in ("lofi_pulse", "cinematic_drive"):
        beat_samples = max(1, int(round(beat_s * SAMPLE_RATE_HZ)))
        kick_len = min(int(0.16 * SAMPLE_RATE_HZ), beat_samples)
        kt = np.arange(kick_len, dtype=np.float32) / float(SAMPLE_RATE_HZ)
        kick_freq = 48.0 + 75.0 * np.exp(-kt * 28.0)
        kick = 0.24 * np.sin(2.0 * np.pi * np.cumsum(kick_freq) / SAMPLE_RATE_HZ) * np.exp(-kt * 16.0)
        for beat_pos in range(0, n_samples, beat_samples):
            beat_num = (beat_pos // beat_samples) % 4
            if beat_num in (0, 2) or mood == "cinematic_drive":
                end = min(n_samples, beat_pos + kick_len)
                left[beat_pos:end] += kick[: end - beat_pos]
                right[beat_pos:end] += kick[: end - beat_pos]
            # Soft filtered hat tick on off-beats.
            hat_pos = beat_pos + beat_samples // 2
            hat_len = min(int(0.035 * SAMPLE_RATE_HZ), max(0, n_samples - hat_pos))
            if hat_len > 8:
                ht = np.arange(hat_len, dtype=np.float32) / float(SAMPLE_RATE_HZ)
                noise = rng.standard_normal(hat_len).astype(np.float32)
                hat = noise * np.exp(-ht * 90.0) * 0.025
                left[hat_pos : hat_pos + hat_len] += hat
                right[hat_pos : hat_pos + hat_len] += hat

    # Subtle stereo movement & smooth fade-in / fade-out.
    sway = 0.92 + 0.08 * np.sin(2.0 * np.pi * 0.11 * t)
    left *= sway
    right *= 1.84 - sway

    fade_in = min(int(1.0 * SAMPLE_RATE_HZ), n_samples // 6)
    fade_out = min(int(2.0 * SAMPLE_RATE_HZ), n_samples // 5)
    if fade_in > 0:
        curve = np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
        left[:fade_in] *= curve
        right[:fade_in] *= curve
    if fade_out > 0:
        curve = np.linspace(1.0, 0.0, fade_out, dtype=np.float32)
        left[-fade_out:] *= curve
        right[-fade_out:] *= curve

    stereo = np.stack([left, right], axis=1)
    peak = float(np.max(np.abs(stereo)))
    if peak > 0.78:
        stereo *= 0.78 / peak
    return stereo


def _write_wav_stereo(stereo: np.ndarray, path: Path, sample_rate: int = SAMPLE_RATE_HZ) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(stereo * 32767.0, -32768.0, 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())


def run_music_stage(
    project: ProjectSpec,
    script: VideoScript,
    total_duration_s: float,
    work_dir: Path,
) -> MusicTrack:
    """Generate mood-matched background music WAV or bridge to ACE-Step when available."""
    music_dir = work_dir / "music"
    music_dir.mkdir(parents=True, exist_ok=True)
    out_wav = music_dir / "background_music.wav"

    mood = project.strategy.music_mood
    bpm, chords = MOOD_CONFIG.get(mood, MOOD_CONFIG["ambient_calm"])
    safe_duration = max(3.0, float(total_duration_s))

    ace_url = os.environ.get("ACE_STEP_URL", "")
    ace_avail = bool(find_binary("ace-step") or find_binary("acestep")) or (
        bool(ace_url) and is_http_endpoint_reachable(ace_url)
    )
    used_ace = False
    if ace_avail and _try_ace_step(f"{mood} explainer music for {script.title}", safe_duration, out_wav):
        used_ace = True
        engine = "ace-step"
    else:
        seed = abs(hash(f"{project.project_id}:{mood}:{script.title}")) % (2**31)
        stereo = _generate_procedural_music(safe_duration, mood, bpm, chords, seed=seed)
        _write_wav_stereo(stereo, out_wav, SAMPLE_RATE_HZ)
        engine = "procedural-ambient-synth"

    probe = probe_media(out_wav)
    duration_actual = round(max(probe.duration_s, safe_duration if not used_ace else probe.duration_s), 3)

    adapters: list[ToolAdapterRecord] = [
        make_adapter(
            "ace_step",
            "ACE-Step Music Adapter",
            PipelineStageName.MUSIC,
            mode="adapter",
            available=ace_avail,
            used=used_ace,
            notes="Optional local HTTP/CLI music generation via ACE_STEP_URL",
        ),
        make_adapter(
            "procedural_ambient_synth",
            "Procedural NumPy Ambient/Lo-Fi Synth",
            PipelineStageName.MUSIC,
            mode="fallback",
            available=True,
            used=not used_ace,
            notes=f"Generated {mood} stereo bed at {bpm} BPM with chord pads and rhythmic pulse",
        ),
    ]

    return MusicTrack(
        audio_path=str(out_wav),
        duration_s=duration_actual,
        sample_rate_hz=SAMPLE_RATE_HZ,
        bpm=bpm,
        mood=mood,
        engine_used=engine,
        adapters=adapters,
    )
