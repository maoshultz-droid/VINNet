"""Bounded, aggregate-only source checks. Never persist external identifiers."""

import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import requests

from .audit import FILES
from .discover import sample

NZ = "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/MVR_Mar26/FeatureServer/0"
DROM = "https://huggingface.co/datasets/zavzyatiy/cars_from_drom.ru_archive_2007-2025"
SIZE = 5397269185
BLOCK = 4194304
VIN = re.compile("[A-HJ-NPR-Z0-9]{17}")


def drom_window(data, first):
    lines = data.split(b"\n")
    if first:
        header = next(csv.reader([lines[0].decode("utf-8-sig")]))
        if (len(header), header[21], header[23]) != (58, "VIN", "Номер кузова"):
            raise ValueError("unexpected Drom header")
    valid = set()
    c = Counter(rows=0, present=0, masks=0, valid=0, body=0, rejected=0)
    for line in lines[1:-1]:
        try:
            row = next(csv.reader([line.decode("utf8")], strict=True))
            if len(row) != 58:
                raise ValueError
        except (ValueError, csv.Error, StopIteration):
            c["rejected"] += 1
            continue
        c["rows"] += 1
        v = row[21].strip().upper()
        c["present"] += int(bool(v))
        c["masks"] += int(bool(re.search("[*?#]|X{4,}", v)))
        c["body"] += int(bool(row[23].strip()))
        if VIN.fullmatch(v):
            c["valid"] += 1
            valid.add(v)
    return dict(c, unique=len(valid))


def drom(offset):
    rev, name, *_ = FILES["drom_hf"]
    end = offset + BLOCK - 1
    with requests.get(
        f"{DROM}/resolve/{rev}/{name}",
        stream=True,
        headers={"Range": f"bytes={offset}-{end}"},
        timeout=35,
    ) as r:
        if (
            r.status_code != 206
            or r.headers.get("Content-Range") != f"bytes {offset}-{end}/{SIZE}"
        ):
            return dict(http=r.status_code, error="Unexpected Content-Range")
        data = r.raw.read(BLOCK)
        if len(data) != BLOCK:
            raise ValueError("short range")
        return dict(
            offset=offset,
            http=206,
            sha256=hashlib.sha256(data).hexdigest(),
            **drom_window(data, offset == 0),
        )


def nz():
    meta = requests.get(NZ, params={"f": "json"}, timeout=25).json()
    params = dict(
        where="1=1",
        outFields="VIN11,MAKE,MODEL,CHASSIS7",
        resultRecordCount=1000,
        orderByFields="OBJECTID",
        f="json",
    )
    r = requests.get(NZ + "/query", params=params, timeout=30)
    r.raise_for_status()
    rows = [f["attributes"] for f in r.json()["features"]]
    families = set()
    c = Counter(rows=len(rows), full=0, prefix_labeled=0, frame_present=0)
    for row in rows:
        v = (row["VIN11"] or "").upper().strip()
        c["length_" + str(len(v))] += 1
        c["full"] += int(bool(VIN.fullmatch(v)))
        c["frame_present"] += int(bool(row["CHASSIS7"]))
        if (
            re.fullmatch("[A-HJ-NPR-Z0-9]{8}", v[:8])
            and "XXXX" not in v[:8]
            and (row["MAKE"] or "").strip()
            and (row["MODEL"] or "").strip()
        ):
            c["prefix_labeled"] += 1
            families.add(v[:8])
    return dict(
        c,
        families=len(families),
        url=NZ,
        fields=params["outFields"],
        revision=meta.get("editingInfo"),
        http=r.status_code,
        sha256=hashlib.sha256(r.content).hexdigest(),
    )


def rdw():
    url = "https://opendata.rdw.nl/api/views/m9d7-ebf2.json"
    meta = requests.get(url, timeout=25).json()
    cols = [x["fieldName"] for x in meta["columns"]]
    r = requests.get(
        "https://opendata.rdw.nl/resource/m9d7-ebf2.json",
        params={"$select": "merk,handelsbenaming", "$limit": 500},
        timeout=25,
    )
    return dict(
        url=url,
        revision=meta.get("rowsUpdatedAt"),
        columns=cols,
        rows=len(r.json()) if r.ok else None,
        http=r.status_code,
        license=meta.get("licenseId"),
    )


def ru():
    url = "https://www.kaggle.com/api/v1/datasets/download/beaver68/cars-dataset-in-russia"
    with requests.get(
        url, params={"datasetVersionNumber": 2}, stream=True, timeout=20
    ) as r:
        r.raise_for_status()
        data = r.raw.read(1000000)
        return dict(
            url=url,
            revision=2,
            http=r.status_code,
            sha256=hashlib.sha256(data).hexdigest(),
            **sample(data),
        )


def main():
    report = {}
    for name, fn in [("RU", ru), ("NZ", nz), ("NL", rdw)] + [
        (f"drom{i}", lambda i=i: drom(i * (SIZE - BLOCK) // 4)) for i in range(5)
    ]:
        try:
            report[name] = fn()
        except Exception as e:
            report[name] = {"error": type(e).__name__}
        print(
            name,
            {
                k: v
                for k, v in report[name].items()
                if k not in ["columns", "sha256", "url"]
            },
            flush=True,
        )
    Path("research/reports/R11.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    )


if __name__ == "__main__":
    main()
