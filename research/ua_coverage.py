"""Aggregate overlap of R10 training families with vPIC WMI and catalog labels."""
import json
import sqlite3
from pathlib import Path

import duckdb
import pyarrow as pa

from .catalog import pair
from .catalog_storage import verify
from .ua_refresh import ROOT, inputs
from .vpic import DB, build

PRIORITY = ["LADA", "ВАЗ", "ГАЗ", "УАЗ", "BYD", "CHERY", "GEELY", "HAVAL", "CHANGAN", "ZEEKR",
            "BAIC", "GREAT WALL", "JAC", "FAW", "JETOUR", "DONGFENG", "DONG FENG"]


def labels(db, country):
    receipt = json.loads(Path(f"research/reports/data/{country}.json").read_text())
    m = receipt["manifest"]
    base = Path("data/processed/catalogs") / receipt["revision"]
    verify(m, lambda name: base / name)
    paths = [str(base / m["prefix"] / f["name"]) for f in m["files"]]
    db.read_parquet(paths).create_view(country)
    fields = "merk, handelsbenaming" if country == "nl" else "make, model"
    rows = db.execute(f"SELECT DISTINCT {fields} FROM {country}").fetchall()
    return {pair(a,b) for a,b in rows if a and b and b != "MODEL MISSING"}


def register_training(db):
    paths = [str(ROOT / (e["sha256"] + ".parquet")) for e in inputs() if e["year"] < 2025]
    db.read_parquet(paths).create_view("events")
    db.execute("""CREATE TEMP TABLE usable AS WITH labels AS (
        SELECT token, family, segment,
          CASE WHEN make NOT IN ('','-','0','NULL','UNKNOWN','N/A','НЕ ВИЗНАЧЕНО') THEN make END AS a,
          CASE WHEN model NOT IN ('','-','0','NULL','UNKNOWN','N/A','НЕ ВИЗНАЧЕНО') THEN model END AS b
        FROM events WHERE yr<2025)
        SELECT min(family) AS family,min(a) AS make,min(b) AS model
        FROM labels GROUP BY token HAVING min(a)=max(a) AND min(b)=max(b)
        AND min(segment)=max(segment)""")


def main():
    build()
    with sqlite3.connect(DB) as conn:
        codes = pa.table({"code": [r[0] for r in conn.execute(
            "SELECT DISTINCT code FROM wmi WHERE length(code)=3")]})
    with duckdb.connect(config={"threads": 4, "memory_limit": "12GB"}) as db:
        db.register("codes", codes)
        register_training(db)
        stats = {}
        for name, table in [("all", "usable"), ("vpic_three_character_match",
                            "(SELECT * FROM usable JOIN codes ON left(family,3)=code)")]:
            n, wmi, fam = db.execute(f"""SELECT count(*),count(distinct left(family,3)),
                count(distinct family) FROM {table}""").fetchall()[0]
            stats[name] = dict(vehicles=n, wmi=wmi, families=fam)
        ua, uk, nl = (labels(db,k) for k in ("ua","uk","nl"))
        stats["catalog_pair_overlap"] = dict(ua_uk=len(ua & uk), ua_nl=len(ua & nl),
                                            all_three=len(ua & uk & nl))
        stats["make_labels"] = {}
        for make in PRIORITY:
            n, fam, models = db.execute("""SELECT count(*),count(distinct family),
                count(distinct model) FROM usable WHERE make=?""", [make]).fetchall()[0]
            represented = db.execute("SELECT sum(cast(vehicles AS BIGINT)) FROM ua WHERE make=?", [make]).fetchall()[0][0]
            stats["make_labels"][make] = dict(vehicles=n, families=fam, models=models,
                                              grouped_vehicles=represented or 0)
    print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
