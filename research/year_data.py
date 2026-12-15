"""Project production years and observed specifications onto frozen R10 cohorts."""

import hashlib
import json
import time
import zipfile
from pathlib import Path
import pyarrow as pa
import pyarrow.csv as csv
from .archives import PIN, local
from .cohorts import OUT, SNAPSHOTS, PERIOD, KIND, connect

ROOT = OUT.parent / "r13"
DATA = ROOT / "facts.parquet"


def build():
    start = time.monotonic()
    ROOT.mkdir(parents=True, exist_ok=True)
    db = connect()
    cols = "VIN MAKE_YEAR D_REG KIND TOTAL_WEIGHT BODY FUEL CAPACITY".split()
    for a in json.loads(PIN.read_text()):
        if a["id"][:8] not in SNAPSHOTS:
            continue
        with local(a).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != a["sha256"]:
                raise ValueError("Unapproved revision")
        with zipfile.ZipFile(local(a)) as z, z.open(a["members"][0]["name"]) as f:
            reader = csv.open_csv(
                f,
                read_options=csv.ReadOptions(block_size=4194304),
                parse_options=csv.ParseOptions(delimiter=";", newlines_in_values=True),
                convert_options=csv.ConvertOptions(
                    include_columns=cols, column_types={c: pa.string() for c in cols}
                ),
            )
            db.register("src", reader)
            db.execute(f"""COPY (WITH src2 AS (SELECT upper(trim(VIN)) AS v,
              try_strptime(trim(D_REG),['%d.%m.%y','%d.%m.%Y','%Y-%m-%d'])::DATE AS day,
              trim(KIND) AS kind,try_cast(TOTAL_WEIGHT AS double) AS kg,
              try_cast(MAKE_YEAR AS int) AS y, nullif(upper(trim(BODY)),'') AS body,
              nullif(upper(trim(FUEL)),'') AS fuel,try_cast(CAPACITY AS int) AS cc FROM src)
              SELECT v, {PERIOD} AS period, y, body, fuel,cc FROM src2
              WHERE day<'2026-06-01' AND ({KIND}) IN ('car','light_proxy'))
              TO '{ROOT}/events{a["year"]}.parquet' (FORMAT parquet)""").fetchall()
            db.unregister("src")
            print(a["year"], flush=True)
    db.execute(f"""COPY (SELECT *,hash(v)%16 AS bucket FROM '{ROOT}/events*.parquet')
                  TO '{ROOT}/b' (FORMAT parquet, PARTITION_BY(bucket), OVERWRITE)""").fetchall()
    for i in range(16):
        db.execute(f"""COPY (WITH evidence AS (
           SELECT sha256(v) AS key, period, substr(v,10,1) AS code,
             CASE WHEN min(y)=max(y) AND min(y) BETWEEN 1886 AND 2026 THEN min(y) END AS y,
             min(y)<>max(y) AS conflict,
             CASE WHEN min(body)=max(body) THEN min(body) END AS body,
             CASE WHEN min(fuel)=max(fuel) THEN min(fuel) END AS fuel,
             CASE WHEN min(cc)=max(cc) AND min(cc) BETWEEN 1 AND 20000 THEN min(cc) END AS cc
           FROM '{ROOT}/b/bucket={i}/*.parquet' GROUP BY v,period)
           SELECT family, code, cohort, segment, make, model,y,conflict,body,fuel,cc
           FROM '{OUT}/unique{i}.parquet' u JOIN evidence e USING(key)
           WHERE e.period=u.cohort AND NOT class_conflict AND cohort IN ('train','calibration','test'))
           TO '{ROOT}/part{i}.parquet' (FORMAT parquet)""").fetchall()
    db.execute(
        f"COPY (FROM '{ROOT}/part*.parquet') TO '{DATA}' (FORMAT parquet)"
    ).fetchall()
    print(
        db.sql(
            f"SELECT cohort,count(*),count(y),countif(conflict) FROM '{DATA}' GROUP BY 1"
        ).fetchall(),
        time.monotonic() - start,
    )


if __name__ == "__main__":
    build()
