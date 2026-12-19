"""Private technical projections. Source-specific labels remain isolated."""

from collections import Counter
import csv, json, sys
from pathlib import Path
import openpyxl
import pyarrow.parquet as pq
from .intake_v04 import review_dir, upload, grouped
from .catalog_storage import sha, fetch
from .markets_v05 import japan

OUT = review_dir("v13")
RAW = OUT / "inputs"
PINS = json.loads(Path(__file__).with_name("pins_v13.json").read_text())


def us():
    for i in range(8):
        with (RAW / f"epa{i}").open("rb") as stream:
            book = openpyxl.load_workbook(stream, read_only=True, data_only=True)
            rows = book.active.iter_rows(max_col=16, values_only=True)
            head = next(rows)
            if head[12:15] != (
                "Engine Code",
                "Tested Transmission Type Code",
                "Tested Transmission Type",
            ):
                raise ValueError("EPA schema")
            for r in rows:
                if r[3] and r[4] and str(r[0]) == str(2027 - i):
                    yield tuple(r[j] for j in (0, 3, 4, 7, 10, 11, 12, 13, 14, 15))
            book.close()


def germany():
    with (RAW / "kba").open("rb") as stream:
        book = openpyxl.load_workbook(stream, read_only=True, data_only=True)
        rows = book["FZ 2.2"].iter_rows(
            min_row=8, min_col=2, max_col=9, values_only=True
        )
        if next(rows)[1] != "Handelsname":
            raise ValueError("KBA schema")
        make = model = None
        for a, b, code, kw, fuel, awd, body, count in rows:
            if a:
                make, model = a, None
            if b:
                model = b
            if make and model and code and str(kw).isdigit() and isinstance(count, int):
                yield make, model, code, kw, fuel, awd, body, count
        book.close()


def netherlands():
    with (RAW / "nl").open(encoding="utf8", newline="") as stream:
        rows = csv.reader(stream)
        if next(rows) != [
            "merk",
            "handelsbenaming",
            "cilinderinhoud",
            "aantal_cilinders",
            "inrichting",
        ]:
            raise ValueError("RDW schema")
        for r in rows:
            if len(r) == 5 and r[0] and r[1]:
                yield r


def jp(skipped):
    for key in PINS:
        if key.isdigit():
            for row in japan(key, skipped, RAW):
                yield [
                    row[s]
                    for s in "source sheet make model type_code engine displacement_l transmission".split()
                ]


def build():
    for k, (url, digest) in PINS.items():
        fetch(url, RAW / k, digest)
    skipped = []
    files = {}
    for name, cols, rows in [
        (
            "us",
            "model_year make model litres hp cylinders engine transmission_code transmission gears",
            us(),
        ),
        ("de", "make model type_code kw fuel awd body stock", germany()),
        ("nl", "make model cc cylinders body", netherlands()),
        (
            "jp",
            "source sheet make model type_code engine litres transmission",
            jp(skipped),
        ),
    ]:
        counts = Counter(
            tuple(str(v).strip() if v is not None else "" for v in row) for row in rows
        )
        table = grouped(cols.split(), counts)
        target = OUT / (name + ".parquet")
        pq.write_table(table, target, compression="zstd")
        files[name] = dict(
            rows=len(table),
            observations=counts.total(),
            columns=table.column_names,
            sha256=sha(target),
        )
        print(name, len(table), counts.total(), flush=True)
    return dict(
        version="1.3",
        split="review_only",
        training=False,
        redistribution=False,
        inputs=PINS,
        files=files,
        skipped=skipped,
    )


if __name__ == "__main__":
    manifest = build()
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2))
    if "--upload" in sys.argv:
        receipt = dict(manifest=manifest, storage=upload(manifest))
        (OUT / "receipt.json").write_text(
            json.dumps(receipt, indent=2, ensure_ascii=False)
        )


def review_specs(market, make, model):
    """Return distinct observed configurations, with no VIN assignment."""
    import duckdb

    if market not in ("jp", "us"):
        raise ValueError("Expected jp or us")
    path = OUT / (market + ".parquet")
    manifest = json.loads((OUT / "manifest.json").read_text())
    if sha(path) != manifest["files"][market]["sha256"]:
        raise ValueError("Review digest mismatch")
    with duckdb.connect() as db:
        return db.execute(
            """SELECT DISTINCT engine,transmission,litres FROM read_parquet(?)
            WHERE upper(make)=upper(?) AND upper(model)=upper(?) ORDER BY ALL""",
            [str(path), make, model],
        ).fetchall()
