# HEIDEE witness — simulated quantum-kernel evidence

Date: 2026-12-03  
Status: DRAFT_UNBOUND  
Authority created: false  
Production: HOLD

## Source receipt

- Paper: Takao Tomono and Kazuya Tsujimura, [arXiv:2611.37006v1](https://arxiv.org/abs/2611.37006v1).
- Comparison: the supplied PDF and the [version-pinned arXiv PDF](https://arxiv.org/pdf/2611.37006v1) were equal under direct byte comparison. Both are 2,194,492 bytes. SHA-256: `df1413be9778ab389c8dab3a696b70b5dccde2d6af9a8ec71674ef7b652cfb4e`.
- Evidence workflow: [JOY Δ17 Daily Evidence Replay](../../joyspace/DELTA17_DAILY_REPLAY_V0_1.md) and [HEIDEE PDF Change Detective](https://github.com/jsonwisdom/HEIDEE/blob/master/docs/joyspace/pdf-change-detective.html). This is a version identity witness. Result cells below were also checked on rendered PDF pages 9–10.

## Metric-bound observations

| Experiment | Method | F₂, Table 3 | AUROC A1, Table 4 | AUROC A2, Table 4 |
| --- | --- | ---: | ---: | ---: |
| Single anomaly | QK25 | 0.994 | 0.989 | 0.976 |
| Two simultaneous anomalies | QK25 | 0.872 | 0.942 | 0.901 |
| Two simultaneous anomalies | QK23 | 0.713 | 0.904 | 0.913 |
| Two simultaneous anomalies | RBF | 0.470 | 0.715 | 0.710 |
| Two simultaneous anomalies | Isolation Forest (90th percentile) | 0.488 | 0.775 | 0.799 |

A1 counts anomalous subsegments. A2 uses the mean decision-function value. QK25 leads paired-fault F₂ and A1 AUROC, while QK23 leads paired-fault A2 AUROC. Store operating threshold, aggregation, dataset, and metric with every score. The paper evaluates five of the 45 mathematically possible unordered pairs of ten anomaly types. The design covers 5/45 candidate pairs, with no inference about untested pairs.

## Small independent check

For the single-axis gate `Ry(t)`, the sine and cosine addition identities give `Ry(t)Ry(t) = Ry(2t)`. A local matrix evaluation checked five angles (0, π/6, π/3, π/2, −π/2) with maximum absolute element difference approximately 1.61e-16. For toy inputs with angle difference π/3, the single-qubit fidelity is cos²(π/6) = 0.75, and doubling the angle difference gives cos²(π/3) = 0.25. This verifies the local rotation identity and illustrates sensitivity to feature scaling. The complete six-qubit feature maps and experiment have not been replayed here.

## Proposed admission rule

1. Bind source version and bytes. Record the exact table, row, column, aggregation, and experimental split.
2. Admit **reported simulated benchmark** when the source and metrics match. Require an independent run receipt for **replicated benchmark**.
3. Require held-out recording sessions, a comparably tuned classical baseline, and explicit compute and error measurements before crediting an operational improvement. The paper reports a state-vector simulator (§3.4), five anomaly pairs and temporally correlated samples (§6.3). A reported predictive score cannot close a hardware, speedup, or field-performance claim.
4. Keep independent replay, hardware effects, operational performance, and end-to-end machine timings at HOLD or UNMEASURED until the matching evidence is available.

Next evidence: obtain the raw recording/session map and exact feature-map, split, and threshold configuration. Replay on independently held-out recording sessions and compare against an RBF bandwidth sweep under the same scoring rules.

## Replay and JoySpace activity

- [Independent replay receipt](receipts/JOY-Witness-Replay-2026-12-03.json): six CI groups passed and a fresh replay reproduced the bundled JSON byte for byte (SHA-256 `9d13a2977745421e54dcec37aadfb1426a25e1e1286f510e07dc832131991529`). The three cases produced `REPORTED_SIMULATION`, `UNKNOWN`, and `FAILED`. This was the independent witness harness.
- [HEIDEE · Who wins when you change the question?](https://github.com/jsonwisdom/HEIDEE/blob/c3772dca4b3da5add01993d387e9e38e0890b125/docs/joyspace/auroc-column-detective.html): offline activity that lets the reader switch columns, challenge a swapped label, hide the source fixture, or save a private witness copy. Local checks matched all four AUROC cells against the receipt and checked both leaders and all three outcomes. Browser and device interaction are pending.

## Family provenance

The dated Δ17 spec contributes the rule to preserve UNKNOWN. HEIDEE's PDF Change Detective contributes the local, unsent witness copy. Those are documented design contributions. The receipt contains no new responses from JOY, HEIDEE, SHAMIR, DELTA13, DELTA17, LeahPrime, MaryDeeBot, Sophia, LeeLoo, or independent women or young reviewers. Their feedback remains open. Reviewers may choose a different story or reject the interaction.

Native JOY kernel execution and six-qubit replication remain HOLD. Speed is UNMEASURED. Review branch only.
