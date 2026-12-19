"""Stream pinned MVS archives from RAM. Persist only technical catalog groups."""
import hashlib
import io
import json
import resource
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.csv as csv
import requests

from .cohorts import KIND, SNAPSHOTS, VALID, records

COLUMNS = 'D_REG VIN BRAND MODEL KIND TOTAL_WEIGHT BODY FUEL CAPACITY MAKE_YEAR'.split()
ROOT = Path("data/processed/ua_refresh")


def project(entry, *, training_dir=None):
    key = entry["id"][:8]
    target = (training_dir or ROOT) / (entry["sha256"] + ".parquet")
    if target.exists():
        return
    buffer = io.BytesIO()
    with requests.get(entry["url"], stream=True, timeout=120) as response:
        response.raise_for_status()
        for chunk in response.iter_content(524288):
            buffer.write(chunk)
            if buffer.tell() > entry["bytes"]:
                raise ValueError("Resource size changed")
    if hashlib.sha256(buffer.getbuffer()).hexdigest() != entry["sha256"]:
        raise ValueError("Source revision changed")
    member, = entry["members"]
    with zipfile.ZipFile(buffer) as archive, archive.open(member["name"]) as f:
        reader = csv.open_csv(f, read_options=csv.ReadOptions(encoding=member["encoding"], block_size=4194304),
            parse_options=csv.ParseOptions(delimiter=";", newlines_in_values=True),
            convert_options=csv.ConvertOptions(include_columns=COLUMNS, column_types={k: pa.string() for k in COLUMNS}))
        with duckdb.connect(config={"threads": 2}) as db:
            db.register("incoming", reader)
            extra = "" if training_dir is None else "month(day) AS reg_month, substr(v,10,1) AS p10,"
            db.execute(f"""COPY (WITH clean AS (
                SELECT try_strptime(trim(D_REG),['%d.%m.%y','%d.%m.%Y','%Y-%m-%d'])::date AS day,
                upper(trim(VIN)) AS v, trim(KIND) AS kind, try_cast(TOTAL_WEIGHT AS double) AS kg,
                upper(trim(BRAND)) AS make, upper(trim(MODEL)) AS model,
                upper(trim(BODY)) AS body, upper(trim(FUEL)) AS fuel,
                try_cast(CAPACITY AS integer) AS cc, try_cast(MAKE_YEAR AS integer) AS manufacture_year
                FROM incoming)
                SELECT sha256(v) AS token, left(v,8) AS family, year(day) AS yr,
                {extra} {KIND} AS segment, make,model,body,fuel,cc,manufacture_year
                FROM clean WHERE day < '2026-07-01' AND ({KIND}) IN ('car','light_proxy')
                AND {VALID}) TO '{target}.part' (FORMAT parquet, COMPRESSION zstd)""")
    target.with_suffix(".parquet.part").replace(target)
    print(key, "verified", flush=True)


def inputs():
    index = json.loads(Path("research/reports/R10-archives.json").read_text())
    entries = [e for e in index if e["id"][:8] in SNAPSHOTS]
    if sorted(e["id"][:8] for e in entries) != sorted(SNAPSHOTS):
        raise ValueError("Incomplete inventory")
    return entries


def summarize(db, output):
    fields = ["segment", "make", "model", "fuel", "body", "cc", "manufacture_year"]
    clean = [f"case when {k} not in ('','-','0','NULL','UNKNOWN','N/A','НЕ ВИЗНАЧЕНО') then {k} end as {k}"
             for k in fields[:5]]
    clean += ["case when cc between 1 and 20000 then cc end as cc",
              "case when manufacture_year between 1886 and yr+1 then manufacture_year end as manufacture_year"]
    consensus = [f"case when min({k})=max({k}) then min({k}) end as {k}, "
                 f"min({k})<>max({k}) as conflict_{k}" for k in fields]
    db.execute(f"""CREATE TEMP TABLE training AS WITH observations AS (
        SELECT token,family,{','.join(clean)} FROM events WHERE yr<2025)
        SELECT token,min(family) AS family,{','.join(consensus)} FROM observations GROUP BY token""")
    eligible = "segment is not null and make is not null and model is not null"
    counts = [f"countif(conflict_{k}) as {k}_conflicts, countif({eligible} and {k} is not null) as {k}_filled"
              for k in fields]
    report = records(db, f"""SELECT count(*) AS first_period_vehicles,
        countif({eligible}) as eligible, {','.join(counts)}
        FROM training""")[0]
    report.update(records(db, """SELECT count(*) AS screened_events, count(distinct token) as unique_vins
        FROM events""")[0])
    report.update(records(db, f"""SELECT count(distinct family) as train_families,
        count(distinct left(family,3)) AS train_wmi, count(distinct make) as makes,
        count(distinct (make,model)) as pairs FROM training WHERE {eligible}""")[0])
    # No VIN-derived identifiers or individual observations leave this stage.
    db.execute(f"""CREATE TEMP TABLE groups_ua AS SELECT segment,make,model,body,fuel,cc,
        manufacture_year,count(*) as vehicles FROM training
        WHERE {eligible} AND regexp_full_match(make,'[A-ZА-ЯІЇЄҐ0-9 ./()+_-]{{1,40}}')
        AND regexp_full_match(model,'[A-ZА-ЯІЇЄҐ0-9 ./()+_-]{{1,50}}')
        AND NOT regexp_matches(make || ' ' || model,'[A-Z0-9]{{17}}|[0-9]{{7}}')
        GROUP BY ALL HAVING count(*)>=20""")
    report.update(records(db, """SELECT count(*) AS groups, sum(vehicles) AS represented,
        count(distinct make) AS catalog_makes, count(distinct (make,model)) AS catalog_pairs,
        sum(vehicles) filter(where make in ('ВАЗ','VAZ','LADA','ЛАДА','ГАЗ','GAZ','УАЗ','UAZ')) AS priority_make_labels
        FROM groups_ua""")[0])
    db.execute(f"COPY (SELECT * FROM groups_ua ORDER BY ALL) TO '{output}' (FORMAT csv, HEADER)")
    return report


def main():
    start = time.monotonic()
    ROOT.mkdir(exist_ok=True, parents=True, mode=0o700)
    entries = inputs()
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(project, entries))
    paths = [ROOT / (e["sha256"] + ".parquet") for e in entries]
    out = Path("data/raw/ua.csv")
    out.parent.mkdir(exist_ok=True, parents=True)
    with duckdb.connect(config={"threads": 4, "memory_limit": "16GB"}) as db:
        db.read_parquet([str(p) for p in paths]).create_view("events")
        report = summarize(db, out)
    report.update(inputs={e["id"]: e["sha256"] for e in entries},
                  zip_bytes=sum(e["bytes"] for e in entries),
                  projected_bytes=sum(p.stat().st_size for p in paths),
                  seconds=round(time.monotonic()-start, 2), peak_KiB=resource.getrusage(0).ru_maxrss,
                  csv_sha256=hashlib.sha256(out.read_bytes()).hexdigest())
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
