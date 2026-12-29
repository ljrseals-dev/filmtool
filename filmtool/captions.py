"""Local ASR captioning interface and SRT/VTT serialization."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from .stage import StageResult


class Captioner(ABC):
    """Interface: transcribe audio to [{start, end, text}, ...] in seconds."""

    @abstractmethod
    def transcribe(self, audio_path: Path,
                   language: str = "en") -> StageResult: ...


class WhisperCaptioner(Captioner):
    """Local Whisper via faster-whisper. Reports SKIPPED if uninstalled."""

    def __init__(self, model: str = "base", device: str = "auto"):
        self.model = model
        self.device = device

    def transcribe(self, audio_path: Path,
                   language: str = "en") -> StageResult:
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except ImportError as e:
            return StageResult.skipped(
                "captions",
                reason=f"faster-whisper not installed: {e}",
            )

        try:
            w = WhisperModel(self.model, device=self.device)
            segments, info = w.transcribe(str(audio_path), language=language)
            result = [
                {"start": s.start, "end": s.end, "text": s.text.strip()}
                for s in segments
            ]
            return StageResult.neural(
                "captions",
                data=result,
                language=getattr(info, "language", language),
                model=self.model,
            )
        except Exception as e:
            return StageResult.failed("captions", error=str(e))


def _timestamp(sec: float, sep: str) -> str:
    """HH:MM:SS<sep>mmm using total-ms rounding (avoids the 59.9996 bug)."""
    total_ms = int(round(max(0.0, sec) * 1000))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def segments_to_srt(segments: list[dict]) -> str:
    lines: list[str] = []
    for i, seg in enumerate(segments, 1):
        start = _timestamp(seg["start"], ",")
        end = _timestamp(seg["end"], ",")
        lines.append(f"{i}\n{start} --> {end}\n{seg['text']}\n")
    return "\n".join(lines)


def segments_to_vtt(segments: list[dict]) -> str:
    lines: list[str] = ["WEBVTT", ""]
    for seg in segments:
        start = _timestamp(seg["start"], ".")
        end = _timestamp(seg["end"], ".")
        lines.append(f"{start} --> {end}")
        lines.append(seg["text"])
        lines.append("")
    return "\n".join(lines)
