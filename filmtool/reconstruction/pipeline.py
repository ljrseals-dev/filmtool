"""Explicit backend adapter boundary; this package does not pretend to run gsplat."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
@dataclass(frozen=True)
class ReconstructionRequest:
    source_image: Path
    output_directory: Path
    configuration: dict
    consent_id: str
    actor_id: str
    subject_id: str
    purpose: str
@dataclass(frozen=True)
class ReconstructionResult:
    artifact_paths: tuple[Path,...]
    backend_id: str
    backend_version: str
    model_sha256: str | None
    warnings: tuple[str,...]=()
class ReconstructionBackend(Protocol):
    backend_id: str
    backend_version: str
    def reconstruct(self, request: ReconstructionRequest) -> ReconstructionResult: ...
def run_backend(backend: ReconstructionBackend, request: ReconstructionRequest) -> ReconstructionResult:
    if not all((request.consent_id,request.actor_id,request.subject_id,request.purpose)):
        raise PermissionError("explicit reconstruction consent context is required")
    candidate=Path(request.source_image).expanduser()
    if candidate.is_symlink(): raise ValueError("source image must not be a symlink")
    source=candidate.resolve(strict=True)
    output=Path(request.output_directory).expanduser().resolve()
    if not source.is_file(): raise ValueError("source image must be a regular file")
    if output==source or source.is_relative_to(output):
        raise ValueError("output directory must not contain or overwrite the source image")
    result=backend.reconstruct(request)
    if not isinstance(result,ReconstructionResult) or not result.artifact_paths:
        raise RuntimeError("backend returned no reconstruction artifacts")
    for artifact in result.artifact_paths:
        candidate=Path(artifact)
        if candidate.is_symlink(): raise RuntimeError("backend artifact must not be a symlink")
        resolved=candidate.resolve(strict=True)
        if not resolved.is_file() or resolved==source: raise RuntimeError("backend artifact is invalid or replaces source image")
    return result
