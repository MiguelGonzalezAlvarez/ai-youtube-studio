"""Export runnable scaffolds for optional external motion-graphics tools."""

from __future__ import annotations

import json
from pathlib import Path

from ai_youtube_studio.schemas import ProjectSpec, VideoScript


def _export_manim_scaffold(script: VideoScript, out_dir: Path) -> Path:
    path = out_dir / "manim_scene.py"
    scenes_json = json.dumps(
        [
            {
                "id": s.scene_id,
                "headline": s.headline,
                "duration": s.estimated_duration_s,
                "bullets": s.bullet_points[:4],
                "accent": s.accent_color,
            }
            for s in script.scenes
        ],
        ensure_ascii=False,
        indent=2,
    )
    content = f'''"""Auto-generated Manim Community scaffold for: {script.title}."""

from __future__ import annotations

try:
    from manim import DOWN, UP, FadeIn, FadeOut, Scene, Text, VGroup
except ImportError as exc:
    raise SystemExit("Install manim (`pip install manim`) to render this scaffold.") from exc

SCENES = {scenes_json}


class ExplainerScene(Scene):
    """Render each VideoScript scene sequentially as clean kinetic cards."""

    def construct(self) -> None:
        self.camera.background_color = "#0F172A"
        for scene in SCENES:
            title = Text(scene["headline"], font_size=44, color=scene["accent"]).to_edge(UP, buff=1.0)
            bullets = VGroup(
                *[Text(f"• {{b}}", font_size=26, color="#E2E8F0") for b in scene["bullets"]]
            ).arrange(DOWN, aligned_edge=UP, buff=0.35)
            bullets.next_to(title, DOWN, buff=0.7)
            self.play(FadeIn(title, shift=UP * 0.2), run_time=0.5)
            if len(bullets) > 0:
                self.play(FadeIn(bullets, lag_ratio=0.15), run_time=0.6)
            self.wait(max(0.5, float(scene["duration"]) - 1.5))
            self.play(FadeOut(title), FadeOut(bullets), run_time=0.4)
'''
    path.write_text(content, encoding="utf-8")
    return path


