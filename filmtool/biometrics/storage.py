"""Local SQLite persistence. Templates are encrypted before they enter SQLite."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Protocol

from .core import ConsentRecord, EnrollmentRecord, VerificationRecord


class TemplateCipher(Protocol):
    def encrypt(self, plaintext: bytes) -> bytes: ...
    def decrypt(self, ciphertext: bytes) -> bytes: ...


class AesGcmCipher:
    """AES-256-GCM adapter; key management and rotation remain caller responsibilities."""

    def __init__(self, key: bytes):
        if len(key) != 32:
            raise ValueError("AES-256-GCM requires a 32-byte key")
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError as exc:
            raise RuntimeError("install cryptography to enable AES-GCM template encryption") from exc
        self._aes = AESGCM(key)

    def encrypt(self, plaintext: bytes) -> bytes:
        import os
        nonce = os.urandom(12)
        return nonce + self._aes.encrypt(nonce, plaintext, b"filmtool-biometric-template-v1")

    def decrypt(self, ciphertext: bytes) -> bytes:
        if len(ciphertext) < 29:
            raise ValueError("encrypted template is truncated")
        return self._aes.decrypt(ciphertext[:12], ciphertext[12:], b"filmtool-biometric-template-v1")


class SQLiteBiometricStore:
    """SQLite store with explicit consent, enrollment and verification records."""

    def __init__(self, path: str | Path, cipher: TemplateCipher):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists() and self.path.is_symlink():
            raise ValueError("biometric database must not be a symlink")
        self.cipher = cipher
        with self._connect() as db:
            db.executescript("""
                PRAGMA foreign_keys=ON;
                CREATE TABLE IF NOT EXISTS consents (
                    consent_id TEXT PRIMARY KEY, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS enrollments (
                    enrollment_id TEXT PRIMARY KEY, payload TEXT NOT NULL,
                    encrypted_template BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS verifications (
                    verification_id TEXT PRIMARY KEY, payload TEXT NOT NULL
                );
            """)
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def save_consent(self, consent: ConsentRecord) -> None:
        with self._connect() as db:
            db.execute("INSERT INTO consents VALUES (?, ?)",
                       (consent.consent_id, json.dumps(consent.__dict__, sort_keys=True)))

    def get_consent(self, consent_id: str) -> ConsentRecord | None:
        with self._connect() as db:
            row = db.execute("SELECT payload FROM consents WHERE consent_id=?", (consent_id,)).fetchone()
        return ConsentRecord(**json.loads(row[0])) if row else None

    def revoke_consent(self, consent_id: str, revoked_at: str) -> None:
        consent = self.get_consent(consent_id)
        if consent is None:
            raise KeyError(consent_id)
        updated = ConsentRecord(**{**consent.__dict__, "revoked_at": revoked_at})
        with self._connect() as db:
            db.execute("UPDATE consents SET payload=? WHERE consent_id=?",
                       (json.dumps(updated.__dict__, sort_keys=True), consent_id))

    def save_enrollment(self, record: EnrollmentRecord, encrypted_template: bytes) -> None:
        with self._connect() as db:
            db.execute("INSERT INTO enrollments VALUES (?, ?, ?)",
                       (record.enrollment_id, json.dumps(record.__dict__, sort_keys=True), encrypted_template))

    def get_enrollment(self, enrollment_id: str):
        with self._connect() as db:
            row = db.execute("SELECT payload, encrypted_template FROM enrollments WHERE enrollment_id=?",
                             (enrollment_id,)).fetchone()
        if not row:
            return None
        return EnrollmentRecord(**json.loads(row[0])), bytes(row[1])

    def save_verification(self, record: VerificationRecord) -> None:
        payload = {**record.__dict__, "status": record.status.value, "result_state": record.result_state.value}
        with self._connect() as db:
            db.execute("INSERT INTO verifications VALUES (?, ?)",
                       (record.verification_id, json.dumps(payload, sort_keys=True)))

    def delete_enrollment(self, enrollment_id: str) -> bool:
        with self._connect() as db:
            cursor = db.execute("DELETE FROM enrollments WHERE enrollment_id=?", (enrollment_id,))
            return cursor.rowcount == 1
