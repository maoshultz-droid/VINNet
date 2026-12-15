"""Private HF catalog snapshots. Only allow reviewed, pinned non-VIN inputs."""
import argparse
import csv
import hashlib
import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import requests
from huggingface_hub import CommitOperationAdd, HfApi, hf_hub_download
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .source_registry_v03 import validate

ROOT = Path(__file__).parent
CONFIG = json.loads((ROOT / "storage_config.json").read_text())
SOURCES = {s["source_id"]: s for s in validate(json.loads((ROOT / "source_registry_v03.json").read_text()))}
INPUTS = {
    "ua": ("ua_mvs_groups", "utf8", "models",
           "МВС України, Відомості про транспортні засоби та їх власників. CC BY. "
           "VINNet derived technical groups from 2021–2024. At least 20 distinct vehicles per group. "
           "Source https://data.gov.ua/dataset/0ffd8b75-0628-48cc-952a-9302f9799ec0"),
    "uk": ("uk_dft_vehicle_stats", "cp1252", "models",
           "Contains public sector information licensed under the Open Government Licence v3.0. DfT/DVLA df_VEH0270."),
    "nl": ("nl_rdw_vehicle", "utf8", "homologations", "RDW m9d7-ebf2 PUBLIC_DOMAIN. Nonrandom projection."),
}


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(url, target, expected):
    if target.exists() and sha(target) == expected:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".part")
    offset = part.stat().st_size if part.exists() else 0
    if offset and sha(part) == expected:
        part.replace(target)
        return
    with requests.Session() as session:
        retry = Retry(total=3, backoff_factor=1, status_forcelist=[429, 502, 503, 504])
        session.mount("https://", HTTPAdapter(max_retries=retry))
        headers = {"Accept-Encoding": "identity"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        with session.get(url, headers=headers, stream=True, timeout=60) as r:
            if r.status_code == 416:
                part.unlink(missing_ok=True)
                raise ValueError("Invalid partial length, retry from zero")
            r.raise_for_status()
            if r.status_code == 206 and not r.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                raise ValueError("Wrong range")
            with part.open("ab" if r.status_code == 206 else "wb") as f:
                for chunk in r.iter_content(262144):
                    f.write(chunk)
    if sha(part) != expected:
        part.unlink()
        raise ValueError("Source drift or incomplete transfer. Review new revision.")
    part.replace(target)


def approved(s):
    return (s["source_id"], s.get("sha256")) in CONFIG["catalog_pins"].items() and (
        s["has_individual_full_vin"] is False and s.get("rights_evidence_url")
        and all(s["rights"][k] == "permitted" for k in ("research", "redistribution")))


def shard(table, directory, limit=128 << 20):
    path = directory / "part-00000.parquet"
    pq.write_table(table.slice(0, min(len(table), 50000)), path, compression="zstd")
    step = max(1, int(min(len(table), 50000) * limit * .75 / path.stat().st_size))
    start = 0
    files = []
    while start < len(table):
        path = directory / f"part-{len(files):05}.parquet"
        block = table.slice(start, step)
        pq.write_table(block, path, compression="zstd")
        if path.stat().st_size > limit:
            if step == 1:
                raise ValueError("Oversized row")
            step = max(1, step // 2)
            continue
        files.append(dict(name=path.name, bytes=path.stat().st_size,
                          sha256=sha(path), rows=len(block)))
        start += len(block)
    return files


def build(key, directory):
    sid, encoding, category, license_text = INPUTS[key]
    s = SOURCES[sid]
    if not approved(s):
        raise ValueError("Unreviewed catalog")
    path = Path("data/raw") / (key + ".csv")
    if key == "ua":
        if not path.exists() or sha(path) != s["sha256"]:
            raise ValueError("Rebuild reviewed aggregate with python -m research.ua_refresh")
    else:
        fetch(s["sample_url"], path, s["sha256"])
    with path.open(encoding=encoding, newline="") as f:
        reader = csv.reader(f, strict=True)
        fields = next(reader)
        if fields != s["schema_fields"]:
            raise ValueError("Schema drift")
        raw = list(reader)
    if not raw or any(len(r) != len(fields) for r in raw):
        raise ValueError("Invalid rows")
    rows = sorted(set(map(tuple, raw)))
    table = pa.table({field: pa.array([v or None for v in values], type=pa.string())
                      for field, values in zip(fields, zip(*rows))})
    make, model = ("Make", "Model") if key == "uk" else ("merk", "handelsbenaming")
    if key == "ua":
        make, model = "make", "model"
        if any(int(row[-1]) < 20 for row in rows):
            raise ValueError("Small cell")
    db = duckdb.connect()
    db.register("catalog", table)
    makes, pairs = db.execute(f'SELECT count(distinct {make}), count(distinct ({make},{model})) FROM catalog').fetchone()
    variant = "Fuel,EngineSizeDesc" if key == "uk" else "variant,uitvoering,cilinderinhoud"
    if key == "ua":
        variant = "body,fuel,cc"
    ambiguous = db.execute(f"""SELECT count(*) FROM (SELECT {make},{model} FROM catalog
        GROUP BY ALL HAVING count(distinct ({variant}))>1)""").fetchone()[0]
    db.close()
    files = shard(table, directory)
    snapshot = f'{sid}-v1-{s["sha256"][:16]}'
    extra = {}
    if key == "ua":
        from .ua_refresh import inputs
        extra["inputs"] = {e["id"]: e["sha256"] for e in inputs() if e["year"] < 2025}
        extra["field_sources"] = dict(segment="KIND,TOTAL_WEIGHT", make="BRAND", model="MODEL",
                                      body="BODY", fuel="FUEL", cc="CAPACITY", manufacture_year="MAKE_YEAR",
                                      vehicles="count distinct screened vehicles with consensus make/model/segment")
    return dict(schema_version=1, snapshot_id=snapshot, source_id=sid, source_revision=s["sha256"],
                url=s.get("sample_url", s["url"]), license_url=s["rights_evidence_url"], attribution=license_text,
                rights_review=s["rights"], split="catalog_only", identifier_type=s["identifier_type"],
                destination=CONFIG["repo_id"], prefix=f"catalogs/{category}/{snapshot}",
                created_utc=datetime.now(timezone.utc).isoformat(),
                builder_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                registration_market=s["jurisdiction"], production_country=None, intended_market=None,
                evidence="catalog_compatible", confidence="direct transcription only",
                field_sources=extra.pop("field_sources", {f: f for f in fields}), **extra, columns=fields, type="string",
                year_semantics="first registration counts" if key == "uk" else ("year of manufacture" if key == "ua" else None),
                input_bytes=path.stat().st_size, input_rows=len(raw), row_count=len(rows),
                distinct_make_labels=makes, distinct_make_model_pairs=pairs, ambiguous_pairs=ambiguous,
                nonempty={f: len(rows)-table[f].null_count for f in fields}, files=files)


def verify(m, get):
    if not m["files"] or sum(f["rows"] for f in m["files"]) != m["row_count"]:
        raise ValueError("Manifest count mismatch")
    for i, f in enumerate(m["files"]):
        if f["name"] != f"part-{i:05}.parquet":
            raise ValueError("Invalid shard name")
        path = Path(get(m["prefix"] + "/" + f["name"]))
        if sha(path) != f["sha256"] or path.stat().st_size != f["bytes"]:
            raise ValueError("Corrupt shard")
        t = pq.read_table(path)
        if len(t) != f["rows"] or t.column_names != m["columns"] or any(c.type != pa.string() for c in t.columns):
            raise ValueError("Schema or count mismatch")


def sync(key, upload=False, revision=None):
    sid = INPUTS[key][0]
    repo = CONFIG["repo_id"]
    token = os.environ["HF_TOKEN"]
    api = HfApi(token=token)
    info = api.dataset_info(repo)
    if info.private is not True or repo != "Mao2/VINNet-Datasets":
        raise ValueError("Private destination required")
    snap = f'{sid}-v1-{SOURCES[sid]["sha256"][:16]}'
    manifest = f"manifests/{snap}.json"
    revision = revision or info.sha
    if upload and manifest not in {x.rfilename for x in info.siblings}:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            m = build(key, directory)
            ops = [CommitOperationAdd(m["prefix"] + "/" + f["name"], directory / f["name"])
                   for f in m["files"]]
            ops.append(CommitOperationAdd(f"licenses/{snap}.md",
                       (m["attribution"] + "\n" + m["license_url"] + "\n" + m["url"]).encode()))
            ops.append(CommitOperationAdd(manifest, json.dumps(m, indent=2).encode()))
            revision = api.create_commit(repo, repo_type="dataset", operations=ops,
                                         parent_commit=info.sha, commit_message=snap).oid

    def get(name):
        return hf_hub_download(repo, name, repo_type="dataset", token=token, revision=revision,
                               local_dir=f"data/processed/catalogs/{revision}")

    m = json.loads(Path(get(manifest)).read_text())
    if m["snapshot_id"] != snap or m["source_revision"] != SOURCES[sid]["sha256"]:
        raise ValueError("Wrong source revision")
    verify(m, get)
    print(json.dumps(dict(revision=revision, manifest=m), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", choices=INPUTS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--upload", action="store_true")
    mode.add_argument("--revision")
    sync(**vars(parser.parse_args()))
