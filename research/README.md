# VINNet data research — v0.2

[Current status](reports/STATUS.md) · [Reproduction and benchmark](reports/R09.md)

[Current roadmap](ROADMAP_v0.2.md) · [UA year estimates](reports/R13.md) · [US public rules](reports/R14.md) · [Catalog](reports/R15.md)

After local builds documented in the linked reports, use
`python -m research.offline --market UA --masks adaptive --production-year`
for Ukrainian registration estimates or
`python -m research.offline --market US --us-passenger` for a known
US passenger car. Both commands read stdin locally. The catalog command
`python -m research.catalog VW Golf --year 2003` lists possible generations
given labels. It does not confirm equipment.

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

## Data handling

Never commit original CSV/Parquet dumps, full VIN lists, seller contact information, or personal details. `.gitignore` excludes local raw data and generated reports. Confirm permissible training and redistribution rights for each source before ingesting at scale.
