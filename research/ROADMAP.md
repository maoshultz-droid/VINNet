# VINNet research roadmap v0.1

Goal: reproducible, small, offline VIN decoder for worldwide vehicles, with basic, technical and trim fields when supported. No paid data. Unknown is preferable to fabricated precision. Global coverage is a research goal, not a release claim.

## Execution queue

| Stage | Issue | Dependency | Deliverable |
|---|---|---|---|
| R01 | PR #1 | none | Environment check (reported complete) |
| R02 | #2 | R01 | Actual Cars.com and Drom audits |
| R03 | #3 | R02 attempted | International source inventory and sample audits |
| R04 | #4 | R02/R03 | Canonical schema, normalized eligible data |
| R05 | #5 | R01 | Offline vPIC rules investigation |
| R06 | #6 | R04/R05 | Eligibility gate and leakage-resistant splits |
| R07 | #7 | R06 passed | Baseline model comparison |
| R08 | #8 | R07 or rules-only fallback | Offline hybrid prototype |
| R09 | #9 | R08 | Reproducibility and release readiness report |

## Instructions for Codex

- Fetch current research/data-discovery-v0; work there or a child branch targeting it. Keep PR #1 draft; never merge main or publish a release without owner approval.
- Read each issue in order, check existing work before repeating it. R05 can run independently if data access blocks R02–R04.
- Before long jobs, check actual memory/disk/network. Previous environment: 8 GiB RAM, 2 effective CPUs, 7.1 GiB free disk. Install only necessary dependencies. Prefer direct downloads, projected Parquet reads, streaming CSV, bounded retries with Retry-After; no viewer pagination loops.
- First disable automatic heavy audits on pushes; retain lightweight tests and optional manual audit. Never spend money or bypass access restrictions.
- Treat listing labels as observations, not OEM truth. Distinguish VIN format, checksum applicability, real vehicle provenance, observed sale market and intended market. Keep chassis IDs separate.
- Document source license and upstream rights; exclude unresolved sources from training and redistribution. Do not commit raw VINs, row-level datasets, seller details, credentials or model weights of uncertain provenance.
- Commit code, tests, configs and aggregate reports only. For each stage write research/reports/Rxx.md and where useful Rxx.json with source revisions, commands, actual metrics, resource use, limitations, and status PASS/PARTIAL/BLOCKED. Use research/reports/STATUS.md as a running index. Record commit and issue links. No fabricated numbers.
- Run tests before each checkpoint. If blocked, record exact error, attempt a bounded reasonable alternative, and continue independent tasks. Do not skip eligibility gates. If session ends, leave a resumable checkpoint and next command; do not assume local files persist between sessions.
- Model training only after R06 eligibility and split checks. Compare simple rules and baselines before neural complexity. Model <=10 MB and p95 <=20 ms are provisional targets, not hard requirements or guaranteed results.
- Final report must distinguish achieved coverage from unsupported markets/fields and recommend next steps. Do not mark an issue complete unless acceptance criteria are met; leave blocked issues open.

## Stop gates

1. R02/R03: actual file access and schema verified, or precise blocker.
2. R04/R06: documented rights, field-level provenance, conflict handling, deduplication, held-out evaluation. If no eligible training data, skip R07 and build only permitted rules prototype.
3. R07: compare against deterministic baseline on identical splits; no unsupported confidence claims.
4. R08/R09: offline tests, measured latency/size, explicit unknown outputs and owner review before release.

Start with issue #2. Continue through the queue as resources permit. The issue descriptions are the detailed acceptance criteria.
