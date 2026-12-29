"""
Local ASR captions via a pluggable Captioner interface.

Captions are timed against the timeline (not the raw audio file) so that
cuts and speed changes remain coherent.  The concrete WhisperCaptioner is
optional; if the binding is absent the stage reports skipped_with_reason
instead of crashing the pipeline.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any


class Captioner(ABC):
    """Abstract speech-to-text stage."""

    @abstractmethod
    def transcribe(
        self,
        audio_path: Path,
        language: str = "en",
    ) -> list[dict[str, Any]]:
        """
        Return a list of segments:
            [{"start": float, "end": float, "text": str}, ...]
        Times are in seconds relative to the start of *audio_path*.
        """


class WhisperCaptioner(Captioner):
    """
    Adapter for local Whisper inference.

    Tries ``faster-whisper`` first (recommended).  If the package is not
    installed the stage raises NotImplementedError with a clear message so
    callers can report ``skipped_with_reason``.
    """

    def __init__(
        self,
        model: str = "base",
        device: str = "auto",
        compute_type: str = "default",
    ) -> None:
        self.model = model
        self.device = device
        self.compute_type = compute_type
        self._model = None

    def _load(self) -> None:
        if self._model is not None:
            return
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except ImportError as exc:
            raise NotImplementedError(
                "faster-whisper is not installed.  "
                "Install with: pip install filmtool[whisper]  "
                "or provide your own Captioner implementation."
            ) from exc
        self._model = WhisperModel(
            self.model,
            device=self.device,
            compute_type=self.compute_type,
        )

    def transcribe(
        self,
        audio_path: Path,
        language: str = "en",
    ) -> list[dict[str, Any]]:
        self._load()
        assert self._model is not None
        segments_iter, _info = self._model.transcribe(
            str(audio_path),
            language=language,
            beam_size=5,
        )
        return [
            {
                "start": float(seg.start),
                "end": float(seg.end),
                "text": seg.text.strip(),
            }
            for seg in segments_iter
        ]


def segments_to_srt(segments: list[dict[str, Any]]) -> str:
    """Convert a list of {start, end, text} dicts into SRT text."""

    def ts(sec: float) -> str:
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        s = int(sec % 60)
        ms = int(round((sec - int(sec)) * 1000))
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    lines: list[str] = []
    for i, seg in enumerate(segments, 1):
        lines.append(
            f"{i}\n"
            f"{ts(seg['start'])} --> {ts(seg['end'])}\n"
            f"{seg['text']}\n"
        )
    return "\n".join(lines)


def segments_to_vtt(segments: list[dict[str, Any]]) -> str:
    """Convert a list of {start, end, text} dicts into WebVTT text."""

    def ts(sec: float) -> str:
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        s = int(sec % 60)
        ms = int(round((sec - int(sec)) * 1000))
        return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"

    lines = ["WEBVTT", ""]
    for seg in segments:
        lines.append(
            f"{ts(seg['start'])} --> {ts(seg['end'])}\n"
            f"{seg['text']}\n"
        )
    return "\n".join(lines)


def write_captions(
    segments: list[dict[str, Any]],
    path: Path,
    fmt: str = "srt",
) -> Path:
    """Write segments to an SRT or VTT file."""
    path = Path(path)
    if fmt == "vtt":
        text = segments_to_vtt(segments)
        if path.suffix.lower() != ".vtt":
            path = path.with_suffix(".vtt")
    else:
        text = segments_to_srt(segments)
        if path.suffix.lower() != ".srt":
            path = path.with_suffix(".srt")
    path.write_text(text, encoding="utf-8")
    return path
