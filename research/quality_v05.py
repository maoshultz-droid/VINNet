"""Compare labels without treating any technical catalog as VIN evidence."""
import json
from pathlib import Path
import unicodedata

import pyarrow.parquet as pq

from .catalog_storage import sha
from .markets_v05 import ROOT

REPORTS = Path("research/reports/data")


def label(a,b):
    if not a or not b:
        return None
    return tuple(" ".join(unicodedata.normalize("NFKC",s).upper().split()) for s in (a,b))


def pairs(t,a,b):
    return {label(x,y) for x,y in zip(t[a].to_pylist(),t[b].to_pylist())} - {None}


def audit():
    previous = set()
    for receipt in ("v04-receipt","v04-sales"):
        files = json.loads((REPORTS/(receipt+".json")).read_text())["manifest"]["files"]
        for key in files.keys() & {"wa","nl","sales"}:
            path = ROOT.parent/"v4"/(key+".parquet")
            if sha(path)!=files[key]["sha256"]:
                raise ValueError("Earlier snapshot drift")
            previous |= pairs(pq.read_table(path),*(("merk","handelsbenaming") if key=="nl" else ("make","model")))
    result = {}
    manifest = json.loads((REPORTS/"v05-receipt.json").read_text())["manifest"]
    for k,entry in manifest["files"].items():
        path = ROOT/(k+".parquet")
        if sha(path)!=entry["sha256"]:
            raise ValueError("Source drift")
        t = pq.read_table(path)
        a,b = {"kr":("manufacturer","model"),"ca":("Make","Model")}.get(k,("make","model"))
        current = pairs(t,a,b)
        stats = dict(rows=len(t),distinct_make_labels=len({x for x in t[a].to_pylist() if x}),
                     explicit_pairs=len(current),matching_v04_pairs=len(current & previous))
        if k=="kr":
            raw = t.to_pylist()
            stats.update(listings=sum(r["count_all"] for r in raw),
                         missing_model=sum(r["count_all"] for r in raw if not r["model"]),
                         six_digit_year=sum(r["count_all"] for r in raw if len(str(r["form_year"]))==6))
        if k=="cn":
            stats.update(brand_ids=len(t["brand_id"].unique()),series_ids=len(t["series_id"].unique()),
                         model_ids=len(t["id"].unique()))
        if k=="jp":
            stats.update(type_codes=len(t["type_code"].unique()),engine_labels=len(t["engine"].unique()),
                         worksheets=len(set(zip(t["source"].to_pylist(),t["sheet"].to_pylist()))))
        if k=="ca":
            years=t["Model year"].to_pylist()
            stats.update(first_year=min(years),last_year=max(years),motor_kw=len(t)-t["Motor (kW)"].null_count)
        result[k]=stats
    return result


if __name__=="__main__":
    print(json.dumps(audit(),indent=2))
