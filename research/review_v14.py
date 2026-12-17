"""Private aggregate QA and candidate links. Never used by the UA decoder."""

import json, sys
from pathlib import Path
import duckdb
from .intake_v14 import OUT, sha, upload
from .ranker_v07 import ROOT

REPORT = Path("research/reports/data")


def manifest():
    m = dict(
        version="1.4",
        split="review_only",
        training=False,
        redistribution=False,
        sources={},
        files={},
    )
    for k in ("dmv", "inspection", "usa", "copart", "iaai", "es"):
        data = json.loads((OUT / (k + ".json")).read_text())
        m["sources"][k] = data["source"]
        m["files"][k] = data["file"]
    return m


def verify(path, digest):
    if sha(path) != digest:
        raise ValueError("Snapshot mismatch")


def audit(m):
    result = {}
    with duckdb.connect(config={"threads": 4}) as db:
        train = ROOT / "train.parquet"
        verify(
            train,
            json.loads((ROOT / "split.json").read_text())["splits"]["train"]["sha256"],
        )
        queries = [f"SELECT family FROM '{train}'"]
        for version, receipt, keys in [
            ("v4", "v04-receipt", ["wa"]),
            ("v4", "v04-sales", ["sales"]),
            ("v6", "v06-receipt", ["auction", "listings", "ny", "spain"]),
            ("v13", "v13-receipt", ["us"]),
        ]:
            files = json.loads((REPORT / (receipt + ".json")).read_text())["manifest"][
                "files"
            ]
            for key in keys:
                path = OUT.parent / version / (key + ".parquet")
                verify(path, files[key]["sha256"])
                if key == "us":
                    db.read_parquet(str(path)).create_view("epa")
                    continue
                prefix = "vin_1_10" if key == "wa" else "vin10"
                queries.append(f"SELECT left({prefix},8) FROM '{path}'")
                if key == "sales":
                    db.read_parquet(str(path)).create_view("sales")
        db.execute("CREATE TEMP TABLE prior AS " + " UNION ".join(queries))
        if db.execute("select count(*) from prior").fetchall()[0][0] != 66178:
            raise ValueError("Unexpected baseline")
        inputs = []
        for k, entry in m["files"].items():
            path = OUT / (k + ".parquet")
            verify(path, entry["sha256"])
            db.read_parquet(str(path)).create_view(k)
            if (
                db.execute(f"SELECT sum(occurrences) FROM {k}").fetchall()[0][0]
                != m["sources"][k]["accepted"]
            ):
                raise ValueError("Counts disagree")
            if "vin10" in entry["columns"]:
                inputs.append(
                    f"SELECT '{k}' AS origin,vin10,left(vin10,8) AS family FROM {k}"
                )
        db.execute("CREATE TEMP TABLE fresh AS " + " UNION ALL ".join(inputs))
        result["prefixes"] = db.execute(
            """SELECT origin,count(distinct vin10),count(distinct family),
            count(distinct family) FILTER(WHERE family NOT IN (SELECT family FROM prior))
            FROM fresh GROUP BY GROUPING SETS ((origin),()) ORDER BY origin"""
        ).fetchall()
        db.execute(
            """CREATE TEMP TABLE grades AS SELECT make,model,year,grade FROM copart
            UNION SELECT make,model,year,grade FROM iaai UNION SELECT upper(make),upper(model),year,upper(trim) FROM sales"""
        )
        db.execute("""CREATE TEMP TABLE catalog AS SELECT make,model,year,
            list(distinct grade order by grade) filter(where grade is not null and grade not in ('UNKNOWN','N/A','-','BASE?')) AS grades
            FROM grades GROUP BY ALL""")
        db.execute(f"""COPY (SELECT c.*, e.configs FROM catalog c LEFT JOIN (
            SELECT upper(make) AS make,upper(model) AS model,model_year AS year,
            list(distinct (engine,transmission,litres) order by (engine,transmission,litres)) AS configs
            FROM epa GROUP BY ALL) e USING(make,model,year)
            ORDER BY ALL) TO '{OUT}/links.parquet' (FORMAT parquet,COMPRESSION zstd)""")
        result["links"] = db.execute(
            f"""SELECT count(*),countif(len(grades)=1),countif(len(grades)>1),
            countif(len(configs)>0),countif(len(configs)=1) FROM '{OUT}/links.parquet'"""
        ).fetchall()[0]
        db.execute(f"""COPY (WITH evidence AS (
          SELECT vin10,upper(make) AS make,upper(model) AS model,year FROM sales
          UNION SELECT vin10,make,model,year FROM usa
          UNION SELECT vin10,make,model,year FROM inspection),
          unique_keys AS (SELECT vin10,min(make) AS make,min(model) AS model,min(year) AS year
          FROM evidence GROUP BY vin10 HAVING count(distinct (make,model,year))=1)
          SELECT * FROM unique_keys JOIN '{OUT}/links.parquet' USING(make,model,year)
          WHERE grades IS NOT NULL OR configs IS NOT NULL ORDER BY ALL)
          TO '{OUT}/prefix_links.parquet' (FORMAT parquet,COMPRESSION zstd)""")
        result["candidate_prefixes"] = db.execute(
            f"""SELECT count(*),countif(len(grades)=1),
            countif(len(configs)=1) FROM '{OUT}/prefix_links.parquet'"""
        ).fetchall()[0]
    return result


def candidates(vin):
    """Review alternatives only. A singleton is not a verified specification."""
    from .api_v11 import prefix_of

    with duckdb.connect() as db:
        rows = db.execute(
            """SELECT make,model,year,grades,configs FROM read_parquet(?)
            WHERE vin10=?""",
            [str(OUT / "prefix_links.parquet"), prefix_of(vin)],
        ).fetchall()
    if not rows:
        return None
    return dict(
        zip(("make", "model", "year", "grades", "epa_options"), rows[0]), verified=False
    )


if __name__ == "__main__":
    m = manifest()
    stats = audit(m)
    print(stats, flush=True)
    (OUT / "quality.json").write_text(json.dumps(stats, indent=2))
    if "--upload" in sys.argv:
        receipt = dict(storage=upload(m), manifest=m)
        (OUT / "receipt.json").write_text(json.dumps(receipt, indent=2))
