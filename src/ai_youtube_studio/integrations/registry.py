"""Pluggable adapter registry probing core engines and optional open-source tools."""

from __future__ import annotations

import importlib.util
import os
import shutil
import urllib.request
from typing import Literal
from urllib.error import URLError

from ai_youtube_studio.schemas import PipelineStageName, ToolAdapterRecord


def _has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _has_bin(name: str) -> bool:
    return shutil.which(name) is not None


def is_http_endpoint_reachable(url: str, timeout_s: float = 0.6) -> bool:
    """Return True if an optional local HTTP service responds without error."""
    if not url:
        return False
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            status = getattr(resp, "status", 200)
            return int(status) < 500
    except (OSError, URLError, ValueError):
        return False


def make_adapter(
    tool_id: str,
    name: str,
    stage: PipelineStageName,
    *,
    mode: Literal["core", "adapter", "fallback"],
    available: bool,
    used: bool,
    notes: str = "",
) -> ToolAdapterRecord:
    """Create a validated ToolAdapterRecord instance."""
    return ToolAdapterRecord(
        tool_id=tool_id,
        name=name,
        stage=stage,
        mode=mode,
        available=available,
        used=used,
        notes=notes,
    )


def probe_adapters() -> list[ToolAdapterRecord]:
    """Probe the local machine truthfully for core engines and optional external tools."""
    ffmpeg_ok = _has_bin("ffmpeg") and _has_bin("ffprobe")
    pillow_ok = _has_module("PIL") and _has_module("numpy")
    manim_ok = _has_bin("manim") or _has_module("manim")
    node_ok = _has_bin("node") and _has_bin("npm")
    remotion_ok = node_ok and (_has_bin("remotion") or bool(os.environ.get("REMOTION_PROJECT_DIR")))
    hyperframes_ok = _has_bin("hyperframes") or bool(os.environ.get("HYPERFRAMES_BIN"))
    blender_ok = _has_bin("blender")
    threejs_ok = node_ok and bool(os.environ.get("THREEJS_RENDER_CMD"))
    espeak_ok = _has_bin("espeak-ng") or _has_bin("espeak")
    piper_ok = _has_bin("piper") and bool(os.environ.get("PIPER_MODEL_PATH"))
    edge_tts_ok = _has_module("edge_tts")
    voicebox_url = os.environ.get("VOICEBOX_URL", "")
    voicebox_ok = bool(voicebox_url) and is_http_endpoint_reachable(voicebox_url)
    ace_url = os.environ.get("ACE_STEP_URL", "")
    ace_ok = _has_bin("ace-step") or _has_bin("acestep") or (
        bool(ace_url) and is_http_endpoint_reachable(ace_url)
    )

    return [
        make_adapter(
            "ffmpeg",
            "FFmpeg Core Compositor",
            PipelineStageName.EDITING,
            mode="core",
            available=ffmpeg_ok,
            used=ffmpeg_ok,
            notes="xfade, silencedetect, sidechaincompress, ass, loudnorm, h264/aac",
        ),
        make_adapter(
            "pillow_numpy",
            "Pillow + NumPy Motion Graphics",
            PipelineStageName.ANIMATION,
            mode="core",
            available=pillow_ok,
            used=pillow_ok,
            notes="Built-in Vox/Kurzgesagt-style 16:9 renderer with charts & kinetic typography",
        ),
        make_adapter(
            "scarlet_silence_trim",
            "Scarlet-Inspired Silence/Pause Trimmer",
            PipelineStageName.EDITING,
            mode="core",
            available=ffmpeg_ok,
            used=False,
            notes="Native MIT FFmpeg silencedetect + jump cuts (replaces GUI-only Forward-Future/scarlet)",
        ),
        make_adapter(
            "neon_clipping",
            "NeonClipping-Inspired 9:16 Shorts Clipper",
            PipelineStageName.SHORTS,
            mode="core",
            available=ffmpeg_ok,
            used=False,
            notes="Native MIT 9:16 reframer with blurred backdrop & ASS captions (zero AGPL code embedded)",
        ),
        make_adapter(
            "explainer_video",
            "Explainer Video Blueprint Exporter",
            PipelineStageName.ANIMATION,
            mode="adapter",
            available=True,
            used=False,
            notes="Exports declarative scene blueprint JSON when export_external_scaffolds=True",
        ),
        make_adapter(
            "manim",
            "Manim Community",
            PipelineStageName.ANIMATION,
            mode="adapter",
            available=manim_ok,
            used=False,
            notes="Optional ManimCommunity/manim (-qm) renderer; exports runnable manim_scene.py scaffold",
        ),
        make_adapter(
            "remotion",
            "Remotion (React Video)",
            PipelineStageName.ANIMATION,
            mode="adapter",
            available=remotion_ok,
            used=False,
            notes="Optional external Remotion (dual license) scaffold exporter only; zero code embedded",
        ),
        make_adapter(
            "hyperframes",
            "HyperFrames",
            PipelineStageName.ANIMATION,
            mode="adapter",
            available=hyperframes_ok,
            used=False,
            notes="Optional HTML/CSS animation renderer; exports HyperFrames composition scaffold",
        ),
        make_adapter(
            "threejs",
            "Three.js 3D Preview",
            PipelineStageName.ANIMATION,
            mode="adapter",
            available=threejs_ok,
            used=False,
            notes="Optional WebGL 3D bridge; exports standalone HTML preview scaffold",
        ),
        make_adapter(
            "blender_mcp",
            "Blender Headless / MCP",
            PipelineStageName.ANIMATION,
            mode="adapter",
            available=blender_ok,
            used=False,
            notes="Optional 3D bpy script bridge; exports blender_scene.py scaffold",
        ),
        make_adapter(
            "voicebox",
            "Voicebox Local TTS Bridge",
            PipelineStageName.VOICEOVER,
            mode="adapter",
            available=voicebox_ok,
            used=False,
            notes="Optional jamiepine/voicebox HTTP bridge; set VOICEBOX_URL to enable",
        ),
        make_adapter(
            "piper",
            "Piper Neural TTS",
            PipelineStageName.VOICEOVER,
            mode="adapter",
            available=piper_ok,
            used=False,
            notes="Requires piper binary and PIPER_MODEL_PATH env var",
        ),
        make_adapter(
            "espeak_ng",
            "eSpeak NG Offline TTS",
            PipelineStageName.VOICEOVER,
            mode="adapter",
            available=espeak_ok,
            used=False,
            notes="Offline formant speech synthesizer fallback when installed",
        ),
        make_adapter(
            "edge_tts",
            "edge-tts (Optional Network Neural TTS)",
            PipelineStageName.VOICEOVER,
            mode="adapter",
            available=edge_tts_ok,
            used=False,
            notes="Opt-in via AI_STUDIO_ALLOW_NETWORK_TTS=1 when edge-tts is installed",
        ),
        make_adapter(
            "ace_step",
            "ACE-Step Music Adapter",
            PipelineStageName.MUSIC,
            mode="adapter",
            available=ace_ok,
            used=False,
            notes="Optional ACE-Music/ACE-Step-1.5 bridge (ACE_STEP_URL); falls back to procedural synth",
        ),
        make_adapter(
            "procedural_audio",
            "Procedural NumPy Audio Engine",
            PipelineStageName.MUSIC,
            mode="fallback",
            available=_has_module("numpy"),
            used=False,
            notes="Offline deterministic cadence voiceover and ambient lo-fi/cinematic music generator",
        ),
    ]
