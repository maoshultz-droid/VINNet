"""Local vehicle facts, separate raw evidence and conflict-aware consensus."""
import json
import resource
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .registry import FORMAT, REVS, events

OUT = Path("data/processed")
MAP = dict(make="BRAND", model="MODEL", year="MAKE_YEAR", body="BODY",
           fuel="FUEL", displacement_cc="CAPACITY", power_kw="POWER_KWT")
UNKNOWN = "generation engine_code transmission drive trim options".split()
TYPES = dict(year=pa.int16(), displacement_cc=pa.int32(), power_kw=pa.float64())
SCHEMA = pa.schema([
    ("vin", pa.string()), ("chassis", pa.string()), ("observed_market", pa.string()),
    ("intended_market", pa.string()), ("first_seen", pa.date32()),
    ("source", pa.list_(pa.string())), ("revision", pa.list_(pa.string())),
    *((x, TYPES.get(x, pa.string())) for x in list(MAP)+UNKNOWN),
    ("conflicts", pa.list_(pa.string())), ("evidence", pa.list_(pa.int32())),
], metadata={b"version": b"0.1", b"labels": b"registration observation"})


def normalize(name, raw):
    s = (raw or "").strip().upper()
    if s in {"", "-", "0", "NULL", "НЕ ВИЗНАЧЕНО", "N/A", "UNKNOWN"}:
        return None
    if name not in TYPES:
        return s
    try:
        n = float(s.replace(",", "."))
    except ValueError:
        return None
    if name == "power_kw":
        return n if 0 < n <= 3000 else None
    lo, hi = (1886, 2027) if name == "year" else (1, 20000)
    return int(n) if lo <= n <= hi and n.is_integer() else None


def merge(vin, records):
    result = dict(vin=vin, observed_market="UA", first_seen=min(x["date"] for x in records),
                  source=sorted({x["source"] for x in records}),
                  revision=sorted({x["revision"] for x in records}),
                  conflicts=[], evidence=[x["id"] for x in records])
    for name, col in MAP.items():
        values = {normalize(name, x[col]) for x in records} - {None}
        if len(values) > 1:
            result["conflicts"].append(name)
        result[name] = next(iter(values)) if len(values) == 1 else None
    return result


def build(limit=50000):
    start = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)
    groups = defaultdict(list)
    raw = []
    counts = Counter()
    for year, (_, rev) in REVS.items():
        for row in events(year, limit):
            counts["input"] += 1
            if row["KIND"] != "ЛЕГКОВИЙ":
                counts["other_kind"] += 1
                continue
            v = row["VIN"].strip().upper()
            if not FORMAT.fullmatch(v) or "XXXX" in v or len(set(v)) < 4:
                counts["invalid_or_suspect"] += 1
                continue
            date = datetime.strptime(row["D_REG"], "%d.%m.%y").date()
            if date.year != year:
                raise ValueError("registration year mismatch")
            row.update(date=date, revision=rev, id=len(raw), source="UA-MVS")
            raw.append(row)
            groups[v].append(row)
    pq.write_table(pa.Table.from_pylist(raw), OUT/"evidence.parquet")
    vehicles = [merge(v, rows) for v,rows in groups.items()]
    table = pa.Table.from_pylist(vehicles, schema=SCHEMA)
    pq.write_table(table, OUT/"vehicles.parquet")
    print(json.dumps(dict(counts=counts, accepted=len(raw), unique=len(vehicles),
                          conflicts=Counter(k for r in vehicles for k in r["conflicts"]),
                          fill={k:len(table)-table[k].null_count for k in list(MAP)+UNKNOWN},
                          seconds=time.monotonic()-start,
                          peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                          bytes=sum((OUT/f).stat().st_size for f in ["vehicles.parquet","evidence.parquet"])),indent=2))


if __name__ == "__main__":
    build()
