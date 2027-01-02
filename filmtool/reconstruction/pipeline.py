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
    warnings: tuple[str,...] = ()

class ReconstructionBackend(Protocol):
    backend_id: str
    backend_version: str
    def reconstruct(self, request: ReconstructionRequest) -> ReconstructionResult: ...

def run_backend(backend: ReconstructionBackend, request: ReconstructionRequest) -> ReconstructionResult:
    if not all((request.consent_id,request.actor_id,request.subject_id,request.purpose)):
        raise PermissionError("explicit reconstruction consent context is required")
    source=request.source_image.resolve(strict=True)
    output=request.output_directory.resolve()
    if not source.is_file() or source.is_symlink(): raise ValueError("source image must be a regular file")
    if source == output or source in output.parents:
        raise ValueError("output directory must not contain or overwrite the source image")
    result=backend.reconstruct(request)
    if not isinstance(result,ReconstructionResult) or not result.artifact_paths:
        raise RuntimeError("backend returned no reconstruction artifacts")
    for artifact in result.artifact_paths:
        resolved=artifact.resolve(strict=True)
        if not resolved.is_file() or resolved.is_symlink():
            raise RuntimeError("backend artifact is not a regular file")
        if resolved == source: raise RuntimeError("backend must not replace the original image")
    return result
