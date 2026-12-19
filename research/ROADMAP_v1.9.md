# VINNet development plan after the [1.9 audit](reports/data/V19.md)

The served API stays at 1.8. This plan supplements [research acceptance criteria](ROADMAP_v0.2.md).
The milestones below are targets. Keep PR #1 in draft. No release or data publication.

## GitHub checkpoint register

| Issues | Evidence and outstanding decision |
|---|---|
| #2, #4, #5, #6, #8, #9 | Completed historical checkpoints [R02](reports/R02.md), [R04](reports/R04.md), [R05](reports/R05.md), [R06](reports/R06.md), [R08](reports/R08.md), [R09](reports/R09.md). Limited to documented samples and markets. R09 recommended holding release. |
| #3, #7 | International discovery and unseen-family baselines partial. See [R03](reports/R03.md) and [R07](reports/R07.md). |
| #10–#14 | [Scale, masks, year and US rules](reports/STATUS.md) have measured experiments. Confirm LCV scope, per-field mask evidence, year ambiguity and external validation before closing. |
| #15–#18 | Expand catalog, compare calibrated predictors, measure technical fields and trim identifiability. |
| #19–#20 | [Docker](reports/data/DOCKER.md) and [RAM](reports/data/RAM.md) measured. Portability, frozen validation and release review remain open. |
| #21–#27 | [Source registry and evidence](reports/data/DATA_STATUS.md) partial. Prioritize eligible independent labels. OEM collection deferred. |
| #28–#30 | Verify manifests, normalization, join accuracy and cross-source family leakage. |
| #31–#32 | [Training handoff](reports/data/D11.md) blocked for new international data. [Storage roundtrip](reports/data/D12.md) verified for limited scope. Check quota, retention and restore before scaling. |

## 2.0 — UA pair coverage (#15, #16)

Start with Volkswagen and ВАЗ ranking, Mercedes-Benz candidate recall, BMW errors and Toyota. Measure exact label
aliases, missing candidate pairs and ambiguity per family on training folds.
Compare broader candidate lists with the frozen baseline. Calibrate only on a
separate split. Target at least 80% joint coverage at 97% conditional precision.
Report per-make errors, correct fraction, support and unseen-family performance.
Freeze artifacts before independent evaluation. July–August 2026 was evaluated in [2.3](reports/data/V23.md). Keep it out of training and tuning. NZ remains sealed.

## 2.1 — Family decoder (#15, #16)

[Local experiment](reports/data/V21.md) completed. Review numeric aliases and Mercedes-Benz gaps before independent validation. Preserve the exact metric.

## International validation (#3, #11, #21–#25, #27–#32)

Separate registration market from WMI. Prioritize CIS, Europe and Asia,
with a separate US passenger track. Require eligible labeled cohorts,
provenance and family-disjoint tests before training. Keep quarantine separate.

## 2.2 — Technical attributes (#13–#18, #26)

Validate generation, engine, gearbox and drive independently. Distinguish
model year from manufacture year. Defer OEM work until resumed by the owner.
Abstain on individual options without evidence.

## 2.3 — Private pilot and release decision (#19, #20)

Test a real 2 GiB limit including page cache, sustained traffic and backpressure.
Add authentication, TLS, rate limits and restore tests before remote access.
Review feedback before any training use. Decide licensing, independent quality
and release readiness with the owner.
