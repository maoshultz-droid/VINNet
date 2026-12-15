# VINNet Data Acquisition v0.3

## Mission
Expand eligible, diverse evidence for offline worldwide VIN decoding before further expensive ML experiments. Prioritize Russia/CIS, Europe, China, Japan, Korea, then other markets including North America. Cover passenger cars and verified LCVs. Prefer marginal new manufacturer/model/generation/VIN-family coverage and technical labels over duplicate volume.

Baseline from R02/R10/R11/R14: 4,200,463 UA training vehicles; 1,600,411 distinct Cars.com format matches excluded pending upstream rights; Drom 0 full format matches in 46,326 sampled rows; NZ 925 labeled prefixes reserved; US vPIC 595,808 patterns. These are different units, not additive. No international generalization established.

## Queue
| Stage | Issue | Dependency |
|---|---|---|
| D01 registry and rights | #21 | existing reports |
| D02 official global registers | #22 | D01 |
| D03 North America rules | #23 | D01, R14 |
| D04 Europe/CIS homologation | #24 | D01 |
| D05 Asia-Pacific | #25 | D01 |
| D06 OEM manuals and catalogs | #26 | D01 |
| D07 marketplaces and archives | #27 | D01 |
| D08 acquisition pipeline | #28 | D01; parallel with discovery |
| D09 normalization/enrichment | #29 | D08 and eligible sources |
| D10 quality and independent validation | #30 | D09 |
| D11 approved snapshot/handoff | #31 | D10 |

## Search protocol
For each target jurisdiction search native-language official portal, transport ministry, registration authority, type approval authority, national open data catalog, OEM public documents, academic archives, then Kaggle/HF. Use queries for VIN, chassis, vehicle identification, type approval, model/variant/version, engine code and local equivalents. Follow dataset documentation to actual downloadable resources. Record unsuccessful searches and exact blockers. A portal or search hit is not a verified dataset. Never bypass authentication, CAPTCHA, rate limits or terms; no paid data or bulk individual VIN lookup enumeration.

## Evidence and rights
Registry fields: source_id, publisher, jurisdiction, URL, revision/hash, access method, license URL, upstream rights, research/training/redistribution statuses separately, privacy risks, identifier type, schema, actual sampled/full counts, sampling method, observed market, intended market evidence, model years, technical fields, resource cost, next action. Statuses verified/uncertain/prohibited with reasons. Hosting license alone does not establish upstream rights. Exclude uncertain sources from training and redistribution. No personal data or raw VINs in Git. Store only authorized minimum vehicle facts locally. Do not reconstruct masked serials. Separate full VIN, prefix, WMI, VIN pattern, chassis/frame ID, type approval and catalog records.

## Acquisition and enrichment
Check disk/RAM/network each session (previous 8 GiB RAM, 2 CPUs, 7.1 GiB free). Use bounded samples first, direct files, streaming and projected columns, immutable revisions/checksums, bounded retries and resumable downloads. Avoid duplicate full copies. No automatic heavy CI. Preserve source field semantics, normalized units, aliases, production ranges, conflicts and field-level provenance. Catalog compatibility is not actual equipment. No guessed labels as ground truth. Separate manufacture/model/registration years and market types. Measure join errors using independent labels.

## Metrics and gates
Report full vs sample counts, unique eligible keys by type, new families versus R10, make/model/generation coverage, field completeness and conflicts, market evidence, duplicate overlap and acquisition cost. Keep July-Aug 2026 and NZ reserved; do not tune on them. Reserve independent new cohorts before training; no leakage through VIN or family overlap. If no new eligible source, report that explicitly, not a fabricated target. D11 must deliver a versioned manifest, rights matrix, aggregate coverage atlas, reproducible builders and recommendation before resuming expensive R16/R17 training. Existing independent rules work may continue.

## Codex execution
Use research/data-discovery-v0 and draft PR #1. Fetch latest state. Execute D01 then D02-D08 as feasible, then D09-D11. Save research/reports/data/Dxx.md and aggregate JSON, plus DATA_STATUS.md in that directory with source links, commands, actual results, PASS/PARTIAL/BLOCKED and next action. Commit checkpoints and run tests. Continue independent tasks when blocked. Do not merge main, publish weights or release without owner review. No automatic outreach; draft permission requests only. No guarantee of worldwide coverage.
