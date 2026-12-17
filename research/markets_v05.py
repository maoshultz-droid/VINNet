"""Pinned technical-only additions for private review."""
import csv
import hashlib
import io
import json
import re
import unicodedata
import zipfile
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import requests
import xlrd

from .catalog_storage import fetch, sha

ROOT = Path("data/staging/v5")
PINS = json.loads(Path(__file__).with_name("pins_v05.json").read_text())
KR = "manufacturer model model_group badge category form_year fuel_type transmission displacement_cc".split()


def korea():
    url, digest = PINS["kr"]
    response = requests.get(url, timeout=90)
    response.raise_for_status()
    if hashlib.sha256(response.content).hexdigest() != digest:
        raise ValueError("Encar revision changed")
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        member, = archive.namelist()
        raw = pq.read_table(io.BytesIO(archive.read(member)), columns=KR)
    return raw.group_by(KR, use_threads=False).aggregate([([], "count_all")]).sort_by(
        [(k, "ascending") for k in KR]), len(response.content)


def china(lines):
    for line in lines:
        match = re.fullmatch(r"INSERT INTO `car_info` VALUES \((.*)\);", line.strip())
        if not match:
            if line.startswith("INSERT"):
                raise ValueError("Unexpected statement")
            continue
        row = next(csv.reader([match[1]], quotechar="'", escapechar="\\", skipinitialspace=True, strict=True))
        if len(row) != 13:
            raise ValueError("Unknown model schema")
        yield dict(zip("id brand_id group_id series_id full_name variant make manufacturer model year_raw".split(),
                       row[:9]+row[-1:]))


def canada(key):
    with (ROOT/key).open(encoding="cp1252" if key=="ca8" else "utf8", newline="") as f:
        for i,row in enumerate(csv.DictReader(f, strict=True),2):
            if None in row or None in row.values() or not row["Model year"].isdigit():
                raise ValueError("Canadian schema drift")
            yield dict(source=key, source_row=i, **{k.strip():v.strip() or None for k,v in row.items()})


def cell(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return unicodedata.normalize("NFKC", str(value)).strip() or None


def japan(key, skipped, root=ROOT):
    book = xlrd.open_workbook(root/key, formatting_info=True)
    for sheet in book.sheets():
        offset = 1 if sheet.name=="DS" and key=="jp337996" else 0
        layout = list(range(offset,offset+11))
        if sheet.name=="Dodge" and key=="jp337996":
            layout = [0,1,2,3,None,4,5,6,7,8,9]
        def at(i,j):
            return cell(sheet.cell_value(i,layout[j])) if layout[j] is not None else None
        head = next((i for i in range(5) if at(i,0)=="車名"),None)
        if head is None or at(head,10) not in ("WLTCモード","JC08モード") or not any(
                at(i,3)==at(i,5)=="型式" for i in range(head+1,head+4)):
            skipped.append([key,sheet.name])
            continue
        merged = {}
        for a,b,c,d in sheet.merged_cells:
            if a>=head+4 and c<12:
                for i in range(a,b):
                    merged[i,c] = cell(sheet.cell_value(a,c))
        for i in range(head+4,sheet.nrows):
            r = [merged.get((i,layout[j]),at(i,j)) for j in range(11)]
            if not r[3] or not r[5] or not r[6] or not re.fullmatch(r"\d+(\.\d+)?", r[6]):
                continue
            yield dict(source=key, sheet=sheet.name, source_row=i+1, cycle=at(head,10),
                       make=r[0], model=r[2] or r[1], type_code=r[3], variant=r[4], engine=r[5],
                       displacement_l=r[6], transmission=r[7], mass_kg=r[8], seats=r[9], km_l=r[10])


def union(rows):
    rows = list(rows)
    return pa.table({k:[r.get(k) for r in rows] for k in dict.fromkeys(k for r in rows for k in r)})


def build():
    ROOT.mkdir(parents=True, exist_ok=True)
    sources = {}
    for key,(url,digest) in PINS.items():
        if key=="kr":
            kr, size = korea()
        else:
            fetch(url, ROOT/key, digest)
            size = (ROOT/key).stat().st_size
        sources[key] = dict(url=url,sha256=digest,bytes=size)
    skipped = []
    tables = dict(kr=kr, cn=union(china((ROOT/"car_info").read_text().splitlines())),
                  ca=union(row for k in PINS if re.fullmatch(r"ca\d+",k) for row in canada(k)),
                  jp=union(row for k in PINS if k.startswith("jp") for row in japan(k,skipped)))
    m = dict(version="0.5",split="review_only",training=False,redistribution=False,
             sources=sources, skipped_japan_sheets=skipped,files={},
             warnings=dict(cn="2019 third-party catalog. No production year inference.",
                           jp="MLIT March 2020. Cycle-specific rows. No VIN inference.",
                           kr="Delisted ad counts, not vehicle counts. form_year as provided.",
                           ca="Canadian model years and test ratings. Keep fuel units distinct."))
    for k,t in tables.items():
        if not len(t):
            raise ValueError("Empty market")
        p=ROOT/(k+".parquet")
        pq.write_table(t,p,compression="zstd")
        m["files"][k]=dict(rows=len(t),columns=t.column_names,bytes=p.stat().st_size,sha256=sha(p),
                            nonempty={name:len(t)-t[name].null_count for name in t.column_names})
    (ROOT/"manifest.json").write_text(json.dumps(m,indent=2))


if __name__ == "__main__":
    build()
