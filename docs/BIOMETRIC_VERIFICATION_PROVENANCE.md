# Biometric verification and provenance

## Scope and reference

This Filmtool milestone implements consent-gated **1:1 biometric verification**
and provenance. Prompt Playbook Pro is used as an orchestration and prompt
design reference; this integration is independently authored and does not
vendor or reproduce third-party source content.

The matcher receives samples only through an explicitly configured provider.
The repository includes no facial feature extractor, camera capture pipeline,
unknown-person identification, or population search. It does not provide 1:N
matching, watchlists, or surveillance.

## Matching and review

- Enrollment and verification require a matching actor, subject, consent ID,
  purpose, and explicit `BIOMETRIC_1_TO_1` scope.
- Authorization checks happen before template decryption or provider calls.
- Enrolled templates are encrypted before SQLite persistence using an injected
  cipher. AES-256-GCM is optional via `filmtool[biometrics]`; key management,
  rotation, and recovery remain deployment responsibilities.
- Providers report sample quality and similarity. Scores are not calibrated
  probabilities or proof of identity.
- Configured accept/reject boundaries and a review margin produce
  `REVIEW_REQUIRED` near decision boundaries.
- Synthetic and non-synthetic evidence cannot be mixed.

The included CI provider is synthetic and must never be used for real biometric
data. Production provider selection requires separate model validation,
licensing, security, and performance review.

## Provenance and integrity

The dedicated JSONL evidence ledger records versioned canonical events and
links each event to its predecessor with SHA-256. Verification returns
`VALID`, `INVALID`, or `INCOMPLETE`; malformed or truncated records are not
silently repaired, and appends fail closed when the existing ledger is invalid.

Optional Ed25519 checkpoints can be signed using a caller-managed private key.
Verification requires a separately pinned public key and expected key ID; a
key embedded in a checkpoint is never trusted as its own trust anchor.

A hash chain and signature establish integrity relative to a trusted key, not
the truth of a capture, identity, timestamp, or provider claim.

## Privacy and operational boundaries

- Raw samples are not written to the evidence ledger.
- Templates are encrypted at rest by an injected cipher.
- Consent revocation is enforced before later operations.
- Enrollment deletion is explicit and audited.
- No network, cloud model, Rust3D, or MCP dependency is introduced.
- No real biometric samples are used in tests or CI.
- Backup copies, database snapshots, filesystem recovery, and external exports
  require deployment-level retention and deletion controls.

## Prompt Playbook Pro companion

`filmtool.biometric_playbook.build_biometric_provenance_prompt` creates a
non-executing evidence-review prompt from an allowlist of non-biometric
metadata. It rejects raw samples, embeddings, templates, media paths, and
unknown fields. It cannot grant consent, run a matcher, inspect media, change
thresholds, or make identity claims.
