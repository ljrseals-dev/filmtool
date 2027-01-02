# Human review playbook

**Work order:** FILMTOOL-BIOMETRIC-PROVENANCE-001  
**Capability:** independent human review evidence  
**Status:** implemented as a host-authorized review event recorder; reviewer authentication remains the host's responsibility.

## Purpose

Record a separate, accountable human decision about a specific immutable verification record. A review does not rewrite the provider's score or status and is not an automated identity determination.

## Required controls

- The host authenticates the reviewer and supplies an authorization assertion.
- The reviewer must hold the `biometric_reviewer` role.
- The reviewer must be independent of the verification actor and subject.
- A non-empty rationale and authorization reference are mandatory.
- The review is bound to a SHA-256 digest of the presented verification record.
- Review decisions are limited to `CONFIRM`, `DO_NOT_CONFIRM`, and `REQUEST_MORE_EVIDENCE`.

## Procedure

1. Retrieve the verification record through the host's authenticated review interface.
2. Verify its associated evidence chain before presenting it.
3. Authenticate the reviewer and check role, case assignment and separation of duties in the host IAM system.
4. Present relevant context with uncertainty and limitations; do not present similarity as calibrated probability or proof of identity.
5. The reviewer records a decision and rationale using `record_human_review`.
6. The event is appended to the biometric evidence ledger and binds to the verification-record digest.
7. Preserve reviewer identity, authorization reference, timestamp and decision for later audit.

## Security boundary

The module checks the host-supplied authorization assertion but cannot prove the reviewer was genuinely authenticated or entitled. The host must protect its IAM integration and authorization references. The module does not provide a web route, reviewer federation, queue, appeal workflow, multi-party approval, or database-backed review query. It does not change the original verification result.

## Acceptance

The tests cover unauthenticated reviewers, missing role, self-review, subject-review, missing authorization reference, missing rationale, invalid decision and naive timestamps. Exact-head CI is required before these tests can be claimed as passing.
