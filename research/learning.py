"""Replay R08 thresholds on nested train prefixes and fixed test families."""

import json
import resource
import sqlite3
import time

from .cohorts import OUT, REPORT, connect, one, records

SIZES = [10000, 50000, 100000, 500000, 1000000]


def estimate(db, size):
    for table, key, label in [
        ("brand", "family", "make"),
        ("variant", "family", "model"),
        ("fallback", "left(family,3)", "make"),
    ]:
        db.execute(f"""CREATE OR REPLACE TEMP TABLE {table} AS
            WITH counts AS (SELECT {key} AS prefix,{label} AS val,count(*) AS n
                            FROM training WHERE rank <= {int(size)} GROUP BY 1,2)
            SELECT prefix,arg_max(val,n) AS label,sum(n) AS support,max(n)*1.0/sum(n) AS agreement FROM counts GROUP BY prefix
            HAVING sum(n)>=5 AND max(n)*100>=95*sum(n)""")


def baseline(db):
    # The frozen v0.1 serving artifact, including separate per-field null masks.
    with sqlite3.connect(
        (OUT.parent / "rules.db").resolve().as_uri() + "?mode=ro", uri=True
    ) as base:
        for table, width, label in [
            ("brand", 8, "make"),
            ("variant", 8, "model"),
            ("fallback", 3, "make"),
        ]:
            db.execute(
                f"CREATE OR REPLACE TEMP TABLE {table}(prefix varchar,label varchar)"
            )
            rows = base.execute(
                "SELECT mask,payload FROM rules WHERE field=? AND length(mask)=?",
                (label, width),
            )
            db.executemany(
                f"INSERT INTO {table} VALUES(?,?)",
                [(s, json.loads(p)["value"]) for s, p in rows],
            )


def score(db):
    return records(
        db,
        """WITH predictions AS (
        SELECT t.*,coalesce(b.label,f.label) AS pm, v.label AS pv
        FROM testing t LEFT JOIN brand b ON t.family=b.prefix
        LEFT JOIN variant v ON t.family=v.prefix
        LEFT JOIN fallback f ON left(t.family,3)=f.prefix),
        flags AS (SELECT *,make IS NOT NULL AND model IS NOT NULL AS known,
                  pm IS NOT NULL AND pv IS NOT NULL AS answered FROM predictions)
        SELECT coalesce(segment,'all') AS class, coalesce(seen::varchar,'all') AS seen_family,
               count(*) AS n,countif(answered) AS answers,countif(known) AS labeled,
               countif(known AND answered) AS evaluated_answers,
               countif(pm=make AND pv=model) AS correct,
               countif(pm IS NOT NULL) AS make_answers,countif(pm=make) AS make_correct,
               count(make) AS make_known,count(pv) AS model_answers,
               countif(pv=model) AS model_correct,count(model) AS model_known
        FROM flags GROUP BY GROUPING SETS ((),(segment),(seen),(segment,seen)) ORDER BY 1,2""",
    )


def run():
    db = connect()
    db.execute(f"CREATE VIEW training AS SELECT * FROM '{OUT}/train.parquet'")
    db.execute(f"CREATE VIEW testing AS SELECT * FROM '{OUT}/test.parquet'")
    total = one(db, "SELECT count(*) FROM training")
    report = {}
    for size in ["v0.1"] + [n for n in SIZES if n < total] + [total]:
        start = time.monotonic()
        if size == "v0.1":
            baseline(db)
        else:
            estimate(db, size)
        scores = score(db)
        report[str(size)] = dict(
            scores=scores,
            seconds=time.monotonic() - start,
            peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        )
        print(size, scores[0], flush=True)
    (REPORT / "R10-curves.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    run()
