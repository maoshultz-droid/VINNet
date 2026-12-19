"""Local technical field audit. Never fit or access the reserved cohorts."""

import json

import duckdb
from .training_v07 import ROOT, CACHE, split
from .ranker_v07 import sha, read

OUT = ROOT.parent / "v24"
FIELDS = ("body", "fuel", "cc", "manufacture_year")


def predict():
    from .service_v17 import Service
    import pyarrow as pa
    import pyarrow.parquet as pq

    OUT.mkdir(exist_ok=True, mode=0o700)
    service = Service()
    try:
        results = []
        for f, c in sorted({(f, c) for f, c, *_ in read("test")}):
            response = service.ua.decode(f + "0" + c)
            results.append(
                dict(family=f, p10=c, **{field: response[field] for field in FIELDS})
            )
        pq.write_table(pa.Table.from_pylist(results), OUT / "pred.parquet")
    finally:
        service.close()


def build(db):
    manifest = json.loads((ROOT / "split.json").read_text())
    paths = [CACHE / (k + ".parquet") for k in manifest["inputs"]]
    if {p.stem: sha(p) for p in paths} != manifest["inputs"] or manifest[
        "source"
    ] != "ua_mvs":
        raise ValueError("Unverified projection")
    db.read_parquet(list(map(str, paths))).create_view("events")
    split(db)
    text = "NOT IN ('','-','0','NULL','UNKNOWN','N/A','НЕ ВИЗНАЧЕНО','.')"
    fields = ",".join(
        f"case when min({k})=max({k}) then min({k}) end as {k},min({k})<>max({k}) as conflict_{k}"
        for k in FIELDS
    )
    db.execute(f"""create temp table vehicles as with obs as (
    select token,segment,case when yr<2025 then 0 when yr=2025 and reg_month<=6 then 1
    when yr=2025 then 2 when reg_month=1 then 3 else 4 end as period,
    case when body {text} then body end body,case when fuel {text} then fuel end fuel,
    case when cc between 1 and 20000 then cc end cc,
    case when manufacture_year between 1886 and yr then manufacture_year end manufacture_year
    from events where yr between 2021 and 2025 or (yr=2026 and reg_month between 1 and 5))
    select token,period,family,p10,make,segment,{fields}
    from cohort join obs using(token,period)
    where not mixed and (period=4 or (period in (0,1,2) and make is not null and model is not null))
    group by all""")
    sizes = dict(
        db.execute("select period,count(*) from vehicles group by period").fetchall()
    )
    if sizes != {0: 4200463, 1: 332205, 2: 393210, 4: 198037}:
        raise ValueError(sizes)
    db.execute(
        f"copy vehicles to '{OUT}/vehicles.parquet' (format parquet,compression zstd)"
    )


def rows(db, sql):
    cur = db.execute(sql)
    names = [c[0] for c in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def guarded_cc(fuel, cc):
    return None if fuel == "ЕЛЕКТРО" else cc


def evaluate(db):
    db.create_function(
        "guarded_cc",
        guarded_cc,
        ["VARCHAR", "BIGINT"],
        "BIGINT",
        null_handling="special",
    )
    db.execute(f"""create temp table power as with s as (
    select token,case when kw between 1 and 1500 then kw end x,
    kw is not null and not (kw between 1 and 1500) bad,
    coalesce(raw_kw,'')<>'' and kw is null invalid from '{OUT}/power.parquet')
    select token,case when min(x)=max(x) then min(x) end kw,min(x)<>max(x) conflict_kw,
    bool_or(bad) bad_kw,bool_or(invalid) invalid_kw from s group by token""")
    cols = ",".join(f"p.{k} as pred_{k}" for k in FIELDS)
    db.execute(
        f"""create temp table test as select v.*,kw,conflict_kw,bad_kw,invalid_kw,{cols}
      from vehicles v join power using(token) join '{OUT}/pred.parquet' p using(family,p10)
      where period=4"""
    )
    if db.execute("select count(*),count(distinct token) from test").fetchall() != [
        (198037, 198037)
    ]:
        raise ValueError("Power or prediction join changed cohort")
    stats = ",".join(
        f"count({k}) known_{k},countif(conflict_{k}) conflict_{k}" for k in FIELDS
    )
    report = dict(
        periods=rows(
            db,
            f"select period,count(*) n,{stats} from vehicles group by period order by period",
        )
    )
    report["predictability"] = {}
    for field in (*FIELDS, "kw"):
        source = "test" if field == "kw" else "vehicles where period=0"
        report["predictability"][field] = rows(
            db,
            f"""with labels as (select family,p10,{field},count(*) n from (select * from {source}) where {field} is not null group by all),
         blocks as (select family,p10,sum(n) n,max(n) hits,count(*) variants from labels group by family,p10)
         select count(*) blocks,sum(n) known,sum(n) filter(where variants>1) ambiguous,sum(hits) modal_hits from blocks""",
        )[0]
    scoring = ",".join(f"""count({k}) known_{k},count(pred_{k}) answered_{k},
       countif(pred_{k} is not null and {k} is not null) evaluable_{k},
       countif(pred_{k}={k}) correct_{k}""" for k in FIELDS)
    scoring += """,count(kw) known_kw,countif(conflict_kw) conflict_kw,countif(bad_kw) bad_kw,
        countif(invalid_kw) invalid_kw,median(kw) median_kw,
        countif(abs(manufacture_year-pred_manufacture_year)<=1) near_year,
        countif(abs(cc-pred_cc)<=50) near_cc,
        countif(fuel='ЕЛЕКТРО' and cc is not null) electric_cc,
        countif(fuel='ЕЛЕКТРО' and pred_cc is not null) electric_pred_cc,
        count(guarded_cc(pred_fuel,pred_cc)) guarded_answers,
        countif(guarded_cc(pred_fuel,pred_cc) is not null and cc is not null) guarded_evaluable,
        countif(guarded_cc(pred_fuel,pred_cc)=cc) guarded_correct,
        countif(fuel='ЕЛЕКТРО' and guarded_cc(pred_fuel,pred_cc) is not null) guarded_electric_cc"""
    report["segments"] = rows(
        db,
        f"""select cohort,count(*) n,{scoring} from (
      select *,unnest(['all',segment,case when fuel='ЕЛЕКТРО' then 'electric' else 'other_or_unknown' end]) cohort from test)
      group by cohort order by cohort""",
    )
    report["makes"] = rows(
        db,
        f"""select make,count(*) n,{scoring} from test group by make having count(*)>=100 order by n desc,make""",
    )
    return report


def run():
    with duckdb.connect(config={"threads": 3, "memory_limit": "6GB"}) as db:
        db.read_parquet(str(OUT / "vehicles.parquet")).create_view("vehicles")
        report = evaluate(db)
        (OUT / "results.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        )
        print(
            report["periods"][0],
            report["segments"][0],
            report["predictability"],
            len(report["makes"]),
        )


if __name__ == "__main__":
    predict()
    with duckdb.connect(config={"threads": 3, "memory_limit": "6GB"}) as db:
        build(db)
    run()
