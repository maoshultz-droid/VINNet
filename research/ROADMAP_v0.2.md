# VINNet Research v0.2

[Previous roadmap](ROADMAP.md) · [Measured baseline](reports/R09.md) · [Status](reports/STATUS.md)

## Product direction

Maximize the number of vehicles recognized offline. Prioritize Russia and
the CIS, Europe, China, Korea and Japan. Include passenger cars, crossovers,
SUVs and light commercial vehicles. Record vehicle class evidence and keep
unclassified trucks separate. Distinguish observed registration or sale
market, intended market and manufacturing origin.

Return one most likely value per supported field with source and calibrated
confidence. Confidence estimates correctness on a stated validation population.
Use null confidence until validated. Never substitute raw training frequency.
Return unknown for missing evidence. Keep format, market-specific check digit
and authenticity separate. Defer Japanese frame numbers to a dedicated
follow-up with its own parser, namespace and evaluation cohort.

Free open-source project. Choose the code license with the owner before
distribution. Audit code, training rights, reference data and derived artifact
permissions separately. Provide local builders and attribution. Portability
starts with a versioned JSON contract, SQLite and optional ONNX. Python is
the reference runtime. No platform mandate. Measure maximum quality before
compression. Select package sizes from observed trade-offs.

## Measuring success

A recognized vehicle receives both make and model. Report paired coverage
on all eligible unique vehicles, plus the following on records with both
reference labels known. Report label completeness separately.

- Joint coverage = both answers / evaluated vehicles.
- Correct recognition = both answers correct / evaluated vehicles.
- Conditional precision = both answers correct / both answered.

Use exact normalized matches with a frozen alias dictionary. Report top-1
per field, make-only reach, confidence reliability and abstentions. Compare
coverage at matching precision against v0.1 on identical cohorts. Prefer
higher coverage at that precision. Publish the full trade-off if no method
dominates. Report pooled and market-balanced results, per-market sample
counts and unseen families. Never infer joint accuracy from marginal scores.

## Sequence and safeguards

Start R10, R11 and R14 independently. R12–13 use eligible training data.
R15 can start after the inventory. R16–18 require documented rights and
a leakage audit. R19 may package a rules fallback. R20 is the final gate.
The June 2026 sample was already evaluated in v0.1. Reserve a new untouched
window before tuning. Deduplicate globally, keep serial suffixes out of
features, and separate train, tuning, calibration and final evaluation.

Use research/data-discovery-v0 and keep PR #1 draft. Never merge or release
without approval. Use free authorized sources only. Exclude unresolved
training rights. Keep all raw data, identifiers, personal information,
credentials and unapproved artifacts out of Git. Stream within 8 GiB and
2 CPUs, check disk before each run. CI on push runs tests only.
For each stage publish tests, commands, revisions, resource use, aggregate
results and limits in research/reports/Rxx.md and update STATUS.md.
Document blockers and continue independent tasks.

## Work queue

### [R10 · Scale registration data and measure learning curves](https://github.com/maoshultz-droid/VINNet/issues/10)

Depends on R09.

Inventory all Ukraine MVS archives by resource ID, date range, hash, schema, encoding and rights. Check 2022 overlaps and missing VIN columns. Stream eligible vehicle fields, exclude personal fields, deduplicate across snapshots and retain conflicts. Separate verified LCVs from ambiguous truck classes.

**Acceptance.** Publish a dataset funnel and make+model learning curves at 10k, 50k, 100k, 500k, 1M and maximum feasible unique training vehicles. Use nested deterministic subsets, fixed temporal and unseen-family tests, separate calibration and a locked future evaluation window. Report missing scales and reasons.

### [R11 · Find licensed international VIN evidence](https://github.com/maoshultz-droid/VINNet/issues/11)

Depends on R03.

Prioritize Russia/CIS, Europe, China, Korea and Japan. Check Kaggle, Hugging Face and official open registries. Sample multiple Drom regions of the file where feasible. Distinguish VIN, masks, frame IDs and catalogs.

**Acceptance.** Rank sources by actual usable counts. Record revision, market evidence, upstream rights for training and redistribution separately, schema and sample bias. Verify at least one independent market or document exact blockers. Reserve independent validation data before training.

### [R12 · Learn manufacturer-specific VIN masks](https://github.com/maoshultz-droid/VINNet/issues/12)

Depends on R10.

Measure position relevance and interactions per make and field using training folds only. Compare WMI, first eight positions and adaptive masks with minimum support. Exclude serial identifiers and leakage through rare combinations.

