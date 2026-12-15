"""Stream ZIP members, store only projected vehicle data under ignored data/."""

import json
import resource
import time
import zipfile
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.csv as csv

from .archives import ROOT, local

OUT = ROOT.parent.parent / "processed" / "r10"


def connect():
    OUT.mkdir(parents=True, exist_ok=True)
    db = duckdb.connect(
        config={
            "threads": 2,
            "memory_limit": "3100MB",
            "temp_directory": str(OUT / "spill"),
        }
    )
    db.execute("SET preserve_insertion_order=false")
    return db


def project(db, entry, member, index):
    start = time.monotonic()
    stem = OUT / (entry["id"] + f"-{index}")
    if stem.with_suffix(".json").exists() and stem.with_suffix(".parquet").exists():
        return
    cols = [next(x for x in member["columns"] if x.upper() == "D_REG")]
    if "VIN" in member["columns"]:
        cols += ["VIN", "BRAND", "MODEL", "KIND", "TOTAL_WEIGHT"]
    errors = 0

    def invalid(row):
        nonlocal errors
        errors += 1
        return "skip"

    with zipfile.ZipFile(local(entry)) as z, z.open(member["name"]) as f:
        reader = csv.open_csv(
            f,
            read_options=csv.ReadOptions(
                encoding=member["encoding"], block_size=4194304
            ),
            parse_options=csv.ParseOptions(
                delimiter=";", newlines_in_values=True, invalid_row_handler=invalid
            ),
            convert_options=csv.ConvertOptions(
                include_columns=cols, column_types={k: pa.string() for k in cols}
            ),
        )
        db.register("incoming", reader)
        other = (
            ""
            if len(cols) == 1
            else """, upper(trim(VIN)) as v,
            upper(trim(BRAND)) as make, upper(trim(MODEL)) as model,
            trim(KIND) as kind, try_cast(TOTAL_WEIGHT as double) as kg"""
        )
        db.execute(f"""COPY (SELECT try_strptime(trim(D_REG),
            ['%d.%m.%y','%d.%m.%Y','%Y-%m-%d'])::DATE AS day {other}
            FROM incoming) TO '{stem}.parquet' (FORMAT parquet, COMPRESSION zstd)""").fetchall()
        db.unregister("incoming")
    row = db.execute(f"""SELECT count(*), min(day),max(day),count(*)-count(day)
                          FROM '{stem}.parquet'""").fetchall()[0]
    report = dict(
        id=entry["id"],
        index=index,
        rows=row[0],
        first=str(row[1]),
        last=str(row[2]),
        date_missing=row[3],
        bad_width=errors,
        vin_column=len(cols) > 1,
        seconds=round(time.monotonic() - start, 2),
        peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        bytes=stem.with_suffix(".parquet").stat().st_size,
    )
    stem.with_suffix(".json").write_text(json.dumps(report))
    print(report, flush=True)


if __name__ == "__main__":
    db = connect()
    for entry in sorted(
        json.loads((ROOT / "inventory.json").read_text()), key=lambda x: -x["year"]
    ):
        for i, m in enumerate(entry.get("members", [])):
            project(db, entry, m, i)
    reports = [json.loads(p.read_text()) for p in sorted(OUT.glob("*-0.json"))]
    if len(reports) != 16 or any(r["first"][:2] != "20" for r in reports):
        raise ValueError("unexpected archive count or date range")

    Path("research/reports/R10-events.json").write_text(
        json.dumps(reports, indent=2) + "\n"
    )
