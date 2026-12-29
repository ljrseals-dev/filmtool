"""
Minimal command-line entry point for filmtool.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .timeline import ScriptLine, build_timeline_from_script, timeline_hash
from .renderer import FFmpegRenderer
from .render_manager import RenderManager
from .audio import AudioChain, FilterNode
from .captions import WhisperCaptioner, write_captions, segments_to_srt
from .keyframes import Keyframe, KeyframeTrack


def cmd_capabilities(_: argparse.Namespace) -> int:
    caps = FFmpegRenderer().capabilities()
    print(
        f"backend={caps.backend}\n"
        f"gpu_encode={caps.gpu_encode}\n"
        f"gpu_decode={caps.gpu_decode}\n"
        f"gpu_filters={caps.gpu_filters}\n"
        f"notes={caps.notes}"
    )
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    lines = [
        ScriptLine("l1", "A", "Hello from filmtool", measured_duration=2.0),
        ScriptLine("l2", "B", "Resumable GPU-aware rendering", measured_duration=2.5),
    ]
    tl = build_timeline_from_script(lines, fps=args.fps)
    print(f"timeline_hash={timeline_hash(tl)}")

    renderer = FFmpegRenderer(prefer_gpu=not args.cpu)
    mgr = RenderManager(renderer, Path(args.cache))
    out = mgr.render_resumable(
        tl,
        Path(args.out),
        fps=args.fps,
        width=args.width,
        height=args.height,
        chunk_frames=args.chunk,
    )
    print(f"wrote {out}")
    return 0


def cmd_demo_keyframes(_: argparse.Namespace) -> int:
    track = KeyframeTrack(
        [
            Keyframe(0.0, 0.0, out_handle=(0.42, 0.0)),
            Keyframe(1.0, 1.0, in_handle=(0.58, 1.0)),
            Keyframe(2.0, 0.5, in_handle=(0.3, 0.5), out_handle=(0.7, 0.5)),
        ]
    )
    for t in [0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0]:
        print(f"t={t:.2f}  value={track.value_at(t):.4f}")
    return 0


def cmd_demo_audio(_: argparse.Namespace) -> int:
    chain = (
        AudioChain()
        .add(FilterNode("loudnorm", {"I": "-16", "TP": "-1.5", "LRA": "11"}))
        .add(FilterNode("equalizer", {"f": "1000", "width_type": "o", "width": "1", "g": "3"}))
    )
    print("FFmpeg -af:", chain.compile_ffmpeg_af())
    print("metadata:", json.dumps(chain.to_metadata(), indent=2))
    return 0


def cmd_captions(args: argparse.Namespace) -> int:
    audio = Path(args.audio)
    if not audio.exists():
        print(f"error: audio file not found: {audio}", file=sys.stderr)
        return 1
    try:
        captioner = WhisperCaptioner(model=args.model)
        segments = captioner.transcribe(audio, language=args.language)
    except NotImplementedError as exc:
        print(f"skipped_with_reason: {exc}", file=sys.stderr)
        return 2
    out = write_captions(segments, Path(args.out), fmt=args.format)
    print(f"wrote {out}  ({len(segments)} segments)")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="filmtool",
        description="Agnostic local-first filmmaking toolkit",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    # capabilities
    sub.add_parser("capabilities", help="Probe FFmpeg GPU/CPU capabilities")

    # render
    r = sub.add_parser("render", help="Render a demo script-driven timeline")
    r.add_argument("--fps", type=float, default=30.0)
    r.add_argument("--width", type=int, default=1280)
    r.add_argument("--height", type=int, default=720)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--cache", type=str, default=".filmtool/cache")
    r.add_argument("--chunk", type=int, default=90, help="Frames per resumable part")
    r.add_argument("--cpu", action="store_true", help="Force CPU-only encode")

    # demos
    sub.add_parser("demo-keyframes", help="Show bezier keyframe evaluation")
    sub.add_parser("demo-audio", help="Show audio-chain compilation")

    # captions
    c = sub.add_parser("captions", help="Transcribe audio to SRT/VTT (requires whisper extra)")
    c.add_argument("--audio", type=Path, required=True)
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--model", default="base")
    c.add_argument("--language", default="en")
    c.add_argument("--format", choices=["srt", "vtt"], default="srt")

    args = p.parse_args(argv)

    if args.cmd == "capabilities":
        return cmd_capabilities(args)
    if args.cmd == "render":
        return cmd_render(args)
    if args.cmd == "demo-keyframes":
        return cmd_demo_keyframes(args)
    if args.cmd == "demo-audio":
        return cmd_demo_audio(args)
    if args.cmd == "captions":
        return cmd_captions(args)

    p.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
