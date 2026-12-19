"""Separate quarantined international candidates from UA powertrain observations."""

import json
import duckdb
from .technical_v11 import base

OUT = base.ROOT.parent / "v12"


def run():
    path = OUT.parent / "v10" / "review_only.parquet"
    if (
        base.sha(path)
        != json.loads((path.parent / "review.json").read_text())["sha256"]
    ):
        raise ValueError("Unverified review queue")
    with duckdb.connect() as db:
        db.execute(f"""CREATE TEMP TABLE pool AS SELECT family,p10,bucket,
          min(label) AS label, list_sort(list_distinct(flatten(list(sources)))) AS tags,
          false AS training FROM '{path}' WHERE training=false GROUP BY family,p10,bucket
          HAVING count(distinct label)=1""")
        if db.execute(
            "SELECT count(*) FROM (SELECT family FROM pool GROUP BY family HAVING count(distinct bucket)>1)"
        ).fetchone()[0]:
            raise ValueError("Review overlap")
        db.execute(f"""COPY (SELECT *,json_extract_string(label,'$[0]') AS make,
            json_extract_string(label,'$[1]') AS model FROM pool ORDER BY ALL)
            TO '{OUT}/blocked.parquet' (FORMAT parquet)""")
        report = dict(
            review=dict(
                db.execute(
                    "SELECT bucket,count(*) FROM pool GROUP BY bucket"
                ).fetchall()
            ),
            training=False,
        )
        db.execute(
            f"""COPY (SELECT family,p10,fuel,cc,sum(n)::BIGINT AS support
            FROM '{OUT}/fields.parquet' WHERE period IN (0,1) AND fuel IS NOT NULL AND cc IS NOT NULL
            GROUP BY ALL HAVING sum(n)>=5 ORDER BY ALL) TO '{OUT}/engines.parquet' (FORMAT parquet)"""
        )
        report["groups"], report["profiles"] = db.execute(
            f"SELECT count(*),count(distinct (fuel,cc)) FROM '{OUT}/engines.parquet'"
        ).fetchone()
        (OUT / "catalog.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
