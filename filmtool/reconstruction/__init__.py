"""Offline-first reconstruction validation and evidence primitives.

GPU reconstruction is supplied by an explicitly configured external backend.
"""
from .biometric_features import BiometricAuthorization, FeatureComparison, FeatureVector, compare_features
from .camera_calibration import CameraModel, reprojection_error
from .evidence import EvidenceRecord, EvidenceStatus, create_evidence, verify_evidence
from .gaussian_ply import GaussianPlyReport, inspect_gaussian_ply
from .geometry import Bounds3D, validate_points
from .hashing import sha256_file
from .image_input import ImageInfo, inspect_image
from .landmarks import LandmarkSet, validate_landmarks
from .pipeline import ReconstructionBackend, ReconstructionRequest, ReconstructionResult, run_backend
from .quality_assurance import QACheck, QAReport, evaluate_qa

__all__ = [
    "BiometricAuthorization", "Bounds3D", "CameraModel", "EvidenceRecord",
    "EvidenceStatus", "FeatureComparison", "FeatureVector", "GaussianPlyReport",
    "ImageInfo", "LandmarkSet", "QACheck", "QAReport", "ReconstructionBackend",
    "ReconstructionRequest", "ReconstructionResult", "compare_features",
    "create_evidence", "evaluate_qa", "inspect_gaussian_ply", "inspect_image",
    "reprojection_error", "run_backend", "sha256_file", "validate_landmarks",
    "validate_points", "verify_evidence",
]
