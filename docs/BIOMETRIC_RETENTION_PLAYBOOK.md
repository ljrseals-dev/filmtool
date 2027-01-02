# Biometric retention and deletion playbook

**Work order:** FILMTOOL-BIOMETRIC-PROVENANCE-001  
**Capability:** deterministic retention planning  
**Status:** implemented as a read-only policy evaluator; no scheduler or deletion worker is provided.

## Objective

Evaluate whether an enrollment should be retained, is eligible for deletion under a configured maximum age, or is protected by an explicit legal hold. The evaluator is a planning aid and is not an authorization system.

## Inputs

- A persisted `EnrollmentRecord` with a timezone-aware ISO-8601 `created_at`.
- A `RetentionPolicy` with a strictly positive maximum age.
- Optional explicit enrollment IDs covered by a legal hold.
- An optional timezone-aware evaluation time for deterministic testing.

## Procedure

1. The host obtains the enrollment records through an authorized store query.
2. The host constructs a policy approved by its data owner and legal/privacy governance.
3. Call `plan_retention` to produce a stable plan sorted by enrollment ID.
4. Review legal holds and policy provenance before acting on any eligible item.
5. The host separately authorizes and performs deletion using its approved lifecycle.
6. Record deletion request, outcome, and any failures in the evidence system.
7. Independently verify active database state, backups, replicas, snapshots and key lifecycle.

## Dispositions

- `RETAIN`: configured maximum age has not elapsed.
- `ELIGIBLE_FOR_DELETION`: maximum age has elapsed; this is not a deletion command.
- `LEGAL_HOLD`: an explicit hold overrides age-based eligibility.

Invalid or timezone-naive timestamps and non-positive retention periods fail closed.

## Outputs and provenance

Each decision contains the enrollment ID, disposition, computed expiry timestamp and a reason. The function does not mutate records, access storage, decrypt templates, append evidence, schedule work or delete data. The caller must preserve the policy version, evaluation time, operator/authorization context and resulting decision set in its own audit record.

## Failure conditions

- Missing or malformed enrollment creation timestamp.
- Timestamp without timezone.
- Naive evaluation time.
- Non-positive maximum age.
- Missing authorization to read or delete the referenced enrollment.

## Acceptance boundary

This increment does **not** implement retention scheduling, automated deletion, cryptographic erasure, backup/replica deletion verification, legal-hold governance, or deletion receipts. Deleting a SQLite row is not proof that ciphertext has disappeared from backups, replicas, filesystem snapshots or storage media. Those controls remain release gates.
