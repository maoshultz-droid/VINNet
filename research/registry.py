"""Ministry of Internal Affairs of Ukraine, registration events, CC BY."""
import csv
import hashlib
import io
import re
import zipfile
from itertools import islice
from pathlib import Path

import requests

BASE = "https://data.gov.ua/dataset/0ffd8b75-0628-48cc-952a-9302f9799ec0"
REVS = {
    2025: ("b7e72d22-55f5-4545-87dc-94e6c8ee03ef", "8f45007b47440d614f90bd1a117bd24263e0ae4307ed0a5de0c26dee1ef2bd0f"),
    2026: ("3f13166f-090b-499e-8e23-e9851c5a5f67", "00c9a73e37f04366998a68b86b109a4e9f1fedafe06f133cbc52374fc50e9459"),
}
FORMAT = re.compile("[A-HJ-NPR-Z0-9]{17}")
KEEP = "D_REG BRAND MODEL VIN MAKE_YEAR KIND BODY FUEL CAPACITY POWER_KWT".split()


def events(year, limit):
    uid, digest = REVS[year]
    path = Path(f"data/raw/reestrTZ{year}.zip")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        url = f"{BASE}/resource/{uid}/download/reestrtz{year}.zip"
        with requests.get(url, stream=True, timeout=60) as r, path.open("wb") as f:
            r.raise_for_status()
            for block in r.iter_content(262144):
                f.write(block)
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise ValueError("Archive revision changed, review before use")
    with zipfile.ZipFile(path) as z, z.open(z.namelist()[0]) as f:
        rows = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""),
                              delimiter=";", strict=True)
        for row in islice(rows, limit):
            if None in row or not set(KEEP[:-1]).issubset(row):
                raise ValueError("Unexpected schema")
            yield {k:row.get(k) for k in KEEP}


if __name__ == "__main__":
    for year in REVS:
        values = [r["VIN"].strip().upper() for r in events(year, 10000)]
        valid = [v for v in values if FORMAT.fullmatch(v)]
        print(year, len(values), sum(map(bool, values)), len(valid), len(set(valid)),
              sum(bool(re.search(r"[*?#]|X{4,}", v)) for v in values))
