"""Import public WMI facts only. Never execute SQL from the dump."""
import hashlib
import json
import resource
import sqlite3
import time
import zipfile
from collections import defaultdict
from pathlib import Path

import requests

URL = "https://vpic.nhtsa.dot.gov/downloads/vPICList_lite_2026_12.plain.zip"
SHA = "53ddb895add3fa4224db580c34dc7163197b44ccadaefc7d22cd539d74ddb2ef"
DB = Path("data/processed/wmi.db")


def copies(lines):
    table = None
    for line in lines:
        if line.startswith(b"COPY vpic."):
            table = line.split()[1].split(b".")[1]
        elif line.startswith(b"\\."):
            table = None
        elif table in (b"wmi", b"manufacturer", b"make", b"wmi_make"):
            yield table, line.decode().rstrip("\r\n").split("\t")


def build():
    path = Path("data/raw/v.zip")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with requests.get(URL, stream=True, timeout=60) as r, path.open("wb") as f:
            r.raise_for_status()
            for block in r.iter_content(262144):
                f.write(block)
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA:
            raise ValueError("unexpected vPIC archive")
    names, makes, codes = {}, {}, {}
    links = defaultdict(set)
    with zipfile.ZipFile(path) as z, z.open(z.namelist()[0]) as f:
        for table, row in copies(f):
            key, value = row[:2]
            if table == b"manufacturer":
                names[key] = value
            elif table == b"make":
                makes[key] = value
            elif table == b"wmi_make":
                links[key].add(value)
            elif table == b"wmi" and row[8][:10] <= "2026-12-15" and row[8][:4].isdigit():
                codes[key] = (value, row[2])
                links[key].add(row[3])
    DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB) as db:
        db.execute("CREATE TABLE IF NOT EXISTS wmi(code TEXT, manufacturer TEXT, make TEXT)")
        db.execute("DELETE FROM wmi")
        db.executemany("INSERT INTO wmi VALUES(?,?,?)",
                       sorted((code,names.get(m,""),makes.get(mid,""))
                              for k,(code,m) in codes.items() for mid in links[k]))
        db.execute("CREATE INDEX IF NOT EXISTS idx ON wmi(code)")
    return len(set(v[0] for v in codes.values()))


def lookup(db, code):
    rows = db.execute("SELECT manufacturer, make FROM wmi WHERE code=?", (code,)).fetchall()
    return [sorted(set(x for x in col if x)) for col in zip(*rows)] if rows else [[], []]


if __name__ == "__main__":
    start = time.monotonic()
    result = dict(distinct=build(), bytes=DB.stat().st_size, tests={})
    with sqlite3.connect(DB) as db:
        for code in ["1FT", "JTD", "WVW", "KMH"]:
            r = requests.get("https://vpic.nhtsa.dot.gov/api/vehicles/DecodeWMI/"+code,
                             params={"format":"json"}, timeout=20)
            local, brands = lookup(db, code)
            test = dict(http=r.status_code, candidates=len(brands))
            if r.ok and (rows := r.json()["Results"]):
                test.update(manufacturer=rows[0]["ManufacturerName"] in local,
                            make_in_candidates=rows[0]["Make"].upper() in {b.upper() for b in brands})
            result["tests"][code] = test
            time.sleep(1)
    result.update(seconds=time.monotonic()-start,
                  peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    print(json.dumps(result, indent=2))
