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
from .media import ingest_media
from .provenance import verify_ledger
from .video import inspect_video, list_video_frames, extract_video_frame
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

    vp = sub.add_parser("video", help="Inspect and extract video frames")
    vs = vp.add_subparsers(dest="video_cmd", required=True)
    vg = vs.add_parser("ingest", help="Register video files in a Filmtool project")
    vg.add_argument("project", type=Path)
    vg.add_argument("sources", type=Path, nargs="+")
    vi = vs.add_parser("inspect", help="Inspect video streams and source checksum")
    vi.add_argument("source", type=Path)
    vf = vs.add_parser("frames", help="List decoded frames with presentation timestamps")
    vf.add_argument("source", type=Path)
    vf.add_argument("--stream-index", type=int, default=0)
    ve = vs.add_parser("extract-frame", help="Extract a frame by presentation-order index")
    ve.add_argument("project", type=Path)
    ve.add_argument("media_id")
    ve.add_argument("frame_index", type=int)
    ve.add_argument("--out", type=Path, required=True)
    ve.add_argument("--stream-index", type=int, default=0)
    ve.add_argument("--overwrite", action="store_true")

    prov = sub.add_parser("provenance", help="Verify project provenance history")
    prov.add_argument("verb", choices=["verify"])
    prov.add_argument("project", type=Path)

    pa = sub.add_parser("project-add", help="Append a media file to a project")
    pa.add_argument("root", type=Path)
    pa.add_argument("media", type=Path)

    args = parser.parse_args(argv)

    if args.cmd == "video":
        if args.video_cmd == "ingest":
            results = ingest_media(Project.load(args.project), args.sources)
            print(json.dumps([
                {"stage": item.stage, "status": item.status.value, "data": item.data,
                 "reason": item.reason, "error": item.error, "metadata": item.metadata}
                for item in results
            ], indent=2, default=str))
            sys.exit(1 if any(item.status == StageStatus.FAILED for item in results) else 0)
        if args.video_cmd == "inspect":
            result = inspect_video(args.source)
            print(json.dumps(result, indent=2, default=str))
        elif args.video_cmd == "frames":
            result = [frame.to_dict() for frame in list_video_frames(
                args.source, stream_index=args.stream_index
            )]
            print(json.dumps(result, indent=2))
        else:
            result = extract_video_frame(
                Project.load(args.project), args.media_id, args.frame_index, args.out,
                stream_index=args.stream_index, allow_overwrite=args.overwrite,
            )
            print(json.dumps(result, indent=2))
        return

    if args.cmd == "provenance":
        result = verify_ledger(args.project)
        print(json.dumps(result, indent=2))
        sys.exit(0 if result["status"] != "INSUFFICIENT_EVIDENCE" else 2)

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
