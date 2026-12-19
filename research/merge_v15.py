"""Reconcile international labels at the exact decoder input granularity."""

import json, sys
from pathlib import Path
import duckdb
import pyarrow.parquet as pq
from .catalog import canonical, clean
from .intake_v04 import review_dir, sha, upload
from .training_v07 import ROOT

OUT = review_dir("v15")
REPORT = Path("research/reports/data")
INPUTS = {
    "v04-receipt": ["wa"],
    "v04-sales": ["sales"],
    "v06-receipt": ["auction", "listings", "spain", "ny"],
    "v14-receipt": ["inspection", "dmv", "usa", "es"],
}
ORIGIN = {
    "ny": "ny_inspection",
    "inspection": "ny_inspection",
    "es": "spain",
    "usa": "auction",
    "copart": "auction",
}
CODES = dict(
    TOYOT="TOYOTA",
    CHEVR="CHEVROLET",
    NISSA="NISSAN",
    SUBAR="SUBARU",
    HYUND="HYUNDAI",
    VOLKS="VOLKSWAGEN",
    CHRYS="CHRYSLER",
    CADIL="CADILLAC",
    MITSU="MITSUBISHI",
    INFIN="INFINITI",
    LINCO="LINCOLN",
    PORSC="PORSCHE",
)
CODES.update({"ME/BE": "MERCEDES-BENZ", "LA/RO": "LAND ROVER"})
MISSING = {"", "-", "UNKNOWN", "NULL", "OTHER", "N/A", "MODEL MISSING", "0"}


def normalize(source, a, b):
    a, b = clean(a), clean(b)
    if source in ("ny", "inspection", "dmv"):
        a = CODES.get(a, a)
    a, b = canonical(a, b)
    return a if a not in MISSING else None, b if b not in MISSING else None


def load(db):
    parts = []
    hashes = {}
    for receipt, keys in INPUTS.items():
        m = json.loads((REPORT / (receipt + ".json")).read_text())["manifest"]
        if m["training"] is not False or m["split"] != "review_only":
            raise ValueError("Unexpected source policy")
        for key in keys:
            path = review_dir(receipt[:3]) / (key + ".parquet")
            hashes[key] = sha(path)
            if hashes[key] != m["files"][key]["sha256"]:
                raise ValueError("Input mismatch")
            vin = "vin_1_10" if key == "wa" else "vin10"
            model = "''" if key == "dmv" else "coalesce(model,'')"
            parts.append(
                f"""SELECT DISTINCT '{key}' AS src,'{ORIGIN.get(key,key)}' AS origin,
                left({vin},8) AS family,right({vin},1) AS p10,make AS a,{model} AS b FROM '{path}'
                WHERE make IS NOT NULL AND regexp_full_match({vin},'[A-HJ-NPR-Z0-9]{{10}}')"""
            )
    db.execute("CREATE TEMP TABLE raw AS " + " UNION ALL ".join(parts))
    db.create_function(
        "norm",
        lambda s, a, b: json.dumps(normalize(s, a, b)),
        ["VARCHAR"] * 3,
        "VARCHAR",
    )
    db.execute(
        """CREATE TEMP TABLE labels AS SELECT *,json_extract_string(label,'$[0]') AS make,
        json_extract_string(label,'$[1]') AS model FROM (SELECT *,norm(src,a,b) AS label
        FROM (SELECT DISTINCT src,a,b FROM raw))"""
    )
    db.execute(
        """CREATE TEMP TABLE evidence AS SELECT * FROM raw JOIN labels USING(src,a,b)
        WHERE make IS NOT NULL"""
    )
    return hashes


def aggregate(db):
    db.execute("""CREATE TEMP TABLE audit AS SELECT family,p10,
        count(distinct (a,b)) FILTER(WHERE model IS NOT NULL) AS raw_pairs,
        count(distinct label) FILTER(WHERE model IS NOT NULL) AS pairs,
        count(distinct make) AS makes,min(make) AS make,min(model) AS model,
        count(distinct origin) FILTER(WHERE model IS NOT NULL) AS votes,
        list(distinct src ORDER BY src) AS sources
        FROM evidence GROUP BY family,p10""")


def run():
    OUT.mkdir(exist_ok=True)
    with duckdb.connect(config={"threads": 4}) as db:
        hashes = load(db)
        aggregate(db)
        manifest = json.loads((ROOT / "split.json").read_text())
        paths = [
            ROOT / (name + ".parquet")
            for name in ("train", "fit", "calibration", "test")
        ]
        for p in paths:
            if sha(p) != manifest["splits"][p.stem]["sha256"]:
                raise ValueError("Unverified exclusion list")
        db.read_parquet(list(map(str, paths))).create_view("ua")
        stats = db.execute(
            """SELECT count(*),countif(raw_pairs>1),countif(pairs>1),countif(makes>1),
            countif(pairs=1 AND makes=1 AND votes>=2),countif(pairs=0)
            FROM audit"""
        ).fetchall()[0]
        quality = dict(
            zip(
                [
                    "keys",
                    "raw_conflicts",
                    "normalized_conflicts",
                    "make_conflicts",
                    "consensus",
                    "no_model",
                ],
                stats,
            )
        )
        db.execute(
            f"""COPY (SELECT family,p10,make,model,sources,votes,false AS training,
            CASE WHEN left(sha256(family),1) IN ('0','1') THEN 'validation' ELSE 'development' END AS bucket
            FROM audit ANTI JOIN (SELECT DISTINCT family FROM ua) USING(family)
            WHERE pairs=1 AND makes=1 AND votes>=2 ORDER BY ALL)
            TO '{OUT}/candidates.parquet' (FORMAT parquet,COMPRESSION zstd)"""
        )
        db.execute(
            f"""COPY (SELECT DISTINCT family,p10,src,a,b,e.make,e.model,false AS training
            FROM evidence e JOIN audit USING(family,p10) WHERE pairs>1 OR makes>1 ORDER BY ALL)
            TO '{OUT}/conflicts.parquet' (FORMAT parquet,COMPRESSION zstd)"""
        )
        quality["buckets"] = db.execute(
            f"""SELECT bucket,count(*),count(distinct family),count(distinct (make,model))
            FROM '{OUT}/candidates.parquet' GROUP BY bucket ORDER BY bucket"""
        ).fetchall()
        bad = db.execute(f"""SELECT count(*) FROM (
            SELECT family FROM '{OUT}/candidates.parquet' GROUP BY family
            HAVING count(distinct bucket)>1 OR bool_or(training OR votes<2)
            UNION ALL SELECT family FROM '{OUT}/candidates.parquet' SEMI JOIN ua USING(family)
            UNION ALL SELECT family FROM '{OUT}/candidates.parquet' SEMI JOIN '{OUT}/conflicts.parquet' USING(family,p10)
            )""").fetchall()[0][0]
        if bad:
            raise ValueError("Review isolation failed")
        quality["isolation_violations"] = bad
    files = {}
    for key in ("candidates", "conflicts"):
        path = OUT / (key + ".parquet")
        table = pq.read_table(path)
        files[key] = dict(sha256=sha(path), rows=len(table), columns=table.column_names)
    m = dict(
        version="1.5",
        training=False,
        redistribution=False,
        split="review_only",
        inputs=hashes,
        files=files,
        quality=quality,
    )
    print(quality, flush=True)
    (OUT / "manifest.json").write_text(json.dumps(m, indent=2))
    if "--upload" in sys.argv:
        (OUT / "receipt.json").write_text(
            json.dumps(dict(storage=upload(m), manifest=m), indent=2)
        )


if __name__ == "__main__":
    run()
