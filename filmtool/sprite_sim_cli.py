"""Command-line entry point for the offline sprite simulation."""
from __future__ import annotations

import argparse
import json

from .sprite_sim import run_sprite_generation_simulation


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the offline synthetic sprite-generation simulation")
    parser.add_argument("--out", required=True, help="new output directory")
    parser.add_argument("--frames", type=int, default=24)
    parser.add_argument("--fps", type=int, default=12)
    parser.add_argument("--columns", type=int, default=6)
    parser.add_argument("--cell-size", type=int, default=192)
    parser.add_argument("--view", choices=("front", "side", "top", "isometric"), default="isometric")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    result = run_sprite_generation_simulation(
        args.out, frame_count=args.frames, fps=args.fps, columns=args.columns,
        cell_size=args.cell_size, view=args.view, allow_overwrite=args.overwrite,
    )
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
