# Dharma × Karma × Computer Wisdom — reference prototype v0.1

**SIMULATION ONLY / DESIGN REVIEW / AUTHORITY=false / PRODUCTION=HOLD.**

Dharma authorizes; Karma simulates permitted execution; Computer Wisdom evaluates evidence: F = V ∘ P ∘ D.

This prototype has no wallet, network, Cloudflare, document-write, or external effect integration. Any injected `perform` function is strictly for synthetic tests; it is **not** a production security boundary.

Run `cd dharma-karma-cw && npm test`. All tests must pass in CI before review; no green status is inferred from source.

Root lineage: [JAYWISDOM_BASE_ETH_ROOT_REPLAY_PLAN_V0_1.md](../JAYWISDOM_BASE_ETH_ROOT_REPLAY_PLAN_V0_1.md). Existing root plan and its pending external anchors are not altered.

## Review gates OPEN
1. Authenticated policy and human override authority.
2. Signed, authoritative revocation and trusted wall-time provider.
3. Cryptographic identity and externally witnessed evidence.
4. Independent verifier identity, evidence thresholds, and scope.
5. Durable transactional idempotency across process restarts.
6. Canonicalization interoperable across runtimes (current sorted JSON is local only).
7. Cross-system causal ordering, crash recovery, and concurrency semantics.
8. Real-world consequence provenance; SHA-256 alone is not an external attestation.

A local `Verified` result is only a simulation state. No deployment or merge is authorized.

## Build 001 independent review reconciliation — 2026-12-14

- Earlier local package receipt: **21/21 reported**; separate local artifact, not byte-identical to first GitHub submission.
- Initial GitHub PR CI: **17/17 observed**; the committed branch contained 17 tests; GitHub did not exclude four tests.
- This branch now contains 21 test definitions after four explicit new regression tests. Check fresh GitHub workflow logs before recording any new PASS.
- Required evidence fields: `event_id actor authorization_ref action consequence verification_result logical_timestamp provenance sha256 status`. All keys appear in emitted records. Conditional fields may be null depending on event type.
- OPEN-7: current deterministic serialization is sorted-key JSON with SHA-256 over the record excluding `sha256`, including predecessor refs. This is **PROVISIONAL**, **not RFC 8785 JCS**, and **not interoperable, externally anchored, or independently attested**.
- Logic Clock is an increasing per-stream integer; `now()` is a separate injected wall-clock source for validity in synthetic tests, **not authenticated or trusted**. Real expiry semantics stay OPEN.
- The key is `auth_ref:idempotency_key` and is reserved before the async operation. Across restarts/Workers it is not durable. Attempt identity and global deduplication remain OPEN.
- Tamper handling rejects with `TAMPER` and creates a separately-held **UNANCHORED_INCIDENT** because appending to a corrupted evidence chain cannot establish trustworthy provenance. External incident sealing stays OPEN.
- There is no authenticated human override implementation. OPEN-3 stays HOLD.
- A generic injected `perform` callback and verifier callback are **not security boundaries**. Real-world Karma and independent V remain HOLD.

No Cloudflare changes, wallet signatures, Drive writes, main-branch updates, merging, or deployments are authorized by this PR.
