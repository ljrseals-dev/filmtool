"""Offline-first, non-identifying 3D reconstruction validation and evidence primitives."""
from .camera_calibration import CameraModel, reprojection_error
from .evidence import EvidenceRecord, EvidenceStatus, create_evidence, verify_evidence
from .gaussian_ply import GaussianPlyReport, inspect_gaussian_ply
from .geometry import Bounds3D, validate_points
from .hashing import sha256_file
from .image_input import ImageInfo, inspect_image
from .landmarks import LandmarkSet, validate_landmarks
from .multi_view import MultiViewConsistency, assess_correspondence_consistency
from .pipeline import ReconstructionBackend, ReconstructionRequest, ReconstructionResult, run_backend
from .quality_assurance import QACheck, QAReport, evaluate_qa
from .visibility import CameraView, FrustumAttribution, attribute_frustum_visibility
__all__ = [
 "Bounds3D","CameraModel","CameraView","EvidenceRecord","EvidenceStatus","FrustumAttribution",
 "GaussianPlyReport","ImageInfo","LandmarkSet","MultiViewConsistency","QACheck","QAReport",
 "ReconstructionBackend","ReconstructionRequest","ReconstructionResult","assess_correspondence_consistency",
 "attribute_frustum_visibility","create_evidence","evaluate_qa","inspect_gaussian_ply","inspect_image",
 "reprojection_error","run_backend","sha256_file","validate_landmarks","validate_points","verify_evidence",
]
