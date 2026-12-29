"""Structured stage results — the honesty contract."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class StageStatus(str, Enum):
    EXECUTED_PROCEDURALLY = "executed_procedurally"
    EXECUTED_NEURALLY = "executed_neurally"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass
class StageResult:
    stage: str
    status: StageStatus
    data: Any = None
    reason: str = ""
    error: str = ""
    metadata: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status in (
            StageStatus.EXECUTED_PROCEDURALLY,
            StageStatus.EXECUTED_NEURALLY,
        )

    @classmethod
    def procedural(cls, stage: str, data: Any = None, **meta) -> "StageResult":
        return cls(stage=stage, status=StageStatus.EXECUTED_PROCEDURALLY,
                   data=data, metadata=meta)

    @classmethod
    def neural(cls, stage: str, data: Any = None, **meta) -> "StageResult":
        return cls(stage=stage, status=StageStatus.EXECUTED_NEURALLY,
                   data=data, metadata=meta)

    @classmethod
    def skipped(cls, stage: str, reason: str = "") -> "StageResult":
        return cls(stage=stage, status=StageStatus.SKIPPED, reason=reason)

    @classmethod
    def failed(cls, stage: str, error: str = "") -> "StageResult":
        return cls(stage=stage, status=StageStatus.FAILED, error=str(error))
