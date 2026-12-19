"""Profile VIN completeness in local CSV/Parquet without publishing raw VINs.

Usage: python -m research.profile path/to/file.csv --vin-column VIN --out report.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import polars as pl


def _scan(path: Path) -> pl.LazyFrame:
    suffix = path.suffix.lower()
    if suffix in {".parquet", ".pq"}:
        return pl.scan_parquet(path)
    if suffix in {".csv", ".gz"}:
        return pl.scan_csv(
            path,
            infer_schema_length=0,
            encoding="utf8-lossy",
            truncate_ragged_lines=False,
        )
    raise ValueError(f"Unsupported input format: {path.suffix}")


def profile_dataset(
    path: Path,
    vin_column: str | None = None,
    fields: list[str] | None = None,
) -> dict:
    frame = _scan(path)
    names = frame.collect_schema().names()
    if vin_column is None:
        vin_column = next(
            (name for name in names if name.casefold() == "vin"),
            None,
        )
    if vin_column is None or vin_column not in names:
        return {
            "file_name": path.name,
            "vin_column": None,
            "columns": names,
            "has_vin_column": False,
            "rows": frame.select(pl.len()).collect().item(),
        }

    raw = pl.col(vin_column).cast(pl.String)
    vin = raw.str.strip_chars().str.to_uppercase()
    present = vin.is_not_null() & vin.ne("")
    valid_format = vin.str.contains(r"^[A-HJ-NPR-Z0-9]{17}$").fill_null(False)
    normalized = frame.with_columns(
        vin.alias("_normalized_vin"),
        present.fill_null(False).alias("_present"),
        valid_format.alias("_valid_format"),
    )
    wanted = fields if fields is not None else [
        "make", "model", "trim", "year", "engine", "transmission",
        "drivetrain", "body_type", "Комплектация", "Поколение",
        "Мощность", "Коробка передач", "Привод", "Тип кузова",
    ]
    wanted = [name for name in wanted if name in names and name != vin_column]
    expr = [
        pl.len().alias("rows"),
        pl.col("_present").cast(pl.Int64).sum().alias("vin_present"),
        pl.col("_valid_format").cast(pl.Int64).sum().alias("vin_valid_format"),
        pl.col("_normalized_vin").filter(pl.col("_valid_format")).n_unique()
            .alias("unique_valid_format_vins"),
    ]
    for idx, col in enumerate(wanted):
        has_value = (
            pl.col(col).cast(pl.String).str.strip_chars().is_not_null()
            & pl.col(col).cast(pl.String).str.strip_chars().ne("")
        ).fill_null(False)
        expr.append(has_value.cast(pl.Int64).sum().alias(f"filled_{idx}"))
    result = normalized.select(expr).collect().row(0, named=True)
    report = {
        "file_name": path.name,
        "vin_column": vin_column,
        "has_vin_column": True,
        "rows": result["rows"],
        "vin_present": result["vin_present"],
        "vin_valid_format": result["vin_valid_format"],
        "unique_valid_format_vins": result["unique_valid_format_vins"],
        "duplicate_valid_format_rows": (
            result["vin_valid_format"] - result["unique_valid_format_vins"]
        ),
        "field_nonempty_counts": {
            col: result[f"filled_{idx}"] for idx, col in enumerate(wanted)
        },
        "checks": {
            "vin_is_17_chars_and_allowed_alphabet": True,
            "check_digit_verified": False,
            "real_vehicle_provenance_verified": False,
        },
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Local CSV, CSV.GZ, or Parquet file")
    parser.add_argument("--vin-column", default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    report = profile_dataset(args.input, vin_column=args.vin_column)
    output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output + "\n", encoding="utf-8")
        print(f"Report written: {args.out}")
    else:
        print(output)


if __name__ == "__main__":
    main()
