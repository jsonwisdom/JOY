# LMFAO67 — Batch 002: Evidence Integrity (additive candidate)

**DESIGN / HOLD.** No authorization, wallet, Cloudflare deployment, R2 writes, real-world verification, or source replacement.

## Recovered baseline

Build 001 implementation is at `src/pipeline.js` on `build/dharma-karma-cw-v01`, **not** `src/evidence.js`. The existing Build 001 source and 21 tests remain unchanged on this branch. This is a separate review module with no automatic wiring.

## Contract and limits

- `jcs(value)`: candidate RFC 8785 serialization of I-JSON-compatible JavaScript values; rejects nonfinite numbers, unsupported values, cyclic objects and invalid Unicode surrogate strings. Original raw JSON duplicate key validation is **not performed** (OPEN).
- `hashRecord(record)`: SHA-256 over UTF-8 encoded candidate JCS of all record fields except `sha256`; includes predecessor refs.
- `validateFields/validateHash`: checks structural schema and content integrity; never authenticates the purported actor.
- `verifyChain(records)`: checks **provided input order**, per-stream hash links, strictly increasing logical counters, positions, and optional externally supplied expected heads. Does not infer cross-stream causality.
- `makeIncident`: produces separately hash-sealed **synthetic** incident records with explicit logical counters and an independent `incident` stream; no `Date.now` clock impersonation.

### Critical non-equivalences

- A chain ending early can appear structurally valid without a separately trusted head: **tail truncation detection HOLD** until external anchoring.
- Existing Build 001 genesis `null` and provisional sorted JSON format are **not** compatible with Batch 002's `GENESIS`/JCS candidate. Never splice or rewrite historical records.
- A SHA-256 digest is not an authenticated signature and does not establish independent verification.
- Per-stream logical clocks do not prove physical chronology or authorization validity.
- Incident separation is a structural property of this synthetic module; external incident persistence, signing and custody proof remain OPEN.

**OPEN-7**: RFC 8785 is proposed only, not approved. Pinning portable implementations and validation against raw I-JSON across Node, Python, Go and Rust is outstanding.

## Test commands

`cd dharma-karma-cw && npm test` includes Build 001 and Batch 002 tests.
`node --test test/evidence-integrity.test.js` runs Batch 002 alone.

See `BATCH_002_RECEIPT.md` for exact bytes and status. **No production promotion.**
