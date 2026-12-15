"""Pinned direct downloads and aggregate-only listing diagnostics."""
import csv
import json
import resource
import sys
import time
from pathlib import Path

import polars as pl
import requests

FILES = {
    "carscom_hf": ("eb3dc435dfdcb23eeae258bab115bd04e14a78a7",
                   "usa_used_cars_carscom_1_6m.parquet", 138627019, "c.parquet"),
    "drom_hf": ("80648d4ceefdf2e3e4851dd524c48d68f0236bea",
                "drom_archive_2007-2025_full_27-07-2025.csv", 4194304, "d.csv"),
}
LABELS = ["make", "model", "year", "trim", "engine"]
DROM = ["Название машины", "Год", "Комплектация", "Тип двигателя", "Номер кузова",
        "Объем двигателя", "Коробка передач", "Привод", "Тип кузова", "Поколение"]
FIELDS = LABELS + ["transmission", "drivetrain", "body_type", "fuel"] + DROM


def summarize(df, key):
    fields = [x for x in FIELDS if x in df.columns]
    def clean(x):
        return pl.col(x).cast(pl.String).str.strip_chars().str.to_uppercase()
    raw = clean(key)
    nulls = ["", "-", "N/A", "NULL", "NONE", "UNKNOWN", "НЕТ", "NAN"]
    d = df.select(*[clean(x).replace(nulls, None).alias(x) for x in fields],
                  raw.alias("raw"), raw.replace(nulls, None).alias("v"))
    valid = d.filter(pl.col("v").str.contains("^[A-HJ-NPR-Z0-9]{17}$"))
    labels = [x for x in LABELS if x in fields]
    groups = valid.group_by("v").agg(pl.len(), *[
        pl.col(x).drop_nulls().n_unique() for x in labels])
    wmi = valid["v"].str.slice(0, 3).value_counts().sort(
        ["count", "v"], descending=[True, False]).head(10)
    return dict(rows=d.height, present=d["v"].len()-d["v"].null_count(),
                placeholders=d["raw"].is_in(nulls[1:]).sum(),
                possible_mask=d["v"].str.contains(r"[*?#]|X{4,}").sum(),
                valid=valid.height, unique=groups.height, extra=valid.height-groups.height,
                repeated_groups=(groups["len"] > 1).sum(),
                conflicts={x: (groups[x] > 1).sum() for x in labels},
                fill={x: d.height-d[x].null_count() for x in fields},
                makes=d["make"].drop_nulls().n_unique() if "make" in fields else None,
                top_wmi=dict(wmi.rows()))


def run(source):
    start = time.monotonic()
    rev, name, size, local = FILES[source]
    entry = next(x for x in json.loads(Path("research/sources.json").read_text())
                 if x["id"] == source)
    path = Path("data/raw") / local
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = source == "drom_hf"
    if not path.exists():
        headers = {"Range": f"bytes=0-{size-1}"} if partial else {}
        with requests.get(f"{entry['url']}/resolve/{rev}/{name}", headers=headers,
                          stream=True, timeout=60) as r:
            if r.status_code != (206 if partial else 200):
                raise RuntimeError(r.status_code)
            with path.open("wb") as out:
                for block in r.iter_content(262144):
                    if out.tell()+len(block) > size:
                        raise ValueError("oversized response")
                    out.write(block)
    if path.stat().st_size != size:
        raise ValueError("invalid cache size")
    if partial:
        with path.open(encoding="utf8", newline="") as f:
            reader = csv.reader(f, strict=True)
            cols = next(reader)
            rows = []
            for _ in range(5000):
                row = next(reader)
                if len(row) != len(cols):
                    raise ValueError("ragged CSV")
                rows.append(row)
            df = pl.DataFrame(rows, schema=cols, orient="row")
    else:
        schema = pl.read_parquet_schema(path)
        df = pl.read_parquet(path, columns=[x for x in schema if x in FIELDS or x == "vin"])
    result = summarize(df, entry["expected_vin_column"])
    result.update(revision=rev, bytes=size, seconds=time.monotonic()-start,
                  peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  schema={k:str(v) for k,v in (df.schema if partial else schema).items()})
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run(sys.argv[1])
