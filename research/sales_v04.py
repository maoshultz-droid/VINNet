"""In-memory sales archive audit. Only aggregate VIN10 and catalog labels survive."""
import csv
import hashlib
import io
import json
import re
import zipfile
from collections import Counter

import pyarrow.parquet as pq
import requests

from .intake_v04 import BASE, grouped, sha

URL = "https://www.kaggle.com/api/v1/datasets/download/syedanwarafridi/vehicle-sales-data"
FIELDS = ["vin10", "year", "make", "model", "trim", "body", "transmission"]


def project(row):
    vin = row["vin"].strip().upper()
    if not re.fullmatch("[A-HJ-NPR-Z0-9]{17}", vin) or "XXXX" in vin or len(set(vin)) < 4:
        return None
    labels = [row[k].strip() for k in FIELDS[1:]]
    if not re.fullmatch("(19|20)[0-9]{2}", labels[0]) or any(
        len(v)>120 or re.search(r"[A-Z0-9]{17}|\d{7}|@|https?://", v, re.I) for v in labels):
        return None
    return vin[:10], *labels


def build():
    response = requests.get(URL, timeout=90)
    response.raise_for_status()
    counts, reasons, keys = Counter(), Counter(), set()
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        name, = archive.namelist()
        with archive.open(name) as f:
            reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))
            if not set(["vin", *FIELDS[1:]]) <= set(reader.fieldnames):
                raise ValueError("Unexpected schema")
            for row in reader:
                if None in row or None in row.values():
                    reasons["width"] += 1
                    continue
                group = project(row)
                if group is None:
                    reasons["screen"] += 1
                    continue
                keys.add(hashlib.sha256(row["vin"].strip().upper().encode()).digest())
                counts[group] += 1
    table = grouped(FIELDS, counts)
    path = BASE / "sales.parquet"
    pq.write_table(table, path, compression="zstd")
    report = dict(url=URL, sha256=hashlib.sha256(response.content).hexdigest(), bytes=len(response.content),
                  accepted=sum(counts.values()), rejected=reasons, distinct_screened_vins=len(keys),
                  vin10=len({r[0] for r in counts}), families=len({r[0][:8] for r in counts}),
                  wmi=len({r[0][:3] for r in counts}), makes=len({r[2] for r in counts if r[2]}))
    return dict(version="0.4", split="review_only", training=False, redistribution=False,
                sources={"sales":report}, warnings={"sales":"Year as supplied. Upstream claims unverified. Prefix groups only."},
                files={"sales":dict(rows=len(table), columns=table.column_names, bytes=path.stat().st_size,
                                     sha256=sha(path), nonempty={k:len(table)-table[k].null_count for k in table.column_names})})


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
