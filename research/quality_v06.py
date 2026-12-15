"""Label and coverage checks for isolated review snapshots."""
import json
from pathlib import Path

import duckdb

from .catalog_storage import sha
from .prefix_v06 import ROOT, SOURCES
from .catalog_v06 import CATALOGS
from .ua_coverage import register_training

REPORTS = Path("research/reports/data")


def manifest():
    result = dict(version="0.6",split="review_only",training=False,redistribution=False,
                  sources={},files={},warnings={
                      "all":"Unverified source labels. No owner data or complete VINs intended. Counts are observations.",
                      "ny":"DMV make codes, nonrandom inspections. No claim of unique registrations.",
                      "spain":"Bounded compressed sample. Field names as supplied. No inferred model year.",
                      "au_ae_ar":"Catalog observations only. No VIN evidence."})
    for key in [*SOURCES,*CATALOGS]:
        report = json.loads((ROOT/(key+".json")).read_text())
        result["files"][key]=report["file"]
        result["sources"][key]=report["source"]
    return result


def stats(db, name):
    def first(sql):
        return db.execute(sql).fetchall()[0]
    n, prefixes, families, wmis, new_train, new_both = first(f"""
        SELECT sum(occurrences),count(distinct vin10),count(distinct family),
            count(distinct left(family,3)),
            count(distinct family) FILTER(WHERE train IS NULL),
            count(distinct family) FILTER(WHERE train IS NULL AND prior IS NULL)
        FROM (SELECT *, left(vin10,8) family FROM {name})
        LEFT JOIN training ON family=train LEFT JOIN previous ON family=prior""")
    conflicts, = first(f"""SELECT count(*) FROM (SELECT vin10 FROM {name}
        WHERE make IS NOT NULL AND model IS NOT NULL GROUP BY vin10
        HAVING count(distinct (make,model))>1)""")
    return dict(accepted=n,vin10=prefixes,families=families,wmi=wmis,
                absent_r10=new_train,absent_both=new_both,multi_label_vin10=conflicts)


def audit(m):
    result={}
    with duckdb.connect(config={"threads":4,"memory_limit":"12GB"}) as db:
        register_training(db)
        db.execute("CREATE TEMP TABLE training AS SELECT DISTINCT family AS train FROM usable")
        for k,ref in [("wa","v04-receipt"),("sales","v04-sales")]:
            local=ROOT.parent/"v4"/(k+".parquet")
            if sha(local)!=json.loads((REPORTS/(ref+".json")).read_text())["manifest"]["files"][k]["sha256"]:
                raise ValueError("Baseline drift")
            db.read_parquet(str(local)).create_view(k)
        db.execute("""CREATE TEMP TABLE previous AS SELECT left(vin10,8) AS prior FROM sales
                      UNION SELECT left(vin_1_10,8) FROM wa""")
        sizes=db.execute("""SELECT (SELECT count(*) FROM training),(SELECT count(*) FROM previous),
            (SELECT count(*) FROM (SELECT train FROM training UNION SELECT prior FROM previous))""").fetchall()[0]
        if sizes!=(42100,11982,48057):
            raise ValueError("Unexpected R10/v0.4 baseline")
        result["baseline_union"]=sizes[-1]
        for k,f in m["files"].items():
            path=ROOT/(k+".parquet")
            if sha(path)!=f["sha256"]:
                raise ValueError("Snapshot drift")
            db.read_parquet(str(path)).create_view(k)
            makes,pairs,n=db.execute(f"""SELECT count(distinct make),count(distinct (make,model)),
                sum(occurrences) FROM {k}""").fetchall()[0]
            if n!=m["sources"][k]["accepted"]:
                raise ValueError("Count mismatch")
            result[k]=dict(make_labels=makes,pairs=pairs,observations=n)
            if k in SOURCES:
                result[k].update(stats(db,k))
        db.execute("CREATE TEMP VIEW combined AS "+" UNION ALL ".join(
            f"SELECT '{k}' AS origin,vin10,make,model,occurrences FROM {k}" for k in SOURCES))
        result["combined"]=stats(db,"combined")
        support=db.execute("""WITH candidates AS (
            SELECT left(vin10,8) AS family, count(distinct origin) AS sources,
                sum(occurrences) AS observations, count(distinct vin10) AS prefixes,
                count(distinct (make,model)) AS pairs
            FROM combined WHERE left(vin10,8) NOT IN (SELECT train FROM training)
            AND left(vin10,8) NOT IN (SELECT prior FROM previous) GROUP BY 1)
            SELECT countif(sources>1),countif(observations=1),countif(observations>=5),
                countif(prefixes>1),countif(pairs=1 AND observations>=5)
            FROM candidates""").fetchall()[0]
        result["new_family_support"]=dict(zip(
            ["multiple_sources","single_observation","at_least_five","multiple_vin10","one_pair_at_least_five"],
            support))
        result["candidate_union"]=sizes[-1]+result["combined"]["absent_both"]
    return result


if __name__=="__main__":
    receipt=REPORTS/"v06-receipt.json"
    print(json.dumps(audit(json.loads(receipt.read_text())["manifest"] if receipt.exists() else manifest()),indent=2))
