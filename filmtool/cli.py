"""Command-line interface for filmtool."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import opentimelineio as otio

from .captions import (
    WhisperCaptioner,
    segments_to_srt,
    segments_to_vtt,
)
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
                    help="Path to an .otio timeline (omit for a 4s demo)")
    rp.add_argument("--fps", type=float, default=30.0)
    rp.add_argument("--width", type=int, default=1920)
    rp.add_argument("--height", type=int, default=1080)
    rp.add_argument("--out", type=Path, required=True)
    rp.add_argument("--no-gpu", action="store_true")
    rp.add_argument("--chunk-frames", type=int, default=300)

    cp = sub.add_parser("captions", help="Generate captions")
    cp.add_argument("audio", type=Path)
    cp.add_argument("--model", default="base")
    cp.add_argument("--language", default="en")
    cp.add_argument("--out", type=Path, required=True)
    cp.add_argument("--format", choices=["srt", "vtt"], default="srt")

    args = parser.parse_args(argv)

    if args.cmd == "capabilities":
        caps = FFmpegRenderer().capabilities()
        print(json.dumps(asdict(caps), indent=2))
        return

    if args.cmd == "render":
        if args.project:
            tl = _load_timeline(args.project)
            project_dir = args.project.parent
        else:
            tl = _demo_timeline(args.fps)
            project_dir = None

        renderer = FFmpegRenderer(prefer_gpu=not args.no_gpu)
        mgr = RenderManager(renderer, Path(".filmtool/cache"))
        result = mgr.render_resumable(
            tl, args.out, args.fps, args.width, args.height,
            chunk_frames=args.chunk_frames,
            project_dir=project_dir,
        )
        print(_result_json(result))
        sys.exit(0 if result.status != StageStatus.FAILED else 1)

    if args.cmd == "captions":
        cap = WhisperCaptioner(model=args.model)
        result = cap.transcribe(args.audio, language=args.language)
        if not result.ok:
            print(_result_json(result))
            sys.exit(1)
        text = (
            segments_to_srt(result.data)
            if args.format == "srt"
            else segments_to_vtt(result.data)
        )
        args.out.write_text(text)
        print(f"wrote {args.out} ({len(result.data)} segments)")
