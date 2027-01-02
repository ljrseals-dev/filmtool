"""Offline-first reconstruction validation and evidence primitives.

GPU reconstruction is supplied by an explicitly configured external backend.
"""
from .camera_calibration import CameraModel, reprojection_error
from .evidence import EvidenceRecord, EvidenceStatus, create_evidence, verify_evidence
from .gaussian_ply import GaussianPlyReport, inspect_gaussian_ply
from .geometry import Bounds3D, validate_points
from .hashing import sha256_file
from .image_input import ImageInfo, inspect_image
from .pipeline import ReconstructionBackend, ReconstructionRequest, ReconstructionResult, run_backend

__all__ = [
    "Bounds3D", "CameraModel", "EvidenceRecord", "EvidenceStatus",
    "GaussianPlyReport", "ImageInfo", "ReconstructionBackend",
    "ReconstructionRequest", "ReconstructionResult", "create_evidence",
    "inspect_gaussian_ply", "inspect_image", "reprojection_error",
    "run_backend", "sha256_file", "validate_points", "verify_evidence",
]
