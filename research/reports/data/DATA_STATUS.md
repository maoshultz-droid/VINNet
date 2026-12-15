# VINNet Data Acquisition v0.3 — checkpoint 2026-12-16 UTC

[Roadmap](../../DATA_ROADMAP_v0.3.md) · [Source registry](../../source_registry_v03.json) · [Validator](../../source_registry_v03.py) · [Bounded CSV probe](../../data_probe_v03.py) · [Draft PR #1](https://github.com/maoshultz-droid/VINNet/pull/1)

## Actual deliverables in this pass

- **14** registry entries, including **3 preexisting measured/sample archives** (UA, Cars.com, Drom), NZ reserved VIN11, vPIC rules, 4 official catalog/approval sources and three unverified regional portal leads. Entries are not datasets or full VIN counts. All have separate research/training/redistribution statuses.
- Official docs confirm: NHTSA vPIC **4.12**, 2026-12-12, PostgreSQL ZIP **68.0 MB**; UK DfT `df_VEH0270` **9.24 MB** CSV with grouped catalog fields; NZ VIN **first 11 only**; China MIIT public approval/model PDF lookup; Australia RAV single-VIN lookup.
- A bounded, whitelist-based CSV header/aggregate inspection tool. Direct file URL pinned only for UK DfT; no raw rows written into Git.
- **11 synthetic unit tests passed locally** for the two new modules. The repository's full preexisting suite was **not** executed in this local container.
- **No new real CSV/PDF/archive downloaded** or profiled. Direct HTTPS from the local Python environment failed with `ConnectionError`; published schemas checked through public web pages. Re-run real probes in Codex before claiming row counts or field completeness.

## Stage status

| Stage | Status | Result | Next |
|---|---|---|---|
| [D01](D01.md) / [#21](https://github.com/maoshultz-droid/VINNet/issues/21) | PARTIAL | 14-entry rights-aware registry and validator | Expand source-specific license checks |
| [D02](D02.md) / [#22](https://github.com/maoshultz-droid/VINNet/issues/22) | PARTIAL | UK DfT/DVLA, NZTA and RDW official source documentation | Bounded UK/NZ actual CSV samples |
| [D03](D03.md) / [#23](https://github.com/maoshultz-droid/VINNet/issues/23) | PARTIAL | NHTSA vPIC 4.12 official offline download verified | Obtain archive and diff R14 |
| [D04](D04.md) / [#24](https://github.com/maoshultz-droid/VINNet/issues/24) | PARTIAL | EU/CIS leads, no usable type-approval file proved | Identify actual type approval data |
| [D05](D05.md) / [#25](https://github.com/maoshultz-droid/VINNet/issues/25) | PARTIAL | China MIIT and Australia RAV documented, no bulk VIN | Check model PDF rights/data |
| [D06](D06.md) / [#26](https://github.com/maoshultz-droid/VINNet/issues/26) | BLOCKED | Existing R15 OEM references only | Rights-cleared manufacturer documents |
| [D07](D07.md) / [#27](https://github.com/maoshultz-droid/VINNet/issues/27) | PARTIAL | Existing Drom/Cars audits, unresolved upstream rights | Resolve source permission |
| [D08](D08.md) / [#28](https://github.com/maoshultz-droid/VINNet/issues/28) | PARTIAL | Bounded prefix profiler, validator, 11 synthetic tests | Run real UK sample in network-enabled Codex |
| [D09](D09.md) / [#29](https://github.com/maoshultz-droid/VINNet/issues/29) | BLOCKED | No new eligible join/normalization | Obtain permitted external source |
| [D10](D10.md) / [#30](https://github.com/maoshultz-droid/VINNet/issues/30) | BLOCKED | No new measured family coverage | Independent eligible samples and holdout |
| [D11](D11.md) / [#31](https://github.com/maoshultz-droid/VINNet/issues/31) | BLOCKED | No approved new training snapshot | Rights, data-quality and leakage gates |

## Reproduction

```bash
python -m research.source_registry_v03 research/source_registry_v03.json
python -m unittest discover -s tests -p 'test_*v03.py' -v
# In a network-enabled, permitted Codex environment only:
python -m research.data_probe_v03 --source uk_dft_vehicle_stats --max-bytes 1048576 --max-rows 100 --out data/reports/dft-veh0270-sample.json
```

Do **not** equate page verification with successful data transfer. A real `data_probe_v03` report uses only the first CSV rows and must not be generalized to the full population. For licensed files, preserve original revision, download SHA256, access time and permitted source license locally. Do not use NZ or UA July–August 2026 holdouts for tuning.

## Recommended next session

1. Run the above validator, full `pytest -q` and UK CSV probe in the user's Codex environment; publish aggregate outcomes/errors in D08.
2. Download a **rights-approved** NZTA CSV into private storage, inspect schema and record source version, without training on reserved NZ labels.
3. Download official NHTSA PG snapshot, verify digest and compare R14 decoders/rules, respecting reuse.
4. Inspect a specific MIIT model data/PDF document and source rights. Expand D02/D04 to real independent official files.
5. Run D09/D10 only after source permissions; keep R16 international experiments on hold until D11 gate passes.

No merge or release. PR #1 remains draft.
