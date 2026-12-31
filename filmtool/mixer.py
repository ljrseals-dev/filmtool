"""Persistent, validated mixer state for Filmtool's OTIO timeline.

This module models channel strips, sends, routing and frame-addressed automation.
It deliberately does not claim real-time playback or sample-accurate processing;
the current renderer consumes the established FFmpeg filter-chain path.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
import math
from typing import Any


SCHEMA_VERSION = 1
CHANNEL_KINDS = {
    "dialogue", "voiceover", "music", "sfx", "foley", "ambience",
    "submix", "master",
}
AUTOMATABLE = {
    "gain_db", "pan", "mute", "send_level_db",
    "eq_frequency", "eq_gain_db", "eq_q", "threshold_db",
    "ratio", "attack_ms", "release_ms", "effect_parameter",
}


def db_to_linear(db: float) -> float:
    """Convert dBFS gain to a linear multiplier; -inf is represented by zero."""
    value = float(db)
    if math.isnan(value) or value == math.inf:
        raise ValueError("gain must be finite or negative infinity")
    if value == -math.inf:
        return 0.0
    return 10.0 ** (value / 20.0)


def linear_to_db(value: float) -> float:
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < 0:
        raise ValueError("linear gain must be finite and non-negative")
    return -math.inf if numeric == 0 else 20.0 * math.log10(numeric)


def constant_power_pan(pan: float) -> tuple[float, float]:
    """Return equal-power left/right gains for pan in [-1, 1]."""
    value = float(pan)
    if not math.isfinite(value) or not -1.0 <= value <= 1.0:
        raise ValueError("pan must be between -1 and 1")
    angle = (value + 1.0) * math.pi / 4.0
    return math.cos(angle), math.sin(angle)


class AutomationMode(str, Enum):
    OFF = "off"
    READ = "read"
    TOUCH = "touch"
    LATCH = "latch"
    WRITE = "write"


@dataclass
class AutomationPoint:
    frame: int
    value: float | bool

    def validate(self) -> None:
        if isinstance(self.frame, bool) or int(self.frame) != self.frame or self.frame < 0:
            raise ValueError("automation frame must be a non-negative integer")
        if isinstance(self.value, bool):
            return
        if not math.isfinite(float(self.value)):
            raise ValueError("automation value must be finite")


@dataclass
class AutomationLane:
    parameter: str
    points: list[AutomationPoint] = field(default_factory=list)
    mode: AutomationMode = AutomationMode.READ

    def validate(self) -> None:
        if self.parameter not in AUTOMATABLE:
            raise ValueError(f"unsupported automation parameter: {self.parameter}")
        previous = -1
        for point in self.points:
            point.validate()
            if point.frame <= previous:
                raise ValueError("automation frames must be strictly increasing")
            previous = point.frame
        self.mode = AutomationMode(self.mode)

    def evaluate(self, frame: int, default: float | bool) -> float | bool:
        """Evaluate linear, frame-addressed automation; endpoint values are held."""
        self.validate()
        if self.mode in (AutomationMode.OFF, AutomationMode.WRITE) or not self.points:
            return default
        if frame < 0:
            raise ValueError("frame must be non-negative")
        if frame <= self.points[0].frame:
            return self.points[0].value
        if frame >= self.points[-1].frame:
            return self.points[-1].value
        for left, right in zip(self.points, self.points[1:]):
            if left.frame <= frame <= right.frame:
                if isinstance(left.value, bool) or isinstance(right.value, bool):
                    return left.value
                fraction = (frame - left.frame) / (right.frame - left.frame)
                return float(left.value) + (float(right.value) - float(left.value)) * fraction
        return default

    def record(self, frame: int, value: float | bool) -> None:
        """Write a deterministic point, replacing an existing point at that frame."""
        point = AutomationPoint(frame, value)
        point.validate()
        self.points = [p for p in self.points if p.frame != frame]
        self.points.append(point)
        self.points.sort(key=lambda p: p.frame)
        self.validate()


@dataclass
class Send:
    target_id: str
    level_db: float = -12.0
    pre_fader: bool = False
    enabled: bool = True

    def validate(self) -> None:
        if not self.target_id:
            raise ValueError("send target_id is required")
        if not math.isfinite(float(self.level_db)):
            raise ValueError("send level must be finite")
        if not isinstance(self.pre_fader, bool) or not isinstance(self.enabled, bool):
            raise ValueError("send flags must be booleans")


@dataclass
class ChannelStrip:
    id: str
    name: str
    kind: str = "dialogue"
    color: str = "#64748b"
    source_track: str | None = None
    gain_db: float = 0.0
    pan: float = 0.0
    muted: bool = False
    solo: bool = False
    solo_safe: bool = False
    output_id: str | None = None
    sends: list[Send] = field(default_factory=list)
    inserts: list[dict[str, Any]] = field(default_factory=list)
    automation: dict[str, AutomationLane] = field(default_factory=dict)
    channel_count: int = 2

    def validate(self) -> None:
        if not self.id or not self.name:
            raise ValueError("channel id and name are required")
        if self.kind not in CHANNEL_KINDS:
            raise ValueError(f"unsupported channel kind: {self.kind}")
        if not math.isfinite(float(self.gain_db)) or not -120.0 <= self.gain_db <= 24.0:
            raise ValueError("gain_db must be between -120 and +24 dB")
        constant_power_pan(self.pan)
        if any(not isinstance(v, bool) for v in (self.muted, self.solo, self.solo_safe)):
            raise ValueError("mute, solo and solo_safe must be booleans")
        if self.channel_count not in (1, 2, 6):
            raise ValueError("channel_count must be mono (1), stereo (2), or 5.1 (6)")
        for send in self.sends:
            send.validate()
        for lane in self.automation.values():
            lane.validate()
        if len(self.inserts) > 32:
            raise ValueError("a channel may contain at most 32 inserts")


@dataclass
class MixerState:
    channels: dict[str, ChannelStrip] = field(default_factory=dict)
    master_id: str = "master"

    def add_channel(self, channel: ChannelStrip) -> None:
        channel.validate()
        if channel.id in self.channels:
            raise ValueError(f"duplicate channel id: {channel.id}")
        if channel.kind == "master" and any(c.kind == "master" for c in self.channels.values()):
            raise ValueError("mixer may contain only one master channel")
        self.channels[channel.id] = channel
        try:
            self.validate()
        except Exception:
            self.channels.pop(channel.id, None)
            raise

    def get_channel(self, channel_id: str) -> ChannelStrip:
        try:
            return self.channels[channel_id]
        except KeyError as exc:
            raise KeyError(f"unknown mixer channel: {channel_id}") from exc

    def validate(self) -> None:
        if self.master_id not in self.channels:
            raise ValueError("mixer master channel is missing")
        if self.channels[self.master_id].kind != "master":
            raise ValueError("master_id must identify a master channel")
        for channel in self.channels.values():
            channel.validate()
            if channel.output_id is not None and channel.output_id not in self.channels:
                raise ValueError(f"unknown output route: {channel.output_id}")
            for send in channel.sends:
                if send.target_id not in self.channels:
                    raise ValueError(f"unknown send target: {send.target_id}")
        # Treat sends and main outputs as graph edges. Any cycle can feed back.
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(node: str) -> None:
            if node in visiting:
                raise ValueError(f"routing feedback loop detected at {node}")
            if node in visited:
                return
            visiting.add(node)
            channel = self.channels[node]
            targets = ([channel.output_id] if channel.output_id else [])
            targets.extend(s.target_id for s in channel.sends if s.enabled)
            for target in targets:
                visit(target)
            visiting.remove(node)
            visited.add(node)

        for channel_id in self.channels:
            visit(channel_id)
        if self.channels[self.master_id].output_id is not None:
            raise ValueError("master channel cannot route to another channel")

    def set_output(self, channel_id: str, target_id: str | None) -> None:
        channel = self.get_channel(channel_id)
        previous = channel.output_id
        channel.output_id = target_id
        try:
            self.validate()
        except Exception:
            channel.output_id = previous
            raise

    def add_send(self, channel_id: str, send: Send) -> None:
        channel = self.get_channel(channel_id)
        channel.sends.append(send)
        try:
            self.validate()
        except Exception:
            channel.sends.pop()
            raise

    def audible(self, channel_id: str) -> bool:
        channel = self.get_channel(channel_id)
        if channel.muted:
            return False
        soloed = [c for c in self.channels.values() if c.solo]
        if not soloed:
            return True
        return channel.solo or channel.solo_safe or channel.kind in ("master", "submix")

    def effective_gain(self, channel_id: str, frame: int | None = None) -> float:
        channel = self.get_channel(channel_id)
        if not self.audible(channel_id):
            return 0.0
        gain = channel.gain_db
        lane = channel.automation.get("gain_db")
        if lane is not None and frame is not None:
            gain = float(lane.evaluate(frame, gain))
        return db_to_linear(gain)

    def to_metadata(self) -> dict[str, Any]:
        self.validate()
        return {
            "schema_version": SCHEMA_VERSION,
            "master_id": self.master_id,
            "channels": {
                key: {
                    **{k: v for k, v in asdict(channel).items()
                       if k not in ("sends", "automation")},
                    "sends": [asdict(send) for send in channel.sends],
                    "automation": {
                        name: {
                            "parameter": lane.parameter,
                            "mode": lane.mode.value,
                            "points": [asdict(point) for point in lane.points],
                        }
                        for name, lane in channel.automation.items()
                    },
                }
                for key, channel in self.channels.items()
            },
        }

    @classmethod
    def from_metadata(cls, data: dict[str, Any]) -> "MixerState":
        if not hasattr(data, "get") or data.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("unsupported mixer metadata schema")
        channels: dict[str, ChannelStrip] = {}
        for key, raw in data.get("channels", {}).items():
            values = dict(raw)
            sends = [Send(**item) for item in values.pop("sends", [])]
            automation = {}
            for name, lane in values.pop("automation", {}).items():
                automation[name] = AutomationLane(
                    parameter=lane["parameter"],
                    mode=AutomationMode(lane.get("mode", "read")),
                    points=[AutomationPoint(**point) for point in lane.get("points", [])],
                )
            channel = ChannelStrip(**values, sends=sends, automation=automation)
            if channel.id != key:
                raise ValueError("mixer channel key/id mismatch")
            channels[key] = channel
        state = cls(channels=channels, master_id=str(data.get("master_id", "master")))
        state.validate()
        return state



def ffmpeg_automation_expression(
    lane: AutomationLane, default: float, fps: float, time_expr: str = "t"
) -> str:
    """Compile a READ automation lane to an FFmpeg expression in timeline seconds.

    The FFmpeg volume filter evaluates this expression once per audio frame.
    This is block/frame-rate automation, not sample-accurate automation.
    """
    lane.validate()
    if not math.isfinite(float(default)):
        raise ValueError("automation default must be finite")
    if not math.isfinite(float(fps)) or fps <= 0:
        raise ValueError("fps must be positive and finite")
    if lane.mode in (AutomationMode.OFF, AutomationMode.WRITE) or not lane.points:
        return format(float(default), ".12g")
    if any(isinstance(point.value, bool) for point in lane.points):
        raise ValueError("gain automation values must be numeric")
    points = [(point.frame / fps, float(point.value)) for point in lane.points]
    expression = format(points[-1][1], ".12g")
    for index in range(len(points) - 2, -1, -1):
        left_t, left_v = points[index]
        right_t, right_v = points[index + 1]
        t0, t1 = format(left_t, ".12g"), format(right_t, ".12g")
        interpolation = (
            f"({format(left_v, '.12g')}+"
            f"({format(right_v - left_v, '.12g')})*"
            f"(({time_expr})-{t0})/({format(right_t-left_t, '.12g')}))"
        )
        expression = (
            f"if(lt(({time_expr})\\,{t0})\\,{format(left_v, '.12g')}\\,"
            f"if(lt(({time_expr})\\,{t1})\\,{interpolation}\\,{expression}))"
        )
    first_t, first_v = points[0]
    return (
        f"if(lt(({time_expr})\\,{format(first_t, '.12g')})\\,"
        f"{format(first_v, '.12g')}\\,{expression})"
    )


def set_mixer(timeline, mixer: MixerState) -> None:
    """Persist mixer state in timeline metadata without replacing other metadata."""
    payload = mixer.to_metadata()
    metadata = timeline.metadata.get("filmtool")
    metadata = dict(metadata.items()) if metadata is not None and hasattr(metadata, "items") else {}
    metadata["mixer"] = payload
    timeline.metadata["filmtool"] = metadata


def get_mixer(timeline) -> MixerState | None:
    """Load and validate mixer state; malformed state fails closed."""
    metadata = timeline.metadata.get("filmtool") or {}
    payload = metadata.get("mixer") if hasattr(metadata, "get") else None
    return MixerState.from_metadata(payload) if payload is not None else None
