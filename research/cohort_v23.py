"""Extract private, de-identified temporal evaluation inputs from pinned UA archives."""

import hashlib, io, json, zipfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import pyarrow as pa
import pyarrow.csv as csv
import requests
import duckdb
from .freeze_v23 import verify
from .cohorts import SNAPSHOTS, EXTRAS, KIND, VALID

DIR = Path("data/staging/v23")


def extract(entry):
    key = entry["id"][:8]
    recent = key == "3f13166f"
    local = DIR / "2026.zip"
    if recent and local.exists():
        data = local.read_bytes()
    else:
        response = requests.get(entry["url"], timeout=150)
        response.raise_for_status()
        data = response.content
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError("Archive drift " + key)
    (member,) = entry["members"]
    cols = ["VIN", "D_REG"] + (
        "BRAND MODEL KIND TOTAL_WEIGHT FUEL".split() if recent else []
    )
    with (
        zipfile.ZipFile(io.BytesIO(data)) as z,
        z.open(member["name"]) as f,
        duckdb.connect(config={"threads": 2}) as db,
    ):
        reader = csv.open_csv(
            f,
            read_options=csv.ReadOptions(
                encoding=member["encoding"], block_size=4194304
            ),
            parse_options=csv.ParseOptions(delimiter=";", newlines_in_values=True),
            convert_options=csv.ConvertOptions(
                include_columns=cols, column_types={k: pa.string() for k in cols}
            ),
        )
        db.register("incoming", reader)
        more = (
            ", upper(trim(BRAND)) a, upper(trim(MODEL)) b, trim(KIND) kind, try_cast(TOTAL_WEIGHT AS double) kg, upper(trim(FUEL)) fuel"
            if recent
            else ""
        )
        db.execute(
            f"""CREATE TEMP TABLE raw AS SELECT upper(trim(VIN)) v,
        try_strptime(trim(D_REG),['%d.%m.%y','%d.%m.%Y','%Y-%m-%d'])::date AS day {more} FROM incoming"""
        )
        db.execute(
            f"""COPY (SELECT sha256(v) token FROM raw WHERE v IS NOT NULL AND (day IS NULL OR day<'2026-07-01')) TO '{DIR}/{key}.parquet' (FORMAT PARQUET)"""
        )
        if recent:
            db.execute(
                f"""COPY (SELECT sha256(v) token,left(v,8) family,substr(v,10,1) p10,{KIND} AS segment,a,b,fuel FROM raw
                WHERE day BETWEEN '2026-07-01' AND '2026-08-31' AND {VALID} AND ({KIND}) IN ('car','light_proxy')) TO '{DIR}/future.parquet' (FORMAT PARQUET)"""
            )
    print(key, "verified", flush=True)


def prepare():
    verify()
    DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    entries = [
        e
        for e in json.loads(Path("research/reports/R10-archives.json").read_text())
        if e["id"][:8] in SNAPSHOTS + EXTRAS
    ]
    assert sorted(e["id"][:8] for e in entries) == sorted(SNAPSHOTS + EXTRAS)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(extract, entries))


if __name__ == "__main__":
    prepare()


def screen(db):
    db.execute(
        """CREATE TEMP TABLE fresh AS SELECT * FROM future ANTI JOIN prior USING(token)"""
    )
    db.execute("""CREATE TEMP TABLE vehicles AS WITH cleaned AS (
        SELECT token,family,p10,segment,fuel,
        CASE WHEN a NOT IN ('','-','0','NULL','UNKNOWN','N/A','НЕ ВИЗНАЧЕНО') THEN a END a,
        CASE WHEN b NOT IN ('','-','0','NULL','UNKNOWN','N/A','НЕ ВИЗНАЧЕНО') THEN b END b
        FROM fresh)
        SELECT token,min(family) family,min(p10) p10,min(segment) segment,
        CASE WHEN min(a)=max(a) THEN min(a) END make,
        CASE WHEN min(b)=max(b) THEN min(b) END model,
        bool_and(fuel='ЕЛЕКТРО') ev
        FROM cleaned GROUP BY token HAVING min(segment)=max(segment)""")

    def scalar(sql):
        return db.execute(sql).fetchall()[0][0]

    counts = dict(
        screened=scalar("SELECT count(*) FROM future"),
        unique_vehicles=scalar("SELECT count(distinct token) FROM future"),
        fresh=scalar("SELECT count(distinct token) FROM fresh"),
        eligible=scalar("SELECT count(*) FROM vehicles"),
        overlap=scalar("SELECT count(*) FROM vehicles SEMI JOIN prior USING(token)"),
    )
    if counts["overlap"] or not counts["eligible"]:
        raise ValueError("Invalid cohort")
    return counts


def cohort():
    verify()
    with duckdb.connect(config={"threads": 3, "memory_limit": "3GB"}) as db:
        db.read_parquet(
            [str(DIR / (k + ".parquet")) for k in SNAPSHOTS + EXTRAS]
        ).create_view("prior")
        db.read_parquet(str(DIR / "future.parquet")).create_view("future")
        counts = screen(db)
        from .training_v07 import CACHE, ROOT

        manifest = json.loads((ROOT / "split.json").read_text())
        paths = []
        for k, digest in manifest["inputs"].items():
            p = CACHE / (k + ".parquet")
            if hashlib.sha256(p.read_bytes()).hexdigest() != digest:
                raise ValueError("Historical projection drift")
            paths.append(str(p))
        db.read_parquet(paths).create_view("history")
        counts["v07_overlap"] = db.execute(
            "SELECT count(*) FROM vehicles SEMI JOIN history USING(token)"
        ).fetchall()[0][0]
        if counts["v07_overlap"]:
            raise ValueError("History overlap")
        print(counts, flush=True)
        return (
            counts,
            db.execute(
                "SELECT family,p10,make,model,segment,ev,count(*) FROM vehicles GROUP BY ALL ORDER BY ALL"
            ).fetchall(),
        )
