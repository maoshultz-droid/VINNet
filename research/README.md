# VINNet data research — v0.1

## Goal

Build a reproducible inventory of openly accessible VIN datasets and **measure** whether they contain usable VIN-to-vehicle labels. Source descriptions do not substitute for actual row-level audits.

## First sources

- Drom 2007–2025 (RU/CIS listings): https://huggingface.co/datasets/zavzyatiy/cars_from_drom.ru_archive_2007-2025
- Cars.com (US listings): https://huggingface.co/datasets/KTHESAT/usa-used-car-market-cars-com
- Craigslist (US listings): https://www.kaggle.com/datasets/austinreese/craigslist-carstrucks-data
- NHTSA vPIC: https://vpic.nhtsa.dot.gov/Downloads

Machine-readable source registry: [sources.json](sources.json).

**Critical hypotheses to test:** Drom has a VIN column but it may contain mostly placeholders or partial values. Count unique 17-character VINs, not merely non-null entries. Listings are not independently verified vehicle specifications. License tags on a dataset repository may not cover underlying listing data.

## Install

```bash
python -m pip install -e ".[dev]"
```

## Download only the chosen source

```bash
python -m research.download carscom_hf
python -m research.download drom_hf
python -m research.download craigslist_kaggle
```

Drom is large; inspect the source files/README before downloading. Download paths and sizes may change. The download script does not execute unless explicitly run.

## Profile a local file

```bash
python -m research.profile data/raw/carscom_hf/FILE.parquet --out data/reports/carscom.json
python -m research.profile data/raw/drom_hf/FILE.csv --vin-column VIN --out data/reports/drom.json
pytest -q
```

The report includes total rows, nonempty VINs, format-valid VINs, unique format-valid VINs, duplicate rows, and filled counts for selected vehicle fields. It intentionally prints **only aggregates**, not individual VINs or seller details.

```json
{
  "rows": 0,
  "vin_present": 0,
  "vin_valid_format": 0,
  "unique_valid_format_vins": 0,
  "field_nonempty_counts": {}
}
```

Example values above are placeholders, **not measurements**.

## Next experiments

1. Profile complete Drom and Cars.com downloads; compare VIN coverage.
2. Segment by source and WMI, then measure label completeness and contradictory labels per VIN.
3. Verify North American check digits separately (not globally valid for every market).
4. Normalize into a privacy-conscious, provenance-aware schema and establish a dataset usage policy.
5. Build an evaluation split by VIN family/pattern and model year to avoid leakage.
6. Add wider-market candidates, especially sources with actual full VIN (not just vehicle specifications).

## Data handling

Never commit original CSV/Parquet dumps, full VIN lists, seller contact information, or personal details. `.gitignore` excludes local raw data and generated reports. Confirm permissible training and redistribution rights for each source before ingesting at scale.
