"""Non-destructive audio filter chain with proper filtergraph escaping."""
from __future__ import annotations

from dataclasses import dataclass, field


def _escape(value: str) -> str:
    """Escape filtergraph special chars in a parameter value."""
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace(",", "\\,")
    )


@dataclass
class FilterNode:
    name: str
    params: dict[str, str] = field(default_factory=dict)


class AudioChain:
    """An ordered list of FFmpeg filter nodes; compiled to `-af` at render time."""

    def __init__(self, nodes: list[FilterNode] | None = None):
        self._nodes: list[FilterNode] = list(nodes) if nodes else []

    def add(self, node: FilterNode) -> "AudioChain":
        self._nodes.append(node)
        return self

    def volume(self, level: float = 1.0) -> "AudioChain":
        if level < 0:
            raise ValueError("volume level must be non-negative")
        return self.add(FilterNode("volume", {"volume": str(level)}))

    def fade_in(self, duration: float) -> "AudioChain":
        if duration <= 0:
            raise ValueError("fade duration must be positive")
        return self.add(FilterNode("afade", {"t": "in", "st": "0", "d": str(duration)}))

    def fade_out(self, start: float, duration: float) -> "AudioChain":
        if start < 0 or duration <= 0:
            raise ValueError("fade start must be non-negative and duration positive")
        return self.add(FilterNode("afade", {"t": "out", "st": str(start), "d": str(duration)}))

    def loudnorm(self, i: str = "-16", tp: str = "-1.5",
                 lra: str = "11") -> "AudioChain":
        return self.add(FilterNode("loudnorm", {"I": i, "TP": tp, "LRA": lra}))

    def simple_eq(self, freq: int = 1000, gain: float = 0.0,
                  q: float = 1.0) -> "AudioChain":
        return self.add(FilterNode("equalizer", {
            "f": str(freq), "t": "q", "w": str(q), "g": str(gain),
        }))

    def compile_ffmpeg_af(self) -> str:
        parts = []
        for n in self._nodes:
            if not n.params:
                parts.append(n.name)
            else:
                kv = ":".join(f"{k}={_escape(v)}" for k, v in n.params.items())
                parts.append(f"{n.name}={kv}")
        return ",".join(parts)

    def to_metadata(self) -> list[dict]:
        return [{"name": n.name, "params": dict(n.params)} for n in self._nodes]

    @classmethod
    def from_metadata(cls, data: list[dict]) -> "AudioChain":
        return cls([FilterNode(d["name"], d.get("params", {})) for d in data])
