"""Consent-gated 1:1 feature comparison; no detector, identity lookup or 1:N search."""
from dataclasses import dataclass
from datetime import datetime, timezone
import math
@dataclass(frozen=True)
class BiometricAuthorization:
    actor_id: str
    subject_id: str
    purpose: str
    scope: str
    consent_id: str
    issued_at: str
    expires_at: str | None = None
    revoked: bool = False
    def validate(self, *, actor_id: str, subject_id: str, purpose: str) -> None:
        if self.scope!="BIOMETRIC_1_TO_1" or self.actor_id!=actor_id or self.subject_id!=subject_id: raise PermissionError("authorization does not permit this actor/subject 1:1 operation")
        if self.purpose!=purpose or not self.consent_id or self.revoked: raise PermissionError("consent purpose mismatch, missing consent, or revoked consent")
        now=datetime.now(timezone.utc); issued=datetime.fromisoformat(self.issued_at.replace("Z","+00:00"))
        if issued.tzinfo is None or issued>now: raise PermissionError("consent is not yet effective")
        if self.expires_at:
            expires=datetime.fromisoformat(self.expires_at.replace("Z","+00:00"))
            if expires.tzinfo is None or expires<=now: raise PermissionError("consent has expired")
@dataclass(frozen=True)
class FeatureVector:
    model_id: str
    model_sha256: str
    values: tuple[float,...]
    def validate(self):
        if not self.model_id or len(self.model_sha256)!=64 or any(c not in "0123456789abcdef" for c in self.model_sha256): raise ValueError("feature model identity and SHA-256 are required")
        if not self.values or any(type(v) not in (int,float) or not math.isfinite(v) for v in self.values): raise ValueError("feature vector must contain finite values")
@dataclass(frozen=True)
class FeatureComparison:
    similarity: float
    confidence_label: str
    uncertainty: str
def compare_features(reference: FeatureVector, probe: FeatureVector, *, authorization: BiometricAuthorization, actor_id: str, subject_id: str, purpose: str) -> FeatureComparison:
    authorization.validate(actor_id=actor_id,subject_id=subject_id,purpose=purpose)
    reference.validate(); probe.validate()
    if reference.model_id!=probe.model_id or reference.model_sha256!=probe.model_sha256: raise ValueError("feature vectors must use the same pinned model and hash")
    if len(reference.values)!=len(probe.values): raise ValueError("feature dimensions differ")
    dot=sum(a*b for a,b in zip(reference.values,probe.values)); na=math.sqrt(sum(a*a for a in reference.values)); nb=math.sqrt(sum(b*b for b in probe.values))
    if na==0 or nb==0: raise ValueError("zero-norm feature vector")
    score=max(-1.0,min(1.0,dot/(na*nb)))
    return FeatureComparison(score,"NOT_CALIBRATED","Cosine similarity is model-dependent, not a probability or proof of identity; independent validation and human review are required.")
