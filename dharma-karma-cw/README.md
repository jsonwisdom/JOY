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
