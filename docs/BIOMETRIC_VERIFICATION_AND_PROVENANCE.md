# Filmtool biometric verification and provenance

**Work order:** FILMTOOL-BIOMETRIC-PROVENANCE-001  
**Implementation language:** Python; Filmtool supports Python 3.10+  
**Status:** Initial provider-neutral service boundary; not a certified biometric product.

## Scope and prohibited workflows

This subsystem is limited to explicit-consent, user-controlled 1:1 verification against one named enrollment. It does not identify unknown people, search galleries or populations, maintain watchlists, collect covertly, surveil continuously, infer sensitive traits, or assess criminality, risk or guilt. Similarity is not identity proof. No biometric accuracy or demographic fairness claim is made.

## Reconciled architecture

- `filmtool.biometrics.core`: consent validation, enrollment, 1:1 matching orchestration, thresholds and human-review event recording.
- `filmtool.biometrics.storage`: SQLite persistence and an AES-256-GCM adapter. The encryption key must be supplied by the host's secret/key-management system; there is no plaintext fallback.
- `filmtool.biometrics.provenance`: dedicated, versioned, canonical JSONL evidence domain with SHA-256 chain verification.
- `filmtool.provenance`: existing project-level ledger remains intact and is not replaced.
- `tests/test_biometrics.py`: deterministic synthetic-only provider and fixtures.

The service accepts a provider explicitly. No default production matcher is bundled. The provider interface is not permission-bearing: the service checks consent, actor, subject, enrollment ownership and matching consent before template decryption or provider matching.

## Data and security model

Enrollment and verification are bound to the exact provider ID and version. A provider change requires an explicit migration or re-enrollment path; a different provider cannot silently interpret an existing template. Capture timestamps must be valid timezone-aware ISO-8601 values.

Raw samples are passed transiently to the provider and are not written to SQLite or ordinary logs. The synthetic flag is caller-supplied metadata, not a trusted sensor attestation; deployments must bind it to a trusted fixture/capture source. The service rejects mixing synthetic enrollments with non-synthetic verification and vice versa. The provider-generated template is encrypted before persistence. AES-GCM is optional and requires the `cryptography` package and an externally managed 32-byte key. The test-only cipher is intentionally insecure and must never be used with real data.

Template hashes are integrity checks, not protection against template inversion or proof of authenticity. Backups, replicas, filesystem snapshots and SSD wear-leveling may retain deleted ciphertext; host backup lifecycle and key destruction must be addressed separately. Key rotation and hardware-backed key storage are host responsibilities. Database permissions are set to owner-only where supported.

Consent revocation is checked on each operation. Enrollment deletion removes the active SQLite row; this does not prove deletion from external backups. Denied operations must not invoke matching or append success evidence.

## Matching semantics

Providers return a similarity value in [0, 1], not a calibrated probability. Thresholds are explicit, validated and captured in every verification record. Boundary scores are sent to `REVIEW_REQUIRED`; low-quality samples are `INDETERMINATE`. `VERIFIED` means only that the selected provider's configured threshold was met for this 1:1 operation. It does not establish legal identity, authorship, truth or entitlement. Confidence is labelled `NOT_CALIBRATED`.

A production provider must be independently evaluated, pinned by version and artifact digest, documented for its preprocessing and operating conditions, and reviewed before deployment. Do not use the included synthetic provider as a production matcher.

## Evidence and integrity

Every persisted operation records the consent/enrollment references, capture source/time, source sample hash, provider/version, template hash at enrollment, thresholds, result, uncertainty and synthetic marker. The evidence ledger records schema version, sequence, unique event ID, previous hash and current hash. Incomplete trailing writes are reported as `INCOMPLETE`; tampering or broken links are `INVALID`. The implementation never repairs a broken chain.

A hash chain alone is not a signature. The optional `Ed25519CheckpointSigner` signs a valid ledger checkpoint using a caller-managed 32-byte private key. Verification requires a separately pinned 32-byte public key and expected key ID; a key carried in a checkpoint is never trusted as its own trust anchor. Signing requires the `cryptography` package from `filmtool[biometrics]`. No private key is embedded in Filmtool. A valid signature attributes the checkpoint to the holder of the pinned key, but does not establish trusted time or factual truth.

## Human review and appeals

Reviewer actions are not exposed as a public service method in this initial implementation because authenticated reviewer authorization is not yet integrated. A host adapter may append a reviewer event only after authenticating the reviewer, checking the verification reference and enforcing separation of duties. Appeals must be represented as a distinct `APPEAL` event. Reviewer account management and an appeal workflow UI remain host responsibilities.

## Filmtool and external integration

OpenTimelineIO remains canonical. Biometric decisions must not be inserted as authoritative identity facts in the timeline. A future UI may add an optional annotation containing only a verification-record reference and review state. FFmpeg, FFprobe, media import/export, audio, project persistence and existing Prompt Playbook workflows are unchanged.

Rust3D is optional and visual-only. It may render synthetic workflow illustrations or evidence-flow diagrams. No raw samples, templates, identifiers or biometric metadata may be sent to Rust3D or an MCP tool. Filmtool does not depend on Rust3D for matching.

Filmtool currently has no declared HTTP server framework in its runtime dependencies. The service is therefore transport-neutral; the suggested `/api/v1/biometrics/*` routes are an integration contract, not endpoints claimed to exist. A future adapter must authenticate every request, enforce per-record authorization and never expose templates.

## Prompt Playbook Pro playbook requirements

The following independently authored playbook subjects are required for orchestration: Enrollment; Consent Validation; 1:1 Verification; Provenance Generation; Evidence Integrity; Human Review; Retention and Deletion; Security Regression; Release Acceptance.

Each playbook must state objective, inputs, authorization, procedure, outputs, failure conditions, verification criteria and provenance requirements. Prompts are untrusted instructions/data and cannot grant access. No runtime dependency on Prompt Playbook Pro is introduced and no companion application/book content is copied.

## Acceptance gaps

The initial implementation does not yet provide a production matcher, signed checkpoints, configurable retention scheduler, cryptographic erasure, export authorization/reporting, API routes, reviewer identity federation, deletion verification across backups, or a complete integration/regression test matrix. It must not be described as production-ready until these are implemented and independently verified.
