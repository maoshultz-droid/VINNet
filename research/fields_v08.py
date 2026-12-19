"""Independent UA field estimators and isolated international review queue."""

import json
from collections import Counter, defaultdict
import duckdb
from .training_v07 import split, ROOT, CACHE
from .hybrid_v08 import OUT, TARGET, base


def project(db, output=OUT, include_fit=False):
    periods = "0,1,2" if include_fit else "0,2"
    manifest = json.loads((ROOT / "split.json").read_text())
    paths = [CACHE / (k + ".parquet") for k in manifest["inputs"]]
    if (
        manifest["source"] != "ua_mvs"
        or {p.stem: base.sha(p) for p in paths} != manifest["inputs"]
    ):
        raise ValueError("Unexpected projection")
    db.read_parquet(list(map(str, paths))).create_view("events")
    split(db)
    db.execute(f"""COPY (WITH obs AS (
        SELECT token, CASE WHEN yr<2025 THEN 0 WHEN yr=2025 AND reg_month<=6 THEN 1
          WHEN yr=2025 THEN 2 WHEN reg_month=1 THEN 3 ELSE 4 END AS period,
          CASE WHEN body NOT IN ('','-','0','NULL','UNKNOWN','N/A','НЕ ВИЗНАЧЕНО') THEN body END b,
          CASE WHEN fuel NOT IN ('','-','0','NULL','UNKNOWN','N/A','НЕ ВИЗНАЧЕНО') THEN fuel END f,
          CASE WHEN cc BETWEEN 1 AND 20000 THEN cc END d,
          CASE WHEN manufacture_year BETWEEN 1886 AND yr THEN manufacture_year END y
          FROM events WHERE yr BETWEEN 2021 AND 2025 OR (yr=2026 AND reg_month BETWEEN 1 AND 5)),
        vehicles AS (SELECT token,period,family,p10,
          CASE WHEN min(b)=max(b) THEN min(b) END body,
          CASE WHEN min(f)=max(f) THEN min(f) END fuel,
          CASE WHEN min(d)=max(d) THEN min(d) END cc,
          CASE WHEN min(y)=max(y) THEN min(y) END manufacture_year
          FROM cohort JOIN obs USING(token,period)
          WHERE NOT mixed AND (period=4 OR (period IN ({periods}) AND make IS NOT NULL AND model IS NOT NULL))
          GROUP BY ALL)
        SELECT period,family,p10,body,fuel,cc,manufacture_year,count(*) n FROM vehicles GROUP BY ALL ORDER BY ALL)
        TO '{output}/fields.parquet' (FORMAT parquet)""")
    sizes = dict(
        db.execute(
            f"SELECT period,sum(n) FROM '{output}/fields.parquet' GROUP BY period"
        ).fetchall()
    )
    if sizes != {
        i: manifest["splits"][k]["vehicles"]
        for i, k in [(0, "train"), (1, "fit"), (2, "calibration"), (4, "test")]
        if include_fit or i != 1
    }:
        raise ValueError("Cohort mismatch")


def field_model(rows):
    counts = defaultdict(Counter)
    for f, c, value, n in rows:
        if value is not None:
            for key in (f, f + c):
                counts[key][value] += n
    model = {}
    for key, values in counts.items():
        label, hits = values.most_common(1)[0]
        if values.total() >= 5:
            model[key] = (hits / (values.total() + 1), (label, label))
    return model


def evaluate(model, rows):
    truth = defaultdict(Counter)
    winners = {}
    for f, c, value, n in rows:
        truth[f, c][value, value] += n
        if f + c in model or f in model:
            winners[f, c] = model.get(f + c, model.get(f))
    return truth, winners


def review(db):
    path = ROOT / "review_only.parquet"
    if base.sha(path) != json.loads((ROOT / "merge.json").read_text())["sha256"]:
        raise ValueError("Review hash mismatch")
    db.execute(
        f"""COPY (SELECT vin10,min(label) AS label,list(distinct source ORDER BY source) AS sources,
        false AS training FROM '{path}' WHERE regexp_full_match(vin10,'[A-HJ-NPR-Z0-9]{{10}}')
        AND left(vin10,8) NOT IN (SELECT family FROM '{ROOT}/train.parquet'
        UNION SELECT family FROM '{ROOT}/fit.parquet' UNION SELECT family FROM '{ROOT}/calibration.parquet')
        GROUP BY vin10 HAVING count(distinct label)=1 AND count(distinct source)>=2 ORDER BY vin10)
        TO '{OUT}/blocked.parquet' (FORMAT parquet)"""
    )
    return db.execute(f"SELECT count(*) FROM '{OUT}/blocked.parquet'").fetchone()[0]


def run():
    OUT.mkdir(exist_ok=True)
    with duckdb.connect(config={"threads": 4, "memory_limit": "16GB"}) as db:
        project(db)
        report = {}
        for field in ("body", "fuel", "cc"):

            def rows(period):
                return db.execute(
                    f"SELECT family,p10,{field},n FROM '{OUT}/fields.parquet' WHERE period={period} ORDER BY ALL"
                ).fetchall()

            model = field_model(rows(0))
            cal = evaluate(model, rows(2))
            cutoff = base.choose(*cal, TARGET)
            report[field] = dict(
                cutoff=cutoff,
                calibration=base.metrics(*cal, cutoff),
                test=base.metrics(*evaluate(model, rows(4)), cutoff),
            )
        report["blocked_prefixes"] = review(db)
        (OUT / "technical.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
