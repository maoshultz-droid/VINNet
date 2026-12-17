"""Build local US rule tables from a pinned public vPIC COPY stream."""

import hashlib
import json
import resource
import sqlite3
import time
import zipfile
from collections import defaultdict, Counter
from pathlib import Path

from .vpic import SHA
from .us_rules import FILE, FIELDS, compile_key

SPEC = {
    "vehiclespecpattern",
    "vehiclespecschema",
    "vehiclespecschema_model",
    "vehiclespecschema_year",
    "vspecschemapattern",
}
TABLES = SPEC | {
    "vinexception",
    "wmi",
    "wmi_vinschema",
    "vinschema",
    "element",
    "pattern",
    "make_model",
    "make",
    "model",
    "wmi_make",
    "transmission",
    "drivetype",
    "fueltype",
    "bodystyle",
    "enginemodel",
    "enginemodelpattern",
}


def rows(stream):
    table = None
    for line in stream:
        if line.startswith(b"COPY vpic."):
            table = line.split()[1].decode().split(".")[1]
        elif line.startswith(b"\\."):
            table = None
        elif table in TABLES:
            yield table, line.decode().rstrip("\r\n").split("\t")


def public(date):
    return date[:4].isdigit() and date[:10] <= "2026-12-15"


def build(report="R14-import.json"):
    start = time.monotonic()
    path = Path("data/raw/v.zip")
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA:
            raise ValueError("Unapproved snapshot")
    FILE.parent.mkdir(exist_ok=True, parents=True)
    tmp = FILE.with_suffix(".tmp")
    db = sqlite3.connect(tmp)
    db.executescript("""
    DROP TABLE IF EXISTS exceptions;
    CREATE TABLE exceptions(digest BLOB PRIMARY KEY) WITHOUT ROWID;
    DROP TABLE IF EXISTS sp; DROP TABLE IF EXISTS sm; DROP TABLE IF EXISTS sy;
    DROP TABLE IF EXISTS ss; DROP TABLE IF EXISTS attrs; DROP TABLE IF EXISTS tags;
    CREATE TABLE sp(pid INTEGER,s INTEGER);
    CREATE TABLE sm(s INTEGER,model INTEGER);
    CREATE TABLE sy(s INTEGER,y INTEGER);
    CREATE TABLE ss(s INTEGER,make INTEGER,vehicle INTEGER);
    CREATE TABLE attrs(pid INTEGER,iskey INTEGER,e INTEGER,val TEXT,stamp TEXT);
    CREATE TABLE tags(w TEXT,make INTEGER,vehicle INTEGER);
    DROP TABLE IF EXISTS rule; DROP TABLE IF EXISTS link; DROP TABLE IF EXISTS maker;
    DROP TABLE IF EXISTS engine;
    CREATE TABLE rule(id INTEGER PRIMARY KEY,s INTEGER,k TEXT,e INTEGER,val TEXT,stamp TEXT);
    CREATE TABLE link(w TEXT,s INTEGER,lo INTEGER,hi INTEGER);
    CREATE TABLE maker(w TEXT,model TEXT,brand TEXT);
    CREATE TABLE engine(name TEXT,e INTEGER,val TEXT,stamp TEXT,id INTEGER);
    """)
    types = {}
    lookup = defaultdict(dict)
    eligible = set()
    links = []
    makes = defaultdict(set)
    model_makes = defaultdict(set)
    counters = Counter()
    elements = {}
    with zipfile.ZipFile(path) as z, z.open(z.namelist()[0]) as f:
        for table, r in rows(f):
            if table == "vinexception":
                if r[2] == "t":
                    db.execute(
                        "INSERT OR IGNORE INTO exceptions VALUES(?)",
                        (hashlib.sha256(r[1].encode()).digest(),),
                    )
            elif table == "element":
                if r[5] != "t" and r[11] != r"\N" and int(r[0]) in FIELDS:
                    elements[r[0]] = r[3].lower() if r[3] != r"\N" else "literal"
            elif table == "wmi":
                if public(r[8]):
                    lookup["wmi"][r[0]] = r[1]
                    types[r[0]] = r[4]
            elif table == "wmi_make":
                makes[r[0]].add(r[1])
            elif table == "make_model":
                model_makes[r[2]].add(r[1])
            elif table == "vinschema":
                if r[5] != "t":
                    eligible.add(r[0])
            elif table == "wmi_vinschema":
                links.append(r[1:5])
            elif table == "vehiclespecpattern":
                if r[2] == "t" or r[3] in elements:
                    db.execute(
                        "INSERT INTO attrs VALUES(?,?,?,?,?)",
                        (
                            r[1],
                            int(r[2] == "t"),
                            r[3],
                            r[4],
                            r[5] if r[6] == r"\N" else r[6],
                        ),
                    )
            elif table == "vehiclespecschema":
                if r[6] != "t":
                    db.execute("INSERT INTO ss VALUES(?,?,?)", (r[0], r[1], r[4]))
            elif table == "vehiclespecschema_model":
                db.execute("INSERT INTO sm VALUES(?,?)", r[1:3])
            elif table == "vehiclespecschema_year":
                db.execute("INSERT INTO sy VALUES(?,?)", r[1:3])
            elif table == "vspecschemapattern":
                db.execute("INSERT INTO sp VALUES(?,?)", r[:2])
            elif table == "pattern":
                if r[3] not in elements:
                    continue
                if compile_key(r[2]) is None:
                    counters["unsupported_patterns"] += 1
                    continue
                db.execute(
                    "INSERT INTO rule VALUES(?,?,?,?,?,?)",
                    (*r[:5], r[5] if r[6] == r"\N" else r[6]),
                )
            elif table == "enginemodelpattern":
                if r[2] in elements and r[1] in lookup["enginemodel"]:
                    db.execute(
                        "INSERT INTO engine VALUES(?,?,?,?,?)",
                        (
                            lookup["enginemodel"][r[1]].strip().upper(),
                            r[2],
                            r[3],
                            r[4] if r[5] == r"\N" else r[5],
                            r[0],
                        ),
                    )
            else:
                lookup[table][r[0]] = r[1]
    for wid, s, lo, hi in links:
        if wid in lookup["wmi"] and s in eligible and lo.isdigit():
            db.execute(
                "INSERT INTO link VALUES(?,?,?,?)",
                (lookup["wmi"][wid], s, lo, hi if hi.isdigit() else 2999),
            )
    for wid, brands in makes.items():
        if wid in lookup["wmi"]:
            for mid in brands:
                db.execute(
                    "INSERT INTO tags VALUES(?,?,?)",
                    (lookup["wmi"][wid], mid, types[wid]),
                )
                if mid in lookup["make"]:
                    db.execute(
                        "INSERT INTO maker VALUES(?,?,?)",
                        (lookup["wmi"][wid], None, lookup["make"][mid]),
                    )
    for model, brands in model_makes.items():
        for mid in brands:
            if mid in lookup["make"] and model in lookup["model"]:
                db.execute(
                    "INSERT INTO maker VALUES(?,?,?)",
                    (None, model, lookup["make"][mid]),
                )
    db.execute("DELETE FROM rule WHERE s NOT IN (SELECT s FROM link)")
    db.execute("DROP TABLE IF EXISTS dictionary")
    db.execute(
        "CREATE TABLE dictionary(e INTEGER,id TEXT,name TEXT,PRIMARY KEY(e,id)) WITHOUT ROWID"
    )
    for e, table in elements.items():
        db.executemany(
            "INSERT INTO dictionary VALUES(?,?,?)",
            [(e, k, v) for k, v in lookup[table].items()],
        )
    db.executescript("""
    CREATE INDEX sp1 ON sp(s); CREATE INDEX sm1 ON sm(model); CREATE INDEX sy1 ON sy(s);
    CREATE INDEX ss1 ON ss(s); CREATE INDEX a1 ON attrs(pid); CREATE INDEX t1 ON tags(w);
    CREATE INDEX ls ON link(w,lo,hi); CREATE INDEX rs ON rule(s);
    CREATE INDEX mm ON maker(model); CREATE INDEX mw ON maker(w);
    CREATE INDEX en ON engine(name);
    """)
    for table in (
        "rule",
        "link",
        "dictionary",
        "engine",
        "maker",
        "attrs",
        "exceptions",
    ):
        counters[table] = db.execute("SELECT count(*) FROM " + table).fetchone()[0]
    db.commit()
    db.execute("VACUUM")
    db.close()
    tmp.replace(FILE)
    counters.update(
        bytes=FILE.stat().st_size,
        seconds=time.monotonic() - start,
        peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    (Path("research/reports") / report).write_text(
        json.dumps(dict(counts=counters, elements=elements), indent=2) + "\n"
    )
    print(counters, elements)


if __name__ == "__main__":
    build()
