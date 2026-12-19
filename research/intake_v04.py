"""Build isolated private review tables. No training or release integration."""
import csv
import hashlib
import json
import os
import re
import tempfile
from collections import Counter
from pathlib import Path

import openpyxl
import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import HfApi, CommitOperationAdd, hf_hub_download

from .catalog_storage import CONFIG, fetch, sha
from .regional_v04 import FIELDS, ROOT

BASE = ROOT.parent
PINS = {
    "wa.csv": ("https://data.wa.gov/resource/f6w7-q2d2.csv?$select=vin_1_10,make,model,model_year,ev_type,electric_range&$limit=500000",
               "092bcbdc94220e2a722307010a8e2587f2bba0de5ce8fb45f5ad13947b603c54"),
    "nl.csv": ("https://opendata.rdw.nl/resource/m9d7-ebf2.csv?$select=merk,handelsbenaming,typegoedkeuringsnummer,variant,uitvoering,cilinderinhoud&$limit=100000",
               "cdd30900e5b5b3ef196d3e9061b3ff04794f1e3376f6e517fa658fa523781f9d"),
    "kz.xlsx": ("https://stat.gov.kz/api/iblock/element/355056/file/ru/",
                "318b8037aad23689f5af6960efcafd43aa4d0ddfee879e521f53167a80717815"),
}
WA = "vin_1_10 make model model_year ev_type electric_range".split()
NL = "merk handelsbenaming typegoedkeuringsnummer variant uitvoering cilinderinhoud".split()


def grouped(columns, counts):
    if not counts or any(len(row) != len(columns) or n < 1 for row,n in counts.items()):
        raise ValueError("Unexpected projection")
    rows = sorted(counts)
    return pa.table({**{name: pa.array([row[i] or None for row in rows], type=pa.string())
                        for i,name in enumerate(columns)}, "occurrences": [counts[row] for row in rows]})


def read_csv(path, fields):
    with path.open(encoding="utf8", newline="") as f:
        reader = csv.reader(f, strict=True)
        if next(reader) != fields:
            raise ValueError("Schema drift")
        counts = Counter(tuple(row) for row in reader)
    if fields == WA and any(not re.fullmatch("[A-HJ-NPR-Z0-9]{10}", r[0]) for r in counts):
        raise ValueError("Unexpected prefix")
    return grouped(fields, counts)


def kz(path):
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    rows = []
    for sheet, dimension in zip(["1", "1.1", "1.2", "1.3"], ["class", "displacement", "fuel", "age"]):
        data = list(book[sheet].iter_rows(max_row=28, values_only=True))
        if data[5][0] != "Республика Казахстан":
            raise ValueError("Region drift")
        band = None
        for j in range(2 if sheet == "1" else 1, len(data[4])):
            if sheet == "1":
                category = data[4][j] or data[3][j]
            else:
                category = data[4][j]
                band = data[3][j] or band
            if not category:
                continue
            for r in data[5:28]:
                rows.append(dict(region=r[0], dimension=dimension, band=band, category=category,
                                 source_value=str(r[j]) if r[j] is not None else None))
    book.close()
    return pa.Table.from_pylist(rows)


def russian():
    counts, sources = Counter(), []
    for link in json.loads((BASE / "links.json").read_text()):
        p = ROOT / (Path(link).name.split(".")[0] + ".json")
        result = json.loads(p.read_text())
        if result["url"] != "https://dtp-stat.ru" + link:
            raise ValueError("Regional source mismatch")
        for *row, n in result.pop("groups"):
            counts[tuple(row)] += n
        sources.append(result)
    return grouped(FIELDS, counts), sources


def build():
    for name,(url,digest) in PINS.items():
        fetch(url, BASE / name, digest)
    ru, sources = russian()
    tables = dict(ru=ru, wa=read_csv(BASE/"wa.csv", WA), nl=read_csv(BASE/"nl.csv", NL),
                  kz=kz(BASE/"kz.xlsx"))
    manifest = dict(version="0.4", split="review_only", training=False, redistribution=False,
                    warnings={"ru":"Model field unreliable. Exclude from joins and learning.",
                              "wa":"VIN10 only. Range zero may be unknown. Washington DOL, ODbL 1.0.",
                              "nl":"Unordered projection. No registration identifiers.",
                              "kz":"Separate marginal distributions. Do not sum across dimensions or geography."},
                    sources=PINS, regional_inputs=sources, files={})
    for key,t in tables.items():
        p = BASE / (key+".parquet")
        pq.write_table(t, p, compression="zstd")
        manifest["files"][key] = dict(rows=len(t), columns=t.column_names, bytes=p.stat().st_size,
            sha256=sha(p), nonempty={k: len(t)-t[k].null_count for k in t.column_names})
    return manifest


REVIEW_KEYS = {
    "v15": {"candidates","conflicts"},
    "v14": {"copart","iaai","dmv","inspection","usa","es"},
    "v13": {"us","de","nl","jp"},
    "v04": {"ru","wa","nl","kz","sales"},
    "v05": {"cn","kr","jp","ca"},
    "v06": {"auction","listings","ny","spain","au","ar","ae"},
}


def review_dir(version):
    if version not in REVIEW_KEYS:
        raise ValueError("Unknown snapshot")
    return BASE if version=="v04" else BASE.parent / ("v"+str(int(version[1:])))


def upload(m):
    version = {"1.5":"v15", "1.4":"v14", "1.3":"v13", "0.4": "v04", "0.5": "v05", "0.6": "v06"}[m["version"]]
    base = review_dir(version)
    if m.get("split") != "review_only" or m.get("training") is not False or m.get("redistribution") is not False:
        raise ValueError("Review-only snapshots required")
    if not m["files"] or not set(m["files"]) <= REVIEW_KEYS[version]:
        raise ValueError("Unexpected review files")
    repo = CONFIG["repo_id"]
    api = HfApi(token=os.environ["HF_TOKEN"])
    info = api.dataset_info(repo)
    if repo != "Mao2/VINNet-Datasets" or info.private is not True:
        raise ValueError("Expected private destination")
    data = json.dumps(m, sort_keys=True, ensure_ascii=False, indent=2).encode()
    prefix = f"quarantine/{version}/" + hashlib.sha256(data).hexdigest()[:20] + "/"
    path = prefix + "manifest.json"
    revision = info.sha
    if path not in {s.rfilename for s in info.siblings}:
        ops = [CommitOperationAdd(path,data)]
        for key,entry in m["files"].items():
            local = base / (key+".parquet")
            if sha(local) != entry["sha256"]:
                raise ValueError("Changed shard")
            ops.append(CommitOperationAdd(prefix+local.name, local))
        revision = api.create_commit(repo, repo_type="dataset", operations=ops,
            commit_message=f"Isolated {version} technical projections pending review", parent_commit=info.sha).oid
    with tempfile.TemporaryDirectory() as tmp:
        def get(name):
            return Path(hf_hub_download(repo, prefix+name, repo_type="dataset", revision=revision,
                                     token=os.environ["HF_TOKEN"], local_dir=tmp))
        if get("manifest.json").read_bytes() != data:
            raise ValueError("Manifest mismatch")
        for key,entry in m["files"].items():
            path = get(key+".parquet")
            t = pq.read_table(path)
            if sha(path) != entry["sha256"] or len(t) != entry["rows"] or t.column_names != entry["columns"]:
                raise ValueError("Verification failed")
    return dict(repo=repo, revision=revision, prefix=prefix, verified=True)


if __name__ == "__main__":
    manifest = build()
    (BASE/"manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest["files"], indent=2))
