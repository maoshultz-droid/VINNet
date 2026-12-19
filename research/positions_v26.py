"""Private 2025 descriptor experiment. No serial suffix as model input."""

from pathlib import Path
import json
from .ua_refresh import (
    inputs,
    requests,
    io,
    zipfile,
    hashlib,
    csv,
    pa,
    duckdb,
    KIND,
    VALID,
)
from .technical_v24 import OUT as DATA, FIELDS

OUT = Path("data/staging/v26")


def prepare():
    OUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    entry = next(e for e in inputs() if e["year"] == 2025)
    r = requests.get(entry["url"], timeout=150)
    r.raise_for_status()
    if hashlib.sha256(r.content).hexdigest() != entry["sha256"]:
        raise ValueError("Archive drift")
    (member,) = entry["members"]
    cols = "VIN D_REG KIND TOTAL_WEIGHT".split()
    with (
        zipfile.ZipFile(io.BytesIO(r.content)) as z,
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
        db.execute(f"""create temp table positions as with raw as (
        select upper(trim(VIN)) v,trim(KIND) kind, try_cast(TOTAL_WEIGHT as double) kg,
        try_strptime(trim(D_REG),['%d.%m.%y','%d.%m.%Y','%Y-%m-%d'])::date AS day from incoming)
        select distinct sha256(v) token,substr(v,9,1) p9,substr(v,11,1) p11 from raw
        where year(day)=2025 and {VALID} and ({KIND}) in ('car','light_proxy')""")
        db.execute(
            f"""create temp table sample as select * from '{DATA}/vehicles.parquet'
        join positions using(token) where period in (1,2)"""
        )
        sizes = db.execute(
            "select period,count(*),count(distinct token) from sample group by period order by period"
        ).fetchall()
        if (
            sizes != [(1, 332205, 332205), (2, 393210, 393210)]
            or db.execute("select count(distinct token) from sample").fetchall()[0][0]
            != 725415
        ):
            raise ValueError(sizes)
        db.execute(
            f"copy (select * exclude(token) from sample) to '{OUT}/sample.parquet' (format parquet)"
        )
        print(sizes)


def compare(db, field, extra):
    if field not in FIELDS or extra not in ("", "p9", "p11", "p9,p11"):
        raise ValueError("Unsupported comparison")
    keys = "family,p10" + ("," + extra if extra else "")
    return db.execute(
        f"""with evidence as (
        select {keys},{field} label_value,count(*) hits from sample where period=1 and {field} is not null group by all),
        rules as (select {keys},arg_max(label_value,hits) candidate from evidence group by all
        having sum(hits)>=5 and max(hits)>=.95*sum(hits))
        select make,count(*),count(candidate),countif(candidate is not null and {field} is not null),
        countif(candidate={field}) from sample left join rules using({keys}) where period=2
        group by grouping sets ((make),()) having count(*)>=5000 order by count(*) desc"""
    ).fetchall()


def audit():
    report = {}
    with duckdb.connect(config={"threads": 3}) as db:
        db.read_parquet(str(OUT / "sample.parquet")).create_view("sample")
        for field in FIELDS:
            report[field] = {}
            for extra in ("", "p9", "p11", "p9,p11"):
                scores = {}
                for make, n, a, e, h in compare(db, field, extra):
                    scores[make or "ALL"] = dict(
                        n=n,
                        answers=a,
                        evaluable=e,
                        correct=h,
                        coverage=a / n,
                        precision=h / e if e else None,
                    )
                report[field][extra or "baseline"] = scores
    (OUT / "positions.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    )


if __name__ == "__main__":
    prepare()
    audit()
