"""
Non-destructive audio filter chain.

Per-clip and per-track processing is an ordered list of FFmpeg filter-graph
nodes.  The chain is serialised into OTIO metadata and compiled to an
FFmpeg ``-af`` string only at render time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FilterNode:
    """One node in an FFmpeg audio filter graph."""

    name: str  # e.g. "loudnorm", "equalizer", "compand", "agate"
    params: dict[str, str] = field(default_factory=dict)


class AudioChain:
    """Ordered list of FilterNodes that can be compiled to an FFmpeg -af string."""

    def __init__(self, nodes: list[FilterNode] | None = None) -> None:
        self._nodes: list[FilterNode] = list(nodes or [])

    def add(self, node: FilterNode) -> "AudioChain":
        self._nodes.append(node)
        return self

    def insert(self, index: int, node: FilterNode) -> "AudioChain":
        self._nodes.insert(index, node)
        return self

    def remove(self, index: int) -> "AudioChain":
        del self._nodes[index]
        return self

    @property
    def nodes(self) -> list[FilterNode]:
        return list(self._nodes)

    def compile_ffmpeg_af(self) -> str:
        """Produce a comma-separated FFmpeg filter-graph string."""
        parts: list[str] = []
        for n in self._nodes:
            if not n.params:
                parts.append(n.name)
            else:
                kv = ":".join(f"{k}={v}" for k, v in n.params.items())
                parts.append(f"{n.name}={kv}")
        return ",".join(parts)

    def to_metadata(self) -> list[dict[str, Any]]:
        """Serialise for OTIO metadata / JSON."""
        return [{"name": n.name, "params": dict(n.params)} for n in self._nodes]

    @classmethod
    def from_metadata(cls, data: list[dict[str, Any]] | None) -> "AudioChain":
        if not data:
            return cls()
        nodes = [
            FilterNode(name=d["name"], params=dict(d.get("params", {})))
            for d in data
        ]
        return cls(nodes)

    # Convenience builders -------------------------------------------------

    @classmethod
    def loudnorm(
        cls,
        I: float = -16.0,
        TP: float = -1.5,
        LRA: float = 11.0,
    ) -> "AudioChain":
        """EBU R128 loudness normalisation chain."""
        return cls(
            [
                FilterNode(
                    "loudnorm",
                    {
                        "I": str(I),
                        "TP": str(TP),
                        "LRA": str(LRA),
                    },
                )
            ]
        )

    @classmethod
    def simple_eq(
        cls,
        frequency: float = 1000.0,
        width_type: str = "o",
        width: float = 1.0,
        gain: float = 0.0,
    ) -> "AudioChain":
        return cls(
            [
                FilterNode(
                    "equalizer",
                    {
                        "f": str(frequency),
                        "width_type": width_type,
                        "width": str(width),
                        "g": str(gain),
                    },
                )
            ]
        )
