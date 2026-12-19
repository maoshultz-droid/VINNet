"""Private review database. Each row is evidence from one source only."""

import argparse, json
from pathlib import Path
import duckdb
from .catalog_storage import sha
from .positions_v26 import OUT
from .vpic import SHA
from .api_v14 import CATALOG
from .catalog_build import VW

DB = OUT / "technical.duckdb"
REPORT = Path("research/reports/data")
# No VINs, no fuzzy linkage, no inferred cross-market configurations.
SOURCES = {
    "epa": (
        "US",
        "v26/epa",
        "make,model,model_year,engine,transmission,drive,try_cast(litres as double)*1000 cc,try_cast(hp as double) rated_hp,try_cast(cylinders_rotors as int) cylinders_or_rotors,try_cast(gears as int) gears,try_cast(axle_ratio as double) axle_ratio",
    ),
    "mlit23": (
        "JP",
        "v13/jp",
        "make,model,type_code,engine,transmission,try_cast(litres as double)*1000 cc",
    ),
    "mlit20": (
        "JP",
        "v5/jp",
        "make,model,type_code,variant,engine,transmission,try_cast(displacement_l as double)*1000 cc",
    ),
    "kba": (
        "DE",
        "v13/de",
        "make,model,type_code,try_cast(kw as double) power_kw,fuel,awd awd_code,body",
    ),
    "rdw": (
        "NL",
        "v13/nl",
        "make,model,try_cast(cc as double) cc,try_cast(cylinders as int) cylinders,body",
    ),
    "nrcan": (
        "CA",
        "v5/ca",
        """make,model,"Model year" model_year,transmission,coalesce("Fuel type","Fuel type 1") fuel,try_cast("Motor (kW)" as double) motor_kw,try_cast("Engine size (L)" as double)*1000 cc,try_cast(cylinders as int) cylinders""",
    ),
    "encar": (
        "KR",
        "v5/kr",
        "manufacturer as make,model,badge variant,form_year,transmission,fuel_type fuel,displacement_cc cc",
    ),
    "cn_catalog": ("CN", "v5/cn", "make,model,variant,year_raw"),
}


def checked(source):
    version, name = source.split("/")
    path = Path("data/staging") / (source + ".parquet")
    if version != "v26":
        receipt = json.loads(
            (REPORT / f"v{int(version[1:]):02d}-receipt.json").read_text()
        )["manifest"]
        if sha(path) != receipt["files"][name]["sha256"]:
            raise ValueError("Changed input " + source)
    return path


def build():
    paths = {name: checked(src) for name, (_, src, _) in SOURCES.items()}
    paths.update({name: OUT / (name + ".parquet") for name in ["links", "rules"]})
    summary = dict(
        training=False,
        redistribution=False,
        vpic=SHA,
        files={k: sha(p) for k, p in paths.items()},
    )
    tmp = DB.with_suffix(".building")
    with duckdb.connect(str(tmp)) as db:
        selects = [
            f"select '{name}' origin,'{market}' market,{cols} from '{paths[name]}'"
            for name, (market, src, cols) in SOURCES.items()
        ]
        union = " union all by name ".join(selects)
        db.execute(
            """create or replace macro cleaned(x) as case when upper(trim(x)) not in ('','-','N/A','NULL','UNKNOWN') then trim(x) end"""
        )
        db.execute(f"""create or replace table specs as
         select upper(cleaned(make)) make_key,upper(cleaned(model)) model_key,* exclude(cc,engine,transmission),
         cleaned(engine) engine,cleaned(transmission) transmission,
         case when cc>0 and cc<=20000 then round(cc)::integer end cc,
         count(*) input_rows from ({union}) group by all""")
        for name in ("rules", "links"):
            db.execute(
                f"create or replace table {name} as select * from '{paths[name]}'"
            )
        db.execute(
            "create or replace table generations(model varchar, designation varchar, first_year integer,last_year integer,reference_url varchar)"
        )
        db.executemany(
            "insert into generations values (?,?,?,?,?)",
            [
                (m, n, a, b, VW + slug)
                for m, items in CATALOG.items()
                for n, a, b, slug in items
            ],
        )
        db.execute(
            "create or replace table metadata as select ? as manifest",
            [json.dumps(summary)],
        )
        summary["rules"] = dict(
            db.execute("select attribute,count(*) from rules group by all").fetchall()
        )
        summary["intervals"] = db.execute(
            "select count(*) from generations"
        ).fetchall()[0][0]
        summary["sources"] = {}
        cur = db.execute(
            """select origin,market,sum(input_rows) as inputs,count(*) as configurations,
         count(engine) as engine_rows,count(transmission) as transmission_rows,count(drive) drive_rows,
         count(cc) cc_rows,count(power_kw) kw_rows,count(rated_hp) hp_rows,count(motor_kw) motor_rows,
         count(coalesce(cylinders,cylinders_or_rotors)) cylinder_or_rotor_rows,count(gears) gear_rows,
         count(variant) variant_rows,countif(make_key is null or model_key is null) incomplete
         from specs group by all order by origin"""
        )
        headers = [x[0] for x in cur.description]
        for row in cur.fetchall():
            summary["sources"][row[0]] = dict(zip(headers[1:], row[1:]))
        summary["ambiguity"] = db.execute(
            """select count(*),countif(n>1) from (
         select origin,make_key,model_key,model_year,count(*) n from specs
         where make_key is not null and model_key is not null group by all)"""
        ).fetchall()[0]
    tmp.replace(DB)
    (OUT / "catalog.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(
        sum(x["configurations"] for x in summary["sources"].values()),
        summary["intervals"],
        summary["ambiguity"],
    )


def search(db, market, make, model, year=None):
    return db.execute(
        """select * from specs where market=? and make_key=upper(trim(?))
     and model_key=upper(trim(?)) and (? is null or model_year=?)
     order by origin,model_year,engine,transmission,drive,cc""",
        [market.upper(), make, model, year, str(year)],
    ).fetchall()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--find", nargs=3, metavar=("MARKET", "MAKE", "MODEL"))
    parser.add_argument("--year", type=int)
    args = parser.parse_args()
    if args.find:
        with duckdb.connect(str(DB), read_only=True) as db:
            data = search(db, *args.find, args.year)
            print(
                json.dumps(
                    dict(
                        review_only=True,
                        alternatives=[
                            dict(zip([x[0] for x in db.description], r)) for r in data
                        ],
                    ),
                    ensure_ascii=False,
                )
            )
    else:
        build()
