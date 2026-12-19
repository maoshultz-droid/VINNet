"""Local research only. Extract candidate rules without executing the dump."""
import hashlib
import json
import zipfile
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from .us_import import rows, public
from .us_rules import compile_key, FIELDS
from .vpic import SHA


def main():
    archive = Path("data/raw/v.zip")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
        raise ValueError("vPIC revision mismatch")
    target = Path("data/processed/extra.parquet")
    target.parent.mkdir(exist_ok=True)
    extra, records = {}, []
    baseline = []
    wmis, schemas, links = set(), set(), []
    with zipfile.ZipFile(archive) as z, z.open(z.namelist()[0]) as stream:
        for table, r in rows(stream):
            if table == "wmi" and public(r[8]):
                wmis.add(r[0])
            if table == "vinschema" and r[5] != "t":
                schemas.add(r[0])
            if table == "wmi_vinschema" and r[3].isdigit():
                links.append((r[1], r[2]))
            if table == "element" and r[5] != "t" and r[11] != r"\N":
                if int(r[0]) in {21, 59, 58, 111, 115, 146, 137, 138} | set(FIELDS):
                    extra[r[0]] = r[1]
            if table != "pattern" or r[3] not in extra or compile_key(r[2]) is None:
                continue
            if int(r[3]) in FIELDS:
                baseline.append(r[1])
            elif r[4] != r"\N":
                records.append(dict(pattern_id=r[0], schema_id=r[1], key=r[2],
                                    field=extra[r[3]], value=r[4]))
    eligible = {s for w, s in links if w in wmis and s in schemas}
    records = [r for r in records if r["schema_id"] in eligible]
    baseline = sum(s in eligible for s in baseline)
    pq.write_table(pa.Table.from_pylist(records), target, compression="zstd")
    print(json.dumps(dict(r14=baseline, sha256=SHA, bytes=archive.stat().st_size,
                          parquet_bytes=target.stat().st_size,
                          counts=dict(duckdb.sql(f"select field,count(*) from '{target}' group by field order by field").fetchall())), indent=2))


if __name__ == "__main__":
    main()
