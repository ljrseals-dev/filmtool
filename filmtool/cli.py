"""Command-line interface for filmtool."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import opentimelineio as otio

from .analysis import detect_scenes, retime_captions
from .captions import (
    WhisperCaptioner,
    segments_to_srt,
    segments_to_vtt,
)
from .interchange import export_edl, export_fcpxml, import_fcpxml
from .project import Project
from .render_manager import RenderManager
from .renderer import FFmpegRenderer
from .stage import StageStatus


def _load_timeline(path: Path) -> otio.schema.Timeline:
    return otio.adapters.read_from_file(str(path))


def _demo_timeline(fps: float) -> otio.schema.Timeline:
    tl = otio.schema.Timeline(name="demo")
    track = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
    for _ in range(2):
        track.append(
            otio.schema.Gap(
                duration=otio.opentime.RationalTime(int(fps * 2), fps)
            )
        )
    tl.tracks.append(track)
    return tl


def _result_json(r) -> str:
    return json.dumps(
        {
            "stage": r.stage,
            "status": r.status.value,
            "data": str(r.data) if r.data is not None and not isinstance(r.data, (list, dict)) else r.data,
            "reason": r.reason,
            "error": r.error,
            "metadata": r.metadata,
        },
        indent=2,
        default=str,
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="filmtool")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("capabilities", help="Print renderer capabilities")

    rp = sub.add_parser("render", help="Render a timeline")
    rp.add_argument("--project", type=Path,
                    help="Path to a filmtool project directory or .otio file")
    rp.add_argument("--fps", type=float, default=30.0)
    rp.add_argument("--width", type=int, default=1920)
    rp.add_argument("--height", type=int, default=1080)
    rp.add_argument("--out", type=Path, required=True)
    rp.add_argument("--no-gpu", action="store_true")
    rp.add_argument("--chunk-frames", type=int, default=300)
    rp.add_argument("--overwrite", action="store_true",
                    help="explicitly allow replacing an existing output file")

    cp = sub.add_parser("captions", help="Generate captions")
    cp.add_argument("audio", type=Path)
    cp.add_argument("--model", default="base")
    cp.add_argument("--allow-download", action="store_true",
                    help="let Whisper fetch the model over the network")
    cp.add_argument("--language", default="en")
    cp.add_argument("--out", type=Path, required=True)
    cp.add_argument("--format", choices=["srt", "vtt"], default="srt")

    cp.add_argument("--timeline", type=Path,
                    help=".otio file: re-time captions to this edit")

    sc = sub.add_parser("scenes", help="Detect scene cuts in a video")
    sc.add_argument("video", type=Path)
    sc.add_argument("--threshold", type=float, default=0.3)

    pi = sub.add_parser("project-init", help="Create a new filmtool project")
    pi.add_argument("root", type=Path)
    pi.add_argument("--name", default=None)
    pi.add_argument("--fps", type=float, default=30.0)
    pi.add_argument("--width", type=int, default=1920)
    pi.add_argument("--height", type=int, default=1080)

    ps = sub.add_parser("project-status", help="Show project status")
    ps.add_argument("root", type=Path)

    ic = sub.add_parser("interchange", help="FCPXML / EDL import and export")
    ic.add_argument("verb", choices=["import-fcpxml", "export-fcpxml", "export-edl"])
    ic.add_argument("source", type=Path, help=".fcpxml to import, or .otio to export")
    ic.add_argument("destination", type=Path)

    # `filmtool project init|open|status` (hyphenated forms still work)
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) > 1 and argv[0] == "project" and argv[1] in ("init", "open", "status", "add"):
        verb = "status" if argv[1] == "open" else argv[1]
        argv[:2] = [f"project-{verb}"]

    pa = sub.add_parser("project-add", help="Append a media file to a project")
    pa.add_argument("root", type=Path)
    pa.add_argument("media", type=Path)

    args = parser.parse_args(argv)

    if args.cmd == "interchange":
        if args.verb == "import-fcpxml":
            result = import_fcpxml(args.source, args.destination)
        else:
            export = export_edl if args.verb == "export-edl" else export_fcpxml
            result = export(_load_timeline(args.source), args.destination)
        print(_result_json(result))
        sys.exit(0 if result.ok else 1)

    if args.cmd == "scenes":
        result = detect_scenes(args.video, args.threshold)
        print(_result_json(result))
        sys.exit(0 if result.ok else 1)

    if args.cmd == "capabilities":
        caps = FFmpegRenderer().capabilities()
        print(json.dumps(asdict(caps), indent=2))
        return

    if args.cmd == "project-init":
        proj = Project.create(
            args.root, name=args.name, fps=args.fps,
            width=args.width, height=args.height,
        )
        print(json.dumps(proj.status(), indent=2))
        return

    if args.cmd == "project-add":
        result = Project.load(args.root).add_clip(args.media)
        print(_result_json(result))
        sys.exit(0 if result.ok else 1)

    if args.cmd == "project-status":
        proj = Project.load(args.root)
        print(json.dumps(proj.status(), indent=2))
        return

    if args.cmd == "render":
        project_dir = None
        if args.project:
            p = Path(args.project)
            if p.is_dir() and (p / "project.json").exists():
                proj = Project.load(p)
                tl = proj.timeline
                project_dir = proj.root
                args.fps = proj.fps
                args.width = proj.width
                args.height = proj.height
            else:
                tl = _load_timeline(p)
                project_dir = p.parent
        else:
            tl = _demo_timeline(args.fps)

        renderer = FFmpegRenderer(prefer_gpu=not args.no_gpu)
        mgr = RenderManager(renderer, Path(".filmtool/cache"))
        result = mgr.render_resumable(
            tl, args.out, args.fps, args.width, args.height,
            chunk_frames=args.chunk_frames,
            project_dir=project_dir,
            allow_overwrite=args.overwrite,
        )
        print(_result_json(result))
        sys.exit(0 if result.status != StageStatus.FAILED else 1)

    if args.cmd == "captions":
        cap = WhisperCaptioner(model=args.model,
                               allow_download=args.allow_download)
        result = cap.transcribe(args.audio, language=args.language)
        if not result.ok:
            print(_result_json(result))
            sys.exit(1)
        if args.timeline:
            result.data = retime_captions(
                result.data, _load_timeline(args.timeline), args.audio,
                project_dir=args.timeline.parent,
            )
        text = (
            segments_to_srt(result.data)
            if args.format == "srt"
            else segments_to_vtt(result.data)
        )
        args.out.write_text(text)
        print(f"wrote {args.out} ({len(result.data)} segments)")
