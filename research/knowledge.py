"""Local field evidence store for reviewed catalog revisions."""
import json
from pathlib import Path

import duckdb

from .catalog import pair
from .catalog_storage import verify, SOURCES

REPORTS = Path("research/reports/data")
KINDS = ("vehicles manufacturers wmi makes models generations modifications engines "
         "transmissions trims equipment vin_patterns homologations markets").split()


def create(db):
    db.execute(f"CREATE TYPE entity_kind AS ENUM {tuple(KINDS)}")
    db.execute("""CREATE TABLE entities(id VARCHAR PRIMARY KEY, kind entity_kind NOT NULL);
        CREATE TABLE sources(id VARCHAR PRIMARY KEY, revision VARCHAR, url VARCHAR);
        CREATE TABLE observations(
          entity VARCHAR REFERENCES entities(id), source VARCHAR REFERENCES sources(id),
          source_row BIGINT, field VARCHAR, original_field VARCHAR, value VARCHAR,
          evidence VARCHAR CHECK(evidence IN ('observed','vin_rule','catalog_compatible',
                                             'inferred','unknown')),
          confidence VARCHAR, registration_market VARCHAR,
          production_country VARCHAR, intended_market VARCHAR,
          manufacture_year SMALLINT, model_year SMALLINT, registration_year SMALLINT)""")
    for kind in KINDS:
        db.execute(f"CREATE VIEW {kind} AS SELECT id FROM entities WHERE kind='{kind}'")


def build():
    db = duckdb.connect()
    create(db)
    stats = {}
    for key in ("uk", "nl", "ua"):
        receipt = json.loads((REPORTS / f"{key}.json").read_text())
        m = receipt["manifest"]
        sid = m["source_id"]
        if m["split"] != "catalog_only" or SOURCES[sid]["sha256"] != m["source_revision"]:
            raise ValueError("Invalid input")
        base = Path("data/processed/catalogs") / receipt["revision"]
        verify(m, lambda name: base / name)
        db.execute("INSERT INTO sources VALUES (?,?,?)", [sid, m["source_revision"], m["url"]])
        db.read_parquet([str(base / m["prefix"] / f["name"]) for f in m["files"]]).create_view(key)
        make, model = ("Make", "Model") if key == "uk" else ("merk", "handelsbenaming")
        if key == "ua":
            make, model = "make", "model"
        db.execute(f"""CREATE TEMP TABLE rows_{key} AS
            SELECT row_number() OVER () AS idx, *, {make} AS brand, {model} AS label
            FROM {key} WHERE {make} IS NOT NULL AND {model} IS NOT NULL
            AND {model} <> 'MODEL MISSING'""")
        db.create_function("model_" + key, lambda a, b: pair(a, b)[1], ["VARCHAR","VARCHAR"], "VARCHAR")
        db.create_function("make_" + key, lambda a, b: pair(a, b)[0], ["VARCHAR","VARCHAR"], "VARCHAR")
        db.execute(f"""CREATE TEMP TABLE mapped_{key} AS SELECT *,
            model_{key}(brand,label) AS mid, make_{key}(brand,label) AS bid FROM rows_{key};
            INSERT OR IGNORE INTO entities SELECT DISTINCT mid,'models' FROM mapped_{key};
            INSERT OR IGNORE INTO entities SELECT DISTINCT bid,'makes' FROM mapped_{key}""")
        manufacture = "try_cast(manufacture_year AS SMALLINT)" if key == "ua" else "NULL"
        for field in m["columns"]:
            name = "first_registration_count" if field.isdecimal() else {
                "cc": "displacement_cc", "cilinderinhoud": "displacement_cc", "EngineSizeDesc": "engine_band",
                "typegoedkeuringsnummer": "type_approval", "uitvoering": "version",
                make: "make", model: "model"}.get(field, field)
            db.execute(f"""INSERT INTO observations SELECT mid, ?, idx, ?, ?, "{field}",
                'catalog_compatible','source_transcription',?,NULL,NULL,{manufacture},NULL,?
                FROM mapped_{key} WHERE "{field}" IS NOT NULL""",
                [sid, name, m["field_sources"][field], m["registration_market"], int(field) if field.isdecimal() else None])
        stats[key] = db.execute(f"SELECT count(distinct mid) FROM mapped_{key}").fetchone()[0]
    stats["shared_candidate_pairs"] = db.execute("""SELECT count(*) FROM
        (SELECT mid FROM mapped_uk INTERSECT SELECT mid FROM mapped_nl)""").fetchone()[0]
    stats["three_market_candidate_pairs"] = db.execute("""SELECT count(*) FROM
        (SELECT mid FROM mapped_uk INTERSECT SELECT mid FROM mapped_nl
         INTERSECT SELECT mid FROM mapped_ua)""").fetchall()[0][0]
    stats["observations"] = db.execute("SELECT count(*) FROM observations").fetchone()[0]
    db.execute("COPY observations TO 'data/processed/observations.parquet' (FORMAT PARQUET, COMPRESSION ZSTD)")
    db.execute("COPY entities TO 'data/processed/entities.parquet' (FORMAT PARQUET, COMPRESSION ZSTD)")
    db.execute("COPY sources TO 'data/processed/sources.parquet' (FORMAT PARQUET, COMPRESSION ZSTD)")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    build()
