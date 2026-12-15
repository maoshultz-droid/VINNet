"""Deterministic local manifest. No serial digits in feature matrix."""
import json
from collections import Counter
from hashlib import sha256

import pyarrow as pa
import pyarrow.parquet as pq

from .canonical import OUT
from .registry import REVS

COLUMNS = ["make","model","year","body","fuel","displacement_cc","power_kw"]


def eligible(row):
    return (row["source"] == ["UA-MVS"] and len(row["revision"]) == 1
            and row["revision"][0] == REVS[row["first_seen"].year][1]
            and row["observed_market"] == "UA")


def split(rows):
    train = {r["vin"][:8] for r in rows if r["first_seen"].year == 2025}
    for r in rows:
        family = r["vin"][:8]
        group = "train" if r["first_seen"].year == 2025 else (
            "temporal" if family in train else "unseen")
        yield dict(key=sha256(r["vin"].encode()).hexdigest(), family=family,
                   group=group, **{x:r[x] for x in COLUMNS})


def build():
    vehicles = pq.read_table(OUT/"vehicles.parquet").to_pylist()
    rows = list(split([r for r in vehicles if eligible(r)]))
    if len({r["key"] for r in rows}) != len(rows):
        raise ValueError("VIN overlap")
    stats = {}
    families = set()
    for group in ["train","temporal","unseen"]:
        part = [r for r in rows if r["group"] == group]
        masks = {r["family"] for r in part}
        if not part or (group == "unseen" and masks & families):
            raise ValueError("empty group or family leakage")
        families.update(masks)
        stats[group] = dict(n=len(part), families=len(masks),
                            fill={k:sum(r[k] is not None for r in part) for k in COLUMNS})
    path = OUT/"split.parquet"
    pq.write_table(pa.Table.from_pylist(rows), path)
    print(json.dumps(dict(groups=stats, rejected=len(vehicles)-len(rows),
                          bytes=path.stat().st_size, sha256=sha256(path.read_bytes()).hexdigest()), indent=2))


if __name__ == "__main__":
    build()
