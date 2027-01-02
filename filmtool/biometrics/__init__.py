"""Consent-gated, 1:1 biometric verification primitives for Filmtool.

No identification/search workflow or default biometric provider is included.
"""
from .core import (
    BiometricProvider, ConsentRecord, EnrollmentRecord, MatchThresholds,
    ResultState, VerificationRecord, VerificationService, VerificationStatus,
)
from .provenance import EvidenceLedger, IntegrityStatus
from .storage import AesGcmCipher, SQLiteBiometricStore, TemplateCipher
from .signing import Ed25519CheckpointSigner, verify_checkpoint
from .review import (
    ReviewDecision, ReviewDecisionKind, ReviewerAuthorization,
    record_human_review, verification_digest,
)

__all__ = [
    "AesGcmCipher", "BiometricProvider", "ConsentRecord", "EnrollmentRecord",
    "EvidenceLedger", "IntegrityStatus", "MatchThresholds", "ResultState",
    "SQLiteBiometricStore", "TemplateCipher", "VerificationRecord",
    "Ed25519CheckpointSigner", "verify_checkpoint",
    "VerificationService", "VerificationStatus", "ReviewDecision",
    "ReviewDecisionKind", "ReviewerAuthorization", "record_human_review",
    "verification_digest",
]
