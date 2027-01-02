"""Consent-gated, 1:1 biometric verification primitives for Filmtool.

No identification/search workflow or default biometric provider is included.
"""
from .core import (
    BiometricProvider, ConsentRecord, EnrollmentRecord, MatchThresholds,
    ResultState, VerificationRecord, VerificationService, VerificationStatus,
)
from .provenance import EvidenceLedger, IntegrityStatus
from .storage import AesGcmCipher, SQLiteBiometricStore, TemplateCipher

__all__ = [
    "AesGcmCipher", "BiometricProvider", "ConsentRecord", "EnrollmentRecord",
    "EvidenceLedger", "IntegrityStatus", "MatchThresholds", "ResultState",
    "SQLiteBiometricStore", "TemplateCipher", "VerificationRecord",
    "VerificationService", "VerificationStatus",
]
