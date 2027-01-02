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
    artifact_paths: tuple[Path, ...]
    backend_id: str
    backend_version: str
    model_sha256: str | None
    warnings: tuple[str, ...] = ()


class ReconstructionBackend(Protocol):
    backend_id: str
    backend_version: str

    def reconstruct(self, request: ReconstructionRequest) -> ReconstructionResult: ...


def _regular_file_without_symlink(path: Path, *, label: str) -> Path:
    candidate = Path(path).expanduser()
    if candidate.is_symlink():
        raise ValueError(f"{label} must not be a symlink")
    resolved = candidate.resolve(strict=True)
    if not resolved.is_file() or resolved.is_symlink():
        raise ValueError(f"{label} must be a regular file")
    return resolved


def run_backend(backend: ReconstructionBackend, request: ReconstructionRequest) -> ReconstructionResult:
    """Run only a caller-supplied backend after validating consent and path boundaries."""
    if not all((request.consent_id, request.actor_id, request.subject_id, request.purpose)):
        raise PermissionError("explicit reconstruction consent context is required")

    source = _regular_file_without_symlink(request.source_image, label="source image")
    output_candidate = Path(request.output_directory).expanduser()
    if output_candidate.exists() and output_candidate.is_symlink():
        raise ValueError("output directory must not be a symlink")
    output = output_candidate.resolve()
    if output == source or output in source.parents:
        raise ValueError("output directory must not contain or overwrite the source image")
    if output.exists() and not output.is_dir():
        raise ValueError("output destination must be a directory")

    result = backend.reconstruct(request)
    if not isinstance(result, ReconstructionResult) or not result.artifact_paths:
        raise RuntimeError("backend returned no reconstruction artifacts")
    if not result.backend_id or not result.backend_version:
        raise RuntimeError("backend identity and version are required")
    if result.model_sha256 is not None and (
        len(result.model_sha256) != 64
        or any(c not in "0123456789abcdef" for c in result.model_sha256)
    ):
        raise RuntimeError("backend model digest must be lowercase SHA-256")

    if not output.exists() or not output.is_dir() or output.is_symlink():
        raise RuntimeError("backend must create the requested output directory without using a symlink")
    output_root = output.resolve(strict=True)
    seen: set[Path] = set()
    for artifact_path in result.artifact_paths:
        artifact = _regular_file_without_symlink(artifact_path, label="backend artifact")
        if not artifact.is_relative_to(output_root):
            raise RuntimeError("backend artifacts must remain inside the requested output directory")
        if artifact == source:
            raise RuntimeError("backend must not replace the original image")
        if artifact in seen:
            raise RuntimeError("backend returned duplicate artifact paths")
        seen.add(artifact)
    return result
