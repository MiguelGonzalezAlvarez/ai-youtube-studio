"""Command-line entrypoint (`ai-studio`) for ai-youtube-studio."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from ai_youtube_studio.schemas import PipelineManifest, ProjectSpec, StrategyProfile, VisualStyle
from ai_youtube_studio.stages.repurpose import breakdown_video, repurpose_post_to_idea


def _default_catalog_path() -> Path:
    candidates = [
        Path.cwd() / "data" / "tools_catalog.json",
        Path(__file__).resolve().parents[2] / "data" / "tools_catalog.json",
    ]
    for cand in candidates:
        if cand.exists():
            return cand
    return candidates[0]


def _cmd_init(args: argparse.Namespace) -> int:
    strategy = _strategy_for_preset(args.preset)
    spec = ProjectSpec(
        project_id=args.project_id,
        topic=args.topic,
        language=args.language,
        target_duration_s=args.duration,
        width=args.width,
        height=args.height,
        fps=args.fps,
        output_dir=args.output_dir,
        strategy=strategy,
    )
    out_path = Path(args.config)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(spec.model_dump(mode="json"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Proyecto inicializado en: {out_path}")
    return 0


def _strategy_for_preset(preset: int) -> StrategyProfile:
    from ai_youtube_studio.agentic_loop import build_strategy_for_iteration

    strategy, _ = build_strategy_for_iteration(preset)
    return strategy


def _load_project_from_args(args: argparse.Namespace) -> ProjectSpec:
    if args.config:
        raw = json.loads(Path(args.config).read_text(encoding="utf-8"))
        spec = ProjectSpec.model_validate(raw)
        if args.output_dir:
            spec = spec.model_copy(update={"output_dir": args.output_dir})
        return spec

    strategy = _strategy_for_preset(args.preset)
    if args.style:
        strategy = strategy.model_copy(update={"visual_style": VisualStyle(args.style)})
    if args.shorts:
        strategy = strategy.model_copy(update={"enable_shorts": True})
    source_post = None
    if args.source_post:
        post_path = Path(args.source_post)
        source_post = post_path.read_text(encoding="utf-8") if post_path.exists() else args.source_post
    return ProjectSpec(
        project_id=args.project_id,
        topic=args.topic,
        language=args.language,
        target_duration_s=args.duration,
        width=args.width,
        height=args.height,
        fps=args.fps,
        output_dir=args.output_dir or "output/run",
        source_post=source_post,
        strategy=strategy,
    )


def _cmd_generate(args: argparse.Namespace) -> int:
    from ai_youtube_studio.pipeline import run_pipeline

    spec = _load_project_from_args(args)
    manifest = run_pipeline(spec)
    print(f"OK | run_id={manifest.run_id}")
    print(f"Video: {manifest.edit.video_path} ({manifest.edit.duration_s:.2f}s, {manifest.edit.width}x{manifest.edit.height})")
    print(f"Publish bundle: {manifest.publish.bundle_dir}")
    print(f"Shorts: {len(manifest.shorts)}")
    if manifest.evaluation:
        print(f"Critic score: {manifest.evaluation.overall:.1f}/100")
    return 0


def _cmd_loop(args: argparse.Namespace) -> int:
    from ai_youtube_studio.agentic_loop import run_improvement_loop

    spec = _load_project_from_args(args)
    records = run_improvement_loop(spec, iterations=args.iterations, record_git=True)
    print("Iter | Estrategia          | Score | Delta | Weaknesses")
    print("-" * 62)
    for rec in records:
        delta = f"{rec.delta_from_previous:+.1f}" if rec.iteration > 1 else "  — "
        print(
            f"{rec.iteration:>4} | {rec.label:<19} | {rec.score.overall:5.1f} | {delta:>5} | {len(rec.score.weaknesses)}"
        )
    print(f"\nReport: {Path(spec.output_dir) / 'loop_report.md'}")
    return 0


def _cmd_analyze_tools(args: argparse.Namespace) -> int:
    catalog_path = Path(args.catalog) if args.catalog else _default_catalog_path()
    if not catalog_path.exists():
        print(f"Catalogo no encontrado: {catalog_path}", file=sys.stderr)
        return 1
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        print("Formato inválido: se esperaba una lista JSON.", file=sys.stderr)
        return 1

    counts: dict[str, int] = {}
    print(f"Herramientas evaluadas: {len(data)}")
    print("-" * 78)
    for entry in data:
        decision = str(entry.get("decision", "UNKNOWN"))
        counts[decision] = counts.get(decision, 0) + 1
        name = str(entry.get("name", ""))
        stage = str(entry.get("pipeline_stage", ""))
        fit = entry.get("score_fit", "?")
        repo = str(entry.get("owner_repo", ""))
        stars = entry.get("stars_verified", "")
        meta = f" ({repo}, {stars}★)" if repo else ""
        print(f"{decision:<14} | fit={fit:<3} | {stage:<14} | {name}{meta}")
    print("-" * 78)
    print("Resumen:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))

    print("\nBinarios locales detectados:")
    for binary in ("ffmpeg", "ffprobe", "manim", "node", "npm", "espeak-ng", "piper", "edge-tts", "blender"):
        found = shutil.which(binary)
        status = f"OK ({found})" if found else "no instalado"
        print(f"  - {binary:<10}: {status}")
    return 0


def _cmd_breakdown(args: argparse.Namespace) -> int:
    report = breakdown_video(Path(args.video), sample_fps=args.sample_fps)
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "breakdown.json"
    json_path.write_text(
        json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    lines = [
        f"# Breakdown visual: `{report.source_path}`",
        "",
        f"- Duración: {report.total_duration_s:.2f}s | {report.width}x{report.height} @ {report.fps:.1f}fps",
        f"- Planos detectados: {report.shot_count} | Duración media: {report.avg_shot_duration_s:.2f}s | Ritmo: `{report.pacing_label}`",
        "",
        "| Plano | Inicio | Fin | Duración | Rol | Brillo | Movimiento |",
        "| :---: | :---: | :---: | :---: | :--- | :---: | :---: |",
    ]
    for shot in report.shots:
        lines.append(
            f"| {shot.shot_index} | {shot.start_s:.2f}s | {shot.end_s:.2f}s | "
            f"{shot.duration_s:.2f}s | `{shot.shot_role}` | {shot.avg_brightness:.1f} | {shot.motion_score:.1f} |"
        )
    lines.extend(["", "## Recomendaciones"])
    lines.extend([f"- {r}" for r in report.recommendations])
    md_path = out_dir / "breakdown.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"OK | {report.shot_count} planos ({report.pacing_label}) -> {json_path}")
    return 0


def _cmd_shorts(args: argparse.Namespace) -> int:
    from ai_youtube_studio.stages.clipper import run_shorts_stage

    manifest_path = Path(args.manifest)
    manifest = PipelineManifest.model_validate(json.loads(manifest_path.read_text(encoding="utf-8")))
    out_dir = Path(args.output_dir) if args.output_dir else manifest_path.parent
    project = manifest.project.model_copy(
        update={
            "strategy": manifest.project.strategy.model_copy(
                update={"enable_shorts": True, "max_shorts": args.max_shorts}
            )
        }
    )
    shorts = run_shorts_stage(project, manifest.script, manifest.edit, manifest.voiceover, out_dir)
    for clip in shorts:
        print(
            f"Short {clip.clip_id}: {clip.video_path} ({clip.width}x{clip.height}, {clip.duration_s:.2f}s, score={clip.highlight_score:.1f})"
        )
    return 0


def _cmd_repurpose(args: argparse.Namespace) -> int:
    source = Path(args.input)
    text = source.read_text(encoding="utf-8") if source.exists() else args.input
    draft = repurpose_post_to_idea(text, topic=args.topic, language=args.language)
    payload = json.dumps(draft.model_dump(mode="json"), indent=2, ensure_ascii=False)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload, encoding="utf-8")
        print(f"OK | Repurpose guardado en {out_path}")
    else:
        print(payload)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-studio",
        description="AI YouTube Studio — pipeline open-source en 7 fases con bucle agéntico.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Genera un archivo de configuración project.json.")
    p_init.add_argument("--config", default="project.json")
    p_init.add_argument("--project-id", default="demo_video")
    p_init.add_argument("--topic", default="Automatizar vídeos de YouTube con IA open-source")
    p_init.add_argument("--language", default="es")
    p_init.add_argument("--duration", type=int, default=40)
    p_init.add_argument("--width", type=int, default=1280)
    p_init.add_argument("--height", type=int, default=720)
    p_init.add_argument("--fps", type=int, default=24)
    p_init.add_argument("--preset", type=int, default=3, choices=[1, 2, 3])
    p_init.add_argument("--output-dir", default="output/demo_video")
    p_init.set_defaults(func=_cmd_init)

    p_gen = sub.add_parser("generate", help="Ejecuta el pipeline completo de 7 fases.")
    p_gen.add_argument("--config", default=None)
    p_gen.add_argument("--project-id", default="demo_video")
    p_gen.add_argument("--topic", default="Automatizar vídeos de YouTube con IA open-source")
    p_gen.add_argument("--language", default="es")
    p_gen.add_argument("--duration", type=int, default=36)
    p_gen.add_argument("--width", type=int, default=1280)
    p_gen.add_argument("--height", type=int, default=720)
    p_gen.add_argument("--fps", type=int, default=24)
    p_gen.add_argument("--preset", type=int, default=3, choices=[1, 2, 3])
    p_gen.add_argument("--style", default=None, choices=[s.value for s in VisualStyle])
    p_gen.add_argument("--shorts", action="store_true")
    p_gen.add_argument("--source-post", default=None)
    p_gen.add_argument("--output-dir", default=None)
    p_gen.set_defaults(func=_cmd_generate)

    p_loop = sub.add_parser("loop", help="Ejecuta el bucle agéntico de mejora continua.")
    p_loop.add_argument("--config", default=None)
    p_loop.add_argument("--project-id", default="studio_loop")
    p_loop.add_argument("--topic", default="Automatizar vídeos de YouTube con IA open-source")
    p_loop.add_argument("--language", default="es")
    p_loop.add_argument("--duration", type=int, default=36)
    p_loop.add_argument("--width", type=int, default=1280)
    p_loop.add_argument("--height", type=int, default=720)
    p_loop.add_argument("--fps", type=int, default=24)
    p_loop.add_argument("--preset", type=int, default=1, choices=[1, 2, 3])
    p_loop.add_argument("--style", default=None, choices=[s.value for s in VisualStyle])
    p_loop.add_argument("--shorts", action="store_true")
    p_loop.add_argument("--source-post", default=None)
    p_loop.add_argument("--iterations", type=int, default=3)
    p_loop.add_argument("--output-dir", default="output/loop")
    p_loop.set_defaults(func=_cmd_loop)

    p_tools = sub.add_parser("analyze-tools", help="Muestra la matriz verificada de herramientas y binarios locales.")
    p_tools.add_argument("--catalog", default=None)
    p_tools.set_defaults(func=_cmd_analyze_tools)

    p_brk = sub.add_parser("breakdown", help="Analiza un vídeo plano por plano (Rea Video-inspired).")
    p_brk.add_argument("--video", required=True)
    p_brk.add_argument("--sample-fps", type=float, default=1.0)
    p_brk.add_argument("--output-dir", default="output/breakdown")
    p_brk.set_defaults(func=_cmd_breakdown)

    p_shorts = sub.add_parser("shorts", help="Genera Shorts verticales 9:16 desde un manifest existente.")
    p_shorts.add_argument("--manifest", required=True)
    p_shorts.add_argument("--max-shorts", type=int, default=2)
    p_shorts.add_argument("--output-dir", default=None)
    p_shorts.set_defaults(func=_cmd_shorts)

    p_rep = sub.add_parser("repurpose", help="Transforma un post/hilo viral en IdeaBrief (Popost-inspired).")
    p_rep.add_argument("--input", required=True)
    p_rep.add_argument("--topic", default=None)
    p_rep.add_argument("--language", default="es")
    p_rep.add_argument("--output", default=None)
    p_rep.set_defaults(func=_cmd_repurpose)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
