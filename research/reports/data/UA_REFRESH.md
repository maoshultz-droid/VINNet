# MVS Ukraine — PASS local recount and grouped transfer, BLOCKED full VIN transfer

Source [МВС України, Відомості про транспортні засоби та їх власників](https://data.gov.ua/dataset/0ffd8b75-0628-48cc-952a-9302f9799ec0).
[CKAN metadata](https://data.gov.ua/api/3/action/package_show?id=0ffd8b75-0628-48cc-952a-9302f9799ec0)
returned cc-by, modified 2026-09-01. [Law 2939-VI, art. 10¹(2–3)](https://zakon.rada.gov.ua/laws/show/2939-17/print)
allows reuse with source attribution and separately addresses personal data.
[Law 2297-VI, arts. 2 and 29](https://zakon.rada.gov.ua/laws/show/2297-17/print)
covers identifiability and conditions for international transfers.
[HF terms](https://huggingface.co/terms-of-service) place responsibility for uploaded content on the uploader.
No documented assessment of VIN linkage, processor location or applicable transfer safeguards for this account was available. No clearance inferred for individual records.

## [Recount](ua-refresh.json)

Six SHA-verified annual ZIPs (580,782,047 bytes) streamed through memory. Reused R10 exclusion of two near-duplicate resources. Arrow selected vehicle columns only. Local restricted Parquet (401,489,464 bytes) retains pseudonymous SHA-256 equality keys and first-eight families. Treat these as sensitive. No archive written. July and August 2026 excluded before projection. The local cache is keyed by pinned input hash. Rebuild in a fresh directory if its integrity is uncertain.

9,900,827 screened events through June 2026 yielded 5,238,714 unique keys, exactly R10. Within 2021–24, 4,213,811 vehicles yielded 4,200,463 with consensus make, model and class. Conflicts overlap. Fuel disagreed on 96,355 vehicles, body on 22,716, displacement on 8,460, production year on 1,268. Conflicting attributes become null. Truck class remains a 500–3,500 kg proxy. No evidence of additional full VINs beyond R10. Timing and peak RSS in the report cover the cached aggregation only.

## [Private catalog](ua.json)

Only make, model, segment, body, fuel, displacement, manufacture year and distinct vehicle count. Conservative label filters and a minimum of 20 different vehicles per exact combination are project safeguards. The threshold is not a legal anonymization test. Excludes all identifiers, hashes, families and individual dates. Covers 3,511,464 vehicles in 28,120 groups, 115 make labels and 1,785 make/model pairs. 1,049 pairs have multiple body/fuel/displacement combinations. No exact equipment assignment. This is Ukrainian registration evidence. Country of manufacture and intended market remain unknown.

## [Coverage](ua-coverage.json)

The training denominator has 42,100 first-eight families and 1,361 distinct WMI strings. Exact three-character vPIC lookup covers 474 strings, 29,476 families and 2,760,089 vehicles. Excludes extended manufacturer codes. A key hit says nothing about year/schema eligibility or decode accuracy. VAZ, LADA, GAZ, UAZ and selected Chinese brand labels are tabulated separately. Do not infer Russian registration from labels.

## Reproduction

Run in a private workspace with the scale extras and R14 ZIP at data/raw/v.zip. The first command downloads six ZIPs on a cold run. Verify the resulting CSV hash against the receipt. Restore GB and NL via the summary before the last two commands.

```bash
umask 077
python -m research.ua_refresh
python -m research.catalog_storage ua --revision 7621778ef772ff9076c3d90befdbe4ea7001725a
python -m research.ua_coverage
python -m research.knowledge
```
