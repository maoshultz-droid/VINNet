"""Internal unit consistency only. No VIN queries or decoder changes."""
import hashlib
import json
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.parquet as pq

from .us_import import rows
from .vpic import SHA


def compare(kw, hp):
    if len(hp) != 1:
        return "ambiguous" if hp else "unmatched"
    value = next(iter(hp))
    if value <= 0 or kw <= 0:
        return "nonpositive"
    delta = abs(kw - value * 0.745699872)
    return "within_tolerance" if delta <= max(1, kw * 0.02) else "review"


def main():
    archive = Path("data/raw/v.zip")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
        raise ValueError("Unexpected vPIC revision")
    hp = defaultdict(set)
    with zipfile.ZipFile(archive) as z, z.open(z.namelist()[0]) as f:
        for table, row in rows(f):
            if table == "pattern" and row[3] == "71":
                try:
                    hp[row[1], row[2]].add(float(row[4]))
                except ValueError:
                    continue
    results, nonpositive = Counter(), Counter()
    for row in pq.read_table("data/processed/extra.parquet").to_pylist():
        if row["field"] == "Engine Manufacturer":
            continue
        value = float(row["value"])
        if value <= 0:
            nonpositive[row["field"]] += 1
        if row["field"] == "Engine Power (KW)":
            results[compare(value, hp[row["schema_id"], row["key"]])] += 1
    print(json.dumps(dict(sha256=SHA, kw_vs_hp=results, nonpositive=nonpositive), indent=2))


if __name__ == "__main__":
    main()
