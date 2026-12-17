"""Training-only MVS projection. Never train on review-only evidence."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .ua_refresh import inputs, project

ROOT = Path("data/processed/v07")
CACHE = ROOT / "private"


def prepare():
    CACHE.mkdir(mode=0o700,parents=True,exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda e: project(e,training_dir=CACHE),inputs()))


def split(db):
    # The first period is chosen before discarding ambiguous or incomplete labels.
    db.execute("""CREATE TEMP TABLE cohort AS WITH cleaned AS (
        SELECT token, family, p10, segment,
        CASE WHEN yr < 2025 THEN 0 WHEN yr=2025 AND reg_month<=6 THEN 1
          WHEN yr=2025 THEN 2 WHEN reg_month=1 THEN 3 ELSE 4 END AS period,
        CASE WHEN make NOT IN ('','-','0','NULL','UNKNOWN','N/A','НЕ ВИЗНАЧЕНО') THEN make END AS a,
        CASE WHEN model NOT IN ('','-','0','NULL','UNKNOWN','N/A','НЕ ВИЗНАЧЕНО') THEN model END AS b
        FROM events WHERE yr BETWEEN 2021 AND 2025 OR (yr=2026 AND reg_month BETWEEN 1 AND 5)),
        firsts AS (SELECT *, min(period) OVER (PARTITION BY token) AS first_period FROM cleaned)
        SELECT token,min(family) AS family,min(p10) AS p10,period,
            CASE WHEN min(a)=max(a) THEN min(a) END AS make,
            CASE WHEN min(b)=max(b) THEN min(b) END AS model,
            min(segment)<>max(segment) AS mixed
        FROM firsts WHERE period=first_period GROUP BY token,period""")
    if db.execute("SELECT count(*)-count(distinct token) FROM cohort").fetchall()[0][0]:
        raise ValueError("VIN overlap")


def build():
    import duckdb
    import json
    from .catalog_storage import sha

    registry = json.loads(Path("research/source_registry_v03.json").read_text())
    source = next(s for s in registry["sources"] if s["source_id"]=="ua_mvs")
    if source["rights"]["training"]!="permitted":
        raise ValueError("MVS training rights unavailable")
    prepare()
    paths = [CACHE/(e["sha256"]+".parquet") for e in inputs()]
    report = dict(source=source["source_id"], inputs={p.stem:sha(p) for p in paths},
                  features=["family","p10"], overlap=0, splits={})
    with duckdb.connect(config={"threads":4,"memory_limit":"16GB"}) as db:
        db.read_parquet([str(p) for p in paths]).create_view("events")
        split(db)
        for period,name,expected in [(0,"train",4200463),(1,"fit",332205),
                                     (2,"calibration",393210),(4,"test",198037)]:
            path=ROOT/(name+".parquet")
            known="AND make IS NOT NULL AND model IS NOT NULL" if period!=4 else ""
            db.execute(f"""COPY (SELECT family,p10,make,model,count(*) AS n FROM cohort
                WHERE period={period} AND NOT mixed {known} GROUP BY ALL ORDER BY ALL)
                TO '{path}' (FORMAT parquet, COMPRESSION zstd)""")
            size,families,groups=db.execute(f"""SELECT sum(n),count(distinct family),count(*)
                FROM '{path}'""").fetchall()[0]
            if size!=expected:
                raise ValueError(f"Unexpected cohort {name} {size}")
            report["splits"][name]=dict(vehicles=size,families=families,groups=groups,sha256=sha(path))
    (ROOT/"split.json").write_text(json.dumps(report,indent=2))


if __name__=="__main__":
    build()