def _export_remotion_scaffold(project: ProjectSpec, script: VideoScript, out_dir: Path) -> Path:
    proj_dir = out_dir / "remotion_project"
    src_dir = proj_dir / "src"
    src_dir.mkdir(parents=True, exist_ok=True)

    fps = project.fps
    frame_counts: list[int] = []
    scenes_payload: list[dict[str, object]] = []
    for s in script.scenes:
        frames = max(24, round(s.estimated_duration_s * fps))
        frame_counts.append(frames)
        scenes_payload.append(
            {
                "sceneId": s.scene_id,
                "headline": s.headline,
                "narration": s.narration,
                "visualType": s.visual_type.value,
                "bullets": s.bullet_points,
                "dataPoints": [dp.model_dump() for dp in s.data_points],
                "accentColor": s.accent_color,
                "durationInFrames": frames,
            }
        )
    total_frames = sum(frame_counts)

    (proj_dir / "package.json").write_text(
        json.dumps(
            {
                "name": f"{project.project_id}-remotion",
                "private": True,
                "scripts": {
                    "studio": "remotion studio src/index.ts",
                    "render": "remotion render src/index.ts ExplainerVideo out/video.mp4",
                },
                "dependencies": {
                    "react": "^18.2.0",
                    "react-dom": "^18.2.0",
                    "remotion": "^4.0.0",
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (src_dir / "scenes.json").write_text(
        json.dumps({"title": script.title, "fps": fps, "scenes": scenes_payload}, ensure_ascii=False, indent=2)
        + "\n",
        encoding="utf-8",
    )
    (src_dir / "index.ts").write_text(
        'import { registerRoot } from "remotion";\nimport { RemotionRoot } from "./Root";\nregisterRoot(RemotionRoot);\n',
        encoding="utf-8",
    )
    (src_dir / "Root.tsx").write_text(
        f"""import React from "react";
import {{ Composition }} from "remotion";
import {{ ExplainerVideo }} from "./ExplainerVideo";

export const RemotionRoot: React.FC = () => (
  <Composition
    id="ExplainerVideo"
    component={{ExplainerVideo}}
    durationInFrames={{{total_frames}}}
    fps={{{fps}}}
    width={{{project.width}}}
    height={{{project.height}}}
  />
);
""",
        encoding="utf-8",
    )
    (src_dir / "ExplainerVideo.tsx").write_text(
        """import React from "react";
import { AbsoluteFill, Series, useCurrentFrame, interpolate } from "remotion";
import data from "./scenes.json";

const SceneCard: React.FC<{ headline: string; accentColor: string; bullets: string[] }> = ({
  headline,
  accentColor,
  bullets,
}) => {
  const frame = useCurrentFrame();
  const opacity = interpolate(frame, [0, 12], [0, 1], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill
      style={{
        background: "linear-gradient(135deg, #0F172A 0%, #1E293B 100%)",
        color: "#F8FAFC",
        padding: 72,
        fontFamily: "Inter, sans-serif",
        opacity,
      }}
    >
      <div style={{ width: 96, height: 8, backgroundColor: accentColor, marginBottom: 28 }} />
      <h1 style={{ fontSize: 58, margin: 0, lineHeight: 1.1 }}>{headline}</h1>
      <ul style={{ marginTop: 36, fontSize: 30, lineHeight: 1.5, color: "#CBD5E1" }}>
        {bullets.map((b, i) => (
          <li key={i}>{b}</li>
        ))}
      </ul>
    </AbsoluteFill>
  );
};

export const ExplainerVideo: React.FC = () => (
  <Series>
    {data.scenes.map((scene) => (
      <Series.Sequence key={scene.sceneId} durationInFrames={scene.durationInFrames}>
        <SceneCard
          headline={scene.headline}
          accentColor={scene.accentColor}
          bullets={scene.bullets}
        />
      </Series.Sequence>
    ))}
  </Series>
);
""",
        encoding="utf-8",
    )
    return proj_dir


def _export_hyperframes_scaffold(project: ProjectSpec, script: VideoScript, out_dir: Path) -> Path:
    hf_dir = out_dir / "hyperframes_composition"
    hf_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "engine": "hyperframes",
        "width": project.width,
        "height": project.height,
        "fps": project.fps,
        "title": script.title,
        "scenes": [s.model_dump(mode="json") for s in script.scenes],
    }
    (hf_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    html = f"""<!doctype html>
<html lang="{script.language}">
<head>
  <meta charset="utf-8" />
  <title>{script.title} — HyperFrames Scaffold</title>
  <style>
    body {{ margin: 0; background: #0f172a; color: #f8fafc; font-family: "Noto Sans", sans-serif; display: grid; place-items: center; min-height: 100vh; }}
    .stage {{ width: {project.width}px; height: {project.height}px; max-width: 100vw; background: radial-gradient(circle at 20% 20%, #1e3a8a, #0f172a 65%); padding: 64px; box-sizing: border-box; }}
    .pill {{ display: inline-block; background: #facc15; color: #0f172a; font-weight: 800; padding: 6px 14px; border-radius: 999px; font-size: 16px; }}
    h1 {{ font-size: 56px; margin: 24px 0 12px; }}
    p {{ font-size: 24px; color: #cbd5e1; max-width: 820px; }}
  </style>
</head>
<body>
  <main class="stage">
    <span class="pill">{project.brand_name}</span>
    <h1>{script.title}</h1>
    <p>{script.summary}</p>
  </main>
</body>
</html>
"""
    (hf_dir / "index.html").write_text(html, encoding="utf-8")
    return hf_dir


def _export_threejs_scaffold(project: ProjectSpec, script: VideoScript, out_dir: Path) -> Path:
    three_dir = out_dir / "threejs_preview"
    three_dir.mkdir(parents=True, exist_ok=True)
    html = f"""<!doctype html>
<html lang="{script.language}">
<head>
  <meta charset="utf-8" />
  <title>{script.title} — Three.js 3D Preview</title>
  <style>body {{ margin: 0; overflow: hidden; background: #0b1120; color: #e2e8f0; font-family: sans-serif; }} #hud {{ position: fixed; top: 24px; left: 24px; }}</style>
</head>
<body>
  <div id="hud"><strong>{project.brand_name}</strong> · {len(script.scenes)} scenes ready for WebGL export</div>
  <canvas id="scene"></canvas>
  <script>
    window.__STUDIO_SCENES__ = {json.dumps([s.headline for s in script.scenes], ensure_ascii=False)};
    const canvas = document.getElementById("scene");
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
  </script>
</body>
</html>
"""
    path = three_dir / "index.html"
    path.write_text(html, encoding="utf-8")
    return path


def _export_blender_scaffold(project: ProjectSpec, script: VideoScript, out_dir: Path) -> Path:
    path = out_dir / "blender_scene.py"
    path.write_text(
        f'''"""Auto-generated Blender headless bpy scaffold for: {script.title}."""

try:
    import bpy
except ImportError as exc:
    raise SystemExit("Run inside Blender: blender --background --python blender_scene.py") from exc

scene = bpy.context.scene
scene.render.resolution_x = {project.width}
scene.render.resolution_y = {project.height}
scene.render.fps = {project.fps}
bpy.ops.mesh.primitive_plane_add(size=12)
bpy.ops.object.text_add(location=(0, 0, 1.5))
bpy.context.active_object.data.body = {script.title!r}
''',
        encoding="utf-8",
    )
    return path


def export_external_scaffolds(
    project: ProjectSpec,
    script: VideoScript,
    work_dir: Path,
) -> dict[str, str]:
    """Generate runnable project scaffolds for adopted external tools."""
    out_dir = work_dir / "external_scaffolds"
    out_dir.mkdir(parents=True, exist_ok=True)

    explainer_path = out_dir / "explainer_spec.json"
    explainer_path.write_text(
        json.dumps(
            {
                "project": project.model_dump(mode="json"),
                "script": script.model_dump(mode="json"),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    manim_path = _export_manim_scaffold(script, out_dir)
    remotion_dir = _export_remotion_scaffold(project, script, out_dir)
    hf_dir = _export_hyperframes_scaffold(project, script, out_dir)
    three_path = _export_threejs_scaffold(project, script, out_dir)
    blender_path = _export_blender_scaffold(project, script, out_dir)

    return {
        "explainer_video": str(explainer_path),
        "manim": str(manim_path),
        "remotion": str(remotion_dir),
        "hyperframes": str(hf_dir),
        "threejs": str(three_path),
        "blender_mcp": str(blender_path),
    }
