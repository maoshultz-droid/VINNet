"""Quarantined family partitions for future international review."""

import json
import duckdb
from .chars_v10 import OUT, base


def run():
    OUT.mkdir(exist_ok=True)
    path = base.ROOT.parent / "v08" / "blocked.parquet"
    with duckdb.connect() as db:
        db.execute(f"""CREATE TEMP TABLE queue AS SELECT left(vin10,8) AS family,
          right(vin10,1) AS p10,label,sources,training,
          CASE WHEN left(sha256(left(vin10,8)),1) IN ('0','1') THEN 'validation' ELSE 'development' END AS bucket
          FROM '{path}'""")
        if db.execute(
            "SELECT count(*) FROM queue WHERE training IS DISTINCT FROM false OR len(sources)<2 OR family IS NULL"
        ).fetchone()[0]:
            raise ValueError("Unexpected review input")
        target = OUT / "review_only.parquet"
        db.execute(
            f"COPY (SELECT * FROM queue ORDER BY ALL) TO '{target}' (FORMAT parquet)"
        )
        stats = db.execute(
            "SELECT bucket,count(*),count(distinct family),count(distinct label) FROM queue GROUP BY bucket ORDER BY bucket"
        ).fetchall()
        report = {b: dict(prefixes=n, families=f, labels=l) for b, n, f, l in stats}
        report.update(training=False, sha256=base.sha(target))
        (OUT / "review.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
