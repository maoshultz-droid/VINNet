"""Local catalog from train only. Field evidence separate from OEM references."""

from collections import Counter, defaultdict
import json
import sqlite3
import time
from .catalog import VERSION, canonical, stable, compact, Catalog
from .year_data import ROOT, DATA, connect
from .cohorts import REPORT

FILE = ROOT.parent / "catalog.db"
VW = "https://www.volkswagen-newsroom.com/en/"
GOLF = [
    (1, 1974, 1983, 19467),
    (2, 1983, 1991, 19470),
    (3, 1991, 1997, 19473),
    (4, 1997, 2003, 19476),
    (5, 2003, 2008, 19480),
    (6, 2008, 2012, 19484),
]


def add_reference(db, mid):
    for number, start, end, article in GOLF:
        name = f"Golf {number}"
        source = VW + f"golf-{number}-{start}{end}-{article}"
        gid = stable("generation", mid, name)
        db.execute(
            "INSERT INTO node VALUES(?,?,?,?,?,?,?,?,?)",
            (gid, mid, "generation", name, None, start, end, source, None),
        )

        def add(level, label, lo, hi, spec):
            db.execute(
                "INSERT INTO node VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    stable(level, gid, label),
                    gid,
                    level,
                    label,
                    None,
                    lo,
                    hi,
                    source,
                    json.dumps(spec),
                ),
            )

        if number == 2:
            add("facelift", "August 1989 update", 1989, 1991, dict(month=8))
        if number == 4:
            add(
                "variant",
                "R32 DSG",
                2003,
                2003,
                dict(trim="R32", engine="3.2 VR6", drive="AWD", gearbox="DSG"),
            )
        if number == 5:
            for engine, kw in [("1.9 TDI", 77), ("2.0 TDI", 103)]:
                add(
                    "variant",
                    engine + " DSG 2004",
                    2004,
                    2004,
                    dict(engine=engine, power_kw=kw, gearbox="DSG", speeds=6),
                )


def build():
    start = time.monotonic()
    db = connect()
    db.execute(
        f"""CREATE VIEW facts AS SELECT * FROM '{DATA}' WHERE make IS NOT NULL AND model IS NOT NULL"""
    )
    tmp = FILE.with_suffix(".tmp")
    con = sqlite3.connect(tmp)
    con.executescript(f"""
        PRAGMA user_version={int(VERSION)};
        DROP TABLE IF EXISTS node; DROP TABLE IF EXISTS alias; DROP TABLE IF EXISTS observed;
        CREATE TABLE node(id TEXT PRIMARY KEY,parent TEXT,level TEXT,label TEXT,compact TEXT,
                          start INT,end INT,source TEXT,spec TEXT) WITHOUT ROWID;
        CREATE INDEX links ON node(parent,compact);
        CREATE TABLE alias(brand TEXT,model TEXT,id TEXT,PRIMARY KEY(brand,model)) WITHOUT ROWID;
        CREATE TABLE observed(model_id TEXT,body TEXT,fuel TEXT,cc INT,first_year INT,last_year INT,
                              n INT,source TEXT);
    """)
    mapping = {}
    nodes = {}
    keys = defaultdict(set)
    stats = Counter()
    for (
        brand,
        model,
        n,
    ) in db.sql("""SELECT make,model,count(*) FROM facts WHERE cohort='train'
                                      GROUP BY ALL ORDER BY 1,2""").fetchall():
        b, m = canonical(brand, model)
        bid = stable("make", None, b)
        mid = stable("model", bid, m)
        nodes[bid] = (None, "make", b, None)
        nodes[mid] = (bid, "model", m, compact(m))
        keys[bid, compact(m)].add(mid)
        mapping[brand, model] = mid
        stats["train"] += n
        stats["normalized_rows"] += n * ((b, m) != (brand, model))
    con.executemany(
        "INSERT INTO node VALUES(?,?,?,?,?,NULL,NULL,'UA-MVS train 2021-24',NULL)",
        [(k, *v) for k, v in nodes.items()],
    )
    con.executemany(
        "INSERT INTO alias VALUES(?,?,?)", [(a, b, k) for (a, b), k in mapping.items()]
    )
    stats.update(
        raw_pairs=len(mapping),
        canonical_pairs=len(set(mapping.values())),
        makes=sum(v[1] == "make" for v in nodes.values()),
        compact_collisions=sum(len(v) > 1 for v in keys.values()),
    )
    add_reference(con, mapping["VOLKSWAGEN", "GOLF"])
    observations = db.sql("""SELECT make,model,body,fuel,cc,min(y),max(y),count(*) FROM facts
          WHERE cohort='train' GROUP BY ALL HAVING count(*)>=5 ORDER BY 1,2,3,4,5""").fetchall()
    con.executemany(
        "INSERT INTO observed VALUES(?,?,?,?,?,?,?,'UA-MVS BODY FUEL CAPACITY MAKE_YEAR')",
        [(mapping[b, m], *rest) for b, m, *rest in observations],
    )
    stats.update(
        observation_groups=len(observations),
        observations=sum(r[-1] for r in observations),
    )
    con.commit()
    con.close()
    tmp.replace(FILE)
    catalog = Catalog(FILE)
    for b, m, y, n in db.sql(
        """SELECT make,model,y,count(*) FROM facts WHERE cohort='test' GROUP BY ALL"""
    ).fetchall():
        stats["known_pairs"] += n
        stats["raw_hits"] += n * ((b, m) in mapping)
        match = catalog.resolve(b, m)
        if match:
            stats[match["method"]] += n
        if (b, m) == ("VOLKSWAGEN", "GOLF"):
            stats["golf"] += n
            count = len(catalog.candidates(b, m, y))
            stats[f"golf_candidates_{count}"] += n
    catalog.close()
    stats.update(bytes=FILE.stat().st_size, seconds=time.monotonic() - start)
    (REPORT / "R15.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(stats)


if __name__ == "__main__":
    build()