**Acceptance.** Report joint and per-field coverage, correct fraction, precision among answers, support and size on identical temporal and novel-family cohorts. Publish aggregate masks without individual identifiers.

### [R13 · Resolve year codes and ambiguity](https://github.com/maoshultz-droid/VINNet/issues/13)

Depends on R10, R12.

Separate manufacture year, model year, registration date and generation. Test position 10 applicability by manufacturer and market, 30-year ambiguity and production windows. Avoid using registration time at inference.

**Acceptance.** Measure coverage, exact and ±1 accuracy, MAE and confidence reliability by year definition. Test cycle ambiguity and unknown cases. Do not score model year against manufacture year as equivalent.

### [R14 · Extend public vPIC rules beyond WMI](https://github.com/maoshultz-droid/VINNet/issues/14)

Depends on R05.

Inspect official revisions and terms. Map wmi_vinschema, vinschema, pattern, element and attribute lookups to a local interpreter. Respect public dates, exclusions, year ranges and priority.

**Acceptance.** Compare bounded public reference probes against offline results by field. Test conflicting patterns and unsupported markets. Report discrepancies, database size and scope. Publish importer only where data redistribution is unclear.

### [R15 · Build a versioned vehicle catalog](https://github.com/maoshultz-droid/VINNet/issues/15)

Depends on R11 inventory, R04.

Define stable IDs for make, model, generation, facelift and variant. Normalize multilingual aliases and transliterations. Map production intervals, engine, gearbox, drive, body and trim with field provenance.

**Acceptance.** Test ambiguous aliases and incompatible combinations. Quantify mapping coverage and collisions. Separate catalog compatibility from observed equipment. Allow local rebuilding from approved inputs.

### [R16 · Compare calibrated top-1 predictors](https://github.com/maoshultz-droid/VINNet/issues/16)

Depends on R10, R12, R13, R14, R15.

Compare frequency, WMI, adaptive rules, decision trees, CatBoost, LightGBM, MLP and character CNN. Evaluate a small Transformer and multi-task model if feasible. Use train-only vocabulary, rare-class analysis and convergence monitoring.

**Acceptance.** Report identical split comparisons, coverage–accuracy curves, macro F1, top-1, ECE, Brier score, memory and latency. Fit confidence on disjoint calibration data only. Record skipped models and limits. Select one most likely value per field, abstaining when unsupported.

### [R17 · Decode engine and technical fields](https://github.com/maoshultz-droid/VINNet/issues/17)

Depends on R15, R16.

Evaluate engine family/code, displacement, power, cylinders, fuel, turbo, gearbox, gears, drive and body separately. Normalize units and distinguish measured, catalog and predicted attributes.

**Acceptance.** For each field publish known denominator, answer coverage, accuracy or error with declared tolerance, reliability and unsupported segments. Compare passenger cars, SUVs and verified LCVs. Test impossible combinations.

### [R18 · Measure trim and option identifiability](https://github.com/maoshultz-droid/VINNet/issues/18)

Depends on R15, R17.

Measure disagreement within masks and catalog variants. Separate standard equipment from individual factory options. Estimate empirical ambiguity by market without inferring proprietary build records.

**Acceptance.** Report supported fields, precision and coverage against independent labels where available. Test abstention when evidence is missing. Never label a prediction as factory-confirmed.

### [R19 · Package a portable offline decoder](https://github.com/maoshultz-droid/VINNet/issues/19)

Depends on R16–R18 or documented rules fallback.

Freeze the quality baseline first. Compare SQLite, packed dictionaries or tries and optional ONNX/INT8. Specify versioned JSON input/output, provenance, calibrated confidence, unknown values and compatible runtime versions.

**Acceptance.** Benchmark size versus quality and coverage. Measure warm and cold CPU latency, RSS and separate model/catalog sizes. Verify parity, offline execution and reproducible local builds. Document open-source license choices and third-party notices before distribution.

### [R20 · Evaluate frozen decoder and review readiness](https://github.com/maoshultz-droid/VINNet/issues/20)

Depends on R10–R19.

Lock artifact hashes before opening the final holdout. Evaluate new dates, unseen families, independent markets, rare makes, electric vehicles, LCVs and invalid inputs. Compare v0.1 on matching cohorts.

**Acceptance.** Publish joint coverage, correct fraction, per-field conditional accuracy, calibration, uncertainty intervals, latency, bytes, rights matrix and unsupported markets. Rebuild from a clean checkout. Recommend ship or hold for owner review. No merge, tag or release.
