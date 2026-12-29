"""
filmtool – agnostic, local-first filmmaking toolkit.

Architecture principles
-----------------------
1. Timeline is the single source of truth (OTIO).
2. Renderer-agnostic execution.
3. Resumable, hash-verified rendering.
4. Keyframes as evaluated data (cubic-bezier).
5. Audio as a non-destructive filter chain.
6. Local ASR captions via pluggable Captioner.
7. Honest capability reporting.
"""

from .timeline import ScriptLine, build_timeline_from_script, timeline_hash
from .keyframes import Keyframe, KeyframeTrack
from .audio import FilterNode, AudioChain
from .renderer import Renderer, RenderCapabilities, FFmpegRenderer
from .render_manager import RenderManager
from .captions import Captioner, WhisperCaptioner, segments_to_srt

__version__ = "0.1.0"

__all__ = [
    "ScriptLine",
    "build_timeline_from_script",
    "timeline_hash",
    "Keyframe",
    "KeyframeTrack",
    "FilterNode",
    "AudioChain",
    "Renderer",
    "RenderCapabilities",
    "FFmpegRenderer",
    "RenderManager",
    "Captioner",
    "WhisperCaptioner",
    "segments_to_srt",
]
