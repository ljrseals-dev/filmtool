"""Independent, opt-in adapter boundary for external frame colorization."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Protocol, Sequence
from .stage import StageResult

@dataclass(frozen=True)
class ColorizationResult:
    frames: tuple[Any, ...]
    engine: str
    inference: str
    warnings: tuple[str, ...] = ()

class CallableColorizerAdapter:
    """Wrap an already initialized in-memory colorizer; performs no model loading."""
    def __init__(self, transform_frame, name: str = "external-colorizer"):
        if not callable(transform_frame): raise TypeError("transform_frame must be callable")
        self.transform_frame, self.name = transform_frame, str(name)

    def colorize(self, frames: Sequence[Any], *, scene_context: dict | None = None):
        return tuple(self.transform_frame(frame, scene_context=scene_context) for frame in frames)

class ColorizationAdapter(Protocol):
    name: str
    def colorize(self, frames: Sequence[Any], *, scene_context: dict | None = None) -> Sequence[Any]: ...

def colorize_frames(frames: Sequence[Any], adapter: ColorizationAdapter | None = None,
                    *, enabled: bool = False, scene_context: dict | None = None) -> tuple[StageResult, ColorizationResult | None]:
    """Run only an explicitly enabled adapter; never downloads or mutates source frames."""
    if not enabled:
        return StageResult.skipped("colorization", reason="adapter disabled; source frames unchanged"), None
    if adapter is None:
        return StageResult.skipped("colorization", reason="no colorization adapter configured"), None
    if not callable(getattr(adapter, "colorize", None)):
        return StageResult.failed("colorization", error="adapter does not implement colorize"), None
    original = tuple(frames)
    try:
        output = tuple(adapter.colorize(original, scene_context=scene_context))
        if len(output) != len(original):
            raise ValueError("adapter must return exactly one output frame per input frame")
        if any(frame is None for frame in output):
            raise ValueError("adapter returned an empty frame")
        name = str(getattr(adapter, "name", adapter.__class__.__name__))
        result = ColorizationResult(output, name, "external-adapter")
        return StageResult.procedural("colorization", frames=len(output), adapter=name), result
    except Exception as exc:
        return StageResult.failed("colorization", error=str(exc)), None
