"""Unified evidence index, isolated from supervised fitting."""
import json
from pathlib import Path

import duckdb

from .catalog import canonical
from .catalog_storage import sha
from .intake_v04 import review_dir
from .training_v07 import ROOT

REPORTS = Path("research/reports/data")


def sources():
    for name in ("v04-receipt","v04-sales","v05-receipt","v06-receipt"):
        receipt=json.loads((REPORTS/(name+".json")).read_text())
        for k,entry in receipt["manifest"]["files"].items():
            yield k,review_dir(name[:3])/(k+".parquet"),entry["sha256"]
    for k in ("uk","nl","ua"):
        receipt=json.loads((REPORTS/(k+".json")).read_text())
        m=receipt["manifest"]
        entry,=m["files"]
        yield "catalog_"+k,Path("data/processed/catalogs")/receipt["revision"]/m["prefix"]/entry["name"],entry["sha256"]


def build():
    ROOT.mkdir(parents=True,exist_ok=True)
    report={"inputs":{}, "excluded":{"ru":"unreliable model mapping","kz":"aggregate marginals only"}}
    with duckdb.connect(config={"threads":4}) as db:
        def normalize(make,model):
            return json.dumps(canonical(make,model),ensure_ascii=False)
        db.create_function("normalize_pair",normalize,["VARCHAR","VARCHAR"],"VARCHAR")
        queries=[]
        for k,path,digest in sources():
            if sha(path)!=digest:
                raise ValueError(f"Source mismatch {k}")
            report["inputs"][k]=digest
            if k in report["excluded"]:
                continue
            make,model={"kr":("manufacturer","model"),"nl":("merk","handelsbenaming"),
                        "catalog_nl":("merk","handelsbenaming")}.get(k,("make","model"))
            prefix="vin_1_10" if k=="wa" else "vin10" if k in ("sales","auction","ny","listings","spain") else "NULL"
            queries.append(f"""SELECT '{k}' AS source, {prefix} AS vin10,{make} AS raw_make,
                {model} AS raw_model, count(*) AS source_rows FROM '{path}'
                WHERE trim({make})<>'' AND trim({model})<>'' AND {model}<>'MODEL MISSING'
                GROUP BY ALL""")
        db.execute("CREATE TEMP TABLE evidence AS "+" UNION ALL ".join(queries))
        db.execute("""CREATE TEMP TABLE labels AS SELECT *, normalize_pair(raw_make,raw_model) AS label
            FROM (SELECT DISTINCT raw_make,raw_model FROM evidence)""")
        target=ROOT/"review_only.parquet"
        db.execute(f"""COPY (SELECT source,vin10,label,sum(source_rows)::BIGINT AS source_rows
            FROM evidence JOIN labels USING(raw_make,raw_model) GROUP BY ALL ORDER BY ALL)
            TO '{target}' (FORMAT parquet, COMPRESSION zstd)""")
        report["raw_pairs"],report["canonical_pairs"]=db.execute(
            "SELECT count(*),count(distinct label) FROM labels").fetchall()[0]
        report["prefixes"],report["multi_pair_prefixes"]=db.execute(f"""SELECT count(*),countif(n>1)
            FROM (SELECT vin10,count(distinct label) n FROM '{target}' WHERE vin10 IS NOT NULL GROUP BY vin10)""").fetchall()[0]
        report["groups"]=db.execute(f"SELECT count(*) FROM '{target}'").fetchall()[0][0]
        report["sha256"]=sha(target)
    (ROOT/"merge.json").write_text(json.dumps(report,indent=2))


if __name__=="__main__":
    build()
