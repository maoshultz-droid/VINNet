"""R10. Fixed time windows and globally disjoint vehicles, no serial features."""

import json
import resource
import time
from pathlib import Path

from .project_events import OUT, connect

REPORT = Path("research/reports")
SNAPSHOTS = ["c5cb530d", "b1bcb4a9", "c3a12388", "c3ffecc4", "b7e72d22", "3f13166f"]
EXTRAS = ["bef7b47b", "fb6d9eb4"]
PERIOD = """CASE WHEN day < '2025-01-01' THEN 'train'
                 WHEN day < '2025-07-01' THEN 'tune'
                 WHEN day < '2026-01-01' THEN 'calibration'
                 WHEN day < '2026-02-01' THEN 'prior'
                 WHEN day < '2026-06-01' THEN 'test'
                 ELSE 'prior_june' END"""
KIND = """CASE WHEN kind='ЛЕГКОВИЙ' THEN 'car'
               WHEN kind='ВАНТАЖНИЙ' AND kg BETWEEN 500 AND 3500 THEN 'light_proxy'
               WHEN kind='ВАНТАЖНИЙ' THEN 'other_truck' ELSE 'other' END"""
VALID = """regexp_full_match(v,'[A-HJ-NPR-Z0-9]{17}') AND NOT contains(v,'XXXX')
           AND len(list_distinct(string_split(v,''))) >= 4"""


def records(db, sql):
    cur = db.execute(sql)
    names = [x[0] for x in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


def one(db, sql):
    return db.execute(sql).fetchall()[0][0]


def build():
    start = time.monotonic()
    db = connect()
    files = {k: str(next(OUT.glob(k + "*-0.parquet"))) for k in SNAPSHOTS + EXTRAS}
    report = {}
    for k in EXTRAS:
        report[k] = one(
            db,
            f"""SELECT count(*) FROM
            (SELECT * FROM '{files[k]}' INTERSECT ALL SELECT * FROM '{files[SNAPSHOTS[0]]}')""",
        )
        print(k, report[k], flush=True)
    paths = [files[k] for k in SNAPSHOTS]
    db.execute(f"""CREATE VIEW events AS SELECT *,{KIND} AS segment,
        {PERIOD} AS period FROM read_parquet({paths}) WHERE day < '2026-07-01'""")
    report["funnel"] = records(
        db,
        f"""SELECT segment,count(*) AS n,
        countif({VALID}) AS format_screened FROM events GROUP BY 1 ORDER BY 1""",
    )
    print(report["funnel"], flush=True)
    # Keep null and conflicting labels in the denominator. Ignore later repeats
    # for consensus. Partition to bound memory during global deduplication.
    db.execute(f"""COPY (SELECT v,day,segment,period,
        CASE WHEN make NOT IN ('','-','0','NULL','UNKNOWN','N/A','НЕ ВИЗНАЧЕНО') THEN make END AS make,
        CASE WHEN model NOT IN ('','-','0','NULL','UNKNOWN','N/A','НЕ ВИЗНАЧЕНО') THEN model END AS model,
        hash(v)%16 AS bucket FROM events
        WHERE segment IN ('car','light_proxy') AND {VALID})
        TO '{OUT}/buckets' (FORMAT parquet,PARTITION_BY(bucket),OVERWRITE)""").fetchall()
    for i in range(16):
        db.execute(f"""COPY (WITH ranked AS (
            SELECT *, min(day) OVER (PARTITION BY v) AS first_day
            FROM '{OUT}/buckets/bucket={i}/*.parquet'),
            chosen AS (SELECT *, {PERIOD.replace("day", "first_day")} AS first_period FROM ranked)
            SELECT sha256(v) AS key, left(v,8) AS family, first_period AS cohort,
                min(segment) AS segment, min(segment)<>max(segment) AS class_conflict,
                CASE WHEN min(make)=max(make) THEN min(make) END AS make,
                CASE WHEN min(model)=max(model) THEN min(model) END AS model,
                min(make)<>max(make) AS make_conflict,min(model)<>max(model) AS model_conflict,
                count(*) AS observations
            FROM chosen WHERE first_period=period GROUP BY v,first_period)
            TO '{OUT}/unique{i}.parquet' (FORMAT parquet)""").fetchall()
    db.execute(f"CREATE VIEW vehicles AS SELECT * FROM '{OUT}/unique*.parquet'")
    report["cohorts"] = records(
        db,
        """SELECT cohort, count(*) AS vehicles,
        sum(observations) AS observations,countif(class_conflict) AS mixed,
        countif(make_conflict) AS make_conflicts,countif(model_conflict) AS model_conflicts,
        countif(make IS NOT NULL AND model IS NOT NULL AND NOT class_conflict) AS usable
        FROM vehicles GROUP BY 1 ORDER BY 1""",
    )
    if one(db, "SELECT count(*)-count(distinct key) FROM vehicles"):
        raise ValueError("duplicate keys")
    db.execute(f"""COPY (SELECT row_number() OVER (ORDER BY key) AS rank,
        family,segment,make,model FROM vehicles WHERE cohort='train' AND NOT class_conflict
        AND make IS NOT NULL AND model IS NOT NULL)
        TO '{OUT}/train.parquet' (FORMAT parquet)""").fetchall()
    db.execute(f"""COPY (SELECT v.family,v.segment,v.make,v.model,t.family IS NOT NULL AS seen
        FROM vehicles v LEFT JOIN (SELECT DISTINCT family FROM '{OUT}/train.parquet') t USING(family)
        WHERE cohort='test' AND NOT class_conflict)
        TO '{OUT}/test.parquet' (FORMAT parquet)""").fetchall()
    report["seconds"] = time.monotonic() - start
    report["peak_KiB"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    (REPORT / "R10-cohorts.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    build()
