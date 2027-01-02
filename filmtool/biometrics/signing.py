"""Optional Ed25519 signatures for externally stored provenance checkpoints.

The verifier requires a separately pinned public key. A public key embedded in a
checkpoint is never trusted as its own trust anchor.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
from typing import Any

from .provenance import EvidenceLedger, canonical_json, IntegrityStatus


class Ed25519CheckpointSigner:
    """Sign ledger checkpoints with a caller-managed Ed25519 private key."""

    def __init__(self, private_key: bytes, *, key_id: str):
        if not key_id or len(private_key) != 32:
            raise ValueError("a key id and 32-byte Ed25519 private key are required")
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        except ImportError as exc:
            raise RuntimeError("install filmtool[biometrics] for Ed25519 signing") from exc
        self._key = Ed25519PrivateKey.from_private_bytes(private_key)
        self.key_id = key_id

    def create_checkpoint(self, ledger: EvidenceLedger) -> dict[str, Any]:
        status = ledger.verify()
        if status["status"] != IntegrityStatus.VALID.value:
            raise ValueError(f"cannot sign non-valid ledger: {status['status']}")
        payload = {
            "schema_version": 1,
            "algorithm": "Ed25519",
            "key_id": self.key_id,
            "sequence": status["verified_records"],
            "last_hash": status["last_hash"],
            "signed_at": datetime.now(timezone.utc).isoformat(),
        }
        signature = self._key.sign(canonical_json(payload))
        return {**payload, "signature": base64.b64encode(signature).decode("ascii")}


def verify_checkpoint(checkpoint: dict[str, Any], *, trusted_public_key: bytes,
                      expected_key_id: str) -> bool:
    """Verify with a public key pinned by the caller, never a key from the document."""
    if not expected_key_id or checkpoint.get("key_id") != expected_key_id:
        return False
    if checkpoint.get("schema_version") != 1 or checkpoint.get("algorithm") != "Ed25519":
        return False
    if not isinstance(trusted_public_key, bytes) or len(trusted_public_key) != 32:
        return False
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        signature = base64.b64decode(checkpoint["signature"], validate=True)
        payload = {key: value for key, value in checkpoint.items() if key != "signature"}
        Ed25519PublicKey.from_public_bytes(trusted_public_key).verify(
            signature, canonical_json(payload)
        )
        return True
    except (ImportError, KeyError, TypeError, ValueError):
        return False
    except Exception as exc:
        # InvalidSignature is a provider exception, kept optional to avoid importing
        # cryptography at module import time.
        if exc.__class__.__name__ == "InvalidSignature":
            return False
        raise
